"""Structural shape checks and invalid annotation declarations."""

from typing import Any, Literal, assert_type
from enum import Enum

from typing_extensions import TypedDict

from saqala import And, Contains, Exact, Field, Has, Lacks, Relation, Schema
from schema_aliases import SkuField

type PriceField = Field[Literal["price"], Price | None]
type Price = float  # Forward scalar inside a union.
type Inventory = Schema[SkuField, PriceField]
type InventoryExact = Exact[Inventory]
type InventoryView = Contains[Inventory]
type InventoryWithSku = And[InventoryExact, Has[Literal["sku"], str]]
type InconsistentExact = And[InventoryExact, Has[Literal["extra"], int]]  # E[mypy]: RSC103: contradictory constraints

type Duplicate = Schema[SkuField, SkuField]  # E[mypy]: RSC101: duplicate field names: sku
type WrongFieldKind = Schema[tuple[Literal["sku"], str]]  # E[mypy]: RSC101: Schema expects Field annotations
type WrongShape = Contains[Has[Literal["sku"], str]]  # E[mypy]: RSC101: Contains expects a closed Schema shape
type WrongConjunct = And[SkuField, Lacks[Literal["tax"]]]  # E[mypy]: RSC101: And expects schema predicates
type NotLiteral = Has[str, str]  # E[mypy]: RSC101: expected a single non-empty string Literal
type EmptyName = Field[Literal[""], str]  # E[mypy]: RSC101: expected a single non-empty string Literal
type ManyNames = Lacks[Literal["a", "b"]]  # E[mypy]: RSC101: expected a single non-empty string Literal
type WrongArity = Has[Literal["a"]]  # E[mypy]: RSC101: Has expects 2 type argument
type BadScalar = Has[Literal["a"], int | str]  # E[mypy]: RSC101: unsupported scalar type
type AnyIsNotEvidence = Field[Literal["a"], Any]  # E[mypy]: RSC101: unsupported scalar type
type OptionalName = Field[Literal[False], int]  # E[mypy]: RSC101: expected a single non-empty string Literal
type BytesName = Field[Literal[b"sku"], str]  # E[mypy]: RSC101: expected a single non-empty string Literal


class ColumnName(Enum):
    SKU = "sku"


type EnumName = Field[Literal[ColumnName.SKU], str]  # E[mypy]: RSC101: expected a single non-empty string Literal


class ClosedInventory(TypedDict, closed=True):
    sku: str
    price: float | None


class Reordered(TypedDict, closed=True):
    price: float | None
    sku: str


class More(TypedDict, closed=True):
    sku: str
    price: float | None
    note: str


class NarrowerPrice(TypedDict, closed=True):
    sku: str
    price: float


class OpenInventory(TypedDict):
    sku: str
    price: float | None


def exact(rows: Relation[InventoryExact]) -> None: ...


def exact_conjunct(rows: Relation[InventoryWithSku]) -> None: ...


def contains(rows: Relation[InventoryView]) -> None: ...


def typed_shape(rows: Relation[Inventory]) -> Relation[ClosedInventory]:
    assert_type(rows, Relation[ClosedInventory])
    return rows


def calls(
    same: Relation[ClosedInventory], reversed_: Relation[Reordered],
    more: Relation[More], narrower: Relation[NarrowerPrice], open_: Relation[OpenInventory],
) -> None:
    exact(same)
    exact(reversed_)
    exact_conjunct(same)
    exact(more)  # E[mypy]: incompatible type
    exact(open_)  # E[mypy]: incompatible type
    contains(more)
    contains(open_)
    contains(narrower)  # E[mypy]: incompatible type
