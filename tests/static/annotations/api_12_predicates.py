"""Test conjunction and absence independently of select result checking."""

from typing import Literal, Never, NotRequired, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import And, Has, Lacks, Relation
from schema_aliases import BrazilianTaxInput, HasMoeda, HasValor, TaxInput

type Redundant = And[TaxInput, HasValor, Lacks[Literal["tax"]]]
type BadPresence = And[TaxInput, Has[Literal["tax"], float]]  # E[mypy]: RSC103: contradictory constraints
type BadScalar = And[HasValor, Has[Literal["valor"], int]]  # E[mypy]: RSC103: contradictory constraints
type BadNullable = And[HasValor, Has[Literal["valor"], float | None]]  # E[mypy]: RSC103: contradictory constraints

# The first operand is still unresolved on the first semantic pass.
type Forward = And[Later, HasMoeda]
type Later = And[HasValor, Lacks[Literal["tax"]]]


class Closed(TypedDict, closed=True):
    moeda: str
    valor: float


class Untaxed(TypedDict):
    moeda: str
    valor: float
    tax: NotRequired[ReadOnly[Never]]


class Unknown(TypedDict):
    valor: float
    moeda: str


class Present(TypedDict):
    moeda: str
    valor: float
    tax: float


class Missing(TypedDict, closed=True):
    moeda: str


class Incorrect(TypedDict, closed=True):
    moeda: str
    valor: int


class Nullable(TypedDict, closed=True):
    moeda: str
    valor: float | None


class NoCurrency(TypedDict, closed=True):
    valor: float


def needs_tax(rows: Relation[TaxInput]) -> None: ...


def needs_brazilian(rows: Relation[Forward]) -> None: ...


def keep_untaxed[S: Redundant](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda row: row["valor"] > 0)


def keep_brazilian[S: BrazilianTaxInput](rows: Relation[S]) -> Relation[S]:
    filtered = rows.filter(lambda row: row["moeda"] == "BRL")
    assert_type(filtered, Relation[S])
    return keep_untaxed(filtered)


def generic_forbidden_read[S: TaxInput](rows: Relation[S]) -> None:
    rows.filter(lambda row: row["tax"])  # E[mypy]: "tax" is not a valid TypedDict key
    rows.project(lambda row: row["tax"])  # E[mypy]: "tax" is not a valid TypedDict key


def fixed_forbidden_read(rows: Relation[TaxInput]) -> None:
    rows.filter(lambda row: row["tax"])  # E[mypy]: "tax" is not a valid TypedDict key


def generic_optional_read[S: OptionalNote](rows: Relation[S]) -> None:
    rows.filter(lambda row: row["note"] == "foo")  # E[mypy]: "note" is not a valid TypedDict key


class OptionalNote(TypedDict):
    valor: float
    note: NotRequired[str]


def cases(
    closed: Relation[Closed], untaxed: Relation[Untaxed], unknown: Relation[Unknown],
    present: Relation[Present], missing: Relation[Missing], wrong: Relation[Incorrect], nullable: Relation[Nullable],
) -> None:
    assert_type(keep_brazilian(closed), Relation[Closed])
    assert_type(keep_brazilian(untaxed), Relation[Untaxed])
    needs_brazilian(closed)
    needs_brazilian(untaxed)
    needs_brazilian(unknown)  # E[mypy]: incompatible type
    needs_tax(unknown)  # E[mypy]: incompatible type
    needs_tax(present)  # E[mypy]: incompatible type
    needs_tax(missing)  # E[mypy]: incompatible type
    needs_tax(wrong)  # E[mypy]: incompatible type
    needs_tax(nullable)  # E[mypy]: incompatible type
    keep_untaxed(unknown)  # E[mypy]: cannot be "Unknown"
    keep_untaxed(present)  # E[mypy]: cannot be "Present"


def forward_keeps_every_conjunct(rows: Relation[NoCurrency]) -> None:
    needs_tax(rows)
    needs_brazilian(rows)  # E[mypy]: incompatible type
