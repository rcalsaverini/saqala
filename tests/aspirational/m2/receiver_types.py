"""Static-only probe. Run explicitly with the tracing plugin."""

from typing import TypeVar

from typing_extensions import TypedDict

from saqala import Relation


class HasSku(TypedDict):
    sku: str


class Wider(HasSku):
    valor: float


type Bound = HasSku
type Rows[T] = Relation[T]

S = TypeVar("S", bound=HasSku)


def concrete(rows: Relation[HasSku]) -> None:
    projected = rows.select("sku")
    reveal_type(projected)


def generic[T: HasSku](rows: Relation[T]) -> None:
    projected = rows.select("sku")
    reveal_type(projected)
    rows.select("valor")


def aliased[T: Bound](rows: Rows[T]) -> None:
    projected = rows.select("sku")
    reveal_type(projected)


def legacy(rows: Relation[S]) -> None:
    projected = rows.select("sku")
    reveal_type(projected)


def nested[T: Wider](rows: Relation[T]) -> None:
    def wrapper[U: Bound](inner: Rows[U]) -> None:
        projected = inner.select("sku")
        reveal_type(projected)

    wrapper(rows)
