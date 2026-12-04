"""Static-only M0 controls. Run explicitly with the production mypy plugin."""

from dataclasses import dataclass
from typing import Protocol, assert_type

from saqala import Relation, coalesce, from_objects
from saqala.application.relation import DynamicRow


@dataclass(frozen=True)
class Purchase:
    sku: str
    valor: float
    desconto: float | None = None


@dataclass(frozen=True)
class Sku:
    sku: str


@dataclass(frozen=True)
class Total:
    total: float


class HasSku(Protocol):
    @property
    def sku(self) -> str: ...


def concrete_controls(records: list[Purchase]) -> None:
    # Infer without the annotated assignment and return contexts of the target.
    rows = from_objects(records)
    assert_type(rows, Relation[Purchase])
    totals = rows.project(
        lambda row: Total(row.valor * (1.0 - coalesce(row.desconto, 0.0)))
    )
    assert_type(totals, Relation[Total])
    sku_rows = rows.select("sku").as_type(Sku)
    assert_type(sku_rows.to_objects(), list[Sku])


def bounded_control[S: HasSku](rows: Relation[S]) -> None:
    # Supply a working host-language bound to isolate the production method hook
    # from errors in the aspirational marker annotations.
    selected = rows.select("sku")
    assert_type(selected, Relation[DynamicRow])
