import re
from dataclasses import dataclass
from datetime import date
from datetime import datetime as dt
from typing import Literal

import pandas as pd
from pandas import DataFrame, Series

from vet_clinic.data import DATA_PATH

ADDRESS_REGEX = re.compile(r"(\d+[A-Za-z \.]+),([\w ]+), (\w{2})( \d+)?")
PHONE_NUMBER_REGEX = re.compile(r"\(?(\d{3})(\)|-)?(\d{3})-?(\d{4})")


class Address:
    def __init__(self, address: str):
        matches = ADDRESS_REGEX.match(address)

        assert matches is not None

        self.address = matches.group(1)
        self.city = matches.group(2)
        self.state = matches.group(3)
        self.zip_code = matches.group(4)


@dataclass
class Owner:
    oid: int
    first_name: str
    last_name: str
    phone_number: str
    address: Address
    pets: set["Pet"]
    email: str | None = None
    insurance: str | None = None
    policy_no: str | None = None

    def key(self) -> str:
        return f"{self.first_name}{self.last_name}"


@dataclass
class Pet:
    pid: int
    name: str
    dob: date
    sex: Literal["M", "F"]
    species: Literal["Dog", "Cat"]
    breed: str
    weight: int

    def __eq__(self, other):
        return self.name == other.name


@dataclass
class Clinic:
    cid: int
    name: str
    phone_no: str


@dataclass
class Service:
    sid: int
    name: str
    category: str
    cost: float


@dataclass
class Medication:
    mid: int
    name: str
    category: str
    form: str
    measurement: str
    min_dose: int
    max_dose: int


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


def load_data_from_excel() -> dict[str, DataFrame]:
    sheets = {}

    with pd.ExcelFile(DATA_PATH / "PawsWell_Visits_0nf.xlsx") as xlsx:
        sheets["visit"] = pd.read_excel(xlsx, "PawsWell_Visits")
        sheets["clinic"] = pd.read_excel(xlsx, "Supplement_Clinics")
        sheets["services"] = pd.read_excel(xlsx, "Supplement_Services")
        sheets["medications"] = pd.read_excel(xlsx, "Supplement_Medications")

    return sheets


def create_owner(df: Series, idx: int) -> Owner:
    address = Address(df["OwnerAddress"])
    customer = Owner(
        oid=idx,
        first_name=df["OwnerFirstName"],
        last_name=df["OwnerLastName"],
        phone_number=df["OwnerPhone"],
        address=address,
        pets=set(),
        email=df["OwnerEmail"],
        insurance=df["InsuranceProvider"],
        policy_no=df["PolicyNumber"],
    )

    return customer


def create_pet(df: Series, idx: int) -> Pet:
    pet = Pet(
        pid=idx,
        name=df["PetName"],
        dob=clean_date(df["PetDOB"]),
        sex=df["PetSex"],
        species=df["Species"],
        breed=df["Breed"],
        weight=int(df["PetWeight"]),
    )

    return pet


def create_clinics(df: DataFrame) -> dict[str, Clinic]:
    df = df.transform({"ClinicPhone": clean_phone_num})
    clinics = {
        row["ClinicName"]: Clinic(
            cid=i, name=row["ClinicName"], phone_no=row["ClinicPhone"]
        )
        for i, (_, row) in enumerate(df.iterrows())
    }

    return clinics


def create_owners(visits: DataFrame) -> dict[str, Owner]:
    return {
        o.key(): o
        for o in [create_owner(row, i) for i, (_, row) in enumerate(visits.iterrows())]
    }


def create_services(df: DataFrame) -> dict[str, Service]:
    return {
        row["Name"]: Service(
            sid=i, name=row["Name"], category=row["Category"], cost=row["Cost"]
        )
        for i, (_, row) in enumerate(df.iterrows())
    }


def create_medications(df: DataFrame) -> dict[str, Medication]:
    return {
        row["Name"]: Medication(
            mid=i,
            name=row["Name"],
            category=row["Category"],
            form=row["Form"],
            measurement=row["Measurement"],
            min_dose=int(row["MinDosage"]),
            max_dose=int(row["MaxDosage"]),
        )
        for i, (_, row) in enumerate(df.iterrows())
    }


def parse_visits_rows(df: DataFrame) -> DataFrame:
    visits = df.transform({
        "VisitDate": clean_date,
        "Clinic": lambda x: x.removeprefix("PawsWell - "),
        "PetDOB": clean_date,
        "ClinicPhone": clean_phone_num,
        "OwnerPhone": clean_phone_num,
        "PetWeight": int,
        "InvoiceTotal": float,
        "AmountPaid": float,
    }).sort_values(by="VisitDate")

    return visits


def transform_rows(sheets: dict[str, DataFrame]):
    visits = parse_visits_rows(sheets["visit"])
    owners = create_owners(visits)
    clinics = create_clinics(sheets["clinic"])
    services = create_services(sheets["service"])
    medications = create_medications(sheets["medication"])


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

    sheets = load_data_from_excel()
    visits = sheets["visit"]
    visits["VisitDate"] = visits["VisitDate"].transform(clean_date)
    print(visits.head())
