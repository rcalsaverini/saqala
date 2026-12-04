"""M1's absence witnesses must stay out of callback indexing."""

from dataclasses import dataclass
from typing import Literal, Never, NotRequired, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import Relation


class Counted(TypedDict):
    valor: float
    count: int


class RenameInput(Counted):
    total: NotRequired[ReadOnly[Never]]


class Removed(TypedDict):
    count: int
    valor: NotRequired[ReadOnly[Never]]


@dataclass(frozen=True)
class Count:
    count: int


def forbidden_read(rows: Relation[Counted], key: Literal["valor"]) -> None:
    removed = rows.drop("valor")
    removed.filter(lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key
    removed.select(bad=lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key
    removed.project(lambda r: Count(r[key]))  # E[mypy]: "valor" is not a valid TypedDict key
    removed.add_columns(valor=lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key
    removed.replace_columns(count=lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key


def renamed_read(rows: Relation[RenameInput]) -> None:
    renamed = rows.rename({"valor": "total"})
    renamed.filter(lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key
    renamed.select(bad=lambda r: r["valor"])  # E[mypy]: "valor" is not a valid TypedDict key


def abort() -> Never:
    raise RuntimeError


def computed_never(rows: Relation[Counted]) -> None:
    rows.select(bad=lambda _: abort())  # E[mypy]: RSC301: computed column 'bad' has no value (Never)
    rows.drop("valor").add_columns(valor=lambda _: abort())  # E[mypy]: RSC301: computed column 'valor'
    rows.replace_columns(count=lambda _: abort())  # E[mypy]: RSC301: computed column 'count'


class ReadableCount(TypedDict):
    count: int


def is_positive(row: ReadableCount) -> bool:
    return row["count"] > 0


def valid_callbacks(rows: Relation[Counted]) -> None:
    removed = rows.drop("valor")
    filtered = removed.filter(is_positive).filter(lambda r: r["count"] > 0)  # E[pyright,ty]
    assert_type(filtered, Relation[Removed])  # E[pyright,ty]
    projected = filtered.project(lambda r: Count(r["count"]))
    assert_type(projected.to_objects(), list[Count])
    restored = filtered.add_columns(valor=lambda r: r["count"] * 0.15)
    assert_type(restored, Relation[Counted])  # E[pyright,ty]
