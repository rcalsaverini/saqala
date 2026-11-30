"""Open and exact contracts: the nominal-generic gap the dual witness must close."""

from dataclasses import dataclass
from typing import Literal

from saqala import And, Contains, Exact, ExactOrdered, Has, Lacks, Relation, from_objects


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


def amounts(rows: Relation[Contains[Purchase]]) -> None:
    pass


def exact(rows: Relation[Exact[Purchase]]) -> None:
    pass


def exact_ordered(rows: Relation[ExactOrdered[Purchase]]) -> None:
    pass


def unprocessed(
    rows: Relation[
        And[
            Has[Literal["amount"], float],
            Lacks[Literal["tax"]],
        ]
    ],
) -> None:
    pass


def build(rows: list[Purchase]) -> None:
    relation = from_objects(rows)
    amounts(relation)  # E: Relation[Purchase]
    exact(relation)  # E: Relation[Purchase]
    exact_ordered(relation)  # E: Relation[Purchase]
    unprocessed(relation)  # E: Relation[Purchase]
