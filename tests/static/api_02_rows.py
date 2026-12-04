"""Rows: a lambda receives the record type, so field access and operators are checked."""

from dataclasses import dataclass
from typing import NamedTuple, TypedDict, assert_type

from saqala import Relation, cast, coalesce, is_not_null, is_null, lit, not_


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str
    paid: bool
    discount: float | None

    @property
    def gross(self) -> float:
        return self.amount * 1.15


class PurchaseTuple(NamedTuple):
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float


def accepted(purchases: Relation[Purchase], tuples: Relation[PurchaseTuple], dicts: Relation[PurchaseDict]) -> None:
    assert_type(purchases.filter(lambda p: p.amount > 10), Relation[Purchase])
    assert_type(purchases.filter(lambda p: (p.amount > 10) & (p.currency == "BRL")), Relation[Purchase])
    assert_type(purchases.filter(lambda p: p.paid | not_(p.id == 3)), Relation[Purchase])
    assert_type(purchases.filter(lambda p: p.gross >= 100.0), Relation[Purchase])
    assert_type(purchases.filter(lambda p: is_null(p.discount)), Relation[Purchase])
    assert_type(purchases.filter(lambda p: is_not_null(p.discount)), Relation[Purchase])
    assert_type(purchases.filter(lambda p: coalesce(p.discount, 0.0) < p.amount), Relation[Purchase])
    assert_type(tuples.filter(lambda p: p.amount > p.id), Relation[PurchaseTuple])
    assert_type(dicts.filter(lambda p: p["amount"] > 10), Relation[PurchaseDict])


def helpers(purchase: Purchase) -> None:
    assert_type(lit(1), int)
    assert_type(lit("BRL"), str)
    assert_type(coalesce(purchase.discount, 0.0), float)
    assert_type(cast(purchase.id, float), float)
    assert_type(cast(purchase.id, str), str)
    assert_type(not_(purchase.paid), bool)


def rejected(purchases: Relation[Purchase], dicts: Relation[PurchaseDict]) -> None:
    purchases.filter(lambda p: p.amuont > 10)  # E: amuont
    purchases.filter(lambda p: p.currency > 10)  # E
    purchases.filter(lambda p: p.amount)  # E: float
    purchases.filter(lambda p: p.discount > 1.0)  # E
    purchases.filter(lambda p: p.amount + p.currency > 1)  # E
    dicts.filter(lambda p: p["amuont"] > 10)  # E: amuont
    dicts.filter(lambda p: p.amount > 10)  # E: amount
    purchases.filter(lambda p: coalesce(p.discount, "none") < p.amount)  # E
    lit(None)  # E
