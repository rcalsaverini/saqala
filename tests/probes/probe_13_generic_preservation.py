"""H13: a bounded type variable gives native schema-preserving generic functions.

`def f[S: Bound](rows: Relation[S]) -> Relation[S]` should verify its body
against the bound alone, keep each caller's own extra fields, and reject a body
that uses an undeclared field or returns something other than `S`.

Verdict: holds in mypy and pyright. ty keeps callers' types and rejects a lost
schema, but does not reject an undeclared key on a bounded TypedDict variable.
This covers preservation only. Python typing has no spelling for "S plus a
field" (the specification's `Add[S, F]`), so there is nothing to probe for it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Protocol, TypedDict, TypeVar, assert_type

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    def filter(self, predicate: Callable[[S_co], bool]) -> Relation[S_co]:
        raise NotImplementedError

    def select[R](self, projection: Callable[[S_co], R]) -> Relation[R]:
        raise NotImplementedError


class AmountOnly(TypedDict):
    amount: float


class Purchase(TypedDict):
    id: int
    amount: float
    currency: str


class Taxed(TypedDict):
    amount: float
    tax: float


class Receipt(TypedDict):
    id: int
    total: float


def positive[S: AmountOnly](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p["amount"] > 0.0)


def undeclared_field[S: AmountOnly](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p["currency"] == "BRL")  # E[mypy,pyright]: currency


def loses_schema[S: AmountOnly](rows: Relation[S]) -> Relation[S]:
    return rows.select(lambda p: AmountOnly(amount=p["amount"]))  # E: AmountOnly


def composed[S: Purchase](rows: Relation[S]) -> Relation[S]:
    return positive(rows)


def under_constrained[S: Receipt](rows: Relation[S]) -> Relation[S]:
    return positive(rows)  # E: positive


def call_sites(purchases: Relation[Purchase], taxed: Relation[Taxed], receipts: Relation[Receipt]) -> None:
    assert_type(positive(purchases), Relation[Purchase])
    assert_type(positive(taxed), Relation[Taxed])
    positive(receipts)  # E: Receipt


class HasAmount(Protocol):
    @property
    def amount(self) -> float: ...


@dataclass(frozen=True)
class Order:
    id: int
    amount: float


def positive_records[S: HasAmount](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p.amount > 0.0)


def record_call_site(orders: Relation[Order]) -> None:
    assert_type(positive_records(orders), Relation[Order])
