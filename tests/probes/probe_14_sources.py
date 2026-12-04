"""H14: sources and materialization infer the record type for every record family.

`from_objects(list[T])` yields `Relation[T]`, an explicit `schema=T` witness is
accepted for dataclasses, NamedTuples and TypedDicts, a contradicting witness is
rejected, and `to_objects()` returns `list[T]`.

Verdict: holds in mypy, pyright and ty for records that already have a declared
type, with two caveats when `T` is solved from the records and the witness
together. A contradicting witness is not rejected at the call: the checkers
widen `T` (to `object` in mypy, to a union in pyright and ty). And untyped
literals pull `T` away from the witness: an inline dict becomes
`Mapping[str, object]` in mypy and an empty list becomes `Unknown` in ty.
Letting the witness alone decide `T` (`from_witness`) is exact in all three; the
records are then checked when the relation is built, not by the type checker.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Generic, NamedTuple, TypedDict, TypeVar, assert_type, overload

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]):
    def as_type[R](self, record: type[R]) -> Relation[R]:
        raise NotImplementedError

    def to_objects[R](self: Relation[R]) -> list[R]:
        raise NotImplementedError


def from_objects[T](records: Iterable[T], *, schema: type[T] | None = None) -> Relation[T]:
    raise NotImplementedError


def from_witness[T](records: Iterable[object], *, schema: type[T]) -> Relation[T]:
    raise NotImplementedError


@overload
def from_table(table: object) -> Relation[dict[str, Any]]: ...
@overload
def from_table[T](table: object, *, schema: type[T]) -> Relation[T]: ...
def from_table(table: object, *, schema: object = None) -> object:
    raise NotImplementedError


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float


class PurchaseTuple(NamedTuple):
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float


@dataclass(frozen=True)
class Receipt:
    id: int
    total: float


def inferred(
    records: list[Purchase],
    tuples: list[PurchaseTuple],
    dicts: list[PurchaseDict],
) -> None:
    assert_type(from_objects(records), Relation[Purchase])
    assert_type(from_objects(records).to_objects(), list[Purchase])
    assert_type(from_objects(tuples), Relation[PurchaseTuple])
    assert_type(from_objects(dicts), Relation[PurchaseDict])
    empty: list[Purchase] = []
    assert_type(from_objects(empty), Relation[Purchase])


def witnessed(
    records: list[Purchase],
    tuples: list[PurchaseTuple],
    dicts: list[PurchaseDict],
) -> None:
    assert_type(from_objects(records, schema=Purchase), Relation[Purchase])
    assert_type(from_objects(tuples, schema=PurchaseTuple), Relation[PurchaseTuple])
    assert_type(from_objects(dicts, schema=PurchaseDict), Relation[PurchaseDict])
    _typed: Relation[Purchase] = from_objects(records, schema=Receipt)  # E: Receipt
    assert_type(from_objects(records, schema=Receipt), Relation[Purchase])  # E[mypy]: Relation[object]  # E[pyright,ty]: Purchase | Receipt


def untyped_literals() -> None:
    assert_type(from_objects([{"id": 1, "amount": 2.0}], schema=PurchaseDict), Relation[PurchaseDict])  # E[mypy,pyright]
    assert_type(from_objects([], schema=Purchase), Relation[Purchase])  # E[ty]
    assert_type(from_witness([{"id": 1, "amount": 2.0}], schema=PurchaseDict), Relation[PurchaseDict])
    assert_type(from_witness([], schema=Purchase), Relation[Purchase])
    assert_type(from_witness([Receipt(1, 2.0)], schema=Purchase), Relation[Purchase])


def boundaries(table: object, purchases: Relation[Purchase]) -> None:
    assert_type(from_table(table), Relation[dict[str, Any]])
    assert_type(from_table(table, schema=Purchase), Relation[Purchase])
    assert_type(from_table(table, schema=PurchaseDict), Relation[PurchaseDict])
    assert_type(purchases.as_type(Receipt), Relation[Receipt])
    assert_type(purchases.as_type(PurchaseDict), Relation[PurchaseDict])
    assert_type(purchases.as_type(PurchaseDict).to_objects(), list[PurchaseDict])
