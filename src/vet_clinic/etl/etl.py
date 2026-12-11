"""Clean the 0NF visit log and split it into the ten 3NF tables.

Reads `data/PawsWell_Visits_0nf.xlsx` and writes two outputs with the same data:

- `data/PawsWell_Visits_normalized.xlsx`: one sheet per table
- `sql/migrations/002_seed.sql`: one multi-row INSERT per table

Run it with `uv run etl`. Surrogate keys are assigned from 1, in the order rows
are first seen, so the output only changes when the input workbook changes.
"""

import textwrap
from datetime import date
from datetime import datetime as dt
from typing import Any

import pandas as pd
from pandas import DataFrame, Series

from vet_clinic.data import DATA_PATH, SQL_PATH
from vet_clinic.etl.types import (
    PHONE_NUMBER_REGEX,
    PRESCRIPTIONS_REGEX,
    SERVICE_REGEX,
    Address,
    Clinic,
    Medication,
    Owner,
    Pet,
    Prescription,
    Service,
    Staff,
    ToExcel,
    Visit,
    VisitService,
    VisitTechnician,
)


def clean_phone_num(raw_num: str):
    """Reduce a phone number in any of the 0NF formats to its 10 digits."""
    matches = PHONE_NUMBER_REGEX.match(raw_num)

    assert matches is not None

    return f"{matches.group(1)}{matches.group(3)}{matches.group(4)}"


def clean_date(raw_dob: str) -> date:
    """Parse a date written in any of the three 0NF formats.

    The formats are 2020/01/02, 01/02/2020 and 2020-01-02. None of them can be
    mistaken for another, so the first format that parses is correct.
    """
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
    """Build the Clinic table from the Supplement_Clinics sheet, keyed by name."""
    clinics = {
        row["ClinicName"]: Clinic(
            clinic_ID=i,
            clinic_name=row["ClinicName"],
            phone_number_text=clean_phone_num(row["ClinicPhone"]),
        )
        for i, (_, row) in enumerate(df.iterrows(), start=1)
    }

    return clinics


def owner_key(row: Series) -> str:
    """Return the key that identifies a visit row's owner: name + phone number.

    Email can't be used because some owners never gave one, and a name alone
    could be shared by two people. Name and phone together identify each owner
    in this data. Call it on rows from `parse_visits_rows`, after the phone
    number has been reduced to its digits.
    """
    return f"{row['OwnerFirstName']}|{row['OwnerLastName']}|{row['OwnerPhone']}"


def create_owner(df: Series, idx: int) -> Owner:
    """Build an Owner from one visit row, splitting the address into its parts."""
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
    """Build the Owner table, one row per distinct owner, keyed by `owner_key`.

    `visits` must be sorted by date (see `parse_visits_rows`). Owners who moved
    appear with different addresses on different visits; each later row
    overwrites the address, so every owner keeps their latest one.
    """
    owners = {}
    i = 1
    for _, row in visits.iterrows():
        owner = create_owner(row, i)
        key = owner_key(row)

        if key in owners:
            # Already seen: keep the ID, update to the newer address.
            current = owners[key]
            current.street_address = owner.street_address
            current.city = owner.city
            current.state = owner.state
            current.zip_code = owner.zip_code
        else:
            owners[key] = owner
            i += 1

    return owners


def create_visit_services(
    services_str: str, service_map: dict[str, Service], vid: int
) -> list[VisitService]:
    """Split one visit's Services cell into VisitService junction rows.

    The cell is a ";"-separated list such as
    "New Patient Exam ($80.00);Rabies Vaccine ($30.00)". A service listed more
    than once becomes a single row with a higher quantity, because
    (VisitID, ServiceID) is the primary key.
    """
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
    """Build the Service table from the Supplement_Services sheet, keyed by name."""
    return {
        row["Name"]: Service(
            service_ID=i,
            service_name=row["Name"],
            service_type=row["Category"],
            cost=row["Cost"],
        )
        for i, (_, row) in enumerate(df.iterrows(), start=1)
    }


def create_prescriptions(
    prescriptions_str: str, medications: dict[str, Medication], vid: int
) -> list[Prescription]:
    """Split one visit's Prescriptions cell into Prescription junction rows.

    Each item looks like "Fenbendazole (Panacur) 1135mg x20": medication name,
    dose and quantity. The dose unit is dropped here because it is stored once
    on Medication. An empty cell (no prescriptions) gives no rows.
    """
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
    """Build the Medication table from Supplement_Medications, keyed by name."""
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
        for i, (_, row) in enumerate(df.iterrows(), start=1)
    }


def create_pets(visits: DataFrame, owners: dict[str, Owner]) -> dict[str, Pet]:
    """Build the Pet table, one row per distinct pet.

    A pet is identified by name + owner + date of birth. The name alone is not
    enough: one owner has two different cats with the same name.
    """
    pets = {}
    i = 1

    for _, row in visits.iterrows():
        owner = owners[owner_key(row)]
        pet_name = row["PetName"]
        pet_dob = row["PetDOB"]
        # Same key format is used again in create_visits().
        key = f"{pet_name}{owner.owner_ID}{pet_dob}"

        if key in pets:
            continue

        pets[key] = Pet(
            pet_ID=i,
            owner_ID=owner.owner_ID,
            pet_name=pet_name,
            date_of_birth=pet_dob,
            sex=row["PetSex"],
            species=row["Species"],
            breed=row["Breed"],
            insurance_provider=row["InsuranceProvider"],
            policy_number=row["PolicyNumber"],
        )
        i += 1

    return pets


def create_staff(cdf: DataFrame, clinic_map: dict[str, Clinic]) -> dict[str, Staff]:
    """Build the Staff table from the clinic roster, keyed by "First Last".

    Vets and technicians come from the Supplement_Clinics sheet, so every
    staff member has a home clinic and a type even before any visit is read.
    """
    staff = {}
    idx = 1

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
    """Split one visit's ";"-separated Technicians cell into junction rows."""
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
    """Build the Visit table and its three junction tables.

    Each visit row is linked to its pet, clinic and attending vet by looking
    them up in the tables built earlier, then its Services, Prescriptions and
    Technicians cells are split into junction rows. VisitID follows invoice
    order.
    """
    visits = []
    visit_services = []
    visit_prescriptions = []
    visit_technicians = []

    for i, (_, row) in enumerate(vdf.iterrows(), start=1):
        owner = owners[owner_key(row)]
        pet_name, pet_dob = row["PetName"], row["PetDOB"]
        pet = pets[f"{pet_name}{owner.owner_ID}{pet_dob}"]
        clinic = clinics[row["Clinic"]]
        # The vet name has several spellings, so match it against every staff
        # member instead of looking it up by key. Vet last names are unique.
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
        v_services = create_visit_services(row["Services"], services, i)
        v_prescriptions = create_prescriptions(row["Prescriptions"], medications, i)
        v_techs = create_visit_technicians(row["Technicians"], staff, i)

        visits.append(visit)
        visit_services.extend(v_services)
        visit_prescriptions.extend(v_prescriptions)
        visit_technicians.extend(v_techs)

    return visits, visit_services, visit_prescriptions, visit_technicians


def load_data_from_excel() -> dict[str, DataFrame]:
    """Read the four sheets of the 0NF workbook."""
    sheets = {}

    with pd.ExcelFile(DATA_PATH / "PawsWell_Visits_0nf.xlsx") as xlsx:
        # Read every visit column as text and keep blanks as "" instead of NaN,
        # so pandas does not guess types (e.g. floats for a column with gaps).
        # parse_visits_rows() converts the columns that need it.
        sheets["visits"] = pd.read_excel(
            xlsx, "PawsWell_Visits", dtype=str, keep_default_na=False
        )
        sheets["clinics"] = pd.read_excel(xlsx, "Supplement_Clinics")
        sheets["services"] = pd.read_excel(xlsx, "Supplement_Services")
        sheets["medications"] = pd.read_excel(xlsx, "Supplement_Medications")

    return sheets


def parse_visits_rows(df: DataFrame) -> DataFrame:
    """Clean the visit log column by column and sort it by invoice number.

    Dates and phone numbers are standardized, the "PawsWell - " prefix is
    removed from clinic names so they match the clinic sheet, and numeric
    columns are converted from text. Invoice numbers follow visit date, so the
    result is in date order.
    """
    visits = df.transform({
        # Keep every column; only the ones listed below are changed.
        **{col: lambda x: x for col in df.columns},
        "VisitDate": clean_date,
        "Clinic": lambda x: x.removeprefix("PawsWell - "),
        "PetDOB": clean_date,
        "ClinicPhone": clean_phone_num,
        "OwnerPhone": clean_phone_num,
        "PetWeightLbs": int,
        "InvoiceNo": int,
        "InvoiceTotal": float,
        "AmountPaid": float,
    }).sort_values(by="InvoiceNo")

    return visits


def clean_and_serialize_rows(sheets: dict[str, DataFrame]) -> dict[str, list[Any]]:
    """Clean the 0NF sheets and return the rows of all ten tables.

    The result maps table name to rows. Its order is parent-first, the same
    order as the DDL, so the generated INSERTs never reference a missing row.
    """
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
        "Clinic": list(clinics.values()),
        "Service": list(services.values()),
        "Medication": list(medications.values()),
        "Pet": list(pets.values()),
        "Staff": list(staff.values()),
        "Visit": visits,
        "VisitService": v_services,
        "Prescription": prescriptions,
        "VisitTechnician": v_techs,
    }


def create_normalized_excel(cleaned: dict[str, list[ToExcel]]):
    """Write each table to its own sheet of the normalized workbook."""
    path = DATA_PATH / "PawsWell_Visits_normalized.xlsx"
    dataframes = {
        k: pd.DataFrame([item.data_row() for item in v], columns=v[0].columns())
        for k, v in cleaned.items()
    }

    with pd.ExcelWriter(path) as writer:
        for key, val in dataframes.items():
            val.to_excel(writer, sheet_name=key, index=False)


def gen_sql(cleaned: dict[str, list[ToExcel]]):
    """Write `002_seed.sql`: one multi-row INSERT per table, in the given order."""
    path = SQL_PATH / "migrations" / "002_seed.sql"
    out = ""
    for key, table in cleaned.items():
        columns = f"({','.join(table[0].columns())})"
        rows = ",\n".join([r.sql_insert_row() for r in table])

        out += f"""\
INSERT INTO PawsWell.{key}
    {columns}
VALUES
{textwrap.indent(rows, "    ")};


"""

    with open(path, "w") as w:
        w.write(out)


def run_pipeline():
    """Run the whole ETL: read the 0NF workbook, clean it, write both outputs."""
    data = load_data_from_excel()
    cleaned = clean_and_serialize_rows(data)
    create_normalized_excel(cleaned)
    gen_sql(cleaned)


if __name__ == "__main__":
    run_pipeline()
