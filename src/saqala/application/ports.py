"""The port through which relation use cases delegate to a query runtime.

The application decides what every operation means: result schema, expression
types, what is rejected. The runtime only builds and runs the expressions it is
told to build. Relations and expressions are opaque handles owned by the
runtime; the application never inspects them, and there is no query
representation on this side of the port.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ..domain.scalars import Operator, ScalarKind, ScalarType
from ..domain.schema import Schema

type RelationHandle = Any
"""A relational expression of the runtime. Opaque to the application."""

type ExpressionHandle = Any
"""A scalar expression of the runtime, bound to the relation it was built from."""


@dataclass(frozen=True, slots=True)
class ObservedField:
    """One column as the runtime reports it, mapped to the logical vocabulary."""

    name: str
    type: ScalarType | None
    """None when the runtime's type has no logical counterpart."""
    native: str
    """The runtime's own name for the type, for messages."""


class RelationRuntime(Protocol):
    """Builds relational expressions lazily and executes them on request.

    Only `rows` may execute a query or read data. Every other method builds
    an expression or reads metadata. Scalar semantics are those of SQL: a null
    operand makes an operator null, and a filter keeps a row only when its
    predicate is true. Failures while executing are raised as `ExecutionError`
    with the original exception as its cause.
    """

    def from_columns(self, schema: Schema, columns: Mapping[str, Sequence[object]]) -> RelationHandle:
        """An in-memory relation with exactly the fields of ``schema``; valid for zero rows."""
        ...

    def adopt(self, source: object) -> RelationHandle:
        """Accept an expression that already exists in the runtime, or raise ``TypeError``."""
        ...

    def describe(self, relation: RelationHandle) -> Sequence[ObservedField]:
        """The ordered columns of a relation, from metadata only."""
        ...

    def export(self, relation: RelationHandle) -> object:
        """The relation in the runtime's own representation, for callers leaving the typed API."""
        ...

    def column(self, relation: RelationHandle, name: str) -> ExpressionHandle: ...

    def literal(self, value: object, kind: ScalarKind) -> ExpressionHandle: ...

    def apply(self, operator: Operator, *operands: ExpressionHandle) -> ExpressionHandle: ...

    def is_null(self, operand: ExpressionHandle) -> ExpressionHandle: ...

    def coalesce(self, value: ExpressionHandle, default: ExpressionHandle) -> ExpressionHandle: ...

    def cast(self, operand: ExpressionHandle, kind: ScalarKind) -> ExpressionHandle: ...

    def project(self, relation: RelationHandle, columns: Sequence[tuple[str, ExpressionHandle]]) -> RelationHandle:
        """A relation with exactly the named expressions as its columns, in order."""
        ...

    def filter(self, relation: RelationHandle, predicate: ExpressionHandle) -> RelationHandle:
        """The rows for which the Boolean predicate is true."""
        ...

    def rows(self, relation: RelationHandle) -> Sequence[Mapping[str, object]]:
        """Execute the query and return every row, with nulls as ``None``."""
        ...
