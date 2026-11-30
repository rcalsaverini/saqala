"""Runtime relation over plain Python records, with placeholder static signatures."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from types import SimpleNamespace
from typing import Any, Generic, TypeVar

from .predicates import Predicate
from .schema import Schema, schema_of

S = TypeVar("S")
T = TypeVar("T")
R = TypeVar("R")


class UnknownSchema:
    """Marker for a relation whose schema is not statically known."""


class Relation(Generic[S]):
    def __init__(
        self,
        items: Sequence[Any],
        schema: Schema,
        record: type | None = None,
    ) -> None:
        self._items = list(items)
        self._schema = schema
        self._record = record

    @property
    def schema(self) -> Schema:
        return self._schema

    def select(self, *columns: str) -> Relation[S]:
        unknown = [name for name in columns if name not in self._schema.names]
        if unknown:
            raise KeyError(f"unknown columns: {sorted(unknown)}")
        projected = self._schema.project(columns)
        items = [
            SimpleNamespace(**{name: getattr(item, name) for name in columns})
            for item in self._items
        ]
        return Relation(items, projected)

    def filter(self, predicate: Callable[[Any], bool]) -> Relation[S]:
        kept = [item for item in self._items if predicate(item)]
        return Relation(kept, self._schema, self._record)

    def drop(self, *columns: str) -> Relation[S]:
        return Relation(self._items, self._schema.without(columns))

    def as_type(self, record: type[T]) -> Relation[T]:
        target = schema_of(record)
        if set(target.names) != set(self._schema.names):
            raise ValueError(
                f"field set mismatch: {sorted(self._schema.names)} vs {sorted(target.names)}"
            )
        return Relation(self._items, target, record)

    def to_objects(self) -> list[S]:
        if self._record is None:
            return list(self._items)
        return [self._materialize(item) for item in self._items]

    def _materialize(self, item: Any) -> Any:
        assert self._record is not None
        values = {name: getattr(item, name) for name in self._schema.names}
        return self._record(**values)


def from_objects(items: Sequence[R], *, schema: type[R] | None = None) -> Relation[R]:
    record = schema if schema is not None else type(items[0]) if items else None
    if record is None:
        raise ValueError("cannot infer a schema from an empty sequence without an explicit schema")
    return Relation(items, schema_of(record), record)
