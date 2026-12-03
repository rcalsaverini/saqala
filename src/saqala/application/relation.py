"""Typed relations: the use cases behind the public fluent interface.

`Relation[T]` is a lazy, immutable query whose rows have the shape of `T`. `T`
is a record type (dataclass, NamedTuple, TypedDict) or a structural contract
(TypedDict, Protocol), so a type checker follows field access and projections
natively.

Every operation asks the typing domain what the result is, has the runtime
build one expression, and checks that the runtime agrees. Nothing executes
until `to_objects`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any, Generic, TypeVar, cast

from ..domain.errors import ConformanceError, ExpressionError, RecordError, SchemaError
from ..domain.predicates import Predicate
from ..domain.scalars import ScalarKind, conform
from ..domain.schema import Field, Schema
from .expressions import Expr, Row, as_expr, cast_to, evaluate
from .ports import RelationHandle, RelationRuntime
from .records import RecordShape, shape_of

T_co = TypeVar("T_co", covariant=True)

type DynamicRow = dict[str, Any]
"""Row type of a relation whose schema is known only when the query is built."""

type Column[T] = Callable[[T], object]
"""A computed column: a function from the row to a scalar expression."""


class Relation(Generic[T_co]):
    """A lazy, immutable relational query with a known ordered schema."""

    __slots__ = ("_handle", "_record", "_runtime", "_schema")

    def __init__(
        self, runtime: RelationRuntime, handle: RelationHandle, schema: Schema, record: RecordShape | None = None
    ) -> None:
        if not len(schema):
            raise SchemaError("RSC101", "a relation needs at least one field")
        observed = runtime.describe(handle)
        actual = [(column.name, column.type.kind if column.type else None) for column in observed]
        if actual != [(field.name, field.type.kind) for field in schema]:
            described = ", ".join(f"{column.name}: {column.native}" for column in observed)
            raise ConformanceError("RSC601", f"the runtime produced [{described}] where saqala inferred {schema}")
        if record is not None and record.schema != schema:
            raise RecordError("RSC501", f"{record.name} {record.schema} does not describe {schema}")
        self._runtime = runtime
        self._handle = handle
        self._schema = schema
        self._record = record

    @property
    def schema(self) -> Schema:
        return self._schema

    @property
    def record_type(self) -> type | None:
        """The record class rows materialize into; None means plain dicts."""
        return None if self._record is None else self._record.type

    def __repr__(self) -> str:
        name = "DynamicRow" if self._record is None else self._record.name
        return f"Relation[{name}]{self._schema}"

    def _row(self) -> Row:
        return Row(self._runtime, self._handle, self._schema, self._record)

    def _columns(self, row: Row, computed: Mapping[str, Column[Any]]) -> dict[str, Expr]:
        return {name: as_expr(evaluate(column, row), row, f"column {name!r}") for name, column in computed.items()}

    def _derive(self, schema: Schema, outputs: Mapping[str, Expr], record: RecordShape | None = None) -> Relation[Any]:
        """One delegated projection producing exactly the fields of ``schema``."""
        if not len(schema):
            raise SchemaError("RSC101", "a relation needs at least one field")
        handle = self._runtime.project(self._handle, [(name, outputs[name].handle) for name in schema.names])
        return Relation(self._runtime, handle, schema, record)

    def filter(self, predicate: Callable[[T_co], bool]) -> Relation[T_co]:
        """Keep the rows where the predicate is true. A null predicate drops the row."""
        row = self._row()
        condition = as_expr(evaluate(predicate, row), row, "filter predicate")
        if condition.type.kind is not ScalarKind.BOOL:
            raise ExpressionError("RSC301", f"filter predicate must be Boolean, got {condition.type}")
        handle = self._runtime.filter(self._handle, condition.handle)
        return Relation(self._runtime, handle, self._schema, self._record)

    def project[R](self, projection: Callable[[T_co], R]) -> Relation[R]:
        """Build one record per row: `project(lambda p: Total(id=p.id, total=p.amount * 1.15))`.

        The record constructor is the output schema, so a type checker verifies
        names and types and infers `Relation[Total]`. A dataclass or NamedTuple
        result is associated with its class and checked against its declared
        field types. A TypedDict constructor returns a plain dict, so the schema
        is then the one derived from the expressions.
        """
        row = self._row()
        result = evaluate(projection, row)
        if isinstance(result, Mapping):
            outputs = {name: as_expr(value, row, f"field {name!r}") for name, value in result.items()}
            schema = Schema(tuple(Field(name, expr.type) for name, expr in outputs.items()))
            return self._derive(schema, outputs)
        if isinstance(result, Expr):
            raise RecordError("RSC501", "a projection must build a record; for single columns use select('name')")
        target = shape_of(type(result))
        outputs = {}
        for field in target.schema:
            expr = as_expr(getattr(result, field.name), row, f"field {field.name!r}")
            field.accept(expr.type)
            outputs[field.name] = cast_to(expr, field.type.kind)
        return self._derive(target.schema, outputs, target)

    def select(self, *names: str, **computed: Column[T_co]) -> Relation[DynamicRow]:
        """Keep the named columns, then append computed ones: `select("id", gross=lambda p: ...)`."""
        row = self._row()
        outputs = self._columns(row, computed)
        kept = self._schema.project(names)
        schema = Schema(kept.fields + tuple(Field(name, expr.type) for name, expr in outputs.items()))
        return self._derive(schema, {name: row[name] for name in kept.names} | outputs)

    def add_columns(self, **computed: Column[T_co]) -> Relation[DynamicRow]:
        """Append computed columns. Every name must be new."""
        row = self._row()
        outputs = self._columns(row, computed)
        schema = self._schema.add([Field(name, expr.type) for name, expr in outputs.items()])
        return self._derive(schema, {name: row[name] for name in self._schema.names} | outputs)

    def replace_columns(self, **computed: Column[T_co]) -> Relation[DynamicRow]:
        """Recompute existing columns in place. Every name must exist; types may change."""
        row = self._row()
        outputs = self._columns(row, computed)
        schema = self._schema.replace([Field(name, expr.type) for name, expr in outputs.items()])
        return self._derive(schema, {name: row[name] for name in self._schema.names} | outputs)

    def drop(self, *names: str) -> Relation[DynamicRow]:
        """Remove columns. Every name must exist."""
        row = self._row()
        schema = self._schema.drop(names)
        return self._derive(schema, {name: row[name] for name in schema.names})

    def rename(self, mapping: Mapping[str, str]) -> Relation[DynamicRow]:
        """Rename columns (old name to new name), all at once."""
        row = self._row()
        schema = self._schema.rename(mapping)
        return self._derive(schema, {new: row[old] for old, new in zip(self._schema.names, schema.names)})

    def as_type[R](self, record: type[R]) -> Relation[R]:
        """Associate the relation with a record type whose fields match exactly.

        Checked when the query is built: same field names, each type usable for
        the record field. Columns are reordered to the record's field order.
        Nothing executes.
        """
        target = shape_of(record)
        self._schema.associate(target.schema, target.name)
        if self._schema == target.schema:
            return Relation(self._runtime, self._handle, self._schema, target)
        row = self._row()
        outputs = {field.name: cast_to(row[field.name], field.type.kind) for field in target.schema}
        return self._derive(target.schema, outputs, target)

    def require(self, predicate: Predicate) -> Relation[T_co]:
        """Assert a schema predicate when the query is built; returns the same relation."""
        proof = predicate.prove(self._schema)
        if not proof.proven:
            raise SchemaError(proof.code, f"{self._schema} does not satisfy {predicate!r}: {proof.reason}")
        return self

    def to_ibis(self) -> Any:
        """The underlying expression of the runtime (an Ibis table). Leaves the typed API."""
        return self._runtime.export(self._handle)

    def to_objects[R](self: Relation[R]) -> list[R]:
        """Execute the query and build one object per row.

        Rows become instances of the associated record type through its ordinary
        constructor, or plain dicts when there is no association. Every value is
        checked against the schema first.
        """
        objects: list[Any] = []
        for index, row in enumerate(self._runtime.rows(self._handle)):
            if row.keys() != set(self._schema.names):
                raise ConformanceError("RSC601", f"row {index} has fields {sorted(row)}, expected {self._schema}")
            values: dict[str, object] = {}
            for field in self._schema:
                try:
                    values[field.name] = conform(row[field.name], field.type)
                except ValueError as error:
                    raise ConformanceError("RSC601", f"row {index}, field {field.name!r}: {error}") from error
            objects.append(values if self._record is None else self._record.build(values))
        return cast("list[R]", objects)


def ingest(runtime: RelationRuntime, records: Iterable[object], record: type | None = None) -> Relation[Any]:
    """Establish a relation over in-memory records, validating every value first.

    Without ``record`` the class of the first record is the schema; an empty
    collection or a collection of dicts carries no schema and needs the witness.
    """
    rows = list(records)
    if record is None:
        if not rows:
            raise RecordError("RSC502", "cannot infer a schema from an empty collection; pass schema=")
        if isinstance(rows[0], Mapping):
            raise RecordError("RSC502", "dict records carry no schema; pass schema=<TypedDict class>")
        record = type(rows[0])
    shape = shape_of(record)
    handle = runtime.from_columns(shape.schema, shape.columns(rows))
    return Relation(runtime, handle, shape.schema, shape)


def adopt(
    runtime: RelationRuntime, source: object, record: type | None = None, *, assume_non_null: bool = False
) -> Relation[Any]:
    """Establish a relation over an expression that already exists in the runtime.

    Without ``record`` the relation takes the schema the runtime reports. With
    it, the source must have exactly the record's fields with compatible types.
    ``assume_non_null`` accepts columns the runtime reports as nullable for
    non-nullable fields; a null found at materialization is then an error.
    """
    handle = runtime.adopt(source)
    fields = []
    for column in runtime.describe(handle):
        if column.type is None:
            raise SchemaError("RSC101", f"column {column.name!r} has unsupported type {column.native}")
        fields.append(Field(column.name, column.type))
    relation: Relation[Any] = Relation(runtime, handle, Schema(tuple(fields)))
    if record is None:
        return relation
    if assume_non_null:
        declared = shape_of(record).schema
        trusted = [field.name for field in declared if not field.type.nullable and field.name in relation.schema]
        relation = Relation(runtime, handle, relation.schema.assume_non_null(trusted))
    return relation.as_type(record)
