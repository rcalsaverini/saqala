"""H10: a projection that constructs a declared record infers the output schema.

`select(lambda p: Total(id=p.id, total=p.amount * 1.15))` makes the record
constructor the schema constructor. Output names, types, missing and extra
fields are then checked by the ordinary call rules of the record type.

Verdict: holds in mypy, pyright and ty for dataclass, NamedTuple and TypedDict
targets, including chained projections and `list[T]` materialization.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypedDict, TypeVar, assert_type

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    def select[R](self, projection: Callable[[S_co], R]) -> Relation[R]:
        raise NotImplementedError

    def to_objects[R](self: Relation[R]) -> list[R]:
        raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str
    discount: float | None


@dataclass(frozen=True)
class Total:
    id: int
    total: float


class TotalTuple(NamedTuple):
    id: int
    total: float


class TotalDict(TypedDict):
    id: int
    total: float


def accepted(purchases: Relation[Purchase]) -> None:
    totals = purchases.select(lambda p: Total(id=p.id, total=p.amount * 1.15))
    assert_type(totals, Relation[Total])
    assert_type(totals.to_objects(), list[Total])
    assert_type(purchases.select(lambda p: TotalTuple(id=p.id, total=p.amount)), Relation[TotalTuple])
    assert_type(purchases.select(lambda p: TotalDict(id=p.id, total=p.amount)), Relation[TotalDict])
    chained = totals.select(lambda t: TotalDict(id=t.id, total=t.total * 2))
    assert_type(chained.to_objects(), list[TotalDict])


def rejected(purchases: Relation[Purchase]) -> None:
    purchases.select(lambda p: Total(id=p.id))  # E: total
    purchases.select(lambda p: Total(id=p.id, total=p.amount, tax=0.0))  # E: tax
    purchases.select(lambda p: Total(id=p.currency, total=p.amount))  # E: str
    purchases.select(lambda p: Total(id=p.id, total=p.discount))  # E: None
    purchases.select(lambda p: TotalDict(id=p.id))  # E
    purchases.select(lambda p: TotalDict(id=p.id, total=p.currency))  # E: str
    purchases.select(lambda p: Total(id=p.id, total=p.amount)).select(lambda t: t.amount)  # E: amount


def wrong_return(purchases: Relation[Purchase]) -> Relation[Total]:
    return purchases.select(lambda p: TotalTuple(id=p.id, total=p.amount))  # E: TotalTuple
