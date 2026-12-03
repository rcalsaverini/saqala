"""Schema contracts are ordinary structural types.

- open TypedDict:   the fields exist with exactly these types (Contains)
- closed TypedDict: these fields and no others (Exact)
- NotRequired[ReadOnly[Never]]: the field is absent (Lacks)
- Protocol:         a contract that dataclass and NamedTuple records satisfy
"""

from dataclasses import dataclass
from typing import Never, NotRequired, Protocol, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import Relation, from_objects


class Purchase(TypedDict):
    id: int
    amount: float
    currency: str


class HasAmount(TypedDict):
    amount: float


class OnlyAmount(TypedDict, closed=True):
    amount: float


class Untaxed(TypedDict):
    amount: float
    tax: NotRequired[ReadOnly[Never]]


class Taxed(TypedDict):
    amount: float
    tax: float


class IntAmount(TypedDict):
    amount: int


@dataclass(frozen=True)
class Order:
    id: int
    amount: float


class Priced(Protocol):
    @property
    def amount(self) -> float: ...


def expensive(rows: Relation[HasAmount]) -> Relation[HasAmount]:
    return rows.filter(lambda p: p["amount"] > 100)


def exactly_amount(rows: Relation[OnlyAmount]) -> None: ...


def add_tax(rows: Relation[Untaxed]) -> Relation[Taxed]:
    return rows.project(lambda p: Taxed(amount=p["amount"], tax=p["amount"] * 0.15))


def priced(rows: Relation[Priced]) -> Relation[Priced]:
    return rows.filter(lambda p: p.amount > 100)


def accepted(
    purchases: Relation[Purchase],
    only: Relation[OnlyAmount],
    untaxed: Relation[Untaxed],
    orders: Relation[Order],
) -> None:
    assert_type(expensive(purchases), Relation[HasAmount])
    expensive(only)
    exactly_amount(only)
    add_tax(only)
    add_tax(untaxed)
    priced(orders)
    priced(from_objects([Order(1, 2.0)]))


def rejected(
    purchases: Relation[Purchase],
    ids: Relation[IntAmount],
    taxed: Relation[Taxed],
    orders: Relation[Order],
) -> None:
    exactly_amount(purchases)  # E
    expensive(ids)  # E
    add_tax(taxed)  # E
    add_tax(purchases)  # E
    expensive(orders)  # E
    back: Relation[Purchase] = expensive(purchases)  # E
    del back
