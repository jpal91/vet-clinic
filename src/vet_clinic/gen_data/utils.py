"""Loaders for the JSON config in `data/`, and the dataclasses they produce.

`visit_types.json` defines each visit type: how it is scheduled (`Schedule*`),
which services it may include (`VisitService` / `ServiceOption`) and which
medications it may prescribe (`VisitMedication`). `services.json` and
`medications.json` are the clinic's price list and formulary.
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from vet_clinic.data import DATA_PATH

from .faker_instance import fake


def dirty_date(d: date) -> str:
    """Format a date in one of three formats, picked at random."""
    choices = ["%m/%d/%Y", "%Y/%m/%d", "%Y-%m-%d"]
    pick = fake.random_element(choices)
    return d.strftime(pick)


def random_bool() -> bool:
    return bool(fake.random_int(0, 1))


def get_all_pet_names():
    """Return every pet name from the male and female name lists."""
    with open(DATA_PATH / "male-dog-names.json") as f:
        male: list[Any] = json.load(f)

    with open(DATA_PATH / "female-dog-names.json") as f:
        female: list[Any] = json.load(f)

    return [*male, *female]


def get_dog_breeds() -> list[str]:
    with open(DATA_PATH / "dog-breeds.json") as f:
        res = json.load(f)
        return [breed["name"] for breed in res]


def get_cat_breeds() -> list[str]:
    with open(DATA_PATH / "cat-breeds.json") as f:
        res = json.load(f)
        return [breed["name"] for breed in res]


def get_services_raw() -> list[dict[str, Any]]:
    with open(DATA_PATH / "services.json") as f:
        res = json.load(f)
        return res


def get_services() -> dict[str, "Service"]:
    """Return the service list keyed by service name."""
    res = get_services_raw()
    return {r["name"]: Service(**r) for r in res}


def get_medications_raw() -> list[dict[str, Any]]:
    with open(DATA_PATH / "medications.json") as f:
        res = json.load(f)
        return res


def get_medications() -> dict[tuple[str, str], list["Medication"]]:
    """Return medications grouped by (species, category).

    A medication for both dogs and cats appears in both groups. Visit types
    prescribe by category, so this gives the choices for a given pet.
    """
    res = get_medications_raw()
    map = {}

    for item in res:
        cat = item["category"]

        for s in item["species"]:
            key = (s, cat)

            if not key in map:
                map[key] = []

            map[key].append(Medication(**item))

    return map


@dataclass
class Medication:
    name: str
    category: str
    species: list[Literal["Dog", "Cat"]]
    form: str
    min_dosage: int
    max_dosage: int
    measurement: str

    def to_string(self):
        """Return a random prescription, e.g. "Fenbendazole (Panacur) 1135mg x20".

        The dose is within the medication's range, in steps of 5 when the
        minimum dose is a multiple of 5; the quantity is 1 to 30.
        """
        quantity = fake.random_int(1, 30)

        if self.min_dosage % 5 == 0:
            step = 5
        else:
            step = 1

        dosage = fake.random_int(self.min_dosage, self.max_dosage, step)

        return f"{self.name} {dosage}{self.measurement} x{quantity}"


@dataclass
class Service:
    name: str
    category: str
    species: list[Literal["Dog", "Cat"]]
    cost: float

    def to_string(self):
        """Return the service as it appears in a Services cell, with its price."""
        return f"{self.name} (${self.cost:.2f})"


@dataclass
class Schedule:
    """A one-time visit: "once" (Initial Visit) or "terminal" (End of Life Care)."""

    kind: Literal["once", "terminal"]


@dataclass
class ScheduleRecurring:
    """A visit on a regular interval, such as a yearly wellness exam.

    Each next visit is `interval_days` later, give or take `jitter_days`.
    `skip_probability` is the chance of missing one interval, and visits only
    start once the pet is `min_age_years` old.
    """

    interval_days: int
    jitter_days: int
    skip_probability: float
    min_age_years: float = 0.0
    kind: Literal["recurring"] = "recurring"


@dataclass
class ScheduleRandom:
    """A visit that happens at random, such as a sick or emergency visit.

    `annual_rate` is the average number of visits per year, multiplied by
    `senior_multiplier` once the pet is 7. The Surgery type also carries the
    spay/neuter probability and age range here.
    """

    annual_rate: float
    senior_multiplier: float = 1.0
    weekend_multiplier: float = 1.0
    spay_neuter_probability: float | None = None
    spay_neuter_age_years: tuple[float, float] | None = None
    kind: Literal["random"] = "random"

    def __post_init__(self):
        if self.spay_neuter_age_years is not None:
            self.spay_neuter_age_years = tuple(self.spay_neuter_age_years)


def parse_schedule(data: dict) -> Schedule | ScheduleRecurring | ScheduleRandom:
    """Build the right schedule class from its JSON `kind`."""
    match data["kind"]:
        case "recurring":
            return ScheduleRecurring(**data)
        case "random":
            return ScheduleRandom(**data)
        case "once" | "terminal":
            return Schedule(**data)
        case kind:
            raise ValueError(f"Unknown schedule kind: {kind}")


@dataclass
class ServiceOption:
    """One service a visit may include, and the rules for when it applies.

    `weight` is its relative chance within a one-of group. `quantity` is a
    (min, max) range. The age, `sex` and `requires_intact` rules filter out
    pets it does not apply to, and `interval_days` stops it being repeated too
    soon (e.g. a vaccine that is not due yet).
    """

    service: str
    weight: int = 1
    quantity: tuple[int, int] = (1, 1)
    min_age_years: float | None = None
    max_age_years: float | None = None
    interval_days: int | None = None
    sex: Literal["M", "F"] | None = None
    requires_intact: bool = False

    def __post_init__(self):
        self.quantity = tuple(self.quantity)


@dataclass
class VisitService:
    """A service rule on a visit type: include it with `probability`.

    The rule is either a single service or a `one_of` group, from which one
    option is picked by weight (`pick_one` is True).
    """

    probability: float
    options: list[ServiceOption]
    pick_one: bool

    @classmethod
    def from_dict(cls, data: dict) -> "VisitService":
        """Build a rule from JSON: a `one_of` list, or a single service's fields."""
        data = dict(data)
        probability = data.pop("probability")

        if "one_of" in data:
            options = [ServiceOption(**opt) for opt in data["one_of"]]
        else:
            options = [ServiceOption(**data)]

        return cls(probability, options, "one_of" in data)

    @property
    def is_group(self) -> bool:
        return len(self.options) > 1


@dataclass
class VisitMedication:
    """A prescription rule on a visit type.

    With `probability`, prescribe `count` (min, max) different medications
    from `category`, for pets within the optional age range.
    """

    category: str
    probability: float
    count: tuple[int, int] = (1, 1)
    min_age_years: float | None = None
    max_age_years: float | None = None

    def __post_init__(self):
        self.count = tuple(self.count)


@dataclass
class VisitType:
    """One entry of `visit_types.json`: a visit type and all of its rules."""

    name: str
    description: str
    schedule: Schedule | ScheduleRecurring | ScheduleRandom
    services: list[VisitService]
    medications: list[VisitMedication]

    @classmethod
    def from_dict(cls, data: dict) -> "VisitType":
        return cls(
            name=data["name"],
            description=data["description"],
            schedule=parse_schedule(data["schedule"]),
            services=[VisitService.from_dict(s) for s in data["services"]],
            medications=[VisitMedication(**m) for m in data["medications"]],
        )

    def spay_neuter_info(self) -> tuple[float, float, float]:
        """Return (min age, max age, probability) for a planned spay/neuter.

        Only valid on the Surgery visit type.
        """
        assert (
            self.schedule.kind == "random"
            and self.name == "Surgery"
            and self.schedule.spay_neuter_age_years
            and self.schedule.spay_neuter_probability
        )

        return (
            *self.schedule.spay_neuter_age_years,
            self.schedule.spay_neuter_probability,
        )


def load_visit_types(
    path: Path = DATA_PATH / "visit_types.json",
) -> dict[str, VisitType]:
    """Load the visit types, keyed by name."""
    with open(path) as f:
        res = json.load(f)
        return {vt["name"]: VisitType.from_dict(vt) for vt in res}
