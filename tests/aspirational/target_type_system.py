from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, assert_type

from saqala import Relation, coalesce, from_objects

if TYPE_CHECKING:
    from saqala import (
        Add,
        And,
        Contains,
        Exact,
        ExactOrdered,
        Field,
        Has,
        Lacks,
        Schema,
    )


@dataclass(frozen=True)
class Compra:
    id: int
    sku: str
    valor: float
    quantity: int
    moeda: str
    desconto: float | None = None


@dataclass(frozen=True)
class Pedido:
    sku: str
    observacao: str
    valor: float
    moeda: str


@dataclass(frozen=True)
class CompraReversa:
    sku: str
    id: int
    valor: float
    quantity: int
    moeda: str
    desconto: float | None = None


@dataclass(frozen=True)
class Sku:
    sku: str


@dataclass(frozen=True)
class Total:
    id: int
    total: float


@dataclass(frozen=True)
class CompraTaxada:
    id: int
    valor: float
    tax: float


@dataclass(frozen=True)
class ValorInteiro:
    valor: int


type HasSku = Has[Literal["sku"], str]
type HasValor = Has[Literal["valor"], float]
type HasMoeda = Has[Literal["moeda"], str]
type SkuField = Field[Literal["sku"], str]
type ValorField = Field[Literal["valor"], float]
type MoedaField = Field[Literal["moeda"], str]
type TaxField = Field[Literal["tax"], float]
type SkuShape = Schema[SkuField]
type ValorShape = Schema[ValorField]
type TaxInput = And[HasValor, Lacks[Literal["tax"]]]
type BrazilianTaxInput = And[TaxInput, HasMoeda]
type CompraShape = Schema[
    Field[Literal["id"], int],
    SkuField,
    ValorField,
    Field[Literal["quantity"], int],
    MoedaField,
    Field[Literal["desconto"], float | None],
]

compras: Relation[Compra] = from_objects(
    [
        Compra(1, "geladeira", 10.0, 1, "BRL"),
        Compra(2, "televisao", 250.0, 2, "USD", 0.1),
    ]
)
pedidos: Relation[Pedido] = from_objects(
    [
        Pedido("fogao", "entrega urgente", 35.0, "BRL"),
        Pedido("microondas", "presente", 90.0, "EUR"),
    ]
)


def project_skus[S: HasSku](rows: Relation[S]) -> Relation[SkuShape]:
    return rows.select("sku")


def get_unique_skus(rows: Relation[HasSku]) -> set[str]:
    skus: Relation[Sku] = rows.select("sku").as_type(Sku)
    return {row.sku for row in skus.to_objects()}


def needs_valor(rows: Relation[Contains[ValorShape]]) -> None: ...


def exercise_open_contract(
    rows: Relation[Compra],
    extra_fields: Relation[Pedido],
) -> None:
    needs_valor(rows)
    needs_valor(extra_fields)


def filter_brl[S: HasMoeda](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda row: row.moeda == "BRL")


def add_tax[S: TaxInput](rows: Relation[S]) -> Relation[Add[S, TaxField]]:
    return rows.add_columns(tax=lambda row: row.valor * 0.15)


def add_tax_to_brazilian_purchases[S: BrazilianTaxInput](
    rows: Relation[S],
) -> Relation[Add[S, TaxField]]:
    return add_tax(filter_brl(rows))


def calculate_totals(rows: Relation[Compra]) -> Relation[Total]:
    return rows.project(
        lambda row: Total(
            id=row.id,
            total=row.valor * (1.0 - coalesce(row.desconto, 0.0)),
        )
    )


def exercise_generic_instantiation() -> None:
    if TYPE_CHECKING:
        assert_type(add_tax(compras), Relation[Add[Compra, TaxField]])
        assert_type(add_tax(pedidos), Relation[Add[Pedido, TaxField]])
        assert_type(
            add_tax_to_brazilian_purchases(compras),
            Relation[Add[Compra, TaxField]],
        )


def accept_any_purchase_order(
    rows: Relation[Exact[CompraShape]],
) -> None: ...


def accept_purchase_order(
    rows: Relation[ExactOrdered[CompraShape]],
) -> None: ...


def exercise_order_contracts(
    rows: Relation[Compra],
    reversed_rows: Relation[CompraReversa],
) -> None:
    accept_any_purchase_order(rows)
    accept_purchase_order(rows)
    accept_any_purchase_order(reversed_rows)
    accept_purchase_order(reversed_rows)  # EXPECT ERROR: same fields, different order


def exercise_rejected_tax_inputs(
    missing_value: Relation[HasSku],
    wrong_type: Relation[ValorInteiro],
    already_taxed: Relation[CompraTaxada],
    unknown_tax_presence: Relation[HasValor],
) -> None:
    add_tax(missing_value)  # EXPECT ERROR: "valor" is not established
    add_tax(wrong_type)  # EXPECT ERROR: "valor" has the wrong scalar type
    add_tax(already_taxed)  # EXPECT ERROR: "tax" is not absent
    add_tax(unknown_tax_presence)  # EXPECT ERROR: "tax" absence is not established


def bad_add_tax_discards_other_columns[S: TaxInput](
    rows: Relation[S],
) -> Relation[Add[S, TaxField]]:
    return rows.select(
        "valor", tax=lambda row: row.valor * 0.15
    )  # EXPECT ERROR: drops fields from S
