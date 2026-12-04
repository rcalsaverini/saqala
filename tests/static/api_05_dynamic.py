"""String-keyed operations are validated when the query is built, not by the checker.

Without the mypy plugin they return `Relation[DynamicRow]`, a distinct type that
never passes for a typed relation. `as_type` is the way back.
"""

from dataclasses import dataclass
from typing import Any, assert_type

from saqala import DynamicRow, Relation


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


@dataclass(frozen=True)
class Total:
    id: int
    total: float


def accepted(purchases: Relation[Purchase]) -> None:
    assert_type(purchases.select("id", "amount"), Relation[DynamicRow])
    assert_type(purchases.select("id", gross=lambda p: p.amount * 1.15), Relation[DynamicRow])
    assert_type(purchases.add_columns(tax=lambda p: p.amount * 0.15), Relation[DynamicRow])
    assert_type(purchases.replace_columns(amount=lambda p: p.amount * 2), Relation[DynamicRow])
    assert_type(purchases.drop("amount"), Relation[DynamicRow])
    assert_type(purchases.rename({"amount": "total"}), Relation[DynamicRow])
    assert_type(purchases.rename({"amount": "total"}).as_type(Total), Relation[Total])
    assert_type(purchases.rename({"amount": "total"}).as_type(Total).to_objects(), list[Total])
    assert_type(purchases.drop("amount").to_objects(), list[dict[str, Any]])
    dynamic = purchases.add_columns(tax=lambda p: p.amount * 0.15)
    assert_type(dynamic.filter(lambda p: p["tax"] > 1), Relation[DynamicRow])
    assert_type(dynamic.add_columns(net=lambda p: p["amount"] - p["tax"]), Relation[DynamicRow])


def rejected(purchases: Relation[Purchase]) -> None:
    purchases.select("id", gross=lambda p: p.amuont * 1.15)  # E: amuont
    purchases.add_columns(tax=lambda p: p.currency)  # E: currency
    purchases.add_columns(tax=1.0)  # E
    purchases.select(1)  # E
    purchases.select(lambda p: Total(id=p.id, total=p.amount))  # E
    purchases.drop(1)  # E
    purchases.rename(amount="total")  # E
    purchases.as_type(Total())  # E
    purchases.add_columns(tax=lambda p: p.amount).filter(lambda p: p.tax > 1)  # E: tax


def never_passes_for_typed(purchases: Relation[Purchase]) -> Relation[Total]:
    return purchases.rename({"amount": "total"})  # E
