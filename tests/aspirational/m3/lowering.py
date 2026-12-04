"""Static-only experiment. The negative calls are intentional."""

from typing import Literal, assert_type
from typing_extensions import TypedDict
from aliases import Nested, NoTax
from markers import Has, Relation


class Wider(TypedDict):
    sku: str
    quantity: int


class Absent(TypedDict, closed=True):
    sku: str


class Wrong(TypedDict):
    sku: int


class Present(TypedDict):
    tax: float


def direct(row: Has[Literal["sku"], str]) -> str:
    return row["sku"]


def bound[S: Nested](r: Relation[S]) -> Relation[S]:
    return r


def untaxed(r: Relation[NoTax]) -> None: ...


def calls(good: Relation[Wider], wrong: Relation[Wrong], absent: Relation[Absent], present: Relation[Present]) -> None:
    assert_type(bound(good), Relation[Wider])
    bound(wrong)  # type-var
    untaxed(absent)
    untaxed(good)  # unknown absence
    untaxed(present)  # known present
