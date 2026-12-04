"""H07: `Row[S]` can expose the fields of `S` as `Expr[T]` without checker support.

This is the specification's expression model: the lambda receives a symbolic row
and `row.amount` is an `Expr[float]`. Natively the only link from `Row[S]` to
the fields of `S` is `__getattr__`, so the probe records what that yields.

Verdict: fails in mypy, pyright and ty. Every field is `Expr[Any]`, so a
misspelled field and a wrongly typed operand are both accepted. See H15 for
what a mypy plugin changes, and H08 for the native alternative.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, assert_type


class Expr[T]:
    def __gt__(self, other: T) -> Expr[bool]:
        raise NotImplementedError


class Row[S]:
    def __getattr__(self, name: str) -> Expr[Any]:
        raise NotImplementedError


class Relation[S]:
    def filter(self, predicate: Callable[[Row[S]], Expr[bool]]) -> Relation[S]:
        raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


def fields(row: Row[Purchase]) -> None:
    assert_type(row.amount, Expr[float])  # E: Expr[Any]
    assert_type(row.amout, Expr[Any])


def queries(purchases: Relation[Purchase]) -> None:
    purchases.filter(lambda p: p.amount > 0.0)
    purchases.filter(lambda p: p.amout > 0.0)  # accepted: the typo is not detected
    purchases.filter(lambda p: p.amount > "zero")  # accepted: the operand is not checked
