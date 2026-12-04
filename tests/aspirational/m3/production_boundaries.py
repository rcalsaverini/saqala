"""Static-only. Check this with Saqala's production mypy configuration."""

from typing import Literal, assert_type

from saqala import Field, Has, Lacks, Relation, Schema

type Sku = Field[Literal["sku"], str]
type Amount = Field[Literal["amount"], float]
type Forward = Schema[Sku, Amount]
type Reverse = Schema[Amount, Sku]
type HasSku = Has[Literal["sku"], str]


def order_is_erased(rows: Relation[Reverse]) -> Relation[Forward]:
    assert_type(rows, Relation[Forward])
    return rows


def attribute_callback[S: HasSku](rows: Relation[S]) -> Relation[S]:
    return rows.filter(lambda row: row.sku != "")  # [attr-defined]


def raw_witness_leaks(row: Lacks[Literal["tax"]]) -> None:
    reveal_type(row["tax"])  # Never in native TypedDict indexing.
