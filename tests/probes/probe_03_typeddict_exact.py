"""H03: a closed TypedDict (PEP 728) is a native `Exact` contract.

Exactness ignores declaration order, rejects extra fields, and an open source
cannot prove it has nothing else.

Verdict: holds in mypy, pyright and ty. `closed=True` needs `typing_extensions`
until Python 3.15.
"""

from typing import Generic, TypeVar

from typing_extensions import TypedDict

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]): ...


class Purchase(TypedDict, closed=True):
    id: int
    amount: float


class Reordered(TypedDict, closed=True):
    amount: float
    id: int


class Wider(TypedDict, closed=True):
    id: int
    amount: float
    currency: str


class OpenPurchase(TypedDict):
    id: int
    amount: float


class OpenAmount(TypedDict):
    amount: float


def exact(rows: Relation[Purchase]) -> None: ...


def contains(rows: Relation[OpenAmount]) -> None: ...


def calls(
    same: Relation[Purchase],
    reordered: Relation[Reordered],
    wider: Relation[Wider],
    open_source: Relation[OpenPurchase],
) -> None:
    exact(same)
    exact(reordered)
    exact(wider)  # E: Relation[Wider]
    exact(open_source)  # E: Relation[OpenPurchase]
    contains(same)
    contains(wider)
