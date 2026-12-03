"""H02: an open TypedDict is a native `Contains` contract with exact scalar types.

A covariant `Relation[S]` over TypedDict shapes should accept wider sources, and
reject missing fields, `int` for `float` and nullable for non-nullable, through
ordinary calls, assignments, returns and higher-order use.

Verdict: holds in mypy, pyright and ty.
"""

from collections.abc import Callable
from typing import Generic, TypedDict, TypeVar

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]): ...


class Purchase(TypedDict):
    id: int
    amount: float
    currency: str


class AmountOnly(TypedDict):
    amount: float


class AmountInt(TypedDict):
    amount: int


class AmountNullable(TypedDict):
    amount: float | None


class Receipt(TypedDict):
    id: int
    total: float


def amounts(rows: Relation[AmountOnly]) -> None: ...


def needs_purchase(rows: Relation[Purchase]) -> None: ...


def calls(
    purchases: Relation[Purchase],
    ints: Relation[AmountInt],
    nullable: Relation[AmountNullable],
    receipts: Relation[Receipt],
) -> None:
    amounts(purchases)
    amounts(ints)  # E: Relation[AmountInt]
    amounts(nullable)  # E: Relation[AmountNullable]
    amounts(receipts)  # E: Relation[Receipt]


def assignments(purchases: Relation[Purchase], view: Relation[AmountOnly]) -> None:
    _widened: Relation[AmountOnly] = purchases
    _narrowed: Relation[Purchase] = view  # E: Relation[AmountOnly]


def returns(flag: bool, purchases: Relation[Purchase], receipts: Relation[Receipt]) -> Relation[AmountOnly]:
    if flag:
        return purchases
    return receipts  # E: Relation[Receipt]


def higher_order(apply: Callable[[Callable[[Relation[Purchase]], None]], None]) -> None:
    apply(amounts)
    apply(needs_purchase)


def narrowing_callback(apply: Callable[[Callable[[Relation[AmountOnly]], None]], None]) -> None:
    apply(needs_purchase)  # E: Relation[Purchase]
