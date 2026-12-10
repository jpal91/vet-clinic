import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

ADDRESS_REGEX = re.compile(r"(\d+[A-Za-z \.]+),([\w ]+), (\w{2})( \d+)?")
PHONE_NUMBER_REGEX = re.compile(r"\(?(\d{3})(\)|-)?(\d{3})-?(\d{4})")
SERVICE_REGEX = re.compile(r"([\w\s/()\-]+)\(\$([\d\.]+)\)")
PRESCRIPTIONS_REGEX = re.compile(r"([\w \-()/]+)\s(\d+)\w*\s+x(\d+)")

VET_DOCTOR_NAME_REGEX = re.compile(r"Dr.\s?(\w\.?)? (\w+)")
VET_NAME_REGEX = re.compile(r"(\w+), (\w+)")


def to_pascal_case(title: str) -> str:
    return "".join([word[0].upper() + word[1:] for word in title.split("_")])


class Address:
    def __init__(self, address: str):
        matches = ADDRESS_REGEX.match(address)

        assert matches is not None

        self.address = matches.group(1).strip()
        self.city = matches.group(2).strip()
        self.state = matches.group(3).strip()
        zip_code = matches.group(4)
        self.zip_code = zip_code.strip() if zip_code else None


@dataclass
class ToExcel:
    @classmethod
    def columns(cls) -> list[str]:
        return [to_pascal_case(t) for t in cls.__dataclass_fields__]

    def data_row(self) -> list[Any]:
        return list(self.__dict__.values())

    def sql_insert_row(self) -> str:
        row = self.data_row()
        vals = [
            f"'{v.replace("'", "''")}'"
            if isinstance(v, str) and v != ""
            else f"'{v}'"
            if isinstance(v, date)
            else "null"
            if v is None or v == ""
            else str(v)
            for v in row
        ]

        return f"({','.join(vals)})"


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
