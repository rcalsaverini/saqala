"""H15: a small mypy plugin makes the specification's DSL precise.

Same stubs as H07 plus the specification's `select(*names, **computed)`. With
`spike_plugin.py` loaded, mypy should resolve `row.amount` to `Expr[float]`,
reject typos, and give string-keyed projections an anonymous ordered schema
that later operations and native TypedDict contracts can use.

Verdict: holds in mypy with about a hundred lines of plugin. pyright and ty
cannot load it and see `Expr[Any]` and `Relation[Any]`: nothing is rejected
and nothing is checked. Precision bought this way is mypy-only.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, assert_type

from typing_extensions import TypedDict


class Expr[T]:
    def __gt__(self, other: T) -> Expr[bool]:
        raise NotImplementedError

    def __mul__(self, other: T) -> Expr[T]:
        raise NotImplementedError


class Row[S]:
    def __getattr__(self, name: str) -> Expr[Any]:
        raise NotImplementedError


class Relation[S]:
    def filter(self, predicate: Callable[[Row[S]], Expr[bool]]) -> Relation[S]:
        raise NotImplementedError

    def select(self, *names: str, **computed: Callable[[Row[S]], Expr[Any]]) -> Relation[Any]:
        raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


class IdGross(TypedDict, closed=True):
    id: int
    gross: float


class GrossOnly(TypedDict):
    gross: float


def needs_gross(rows: Relation[GrossOnly]) -> None: ...


def needs_currency(rows: Relation[Purchase]) -> None: ...


def honest_rows(row: Row[Purchase], purchases: Relation[Purchase]) -> None:
    assert_type(row.amount, Expr[float])  # E[pyright,ty]: Expr[Any]
    assert_type(row.amount * 1.15 > 0.0, Expr[bool])
    purchases.filter(lambda p: p.amount > 0.0)
    purchases.filter(lambda p: p.amout > 0.0)  # E[mypy]: amout
    purchases.filter(lambda p: p.amount > "zero")  # E[mypy]: Expr[float]


def anonymous_schemas(purchases: Relation[Purchase]) -> None:
    projected = purchases.select("id", gross=lambda p: p.amount * 1.15)
    assert_type(projected, Relation[IdGross])  # E[pyright,ty]: Relation[Any]
    projected.filter(lambda p: p.gross > 0.0)
    projected.filter(lambda p: p.amount > 0.0)  # E[mypy]: amount
    needs_gross(projected)
    needs_currency(projected)  # E[mypy]: TypedDict({'id': int, 'gross': float})
    purchases.select("amout")  # E[mypy]: amout
    purchases.select("id", "id")  # E[mypy]: duplicate
