"""Copy alongside the production schema_aliases.py for the cache experiment."""

from typing_extensions import TypedDict

from saqala import Relation
from schema_aliases import HasSku, SkuShape


class Stock(TypedDict):
    sku: str
    amount: float


def project[S: HasSku](rows: Relation[S]) -> Relation[SkuShape]:
    return rows.select("sku")


def caller(rows: Relation[Stock]) -> Relation[SkuShape]:
    return project(rows)
