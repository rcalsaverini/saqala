"""Negative cases: invariance of the schema parameter and cross-record mismatch."""

from dataclasses import dataclass
from typing import assert_type

from saqala import Relation, from_objects


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


@dataclass(frozen=True)
class Receipt:
    id: int
    total: float


def build(rows: list[Purchase]) -> None:
    relation = from_objects(rows)
    typed = relation.as_type(Receipt)
    assert_type(typed, Relation[Receipt])


def incompatible(relation: Relation[Purchase]) -> None:
    _target: Relation[Receipt] = relation  # E: Relation[Purchase]


def swap(records: list[Purchase], receipts: list[Receipt]) -> None:
    assert_type(from_objects(receipts), Relation[Receipt])
    relation = from_objects(records)
    _other: Relation[Receipt] = relation  # E: Relation[Purchase]
