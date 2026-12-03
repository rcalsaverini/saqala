"""Generic functions keep the caller's exact row type through a bounded type variable."""

from dataclasses import dataclass
from typing import Protocol, TypedDict, assert_type

from saqala import Relation


class HasAmount(TypedDict):
    amount: float


class Purchase(TypedDict):
    id: int
    amount: float


class Label(TypedDict):
    id: int
    name: str


class Priced(Protocol):
    @property
    def amount(self) -> float: ...


@dataclass(frozen=True)
class Order:
    id: int
    amount: float


def expensive[S: HasAmount](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p["amount"] > 100)


def costly[S: Priced](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p.amount > 100)


def accepted(purchases: Relation[Purchase], orders: Relation[Order]) -> None:
    assert_type(expensive(purchases), Relation[Purchase])
    assert_type(expensive(purchases).filter(lambda p: p["id"] > 1), Relation[Purchase])
    assert_type(costly(orders), Relation[Order])
    assert_type(costly(orders).to_objects(), list[Order])


def rejected(labels: Relation[Label], orders: Relation[Order]) -> None:
    expensive(labels)  # E
    expensive(orders)  # E


def loses_fields[S: HasAmount](rows: Relation[S]) -> Relation[S]:
    return rows.project(lambda p: HasAmount(amount=p["amount"]))  # E


def reads_undeclared[S: HasAmount](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda p: p["id"] > 1)  # E
