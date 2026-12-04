"""With `saqala.adapters.mypy_plugin`, mypy types the string-keyed operations precisely.

pyright and ty cannot load a mypy plugin. They see `Relation[DynamicRow]`, whose
rows are `dict[str, Any]`: the same code is accepted, and checked when the query
is built instead.
"""

from dataclasses import dataclass
from typing import Any, NamedTuple, Never, NotRequired, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import DynamicRow, Relation


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


class PurchaseTuple(NamedTuple):
    id: int
    amount: float


class PurchaseDict(TypedDict):
    id: int
    amount: float


@dataclass(frozen=True)
class Total:
    id: int
    total: float


class IdGross(TypedDict, closed=True):
    id: int
    gross: float


class IdTotal(TypedDict, closed=True):
    id: int
    total: float


class HasGross(TypedDict):
    gross: float


class Untaxed(TypedDict):
    amount: float
    tax: NotRequired[ReadOnly[Never]]


class Taxed(TypedDict):
    amount: float
    tax: float


def needs_gross(rows: Relation[HasGross]) -> None: ...


def needs_purchase(rows: Relation[Purchase]) -> None: ...


def walkthrough(purchases: Relation[Purchase]) -> None:
    q2 = purchases.filter(lambda p: p.amount > 0).select("id", gross=lambda p: p.amount)
    assert_type(q2, Relation[IdGross])  # E[pyright,ty]
    q3 = q2.add_columns(tax=lambda p: p["gross"] * 0.15)
    q4 = q3.replace_columns(gross=lambda p: p["gross"] + p["tax"])
    q5 = q4.drop("tax").rename({"gross": "total"})
    assert_type(q5, Relation[IdTotal])  # E[pyright,ty]
    assert_type(q5.to_objects(), list[IdTotal])  # E[pyright,ty]
    assert_type(q5.as_type(Total).to_objects(), list[Total])
    # Without the plugin a dynamic row satisfies no contract until `as_type` names a record.
    needs_gross(q2)  # E[pyright,ty]
    needs_gross(q4)  # E[pyright,ty]


def every_record_family(tuples: Relation[PurchaseTuple], dicts: Relation[PurchaseDict]) -> None:
    assert_type(tuples.select("id", gross=lambda p: p.amount * 2), Relation[IdGross])  # E[pyright,ty]
    assert_type(dicts.select("id", gross=lambda p: p["amount"] * 2), Relation[IdGross])  # E[pyright,ty]
    assert_type(dicts.select("id", "amount").rename({"amount": "gross"}), Relation[IdGross])  # E[pyright,ty]
    assert_type(tuples.select(id=lambda p: p.id > 1, gross=lambda p: p.amount), Relation[IdGross])  # E


def open_inputs_stay_open(untaxed: Relation[Untaxed], dicts: Relation[PurchaseDict]) -> Relation[Taxed]:
    """A row type is a lower bound, so only a projection proves the full set of columns."""
    dicts.add_columns(tax=lambda p: p["amount"])  # E[mypy]: RSC204: cannot establish absence of: tax
    dicts.drop("id").add_columns(tax=lambda p: p["amount"])  # E[mypy]: RSC204: cannot establish absence of: tax
    return untaxed.add_columns(tax=lambda p: p["amount"] * 0.15)  # E[pyright,ty]


def dynamic_names_stay_dynamic(purchases: Relation[Purchase], name: str, columns: dict[str, Any]) -> None:
    assert_type(purchases.select(name), Relation[DynamicRow])
    assert_type(purchases.drop(name), Relation[DynamicRow])
    assert_type(purchases.rename({name: "total"}), Relation[DynamicRow])
    assert_type(purchases.add_columns(**columns), Relation[DynamicRow])
    assert_type(purchases.select(name).select("id"), Relation[DynamicRow])


def rejected(purchases: Relation[Purchase]) -> None:
    purchases.select("amout")  # E[mypy]: RSC201
    purchases.select("id", "id")  # E[mypy]: RSC101
    purchases.select("id", id=lambda p: p.amount)  # E[mypy]: RSC101
    purchases.select()  # E[mypy]: RSC101
    purchases.add_columns(amount=lambda p: p.amount)  # E[mypy]: RSC203
    purchases.replace_columns(tax=lambda p: p.amount)  # E[mypy]: RSC201
    purchases.drop("tax")  # E[mypy]: RSC201
    purchases.select("id", "amount", "currency").drop("id", "amount", "currency")  # E[mypy]: RSC101
    purchases.rename({"amount": "id"})  # E[mypy]: RSC101
    purchases.rename({"tax": "vat"})  # E[mypy]: RSC201
    purchases.select("id", gross=lambda p: p.amount).filter(lambda p: p["amount"] > 1)  # E[mypy]: amount
    purchases.select("id", gross=lambda p: p.amount).add_columns(net=lambda p: p["gross"] + "x")  # E[mypy]
    needs_gross(purchases.select("id", "amount"))  # E
    needs_purchase(purchases.select("id", "amount", "currency"))  # E


def as_type_is_checked(purchases: Relation[Purchase]) -> None:
    purchases.select("id").as_type(Total)  # E[mypy]: RSC201
    purchases.select("id", "amount", total=lambda p: p.amount).as_type(Total)  # E[mypy]: RSC203
    purchases.select("id", total=lambda p: p.currency).as_type(Total)  # E[mypy]: RSC205
    purchases.select(total=lambda p: p.id, id=lambda p: p.id).as_type(Total)
    purchases.select("currency", "amount", "id").as_type(Purchase)
