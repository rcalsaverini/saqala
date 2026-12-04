"""Default wiring: the public entry points bound to the Ibis runtime.

This is the only place where the application meets a concrete adapter. Ibis is
imported on first use, so importing saqala (for annotations, for the schema
domain, for the mypy plugin) does not load a query engine.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from typing import Any, overload

from .application.ports import RelationRuntime
from .application.relation import DynamicRow, Relation, adopt, ingest


@cache
def default_runtime() -> RelationRuntime:
    from .adapters.ibis_runtime import IbisRuntime

    return IbisRuntime()


@overload
def from_objects[T](records: Iterable[T]) -> Relation[T]: ...
@overload
def from_objects[T](records: Iterable[object], *, schema: type[T]) -> Relation[T]: ...
def from_objects(records: Iterable[object], *, schema: type | None = None) -> Relation[Any]:
    """Build a relation from in-memory records, validating every value first.

    Without ``schema`` the class of the first record is the schema. An empty
    collection or a collection of dicts carries no schema, so ``schema`` is then
    required (a TypedDict class for dicts).
    """
    return ingest(default_runtime(), records, schema)


@overload
def from_ibis(table: object) -> Relation[DynamicRow]: ...
@overload
def from_ibis[T](table: object, *, schema: type[T], assume_non_null: bool = False) -> Relation[T]: ...
def from_ibis(table: object, *, schema: type | None = None, assume_non_null: bool = False) -> Relation[Any]:
    """Wrap an Ibis table expression. Nothing executes.

    Without ``schema`` the relation takes the schema Ibis reports. With it, the
    table must have exactly the record's fields with compatible types; the
    check uses metadata only.

    Ibis reports most columns as nullable whatever the data holds. With
    ``assume_non_null=True`` such columns are accepted for non-nullable record
    fields, and a null found at materialization raises `ConformanceError`.
    """
    return adopt(default_runtime(), table, schema, assume_non_null=assume_non_null)
