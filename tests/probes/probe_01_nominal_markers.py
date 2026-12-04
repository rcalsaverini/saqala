"""H01: the specification's marker spelling is enforced by plain generic classes.

`Relation[Contains[AmountOnly]]`, `Relation[And[Has[...], Lacks[...]]]` and friends
are written exactly as in the specification, with no checker extension.

Verdict: fails in mypy, pyright and ty. The markers are unrelated nominal types,
so even a satisfying relation is rejected. This spelling needs a checker
extension and produces false errors in any checker without one.
"""

from dataclasses import dataclass
from typing import Literal


class Relation[S]: ...


class Contains[R]: ...


class Has[N, T]: ...


class Lacks[N]: ...


class And[*Ps]: ...


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


@dataclass(frozen=True)
class AmountOnly:
    amount: float


def amounts(rows: Relation[Contains[AmountOnly]]) -> None: ...


def unprocessed(
    rows: Relation[And[Has[Literal["amount"], float], Lacks[Literal["tax"]]]],
) -> None: ...


def caller(purchases: Relation[Purchase]) -> None:
    amounts(purchases)  # E: Relation[Purchase]
    unprocessed(purchases)  # E: Relation[Purchase]
