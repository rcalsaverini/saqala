"""H08: typing the lambda parameter as the record itself checks expressions natively.

The alternative to H07: `filter` takes `Callable[[S], bool]`, so the checker sees
the row as an ordinary `S` value. Field names, operand types, nullability and
the Boolean result are then checked by plain Python typing.

Verdict: holds in mypy, pyright and ty for dataclass, NamedTuple and TypedDict
rows. Costs: operands follow Python's rules (`int` promotes to `float`), `~`
on a Boolean is typed `int` so negation needs a helper, and anything valid on a
real record type-checks, so the runtime must reject what it cannot translate.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypedDict, TypeVar, assert_type

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    def filter(self, predicate: Callable[[S_co], bool]) -> Relation[S_co]:
        raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str
    note: str | None
    paid: bool


class PurchaseTuple(NamedTuple):
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float
    note: str | None


def not_(value: bool) -> bool:
    raise NotImplementedError


def dataclass_rows(purchases: Relation[Purchase]) -> None:
    assert_type(purchases.filter(lambda p: p.amount > 0.0), Relation[Purchase])
    purchases.filter(lambda p: (p.amount > 0.0) & (p.currency == "BRL"))
    purchases.filter(lambda p: (p.amount * 2 + p.id > 10.0) | p.paid)
    purchases.filter(lambda p: not_(p.paid))
    purchases.filter(lambda p: p.amout > 0.0)  # E: amout
    purchases.filter(lambda p: p.amount + 1.0)  # E: float
    purchases.filter(lambda p: p.amount + "x" == "y")  # E: float
    purchases.filter(lambda p: p.note + "!" == "late!")  # E: None
    purchases.filter(lambda p: p.currency > 0.0)  # E: str
    purchases.filter(lambda p: ~p.paid)  # E: int


def tuple_rows(purchases: Relation[PurchaseTuple]) -> None:
    purchases.filter(lambda p: p.amount > 0.0)
    purchases.filter(lambda p: p.amout > 0.0)  # E: amout


def dict_rows(purchases: Relation[PurchaseDict]) -> None:
    purchases.filter(lambda p: p["amount"] > 0.0)
    purchases.filter(lambda p: p["amout"] > 0.0)  # E: amout
    purchases.filter(lambda p: p["note"] + "!" == "late!")  # E: None
