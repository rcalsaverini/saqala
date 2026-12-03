"""A relation runtime that builds nothing and evaluates nothing.

It exists to observe the use cases: which expressions they delegate, that
nothing executes before materialization, and what they do when a runtime
misreports a schema or returns values that do not belong to it. It is not a
query engine. Queries have no results here except the rows of an unmodified
source or the rows a test supplies.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from saqala import ExecutionError, ScalarKind, ScalarType, Schema
from saqala.application.ports import ObservedField
from saqala.domain.scalars import Operator, cast_result, operator_result, unify


@dataclass(frozen=True)
class FakeRelation:
    columns: tuple[tuple[str, ScalarType], ...]
    rows: tuple[Mapping[str, object], ...] | None = None
    """Known only for a source nobody has transformed."""


@dataclass(frozen=True)
class FakeExpression:
    type: ScalarType


@dataclass
class FakeRuntime:
    """Implements `RelationRuntime` over handles that only remember their types."""

    results: Sequence[Mapping[str, object]] | None = None
    """Rows that every execution returns, whatever the query."""
    misreported: Mapping[str, ScalarType | None] = field(default_factory=dict)
    """Columns that `describe` reports with another type; None is a type outside the vocabulary."""
    delegated: list[str] = field(default_factory=list)
    """The relational operations requested, in order."""
    executions: int = 0

    def from_columns(self, schema: Schema, columns: Mapping[str, Sequence[object]]) -> FakeRelation:
        self.delegated.append("from_columns")
        names = schema.names
        rows = tuple(dict(zip(names, values, strict=True)) for values in zip(*(columns[name] for name in names)))
        return FakeRelation(tuple((f.name, f.type) for f in schema), rows)

    def adopt(self, source: object) -> FakeRelation:
        if not isinstance(source, FakeRelation):
            raise TypeError(f"expected a fake relation, got {type(source).__name__}")
        return source

    def describe(self, relation: FakeRelation) -> list[ObservedField]:
        observed = []
        for name, declared in relation.columns:
            reported = self.misreported.get(name, declared)
            observed.append(ObservedField(name, reported, "blob" if reported is None else str(reported)))
        return observed

    def export(self, relation: FakeRelation) -> FakeRelation:
        return relation

    def column(self, relation: FakeRelation, name: str) -> FakeExpression:
        return FakeExpression(dict(relation.columns)[name])

    def literal(self, value: object, kind: ScalarKind) -> FakeExpression:
        return FakeExpression(ScalarType(kind))

    def apply(self, operator: Operator, *operands: FakeExpression) -> FakeExpression:
        return FakeExpression(operator_result(operator, *(operand.type for operand in operands)))

    def is_null(self, operand: FakeExpression) -> FakeExpression:
        return FakeExpression(ScalarType(ScalarKind.BOOL))

    def coalesce(self, value: FakeExpression, default: FakeExpression) -> FakeExpression:
        kind = unify(value.type, default.type)
        return FakeExpression(ScalarType(kind, value.type.nullable and default.type.nullable))

    def cast(self, operand: FakeExpression, kind: ScalarKind) -> FakeExpression:
        return FakeExpression(cast_result(operand.type, kind))

    def project(self, relation: FakeRelation, columns: Sequence[tuple[str, FakeExpression]]) -> FakeRelation:
        self.delegated.append("project")
        return FakeRelation(tuple((name, expression.type) for name, expression in columns))

    def filter(self, relation: FakeRelation, predicate: FakeExpression) -> FakeRelation:
        self.delegated.append("filter")
        return FakeRelation(relation.columns)

    def rows(self, relation: FakeRelation) -> Sequence[Mapping[str, object]]:
        self.executions += 1
        known = relation.rows if self.results is None else self.results
        if known is None:
            raise ExecutionError("RSC701", "the query could not be executed") from NotImplementedError(
                "the fake runtime does not evaluate queries"
            )
        return [dict(row) for row in known]
