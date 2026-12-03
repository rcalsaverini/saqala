"""The relation runtime implemented by direct delegation to Ibis.

This is the only module that knows Ibis and Arrow. Relation handles are Ibis
table expressions and expression handles are Ibis column expressions, used as
they are. The adapter translates the logical scalar vocabulary to Ibis types
and back, and turns execution failures into `ExecutionError`. It decides
nothing about what an operation means.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import ibis
import ibis.expr.datatypes as dt
import ibis.expr.types as ir
import pyarrow as pa

from ..application.ports import ObservedField
from ..domain.errors import ExecutionError
from ..domain.scalars import Operator, ScalarKind, ScalarType
from ..domain.schema import Schema

_ARROW: dict[ScalarKind, Any] = {
    ScalarKind.BOOL: pa.bool_(),
    ScalarKind.INT64: pa.int64(),
    ScalarKind.FLOAT64: pa.float64(),
    ScalarKind.STRING: pa.string(),
}
_IBIS: dict[ScalarKind, Any] = {
    ScalarKind.BOOL: dt.Boolean,
    ScalarKind.INT64: dt.Int64,
    ScalarKind.FLOAT64: dt.Float64,
    ScalarKind.STRING: dt.String,
}
_OPERATORS: dict[Operator, Callable[..., Any]] = {
    Operator.ADD: lambda a, b: a + b,
    Operator.SUBTRACT: lambda a, b: a - b,
    Operator.MULTIPLY: lambda a, b: a * b,
    Operator.DIVIDE: lambda a, b: a / b,
    Operator.EQUAL: lambda a, b: a == b,
    Operator.NOT_EQUAL: lambda a, b: a != b,
    Operator.LESS: lambda a, b: a < b,
    Operator.LESS_EQUAL: lambda a, b: a <= b,
    Operator.GREATER: lambda a, b: a > b,
    Operator.GREATER_EQUAL: lambda a, b: a >= b,
    Operator.AND: lambda a, b: a & b,
    Operator.OR: lambda a, b: a | b,
    Operator.NEGATE: lambda a: -a,
    Operator.NOT: lambda a: ~a,
}


def _logical(datatype: Any) -> ScalarType | None:
    for kind, expected in _IBIS.items():
        if type(datatype) is expected:
            return ScalarType(kind, bool(datatype.nullable))
    return None


class IbisRuntime:
    """Implements `RelationRuntime`. Stateless: every handle carries its own backend."""

    def from_columns(self, schema: Schema, columns: Mapping[str, Sequence[object]]) -> Any:
        fields = [pa.field(f.name, _ARROW[f.type.kind], nullable=f.type.nullable) for f in schema]
        arrays = [pa.array(columns[f.name], type=_ARROW[f.type.kind]) for f in schema]
        return ibis.memtable(pa.Table.from_arrays(arrays, schema=pa.schema(fields)))

    def adopt(self, source: object) -> Any:
        if not isinstance(source, ir.Table):
            raise TypeError(f"expected an Ibis table expression, got {type(source).__name__}")
        return source

    def describe(self, relation: Any) -> list[ObservedField]:
        return [ObservedField(name, _logical(datatype), str(datatype)) for name, datatype in relation.schema().items()]

    def export(self, relation: Any) -> Any:
        return relation

    def column(self, relation: Any, name: str) -> Any:
        return relation[name]

    def literal(self, value: object, kind: ScalarKind) -> Any:
        # An untyped Ibis literal takes the narrowest type (int8 for 1), which is outside the vocabulary.
        return ibis.literal(value, type=_IBIS[kind]())

    def apply(self, operator: Operator, *operands: Any) -> Any:
        return _OPERATORS[operator](*operands)

    def is_null(self, operand: Any) -> Any:
        return operand.isnull()

    def coalesce(self, value: Any, default: Any) -> Any:
        return value.coalesce(default)

    def cast(self, operand: Any, kind: ScalarKind) -> Any:
        return operand.cast(_IBIS[kind]())

    def project(self, relation: Any, columns: Sequence[tuple[str, Any]]) -> Any:
        return relation.select([expression.name(name) for name, expression in columns])

    def filter(self, relation: Any, predicate: Any) -> Any:
        return relation.filter(predicate)

    def rows(self, relation: Any) -> list[dict[str, Any]]:
        try:
            # Arrow carries every row; `execute()` could be subject to a configured row limit.
            rows: list[dict[str, Any]] = relation.to_pyarrow().to_pylist()
        except Exception as error:
            raise ExecutionError("RSC701", f"the query could not be executed: {error}") from error
        return rows
