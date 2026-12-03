"""H16: one `select` can serve the record projection and the string-keyed form.

Overloads would let `select(lambda p: Total(...))` and `select('id', gross=...)`
share a name.

Verdict: fails in mypy. To resolve an overload mypy first checks each lambda
with an untyped parameter, and a TypedDict spread (`Taxed(**p, ...)`) is then
reported as missing every spread key. Dataclass targets are unaffected, and
pyright and ty accept both. The two forms therefore need separate methods.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypedDict, TypeVar, assert_type, overload

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    @overload
    def select[R](self, projection: Callable[[S_co], R], /) -> Relation[R]: ...
    @overload
    def select(self, *names: str, **computed: Callable[[S_co], object]) -> Relation[dict[str, Any]]: ...
    def select(self, *selection: Any, **computed: Any) -> Any:
        raise NotImplementedError

    def project[R](self, projection: Callable[[S_co], R]) -> Relation[R]:
        raise NotImplementedError


class Purchase(TypedDict):
    id: int
    amount: float


class Taxed(TypedDict):
    id: int
    amount: float
    tax: float


@dataclass(frozen=True)
class Total:
    id: int
    total: float


def overloaded(purchases: Relation[Purchase]) -> None:
    assert_type(purchases.select("id", gross=lambda p: p["amount"] * 1.15), Relation[dict[str, Any]])
    assert_type(purchases.select(lambda p: Total(id=p["id"], total=p["amount"])), Relation[Total])
    assert_type(purchases.select(lambda p: Taxed(**p, tax=p["amount"] * 0.15)), Relation[Taxed])  # E[mypy]: Missing keys
    purchases.select(lambda p: Taxed(**p))  # E


def separate(purchases: Relation[Purchase]) -> None:
    assert_type(purchases.project(lambda p: Taxed(**p, tax=p["amount"] * 0.15)), Relation[Taxed])
    purchases.project(lambda p: Taxed(**p))  # E
