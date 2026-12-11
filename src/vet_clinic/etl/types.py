"""Table dataclasses and parsing helpers for the ETL.

Each dataclass that extends `ToExcel` is one table of the 3NF model. Its fields
are declared in the same order as the columns in `sql/migrations/001_init.sql`,
because that order is used for both the normalized workbook and the INSERT
statements.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

# "5398 Luna Lodge Flats, Gastonia, NC 28805" -> street, city, state, ZIP.
# The ZIP group is optional because some addresses in the 0NF file have none.
ADDRESS_REGEX = re.compile(r"(\d+[A-Za-z \.]+),([\w ]+), (\w{2})( \d+)?")
# Matches all three phone formats: "9253569080", "290-854-7217", "(644)787-5485".
# Groups 1, 3 and 4 are the digits; group 2 is the optional ")" or "-".
PHONE_NUMBER_REGEX = re.compile(r"\(?(\d{3})(\)|-)?(\d{3})-?(\d{4})")
# One item of the Services cell: "Rabies Vaccine ($30.00)" -> name, price.
SERVICE_REGEX = re.compile(r"([\w\s/()\-]+)\(\$([\d\.]+)\)")
# One item of the Prescriptions cell: "Fenbendazole (Panacur) 1135mg x20"
# -> name, dose (the unit is skipped), quantity.
PRESCRIPTIONS_REGEX = re.compile(r"([\w \-()/]+)\s(\d+)\w*\s+x(\d+)")

# The 0NF file writes each vet's name one of three ways. These two patterns
# cover them all: "Dr. Wright" / "Dr. A. Mccarthy", and "Middleton, Laura".
VET_DOCTOR_NAME_REGEX = re.compile(r"Dr.\s?(\w\.?)? (\w+)")
VET_NAME_REGEX = re.compile(r"(\w+), (\w+)")


def to_pascal_case(title: str) -> str:
    """Convert a snake_case field name to a PascalCase column name.

    For example, "owner_ID" becomes "OwnerID" and "first_name" becomes "FirstName".
    """
    return "".join([word[0].upper() + word[1:] for word in title.split("_")])


class Address:
    """An owner's address, split from a single 0NF field into its parts.

    A missing ZIP code becomes None, so it is loaded as NULL.
    """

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
    """Base class for a table row that can be written to Excel or SQL."""

    @classmethod
    def columns(cls) -> list[str]:
        """Return the table's column names, in field order."""
        return [to_pascal_case(t) for t in cls.__dataclass_fields__]

    def data_row(self) -> list[Any]:
        """Return the row's values, in the same order as `columns()`."""
        return list(self.__dict__.values())

    def sql_insert_row(self) -> str:
        """Format the row as a SQL VALUES tuple, e.g. "(1,'Paul',null)".

        Strings are quoted, with single quotes escaped. Dates are quoted as
        'YYYY-MM-DD'. None and empty strings become null. Anything else
        (numbers) is written as is.
        """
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
        """Check whether a vet name from the 0NF file refers to this staff member.

        Accepts the full roster name ("Laura Middleton") and the three spellings
        in the visit log: "Dr. Middleton", "Dr. L. Middleton" and
        "Middleton, Laura". The last name must match exactly; the first name
        may be the full name, an initial, or missing.
        """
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

        # With "Dr. Middleton" the first name is "", and every first name
        # starts with "", so only the last name decides the match.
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
    """Junction row: one service billed on one visit.

    A service listed more than once on a visit is a single row with a higher
    quantity. `price_charged` is the unit price on that invoice.
    """

    visit_ID: int
    service_ID: int
    quantity: int
    price_charged: float


@dataclass
class VisitTechnician(ToExcel):
    visit_ID: int
    staff_ID: int
