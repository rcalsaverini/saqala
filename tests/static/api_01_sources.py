"""Sources: the record class is the schema, for every record family."""

from dataclasses import dataclass
from typing import Any, NamedTuple, TypedDict, assert_type

from saqala import DynamicRow, Relation, from_ibis, from_objects


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


class PurchaseTuple(NamedTuple):
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float


@dataclass(frozen=True)
class Refund:
    id: int
    reason: str


def inferred_from_values() -> None:
    assert_type(from_objects([Purchase(1, 2.0)]), Relation[Purchase])
    assert_type(from_objects([PurchaseTuple(1, 2.0)]), Relation[PurchaseTuple])
    assert_type(from_objects(iter([Purchase(1, 2.0)])), Relation[Purchase])
    assert_type(from_objects([Purchase(1, 2.0)]).to_objects(), list[Purchase])


def inferred_from_witness() -> None:
    assert_type(from_objects([], schema=Purchase), Relation[Purchase])
    assert_type(from_objects([{"id": 1, "amount": 2.0}], schema=PurchaseDict), Relation[PurchaseDict])
    assert_type(from_objects([], schema=PurchaseDict).to_objects(), list[PurchaseDict])


def witness_decides() -> None:
    """Under a witness the records are validated when the relation is built, not here."""
    assert_type(from_objects([Refund(1, "late")], schema=Purchase), Relation[Purchase])
    assert_type(from_objects([{"id": 1}], schema=PurchaseDict), Relation[PurchaseDict])


def rejected() -> None:
    wrong: Relation[Refund] = from_objects([Purchase(1, 2.0)])  # E
    from_objects([Purchase(1, 2.0)], Purchase)  # E
    from_objects([Purchase(1, 2.0)], schema=Purchase(1, 2.0))  # E
    del wrong


def interop(table: Any) -> None:
    assert_type(from_ibis(table), Relation[DynamicRow])
    assert_type(from_ibis(table, schema=Purchase), Relation[Purchase])
    assert_type(from_ibis(table, schema=Purchase, assume_non_null=True), Relation[Purchase])
    assert_type(from_ibis(table).to_objects(), list[dict[str, Any]])
