"""H11: `select('id', 'amount')` can be typed against the fields of `S` natively.

The specification's projection takes field names as strings and infers an
anonymous result schema. Python typing has no key-of or pick operator, so the
probe records the best native attempt: capturing the literal names.

Verdict: fails in mypy, pyright and ty. Only ty even keeps the literal names,
and no checker can relate them to the fields of `S`, so misspelled names pass.
Natively the result can only be a visibly dynamic row type.
"""

from dataclasses import dataclass
from typing import Any, Generic, Literal, TypedDict, TypeVar, assert_type

S_co = TypeVar("S_co", covariant=True)
K_co = TypeVar("K_co", covariant=True)


class Projection(Generic[S_co, K_co]): ...


class Relation(Generic[S_co]):
    def select[K: str](self, *names: K) -> Projection[S_co, K]:
        raise NotImplementedError

    def select_dynamic(self, *names: str) -> Relation[dict[str, Any]]:
        raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float


def captured(purchases: Relation[Purchase], dicts: Relation[PurchaseDict]) -> None:
    assert_type(purchases.select("id", "amount"), Projection[Purchase, Literal["id", "amount"]])  # E[mypy,pyright]: str
    purchases.select("amout")  # accepted: the typo is not detected
    dicts.select("amout")  # accepted: the typo is not detected


def dynamic(purchases: Relation[Purchase]) -> None:
    assert_type(purchases.select_dynamic("id"), Relation[dict[str, Any]])
    purchases.select_dynamic("amout")  # accepted: only the runtime can reject it
