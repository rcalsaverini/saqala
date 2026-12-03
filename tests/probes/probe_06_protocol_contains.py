"""H06: a Protocol is a native `Contains` contract over attribute records.

Dataclasses and NamedTuples are nominal, so their structural contract has to be
a Protocol. Probes both member spellings against frozen, mutable and tuple
records, and whether scalar types stay exact.

Verdict: identical in mypy, pyright and ty. Property members accept frozen,
mutable and tuple records but are covariant, so `int` satisfies `float`.
Attribute members are exact but reject frozen dataclasses and NamedTuples.
"""

from dataclasses import dataclass
from typing import Generic, NamedTuple, Protocol, TypeVar

S_co = TypeVar("S_co", covariant=True)


class Relation(Generic[S_co]): ...


class HasAmount(Protocol):
    @property
    def amount(self) -> float: ...


class HasAmountAttribute(Protocol):
    amount: float


@dataclass(frozen=True)
class Frozen:
    id: int
    amount: float


@dataclass
class Mutable:
    id: int
    amount: float


class Tupled(NamedTuple):
    id: int
    amount: float


@dataclass(frozen=True)
class FrozenInt:
    amount: int


@dataclass
class MutableInt:
    amount: int


@dataclass(frozen=True)
class Receipt:
    id: int
    total: float


def by_property(rows: Relation[HasAmount]) -> None: ...


def by_attribute(rows: Relation[HasAmountAttribute]) -> None: ...


def property_members(
    frozen: Relation[Frozen],
    mutable: Relation[Mutable],
    tupled: Relation[Tupled],
    frozen_int: Relation[FrozenInt],
    receipts: Relation[Receipt],
) -> None:
    by_property(frozen)
    by_property(mutable)
    by_property(tupled)
    by_property(frozen_int)  # accepted: a read-only member admits int for float
    by_property(receipts)  # E: Relation[Receipt]


def attribute_members(
    frozen: Relation[Frozen],
    mutable: Relation[Mutable],
    tupled: Relation[Tupled],
    mutable_int: Relation[MutableInt],
) -> None:
    by_attribute(frozen)  # E: Relation[Frozen]
    by_attribute(mutable)
    by_attribute(tupled)  # E: Relation[Tupled]
    by_attribute(mutable_int)  # E: Relation[MutableInt]
