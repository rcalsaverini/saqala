"""H05: a tuple of literal names is a native `ExactOrdered` witness.

A second covariant parameter carries field order. `object` means "order not
required". This is the order half of the design document's dual witness.

Verdict: holds in mypy, pyright and ty, but only when someone writes the tuple.
Nothing native derives it from a record, so it is usable only by a plugin that
synthesizes it. Not adopted in v0: order is checked when the query is built.
"""

from typing import Generic, Literal, TypedDict, TypeVar

S_co = TypeVar("S_co", covariant=True)
O_co = TypeVar("O_co", covariant=True)


class Relation(Generic[S_co, O_co]): ...


class Purchase(TypedDict):
    id: int
    amount: float


type IdAmount = tuple[Literal["id"], Literal["amount"]]
type AmountId = tuple[Literal["amount"], Literal["id"]]


def ordered(rows: Relation[Purchase, IdAmount]) -> None: ...


def unordered(rows: Relation[Purchase, object]) -> None: ...


def calls(same: Relation[Purchase, IdAmount], reversed_: Relation[Purchase, AmountId]) -> None:
    ordered(same)
    ordered(reversed_)  # E: Relation[Purchase, 
    unordered(same)
    unordered(reversed_)
