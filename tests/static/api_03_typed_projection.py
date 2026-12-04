"""Typed projection: the record constructor in the lambda is the output schema."""

from dataclasses import dataclass
from typing import NamedTuple, TypedDict, assert_type

from saqala import Relation, coalesce, lit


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


class PurchaseDict(TypedDict):
    id: int
    amount: float


class Taxed(PurchaseDict):
    tax: float


def accepted(purchases: Relation[Purchase], dicts: Relation[PurchaseDict]) -> None:
    totals = purchases.filter(lambda p: p.amount > 0).project(lambda p: Total(id=p.id, total=p.amount * 1.15))
    assert_type(totals, Relation[Total])
    assert_type(totals.to_objects(), list[Total])
    assert_type(totals.filter(lambda t: t.total > 100).to_objects(), list[Total])
    assert_type(purchases.project(lambda p: TotalTuple(p.id, p.amount)), Relation[TotalTuple])
    assert_type(purchases.project(lambda p: Total(p.id, coalesce(p.discount, 0.0))), Relation[Total])
    assert_type(purchases.project(lambda p: Total(id=lit(0), total=p.amount)), Relation[Total])
    assert_type(dicts.project(lambda p: Taxed(**p, tax=p["amount"] * 0.15)), Relation[Taxed])
    assert_type(dicts.project(lambda p: Taxed(**p, tax=p["amount"] * 0.15)).to_objects(), list[Taxed])


def rejected(purchases: Relation[Purchase], dicts: Relation[PurchaseDict]) -> None:
    purchases.project(lambda p: Total(id=p.id))  # E: total
    purchases.project(lambda p: Total(id=p.id, total=p.amount, tax=0.0))  # E: tax
    purchases.project(lambda p: Total(id=p.currency, total=p.amount))  # E: str
    purchases.project(lambda p: Total(id=p.id, total=p.discount))  # E: None
    purchases.project(lambda p: Total(id=p.id, total=p.amount)).filter(lambda t: t.amount > 1)  # E: amount
    dicts.project(lambda p: Taxed(**p))  # E
    dicts.project(lambda p: Taxed(**p, tax="high"))  # E: tax


def wrong_return(purchases: Relation[Purchase]) -> Relation[Total]:
    return purchases.project(lambda p: TotalTuple(id=p.id, total=p.amount))  # E: TotalTuple
