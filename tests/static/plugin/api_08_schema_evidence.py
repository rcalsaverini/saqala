"""M1 regression cases for known, forbidden and unknown column names."""

from dataclasses import dataclass
from typing import Never, NotRequired, Protocol, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import Relation, coalesce, from_objects, lit


class OpenValor(TypedDict):
    valor: float


class Untaxed(OpenValor):
    tax: NotRequired[ReadOnly[Never]]


class ClosedValor(TypedDict, closed=True):
    valor: float


class Taxed(OpenValor):
    tax: float


class ClosedTaxed(TypedDict, closed=True):
    valor: float
    tax: float


class Renamed(TypedDict):
    tax: float
    valor: NotRequired[ReadOnly[Never]]


class Remainder(TypedDict):
    valor: NotRequired[ReadOnly[Never]]
    tax: NotRequired[ReadOnly[Never]]


class Swapped(TypedDict):
    valor: int
    count: float


class Counted(OpenValor):
    count: int


def add_columns(
    open_: Relation[OpenValor], untaxed: Relation[Untaxed],
    closed: Relation[ClosedValor], taxed: Relation[Taxed],
) -> None:
    closed_result = closed.add_columns(tax=lambda r: r["valor"] * 0.15)
    open_result = untaxed.add_columns(tax=lambda r: r["valor"] * 0.15)
    assert_type(closed_result, Relation[ClosedTaxed])  # E[pyright,ty]
    assert_type(open_result, Relation[Taxed])  # E[pyright,ty]
    taxed.add_columns(tax=lambda r: r["valor"] * 0.15)  # E[mypy]: RSC203: fields already present: tax
    open_.add_columns(tax=lambda r: r["valor"] * 0.15)  # E[mypy]: RSC204: cannot establish absence of: tax


def rename(open_: Relation[OpenValor], untaxed: Relation[Untaxed], counted: Relation[Counted]) -> None:
    open_.rename({"valor": "tax"})  # E[mypy]: RSC204: cannot establish absence of: tax
    counted.rename({"valor": "count"})  # E[mypy]: RSC101: duplicate field names: count
    renamed = untaxed.rename({"valor": "tax"})
    assert_type(renamed, Relation[Renamed])  # E[pyright,ty]
    restored = renamed.rename({"tax": "valor"})
    assert_type(restored, Relation[Untaxed])  # E[pyright,ty]
    unchanged = untaxed.rename({"valor": "valor"}).rename({})
    assert_type(unchanged, Relation[Untaxed])  # E[pyright,ty]
    swapped = counted.rename({"valor": "count", "count": "valor"})
    assert_type(swapped, Relation[Swapped])  # E[pyright,ty]


def chains(untaxed: Relation[Untaxed]) -> None:
    replaced = untaxed.replace_columns(valor=lambda r: r["valor"] * 2)
    assert_type(replaced, Relation[Untaxed])  # E[pyright,ty]
    remainder = replaced.drop("valor")
    assert_type(remainder, Relation[Remainder])  # E[pyright,ty]
    remainder.rename({}).add_columns(other=lambda _: lit(1))  # E[mypy]: RSC204: cannot establish absence of: other
    restored_from_remainder = remainder.add_columns(valor=lambda _: lit(1.0))
    assert_type(restored_from_remainder, Relation[Untaxed])  # E[pyright,ty]
    renamed = replaced.rename({"valor": "tax"})
    restored = renamed.add_columns(valor=lambda r: r["tax"] / 2)
    assert_type(restored, Relation[Taxed])  # E[pyright,ty]
    removed_tax = restored.drop("tax")
    assert_type(removed_tax, Relation[Untaxed])  # E[pyright,ty]
    removed_tax.add_columns(tax=lambda r: r["valor"] * 0.15)


@dataclass(frozen=True)
class Compra:
    sku: str
    valor: float
    moeda: str
    desconto: float | None = None


@dataclass(frozen=True)
class Total:
    total: float


class HasMoedaNative(Protocol):
    @property
    def moeda(self) -> str: ...


class SkuDict(TypedDict, closed=True):
    sku: str


def filter_brl_native[S: HasMoedaNative](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda row: row.moeda == "BRL")


def native_and_concrete(records: list[Compra]) -> None:
    compras = from_objects(records)
    assert_type(compras, Relation[Compra])
    assert_type(filter_brl_native(compras), Relation[Compra])
    totals = compras.project(lambda row: Total(row.valor * (1.0 - coalesce(row.desconto, 0.0))))
    assert_type(totals, Relation[Total])
    assert_type(totals.to_objects(), list[Total])
    sku = compras.select("sku")
    assert_type(sku, Relation[SkuDict])  # E[pyright,ty]
    compras.select("nonexistent")  # E[mypy]: RSC201: unknown field 'nonexistent'
    compras.add_columns(tax=lambda row: row.valor * 0.15)  # E[mypy]: RSC204: cannot establish absence of: tax
