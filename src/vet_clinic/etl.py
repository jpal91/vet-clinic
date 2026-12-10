import re
from dataclasses import dataclass
from datetime import date
from datetime import datetime as dt
from typing import Any, Literal

import pandas as pd
from pandas import DataFrame, Series

from vet_clinic.data import DATA_PATH

ADDRESS_REGEX = re.compile(r"(\d+[A-Za-z \.]+),([\w ]+), (\w{2})( \d+)?")
PHONE_NUMBER_REGEX = re.compile(r"\(?(\d{3})(\)|-)?(\d{3})-?(\d{4})")
SERVICE_REGEX = re.compile(r"([\w\s/()\-]+)\(\$([\d\.]+)\)")
PRESCRIPTIONS_REGEX = re.compile(r"([\w \-()/]+)\s(\d+)\w*\s+x(\d+)")

VET_DOCTOR_NAME_REGEX = re.compile(r"Dr.\s?(\w\.?)? (\w+)")
VET_NAME_REGEX = re.compile(r"(\w+), (\w+)")


class Address:
    def __init__(self, address: str):
        matches = ADDRESS_REGEX.match(address)

        assert matches is not None

        self.address = matches.group(1)
        self.city = matches.group(2)
        self.state = matches.group(3)
        self.zip_code = matches.group(4)


@dataclass
class ToExcel:
    @classmethod
    def columns(cls) -> list[str]:
        return [to_pascal_case(t) for t in cls.__dataclass_fields__]

    def data_row(self) -> list[Any]:
        return list(self.__dict__.values())


@dataclass
class Owner(ToExcel):
    owner_ID: int
    first_name: str
    last_name: str
    phone_number_text: str
    email_address_text: str
    street_address: str
    city: str
    state: str
    zip_code: str | None = None

    def key(self) -> str:
        return f"{self.first_name}{self.last_name}"


@dataclass
class Clinic(ToExcel):
    clinic_ID: int
    clinic_name: str
    phone_number_text: str


@dataclass
class Service(ToExcel):
    service_ID: int
    service_name: str
    service_type: str
    cost: float


@dataclass
class Medication(ToExcel):
    medication_ID: int
    medication_name: str
    category: str
    form: str
    measurement: str
    min_dose: int
    max_dose: int


@dataclass
class Prescription(ToExcel):
    visit_ID: int
    medication_ID: int
    dose_amount: int
    quantity: int


@dataclass
class Pet(ToExcel):
    pet_ID: int
    owner_ID: int
    pet_name: str
    date_of_birth: date
    sex: Literal["M", "F"]
    species: Literal["Dog", "Cat"]
    breed: str
    insurance_provider: str | None = None
    policy_number: str | None = None

    def __eq__(self, other):
        return self.pet_name == other.pet_name


@dataclass
class Staff(ToExcel):
    staff_ID: int
    clinic_ID: int
    first_name: str
    last_name: str
    staff_type: str

    def is_same_as(self, name: str) -> bool:
        if name == f"{self.first_name} {self.last_name}":
            return True

        match = VET_DOCTOR_NAME_REGEX.match(name)

        if match is None:
            match = VET_NAME_REGEX.match(name)
            assert match is not None
            first_name_or_initial = match.group(2)
            last_name = match.group(1)
        else:
            assert match is not None
            first_name_or_initial = (match.group(1) or "").removesuffix(".")
            last_name = match.group(2)

        return (
            self.first_name == first_name_or_initial
            or self.first_name.startswith(first_name_or_initial)
        ) and self.last_name == last_name


@dataclass
class Visit(ToExcel):
    visit_ID: int
    pet_ID: int
    vet_ID: int
    clinic_ID: int
    invoice_number: int
    visit_date: date
    visit_type: str
    pet_weight_pounds: str
    amount_paid: float
    payment_method: str


@dataclass
class VisitService(ToExcel):
    visit_ID: int
    service_ID: int
    quantity: int
    price_charged: float


@dataclass
class VisitTechnician(ToExcel):
    visit_ID: int
    staff_ID: int


def to_pascal_case(title: str) -> str:
    return "".join([word.capitalize() for word in title.split("_")])


def clean_phone_num(raw_num: str):
    matches = PHONE_NUMBER_REGEX.match(raw_num)

    assert matches is not None

    return f"{matches.group(1)}{matches.group(3)}{matches.group(4)}"


def clean_date(raw_dob: str) -> date:
    res = None
    for opt in ["%Y/%m/%d", "%m/%d/%Y", "%Y-%m-%d"]:
        try:
            res = dt.strptime(raw_dob, opt).date()
        except ValueError:
            pass
        else:
            break

    assert isinstance(res, date)
    return res


def create_clinics(df: DataFrame) -> dict[str, Clinic]:
    clinics = {
        row["ClinicName"]: Clinic(
            clinic_ID=i,
            clinic_name=row["ClinicName"],
            phone_number_text=clean_phone_num(row["ClinicPhone"]),
        )
        for i, (_, row) in enumerate(df.iterrows())
    }

    return clinics


def create_owner(df: Series, idx: int) -> Owner:
    address = Address(df["OwnerAddress"])
    customer = Owner(
        owner_ID=idx,
        first_name=df["OwnerFirstName"],
        last_name=df["OwnerLastName"],
        phone_number_text=df["OwnerPhone"],
        email_address_text=df["OwnerEmail"],
        street_address=address.address,
        city=address.city,
        state=address.state,
        zip_code=address.zip_code,
    )

    return customer


def create_owners(visits: DataFrame) -> dict[str, Owner]:
    owners = {}
    for i, (_, row) in enumerate(visits.iterrows()):
        owner = create_owner(row, i)
        key = owner.key()

        if key in owners:
            current = owners[key]
            current.street_address = owner.street_address
            current.city = owner.city
            current.state = owner.state
            current.zip_code = owner.zip_code
        else:
            owners[key] = owner

    return owners


def create_visit_services(
    services_str: str, service_map: dict[str, Service], vid: int
) -> list[VisitService]:
    services = {}

    for srv in services_str.split(";"):
        if not srv:
            continue
        matches = SERVICE_REGEX.match(srv)
        assert matches is not None

        service_type = matches.group(1).strip()
        price_charged = matches.group(2).strip()
        service = service_map[service_type]

        if service_type in services:
            services[service_type].quantity += 1
            continue

        services[service_type] = VisitService(
            visit_ID=vid,
            service_ID=service.service_ID,
            quantity=1,
            price_charged=float(price_charged),
        )

    return list(services.values())


def create_services(df: DataFrame) -> dict[str, Service]:
    return {
        row["Name"]: Service(
            service_ID=i,
            service_name=row["Name"],
            service_type=row["Category"],
            cost=row["Cost"],
        )
        for i, (_, row) in enumerate(df.iterrows())
    }


def create_prescriptions(
    prescriptions_str: str, medications: dict[str, Medication], vid: int
) -> list[Prescription]:
    prescriptions = []

    for med in prescriptions_str.split(";"):
        if not med:
            continue
        matches = PRESCRIPTIONS_REGEX.match(med)
        assert matches is not None

        med = matches.group(1).strip()
        dose = int(matches.group(2))
        quantity = int(matches.group(3))
        medication = medications[med]

        prescriptions.append(
            Prescription(
                visit_ID=vid,
                medication_ID=medication.medication_ID,
                dose_amount=dose,
                quantity=quantity,
            )
        )

    return prescriptions


def create_medications(df: DataFrame) -> dict[str, Medication]:
    return {
        row["Name"]: Medication(
            medication_ID=i,
            medication_name=row["Name"],
            category=row["Category"],
            form=row["Form"],
            measurement=row["Measurement"],
            min_dose=int(row["MinDosage"]),
            max_dose=int(row["MaxDosage"]),
        )
        for i, (_, row) in enumerate(df.iterrows())
    }


def create_pets(visits: DataFrame, owners: dict[str, Owner]) -> dict[str, Pet]:
    pets = {}

    for i, (_, row) in enumerate(visits.iterrows()):
        first, last = row["OwnerFirstName"], row["OwnerLastName"]
        owner = owners[f"{first}{last}"]
        pet_name = row["PetName"]
        key = f"{pet_name}{owner.owner_ID}"

        if key in pets:
            continue

        pets[key] = Pet(
            pet_ID=i,
            owner_ID=owner.owner_ID,
            pet_name=pet_name,
            date_of_birth=row["PetDOB"],
            sex=row["PetSex"],
            species=row["Species"],
            breed=row["Breed"],
            insurance_provider=row["InsuranceProvider"],
            policy_number=row["PolicyNumber"],
        )

    return pets


def create_staff(cdf: DataFrame, clinic_map: dict[str, Clinic]) -> dict[str, Staff]:
    staff = {}
    idx = 0

    for _, row in cdf.iterrows():
        clinic = row["ClinicName"]
        clinic_id = clinic_map[clinic].clinic_ID
        vets: list[str] = row["Veterinarians"].split(";")
        techs: list[str] = row["Technicians"].split(";")

        for name in vets:
            f, l = name.split(" ")
            staff[name] = Staff(
                staff_ID=idx,
                clinic_ID=clinic_id,
                first_name=f,
                last_name=l,
                staff_type="Vet",
            )
            idx += 1

        for name in techs:
            f, l = name.split(" ")
            staff[name] = Staff(
                staff_ID=idx,
                clinic_ID=clinic_id,
                first_name=f,
                last_name=l,
                staff_type="Technician",
            )
            idx += 1

    return staff


def create_visit_technicians(
    tech_str: str, staff_map: dict[str, Staff], vid: int
) -> list[VisitTechnician]:
    v_techs = []

    for tech in tech_str.split(";"):
        staff = staff_map[tech]

        v_techs.append(VisitTechnician(visit_ID=vid, staff_ID=staff.staff_ID))

    return v_techs


def create_visits(
    vdf: DataFrame,
    owners: dict[str, Owner],
    pets: dict[str, Pet],
    staff: dict[str, Staff],
    clinics: dict[str, Clinic],
    services: dict[str, Service],
    medications: dict[str, Medication],
) -> tuple[list[Visit], list[VisitService], list[Prescription], list[VisitTechnician]]:
    visits = []
    visit_services = []
    visit_prescriptions = []
    visit_technicians = []

    for i, (_, row) in enumerate(vdf.iterrows()):
        first, last = row["OwnerFirstName"], row["OwnerLastName"]
        owner = owners[f"{first}{last}"]
        pet = pets[f"{row['PetName']}{owner.owner_ID}"]
        clinic = clinics[row["Clinic"]]
        vet: Staff = next(
            iter([v for v in staff.values() if v.is_same_as(row["AttendingVet"])])
        )

        visit = Visit(
            visit_ID=i,
            pet_ID=pet.pet_ID,
            vet_ID=vet.staff_ID,
            clinic_ID=clinic.clinic_ID,
            invoice_number=row["InvoiceNo"],
            visit_date=row["VisitDate"],
            visit_type=row["VisitType"],
            pet_weight_pounds=row["PetWeightLbs"],
            amount_paid=row["AmountPaid"],
            payment_method=row["PaymentMethod"],
        )
        # print(row, type(row["Prescriptions"]))
        v_services = create_visit_services(row["Services"], services, i)
        v_prescriptions = create_prescriptions(row["Prescriptions"], medications, i)
        v_techs = create_visit_technicians(row["Technicians"], staff, i)

        visits.append(visit)
        visit_services.extend(v_services)
        visit_prescriptions.extend(v_prescriptions)
        visit_technicians.extend(v_techs)

    return visits, visit_services, visit_prescriptions, visit_technicians


def load_data_from_excel() -> dict[str, DataFrame]:
    sheets = {}

    with pd.ExcelFile(DATA_PATH / "PawsWell_Visits_0nf.xlsx") as xlsx:
        sheets["visits"] = pd.read_excel(
            xlsx, "PawsWell_Visits", dtype=str, keep_default_na=False
        )
        sheets["clinics"] = pd.read_excel(xlsx, "Supplement_Clinics")
        sheets["services"] = pd.read_excel(xlsx, "Supplement_Services")
        sheets["medications"] = pd.read_excel(xlsx, "Supplement_Medications")

    return sheets


def parse_visits_rows(df: DataFrame) -> DataFrame:
    visits = (
        df
        # .astype(object)
        # .where(df.notna(), None)
        .transform({
            **{col: lambda x: x for col in df.columns},
            "VisitDate": clean_date,
            "Clinic": lambda x: x.removeprefix("PawsWell - "),
            "PetDOB": clean_date,
            "ClinicPhone": clean_phone_num,
            "OwnerPhone": clean_phone_num,
            "PetWeightLbs": int,
            "InvoiceTotal": float,
            "AmountPaid": float,
        }).sort_values(by="VisitDate")
    )

    return visits


def clean_and_serialize_rows(sheets: dict[str, DataFrame]) -> dict[str, list[Any]]:
    visits_df = parse_visits_rows(sheets["visits"])
    owners = create_owners(visits_df)
    clinics = create_clinics(sheets["clinics"])
    services = create_services(sheets["services"])
    medications = create_medications(sheets["medications"])

    pets = create_pets(visits_df, owners)
    staff = create_staff(sheets["clinics"], clinics)
    visits, v_services, prescriptions, v_techs = create_visits(
        visits_df, owners, pets, staff, clinics, services, medications
    )

    return {
        "Owner": list(owners.values()),
        "Pet": list(pets.values()),
        "Staff": list(staff.values()),
        "Visit": visits,
        "Clinic": list(clinics.values()),
        "Service": list(services.values()),
        "Medication": list(medications.values()),
        "VisitService": v_services,
        "Prescription": prescriptions,
        "VisitTechnician": v_techs,
    }


def create_normalized_excel(cleaned: dict[str, list[ToExcel]]):
    path = DATA_PATH / "PawsWell_Visits_normalized.xlsx"
    dataframes = {
        k: pd.DataFrame([item.data_row() for item in v], columns=v[0].columns())
        for k, v in cleaned.items()
    }

    with pd.ExcelWriter(path) as writer:
        for key, val in dataframes.items():
            val.to_excel(writer, sheet_name=key, index=False)


def run_pipeline():
    data = load_data_from_excel()
    cleaned = clean_and_serialize_rows(data)
    create_normalized_excel(cleaned)


if __name__ == "__main__":
    # add_str = "4146 Daniel Burgs Common, Charlotte, NC"
    # add = Address(add_str)
    # print(add.address, add.city, add.state, add.zip_code)

    # phone = "(919)789-3414"7
    # phone = "9197893414"
    # phone = "919-789-3414"
    # print(clean_phone_num(phone))

    # for d in ["2008/01/02", "2008-01-03", "01/04/2008"]:
    #     print(clean_dob(d))

    # sheets = load_data_from_excel()
    # visits = sheets["visit"]
    # visits["VisitDate"] = visits["VisitDate"].transform(clean_date)
    # print(visits.head())

    # print(Medication.columns())
    # clinic = Clinic(clinic_ID=1, clinic_name="Test", phone_number_text="9195551234")
    # print(clinic.__dict__)
    # srv = "New Patient Exam ($80.00)"
    # match = SERVICE_REGEX.match(srv)
    # print(srv)

    run_pipeline()
