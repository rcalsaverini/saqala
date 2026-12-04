"""Typed relational queries over plain Python records, executed by Ibis."""

from typing import TYPE_CHECKING

from .application.expressions import cast, coalesce, is_not_null, is_null, lit, not_
from .application.records import schema_of
from .application.relation import DynamicRow, Relation
from .bootstrap import from_ibis, from_objects
from .domain.errors import (
    ConformanceError,
    ExecutionError,
    ExpressionError,
    RecordError,
    SaqalaError,
    SchemaError,
    UnknownFieldError,
)
from .domain.predicates import And, Contains, Exact, ExactOrdered, Facts, Has, Lacks, Predicate, Proof, Verdict
from .domain.scalars import ScalarKind, ScalarType
from .domain.schema import Field, Schema

if TYPE_CHECKING:
    class _FieldAnnotation[Name, Scalar]:
        """Nominal mypy carrier for a Field term inside Schema."""


__all__ = [
    "And",
    "ConformanceError",
    "Contains",
    "DynamicRow",
    "Exact",
    "ExactOrdered",
    "ExecutionError",
    "ExpressionError",
    "Facts",
    "Field",
    "Has",
    "Lacks",
    "Predicate",
    "Proof",
    "RecordError",
    "Relation",
    "SaqalaError",
    "ScalarKind",
    "ScalarType",
    "Schema",
    "SchemaError",
    "UnknownFieldError",
    "Verdict",
    "cast",
    "coalesce",
    "from_ibis",
    "from_objects",
    "is_not_null",
    "is_null",
    "lit",
    "not_",
    "schema_of",
]
