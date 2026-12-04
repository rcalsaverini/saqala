"""Lowering survives ordinary assignments and generic projection."""

from typing import Callable, Literal, assert_type

from typing_extensions import TypedDict

from saqala import Has, Relation
from schema_aliases import HasSku, SkuShape


class Receipt(TypedDict):
    sku: str
    amount: float


class Stock(TypedDict):
    sku: str
    count: int


class MissingSku(TypedDict):
    amount: float


class NullableSku(TypedDict):
    sku: str | None


class WrongSku(TypedDict):
    sku: int


class SkuOnly(TypedDict, closed=True):
    sku: str


type AliasedSku = HasSku
type Stronger = Has[Literal["sku"], str]


def project_skus[S: HasSku](rows: Relation[S]) -> Relation[SkuShape]:
    projected = rows.select("sku")
    assert_type(projected, Relation[SkuOnly])
    return projected


def invalid_uncalled[S: HasSku](rows: Relation[S]) -> None:
    rows.select("valor")  # E[mypy]: RSC202: schema bound does not establish field 'valor'


def preserves[S: AliasedSku](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda row: row["sku"] != "")


def composed[T: Receipt](rows: Relation[T]) -> Relation[SkuShape]:
    filtered = preserves(rows)
    assert_type(filtered, Relation[T])
    return project_skus(filtered)


def direct(rows: Relation[Has[Literal["sku"], str]]) -> Relation[SkuShape]:
    return rows.select("sku")


def direct_bad_return(rows: Relation[MissingSku]) -> Relation[HasSku]:
    return rows  # E[mypy]: incompatible return value type


def assignments(good: Relation[Receipt], bad: Relation[WrongSku]) -> None:
    valid: Relation[HasSku] = good
    direct(valid)
    invalid: Relation[HasSku] = bad  # E[mypy]: incompatible types in assignment


def calls(
    receipt: Relation[Receipt], stock: Relation[Stock], missing: Relation[MissingSku],
    nullable: Relation[NullableSku], wrong: Relation[WrongSku],
) -> None:
    one = composed(receipt)
    two = project_skus(stock)
    assert_type(one, Relation[SkuOnly])
    assert_type(two, Relation[SkuOnly])
    assert_type(preserves(receipt), Relation[Receipt])
    project_skus(missing)  # E[mypy]: cannot be "MissingSku"
    project_skus(nullable)  # E[mypy]: cannot be "NullableSku"
    direct(wrong)  # E[mypy]: incompatible type
    two.filter(lambda row: row["count"] > 0)  # E[mypy]: "count" is not a valid TypedDict key


def callables() -> None:
    valid: Callable[[Relation[Stronger]], Relation[SkuShape]] = direct
    invalid: Callable[[Relation[WrongSku]], Relation[SkuShape]] = direct  # E[mypy]: incompatible types in assignment
