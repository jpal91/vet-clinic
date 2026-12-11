"""Generate the synthetic 0NF visit log, `data/PawsWell_Visits_0nf.xlsx`.

The simulation creates four clinics, then keeps adding customers and their pets
until there are enough visits. Each pet's visits are simulated as a timeline
(see `Pet.simulate`), driven by the rules in `data/visit_types.json`.

The output is deliberately messy, like a real spreadsheet: every row repeats the
owner, pet and clinic details, lists are packed into single cells, and dates,
vet names, phone numbers and addresses are written inconsistently.

Run it with `uv run gen-data`. Faker is seeded (see `faker_instance.py`), so the
same seed always produces the same workbook.
"""

import csv
import heapq
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import ClassVar

import pandas as pd

from vet_clinic.data import DATA_PATH

from .faker_instance import fake
from .providers import DirtyAddressProvider, PetProvider, VetProvider
from .utils import (
    Medication,
    Service,
    VisitType,
    dirty_date,
    get_medications,
    get_medications_raw,
    get_services,
    get_services_raw,
    load_visit_types,
    random_bool,
)

fake.add_provider(VetProvider)
fake.add_provider(DirtyAddressProvider)
fake.add_provider(PetProvider)

# Visits are only recorded inside this window (the clinic opened in 2020).
WINDOW_START, WINDOW_END = date(2020, 1, 1), date(2026, 9, 30)
VISIT_TYPES = load_visit_types()
SERVICES = get_services()
MEDICATIONS = get_medications()


def random_chance(prob: float):
    """Return True with probability `prob` (0 to 1)."""
    return fake.random.random() <= prob


@dataclass
class Visit:
    """One simulated visit. The invoice number is assigned when it is written."""

    visit_date: date
    visit_type: str
    pet: "Pet"
    weight: int
    services: list[Service]
    prescriptions: list[Medication]
    invoice_no: int | None = None

    def data_row(self):
        """Return the visit as one 0NF row, in `VISITS_COLUMNS` order.

        This is where the mess is added: a random date format, a random
        spelling of the vet's name, the owner's address as of this visit, and
        services, prescriptions and technicians joined with ";". Payment
        (full, partial or none) is also decided here.
        """
        owner = self.pet.owner
        clinic = self.pet.owner.clinic
        total_due = self.invoiced_total()

        match owner.paid_amount():
            case "full":
                amount_paid = total_due
            case "partial":
                amount_paid = fake.random_int(1, int(total_due))
            case _:
                amount_paid = 0

        return [
            self.invoice_no,
            dirty_date(self.visit_date),
            self.visit_type,
            clinic.name,
            clinic.phone_no,
            owner.first_name,
            owner.last_name,
            owner.phone_number,
            owner.email_address,
            owner.customer_address(self.visit_date),
            self.pet.name,
            self.pet.dirty_dob,
            self.pet.sex,
            self.pet.species,
            self.pet.breed,
            self.weight,
            clinic.random_vet().dirty_name,
            ";".join(
                fake.random_elements(
                    clinic.technicians, length=fake.random_int(1, 3), unique=True
                )
            ),
            ";".join(s.to_string() for s in self.services),
            ";".join(med.to_string() for med in self.prescriptions),
            owner.insurance,
            self.pet.policy_id,
            float(f"{total_due:.2f}"),
            float(f"{amount_paid:.2f}"),
            fake.random_element(["Cash", "Credit", "Check"])
            if amount_paid > 0
            else None,
        ]

    def invoiced_total(self):
        """Return the invoice total: the sum of the services' list prices."""
        return sum(s.cost for s in self.services)


class Pet:
    """A pet and its life: birth, first visit, spay/neuter and death dates.

    The dates are chosen when the pet is created; `simulate()` then turns them
    into a list of visits.
    """

    def __init__(self, owner: "Customer"):
        self.name = fake.pet_name()
        self.dob = fake.date_between(
            WINDOW_START - timedelta(days=365 * 12), WINDOW_END - timedelta(weeks=8)
        )
        self.sex = "M" if random_bool() else "F"
        self.owner = owner

        self.policy_id = self.insurance_policy()

        species, breed = fake.pet_species_w_breed()
        self.species = species
        self.weight = (
            fake.random_int(20, 90) if species == "Dog" else fake.random_int(6, 15)
        )
        self.breed = breed

        # Service name -> pet's age in days when it was last given; used to
        # skip services (such as vaccines) that are not due yet.
        self.interval_map: dict[str, int] = {}
        self.alive = True
        # Lifespan of 8 to 20 years, but always alive for at least the first
        # month of the window so the pet has room for a first visit.
        self.death_date = fake.date_between(
            self.dob + timedelta(days=365 * 8), self.dob + timedelta(365 * 20)
        )
        self.death_date = max(self.death_date, WINDOW_START + timedelta(days=30))
        self.first_visit_date = fake.date_between(
            max(self.dob + timedelta(weeks=8), WINDOW_START),
            min(self.death_date, WINDOW_END),
        )

        first_visit_delta = self.first_visit_date - self.dob
        age_at_first = first_visit_delta.days / 365
        spn_min, spn_max, prob = VISIT_TYPES["Surgery"].spay_neuter_info()
        self.sn_date = None

        # Pets young enough at their first visit start intact and may get a
        # planned spay/neuter. Older pets are assumed already fixed (80%).
        if age_at_first < spn_max:
            self.intact = True

            if random_chance(prob):
                self.sn_date = fake.date_between(
                    max(
                        self.dob + timedelta(days=int(spn_min * 365)),
                        self.first_visit_date,
                    ),
                    self.dob + timedelta(days=int(spn_max * 365)),
                )
        else:
            self.intact = random_chance(0.2)

    def visit_date(self):
        return fake.date_between(self.dob)

    @property
    def dirty_dob(self):
        return dirty_date(self.dob)

    def simulate(self) -> list[Visit]:
        """Simulate the pet's visits inside the window, in date order.

        A min-heap holds the next scheduled date for each visit type, as
        (date, visit type, planned spay/neuter). The earliest one is popped,
        turned into a visit, and that type's following date is pushed back.
        The loop ends at the window's end or after the End of Life Care visit.
        """
        heap: list[tuple[date, str, bool]] = []
        visits = []

        if self.sn_date:
            heapq.heappush(heap, (self.sn_date, "Surgery", True))

        # Seed the heap with each visit type's first date.
        for vt in VISIT_TYPES.values():
            if vt.schedule.kind == "once":
                heapq.heappush(heap, (self.first_visit_date, "Initial Visit", False))
            elif vt.schedule.kind != "terminal":
                if vt.name == "Surgery" and self.sn_date:
                    continue
                nxt = self.next_visit(vt.name, self.first_visit_date)
                if nxt:
                    heapq.heappush(heap, (nxt, vt.name, False))
            elif self.death_date < WINDOW_END:
                heapq.heappush(heap, (self.death_date, "End of Life Care", False))

        while heap and self.alive:
            when, vt_name, planned = heapq.heappop(heap)

            assert when >= WINDOW_START
            if when > WINDOW_END:
                break

            visit = self.build_visit(when, VISIT_TYPES[vt_name], planned)
            visits.append(visit)

            nxt = self.next_visit(vt_name, when)
            if nxt:
                heapq.heappush(heap, (nxt, vt_name, False))

        return visits

    def build_visit(self, when: date, vt: VisitType, planned_neuter=False) -> Visit:
        """Pick the services and medications for one visit of type `vt`.

        Each service rule in the visit type is applied with its probability.
        Options are filtered by the pet's age, sex, species and intact status,
        and by how long ago the service was last given; one option is then
        picked by weight. On a planned spay/neuter (`planned_neuter`), one-of
        groups are limited to the spay/neuter options. The pet's weight drifts
        a little after each visit.
        """
        age_days = (when - self.dob).days
        services = []
        medications = []

        for service in vt.services:
            if not (random_chance(service.probability)):
                continue

            possible_choices = [
                opt
                for opt in service.options
                if not (
                    age_days < (opt.min_age_years or 0) * 365
                    or age_days > (opt.max_age_years or age_days) * 365
                    or self.sex != (opt.sex or self.sex)
                    or (opt.requires_intact and not self.intact)
                    or (planned_neuter and service.pick_one and not opt.requires_intact)
                    or self.species not in SERVICES[opt.service].species
                )
            ]

            if not possible_choices:
                continue

            opt = fake.random.choices(
                possible_choices, weights=[o.weight for o in possible_choices]
            )[0]

            serv = SERVICES[opt.service]

            if opt.interval_days:
                last = self.interval_map.get(opt.service)

                if last is not None and age_days < last + opt.interval_days:
                    continue

                self.interval_map[opt.service] = age_days

            if opt.requires_intact:
                self.intact = False

            quant = fake.random_int(*opt.quantity)

            for _ in range(quant):
                services.append(serv)

        age_years = age_days / 365

        for meds in vt.medications:
            if (
                not random_chance(meds.probability)
                or (meds.min_age_years and age_years < meds.min_age_years)
                or (meds.max_age_years and age_years > meds.max_age_years)
            ):
                continue

            key = (self.species, meds.category)
            if not key in MEDICATIONS:
                continue

            rand_meds = fake.random_elements(
                MEDICATIONS[key], length=fake.random_int(*meds.count), unique=True
            )

            medications.extend(rand_meds)

        if vt.schedule.kind == "terminal":
            self.alive = False

        weight = self.weight
        self.weight = (
            fake.random_int(max(self.weight - 5, 10), min(self.weight + 5, 90))
            if self.species == "Dog"
            else fake.random_int(max(self.weight - 1, 6), min(self.weight + 1, 15))
        )

        return Visit(
            when,
            vt.name,
            self,
            weight,
            services,
            medications,
        )

    def next_visit(self, vt_name: str, last: date):
        """Return the next date for a visit type after `last`, or None.

        - once / terminal: no repeat.
        - recurring: `interval_days` later, plus or minus `jitter_days`, with a
          chance of skipping one interval; pushed later until the pet is old
          enough, and dropped if the pet would no longer be alive.
        - random: an exponential gap, so visits arrive at `annual_rate` per
          year on average, raised by `senior_multiplier` from age 7.
        """
        vt = VISIT_TYPES[vt_name]

        if vt.schedule.kind == "once" or vt.schedule.kind == "terminal":
            return
        elif vt.schedule.kind == "recurring":
            interval_date = last + timedelta(days=vt.schedule.interval_days)
            nxt_date = fake.date_between(
                interval_date - timedelta(days=vt.schedule.jitter_days),
                interval_date + timedelta(days=vt.schedule.jitter_days),
            )

            if random_chance(vt.schedule.skip_probability):
                nxt_date += timedelta(days=vt.schedule.interval_days)

            min_age = vt.schedule.min_age_years * 365
            age_at_time = nxt_date - self.dob
            death_delta = self.death_date - self.dob

            if age_at_time.days >= death_delta.days:
                return

            while age_at_time.days < min_age:
                if age_at_time.days >= death_delta.days:
                    return

                nxt_date += timedelta(days=vt.schedule.interval_days)
                age_at_time = nxt_date - self.dob

            return nxt_date
        elif vt.schedule.kind == "random":
            age = last - self.dob
            rate = vt.schedule.annual_rate

            if (age.days / 365) >= 7.0:
                rate *= vt.schedule.senior_multiplier

            gap_days = fake.random.expovariate(rate) * 365

            return last + timedelta(days=gap_days)

    def insurance_policy(self):
        """Return a unique policy number in the insurer's format, or None."""
        if not self.owner.insurance:
            return

        nbrs = str(fake.unique.random_int(100_000_000, 999_999_999))
        match self.owner.insurance:
            case "InsuraPet":
                ltrs = "".join(fake.random_letters(5))
                return f"insurapet-{ltrs}-{nbrs[::-1]}"
            case "PawShield":
                ltrs = "".join(fake.random_letters(10))
                return f"{nbrs}-{ltrs}-ps"
            case _:
                seq = list(fake.random_letters(9)) + [*nbrs]
                fake.random.shuffle(seq)
                return "".join(seq)


class Customer:
    """A pet owner. Owns one to three pets and uses a single clinic.

    About 10% have no email, and 25% move once during the window, so their
    address changes partway through their visit history.
    """

    # Weighted choices: number of pets per owner, and how each invoice is paid.
    pet_dist: ClassVar[OrderedDict] = OrderedDict([(1, 0.7), (2, 0.25), (3, 0.05)])
    payment_amt: ClassVar[OrderedDict] = OrderedDict([
        ("full", 0.9),
        ("partial", 0.05),
        ("none", 0.05),
    ])

    def __init__(self, clinic: "Clinic"):
        self.first_name = fake.first_name()
        self.last_name = fake.last_name()
        self.phone_number = fake.basic_phone_number()
        self.email_address = self._gen_email_address() if random_chance(0.9) else None
        self.address = fake.dirty_address()
        self.old_address = fake.dirty_address()
        # Move date; WINDOW_START means the owner never moved.
        self.moved = (
            fake.date_between(WINDOW_START, WINDOW_END)
            if random_chance(0.25)
            else WINDOW_START
        )
        self.clinic = clinic
        self.insurance = fake.random_element([
            "InsuraPet",
            "PawShield",
            "Universal Animal",
            None,
        ])

    def no_of_pets(self):
        return fake.random_elements(self.pet_dist, length=1, use_weighting=True)[0]

    def customer_address(self, when: date):
        """Return the address the owner had on date `when`."""
        if when < self.moved:
            return self.old_address
        else:
            return self.address

    def paid_amount(self):
        """Pick how an invoice is paid: "full", "partial" or "none"."""
        return fake.random_elements(self.payment_amt, length=1, use_weighting=True)[0]

    def _gen_email_address(self):
        domain = fake.free_email_domain()
        match fake.random_int(0, 2):
            case 0:
                return f"{self.first_name}{self.last_name}@{domain}"
            case 1:
                nbrs = fake.random_int(10, 99)
                return f"{self.first_name.lower()}{nbrs}@{domain}"
            case _:
                return f"{self.last_name.lower()}.{self.first_name[0].lower()}@{domain}"


class Veterinarian:
    def __init__(self):
        self.first_name = fake.first_name()
        self.last_name = fake.last_name()

    @property
    def dirty_name(self) -> str:
        """Return the vet's name the way staff might write it on a visit row.

        One of "Dr. Last" (1 in 4), "Dr. F. Last" (1 in 4) or "Last, First"
        (1 in 2). The clinic sheet always has the clean "First Last".
        """
        pick = fake.random_int(0, 3)

        match pick:
            case 0:
                return "Dr. " + self.last_name
            case 1:
                first_initial = self.first_name[0]
                return f"Dr. {first_initial}. {self.last_name}"
            case _:
                return f"{self.last_name}, {self.first_name}"


class Clinic:
    """A PawsWell location with three vets and five technicians."""

    def __init__(self):
        self.street_name = fake.street_name()
        self.name = "PawsWell - " + self.street_name
        self.vets = [Veterinarian() for _ in range(3)]
        self.technicians = [f"{fake.first_name()} {fake.last_name()}" for _ in range(5)]
        self.phone_no = fake.basic_phone_number()

    def random_vet(self) -> Veterinarian:
        return fake.random_element(self.vets)


def generate_visits(target: int) -> tuple[list[Visit], list[Clinic]]:
    """Add customers and simulate their pets until there are `target` visits.

    The last customer's pets are simulated in full, so the total can go a
    little over `target`. Visits are returned in date order.
    """
    clinics = [Clinic() for _ in range(4)]
    visits: list[Visit] = []
    while len(visits) < target:
        customer = Customer(fake.random_element(clinics))
        for _ in range(customer.no_of_pets()):
            visits.extend(Pet(customer).simulate())
    visits.sort(key=lambda v: v.visit_date)
    return visits, clinics


VISITS_COLUMNS = [
    "InvoiceNo",
    "VisitDate",
    "VisitType",
    "Clinic",
    "ClinicPhone",
    "OwnerFirstName",
    "OwnerLastName",
    "OwnerPhone",
    "OwnerEmail",
    "OwnerAddress",
    "PetName",
    "PetDOB",
    "PetSex",
    "Species",
    "Breed",
    "PetWeightLbs",
    "AttendingVet",
    "Technicians",
    "Services",
    "Prescriptions",
    "InsuranceProvider",
    "PolicyNumber",
    "InvoiceTotal",
    "AmountPaid",
    "PaymentMethod",
]

CLINIC_COLUMNS = ["ClinicName", "ClinicPhone", "Veterinarians", "Technicians"]
SERVICES_COLUMNS = ["Name", "Category", "Species", "Cost"]
MEDICATIONS_COLUMNS = [
    "Name",
    "Category",
    "Species",
    "Form",
    "MinDosage",
    "MaxDosage",
    "Measurement",
]


def write_csv(visits: list[Visit], path: Path, start_invoice: int | None = None) -> int:
    """Write only the visit log as a CSV. Not used by `main`; kept as an option.

    Invoice numbers are assigned in date order, starting at `start_invoice` or
    at a random 5-digit number.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    invoice_no = (
        start_invoice if start_invoice is not None else fake.random_int(10_000, 99_999)
    )

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(VISITS_COLUMNS)

        for visit in sorted(visits, key=lambda v: v.visit_date):
            visit.invoice_no = invoice_no
            invoice_no += 1

            row = visit.data_row()
            assert len(row) == len(VISITS_COLUMNS), (
                "data_row() and VISITS_COLUMNS are out of sync"
            )
            writer.writerow(row)

    return len(visits)


def write_xlsx(
    visits: list[Visit],
    clinics: list[Clinic],
    path: Path,
    start_invoice: int | None = None,
):
    """Write the 0NF workbook: the visit log plus three supplement sheets.

    Invoice numbers are assigned in date order, starting at `start_invoice` or
    at a random 5-digit number. The supplement sheets hold the clinic roster
    and the service and medication lists, as a clinic would keep them.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    invoice_no = (
        start_invoice if start_invoice is not None else fake.random_int(10_000, 99_999)
    )

    visit_rows = []
    clinic_rows = []
    services_rows = []
    medications_rows = []

    for visit in sorted(visits, key=lambda v: v.visit_date):
        visit.invoice_no = invoice_no
        invoice_no += 1

        visit_rows.append(visit.data_row())

    for clinic in clinics:
        row = [
            clinic.street_name,
            clinic.phone_no,
            ";".join([f"{dr.first_name} {dr.last_name}" for dr in clinic.vets]),
            ";".join(clinic.technicians),
        ]

        clinic_rows.append(row)

    for service in get_services_raw():
        row = [";".join(v) if k == "species" else v for k, v in service.items()]
        services_rows.append(row)

    for med in get_medications_raw():
        row = [";".join(v) if k == "species" else v for k, v in med.items()]
        medications_rows.append(row)

    visit_df = pd.DataFrame(visit_rows, columns=VISITS_COLUMNS)
    clinic_df = pd.DataFrame(clinic_rows, columns=CLINIC_COLUMNS)
    service_df = pd.DataFrame(services_rows, columns=SERVICES_COLUMNS)
    med_df = pd.DataFrame(medications_rows, columns=MEDICATIONS_COLUMNS)

    with pd.ExcelWriter(path) as writer:
        visit_df.to_excel(writer, sheet_name="PawsWell_Visits", index=False)
        print(f"Wrote {len(visit_df)} rows to sheet - PawsWell_Visits")
        clinic_df.to_excel(writer, sheet_name="Supplement_Clinics", index=False)
        print(f"Wrote {len(clinic_df)} rows to sheet - Supplement_Clinics")
        service_df.to_excel(writer, sheet_name="Supplement_Services", index=False)
        print(f"Wrote {len(service_df)} rows to sheet - Supplement_Services")
        med_df.to_excel(writer, sheet_name="Supplement_Medications", index=False)
        print(f"Wrote {len(med_df)} rows to sheet - Supplement_Medications")

    owners = len({v.pet.owner for v in visits})
    pets = len({v.pet for v in visits})

    print(f"Owner count - {owners}")
    print(f"Pet count - {pets}")


def main(count=2000):
    """Entry point for `uv run gen-data`: simulate about `count` visits."""
    visits, clinics = generate_visits(count)
    write_xlsx(visits, clinics, DATA_PATH / "PawsWell_Visits_0nf.xlsx")

    # n = write_csv(visits, DATA_PATH / "PawsWell_Visits_0nf.csv")
    # print(f"{n} rows written")
