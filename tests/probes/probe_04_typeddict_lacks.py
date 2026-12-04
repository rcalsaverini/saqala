"""H04: an optional read-only `Never` item is a native `Lacks` contract.

`And[Has['amount', float], Lacks['tax']]` becomes one TypedDict. A closed source
without `tax` proves absence; a source with `tax` is disproven; an open source
cannot prove absence.

Verdict: holds in mypy, pyright and ty, including the three-valued distinction
(a closed source proves absence, an open one does not).
"""

from typing import Generic, TypeVar

from typing_extensions import Never, NotRequired, ReadOnly, TypedDict

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]): ...


class TaxInput(TypedDict):
    amount: float
    tax: NotRequired[ReadOnly[Never]]


class Purchase(TypedDict, closed=True):
    id: int
    amount: float


class Taxed(TypedDict, closed=True):
    amount: float
    tax: float


class OpenAmount(TypedDict):
    amount: float


def unprocessed(rows: Relation[TaxInput]) -> None: ...


def calls(
    purchases: Relation[Purchase],
    taxed: Relation[Taxed],
    open_amount: Relation[OpenAmount],
) -> None:
    unprocessed(purchases)
    unprocessed(taxed)  # E: Relation[Taxed]
    unprocessed(open_amount)  # E: Relation[OpenAmount]
