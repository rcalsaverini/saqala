"""Positive inference: source construction, projection, association, materialization."""

from dataclasses import dataclass
from typing import assert_type

from saqala import Relation, from_objects


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


@dataclass(frozen=True)
class AmountOnly:
    amount: float


def build(rows: list[Purchase]) -> None:
    relation = from_objects(rows)
    assert_type(relation, Relation[Purchase])
    projected = relation.select("amount")
    assert_type(projected, Relation[Purchase])
    typed = projected.as_type(AmountOnly)
    assert_type(typed, Relation[AmountOnly])
    result = typed.to_objects()
    assert_type(result, list[AmountOnly])


def explicit_schema(rows: list[Purchase]) -> None:
    relation = from_objects(rows, schema=Purchase)
    assert_type(relation, Relation[Purchase])
    result = relation.to_objects()
    assert_type(result, list[Purchase])
