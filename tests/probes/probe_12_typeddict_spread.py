"""H12: spreading the input row gives a natively checked `add_columns`.

`Taxed(**p, tax=...)` would state "everything in the input plus `tax`" against a
declared target, checked by the TypedDict constructor rules.

Verdict: holds in mypy, pyright and ty for TypedDict rows. There is no
equivalent for dataclass rows.
"""

from collections.abc import Callable
from typing import Generic, TypedDict, TypeVar, assert_type

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    def select[R](self, projection: Callable[[S_co], R]) -> Relation[R]:
        raise NotImplementedError


class Purchase(TypedDict):
    id: int
    amount: float


class Taxed(TypedDict):
    id: int
    amount: float
    tax: float


class Renamed(TypedDict):
    id: int
    total: float
    tax: float


def accepted(purchases: Relation[Purchase]) -> None:
    taxed = purchases.select(lambda p: Taxed(**p, tax=p["amount"] * 0.15))
    assert_type(taxed, Relation[Taxed])


def rejected(purchases: Relation[Purchase]) -> None:
    purchases.select(lambda p: Taxed(**p))  # E
    purchases.select(lambda p: Renamed(**p, tax=p["amount"] * 0.15))  # E
    purchases.select(lambda p: Taxed(**p, tax="high"))  # E: tax
