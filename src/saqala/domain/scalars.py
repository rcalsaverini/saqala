"""Logical scalar types and the typing rules of scalar operators.

The vocabulary is deliberately closed: Boolean, signed 64-bit integer, 64-bit
float and string, each optionally nullable. The operator rules are a small
specification of the supported expression language; they do not evaluate
anything and do not consult Python's own numeric tower.
"""

from __future__ import annotations

import types
from dataclasses import dataclass
from enum import Enum
from typing import Annotated, ReadOnly, Required, Union, get_args, get_origin

from .errors import ExpressionError, SchemaError

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1


class ScalarKind(Enum):
    BOOL = "bool"
    INT64 = "int64"
    FLOAT64 = "float64"
    STRING = "string"


@dataclass(frozen=True, slots=True)
class ScalarType:
    """A logical value domain. Nullability is a flag, never a union of types."""

    kind: ScalarKind
    nullable: bool = False

    def with_nullable(self, nullable: bool) -> ScalarType:
        return self if nullable == self.nullable else ScalarType(self.kind, nullable)

    def __str__(self) -> str:
        return f"{self.kind.value}?" if self.nullable else self.kind.value


_PYTHON_KINDS: dict[object, ScalarKind] = {
    bool: ScalarKind.BOOL,
    int: ScalarKind.INT64,
    float: ScalarKind.FLOAT64,
    str: ScalarKind.STRING,
}
_NUMERIC = frozenset({ScalarKind.INT64, ScalarKind.FLOAT64})
_WRAPPERS = (Annotated, ReadOnly, Required)


def scalar_of(annotation: object) -> ScalarType:
    """Map a Python annotation (``float``, ``str | None``) to a logical scalar type."""
    if isinstance(annotation, ScalarType):
        return annotation
    while get_origin(annotation) in _WRAPPERS:
        annotation = get_args(annotation)[0]
    nullable = False
    if get_origin(annotation) in (Union, types.UnionType):
        members = [member for member in get_args(annotation) if member is not type(None)]
        nullable = len(members) < len(get_args(annotation))
        if len(members) == 1:
            annotation = members[0]
    kind = _PYTHON_KINDS.get(annotation)
    if kind is None:
        raise SchemaError("RSC101", f"unsupported scalar type {annotation!r}; expected bool, int, float or str")
    return ScalarType(kind, nullable)


def scalar_of_value(value: object) -> ScalarType:
    """Logical type of a Python literal used inside an expression."""
    if isinstance(value, bool):
        return ScalarType(ScalarKind.BOOL)
    if isinstance(value, int):
        if not INT64_MIN <= value <= INT64_MAX:
            raise ExpressionError("RSC301", f"integer literal {value} does not fit in int64")
        return ScalarType(ScalarKind.INT64)
    if isinstance(value, float):
        return ScalarType(ScalarKind.FLOAT64)
    if isinstance(value, str):
        return ScalarType(ScalarKind.STRING)
    if value is None:
        raise ExpressionError("RSC301", "None is not a scalar value; use is_null() or coalesce()")
    raise ExpressionError("RSC301", f"unsupported value in expression: {value!r}")


def arithmetic(symbol: str, left: ScalarType, right: ScalarType) -> ScalarType:
    """Result type of ``+``, ``-``, ``*`` and ``/``."""
    nullable = left.nullable or right.nullable
    if left.kind in _NUMERIC and right.kind in _NUMERIC:
        integral = left.kind is right.kind is ScalarKind.INT64 and symbol != "/"
        return ScalarType(ScalarKind.INT64 if integral else ScalarKind.FLOAT64, nullable)
    if symbol == "+" and left.kind is right.kind is ScalarKind.STRING:
        return ScalarType(ScalarKind.STRING, nullable)
    raise ExpressionError("RSC301", f"operator {symbol} is not defined for {left} and {right}")


def comparison(symbol: str, left: ScalarType, right: ScalarType) -> ScalarType:
    """Result type of ``==``, ``!=``, ``<``, ``<=``, ``>`` and ``>=``."""
    numeric = left.kind in _NUMERIC and right.kind in _NUMERIC
    ordered = left.kind is not ScalarKind.BOOL or symbol in ("==", "!=")
    if (numeric or left.kind is right.kind) and ordered:
        return ScalarType(ScalarKind.BOOL, left.nullable or right.nullable)
    raise ExpressionError("RSC301", f"operator {symbol} is not defined for {left} and {right}")


def logical(symbol: str, *operands: ScalarType) -> ScalarType:
    """Result type of ``&``, ``|`` and logical negation."""
    if all(operand.kind is ScalarKind.BOOL for operand in operands):
        return ScalarType(ScalarKind.BOOL, any(operand.nullable for operand in operands))
    described = " and ".join(str(operand) for operand in operands)
    raise ExpressionError("RSC301", f"operator {symbol} needs Boolean operands, got {described}")


class Operator(Enum):
    """The certified scalar operators. Anything else is not part of the language."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"
    EQUAL = "=="
    NOT_EQUAL = "!="
    LESS = "<"
    LESS_EQUAL = "<="
    GREATER = ">"
    GREATER_EQUAL = ">="
    AND = "&"
    OR = "|"
    NEGATE = "unary -"
    NOT = "~"


_UNARY = frozenset({Operator.NEGATE, Operator.NOT})
_ARITHMETIC = frozenset({Operator.ADD, Operator.SUBTRACT, Operator.MULTIPLY, Operator.DIVIDE})
_LOGICAL = frozenset({Operator.AND, Operator.OR, Operator.NOT})


def operator_result(operator: Operator, *operands: ScalarType) -> ScalarType:
    """Result type of one certified operator applied to operands of the given types."""
    if len(operands) != (1 if operator in _UNARY else 2):
        raise ExpressionError("RSC301", f"operator {operator.value} got {len(operands)} operands")
    if operator is Operator.NEGATE:
        return arithmetic("-", operands[0], operands[0])
    if operator in _LOGICAL:
        return logical(operator.value, *operands)
    if operator in _ARITHMETIC:
        return arithmetic(operator.value, *operands)
    return comparison(operator.value, *operands)


def unify(left: ScalarType, right: ScalarType) -> ScalarKind:
    """Common kind of two alternatives (``coalesce``): equal kinds, or int with float."""
    if left.kind is right.kind:
        return left.kind
    if left.kind in _NUMERIC and right.kind in _NUMERIC:
        return ScalarKind.FLOAT64
    raise ExpressionError("RSC301", f"no common type for {left} and {right}")


_CASTS = frozenset(
    {
        (ScalarKind.INT64, ScalarKind.FLOAT64),
        (ScalarKind.BOOL, ScalarKind.INT64),
        (ScalarKind.INT64, ScalarKind.STRING),
    }
)


def cast_result(source: ScalarType, target: ScalarKind) -> ScalarType:
    """Result type of an explicit cast; only lossless, backend-stable casts are certified."""
    if source.kind is target or (source.kind, target) in _CASTS:
        return ScalarType(target, source.nullable)
    raise ExpressionError("RSC301", f"cast from {source} to {target.value} is not certified")


def fits(source: ScalarType, target: ScalarType) -> bool:
    """Whether a value of ``source`` may populate a record field of ``target``.

    Mirrors what Python typing accepts for the record constructor: the same
    kind, or an integer where a float is declared. A nullable source never
    fits a non-nullable target.
    """
    widening = source.kind is ScalarKind.INT64 and target.kind is ScalarKind.FLOAT64
    return (source.kind is target.kind or widening) and (target.nullable or not source.nullable)


def conform(value: object, expected: ScalarType) -> object:
    """The Python value as a member of a logical type, or ``ValueError`` saying why it is not one.

    `bool` is not an integer, integers must fit in 64 bits, and an integer is
    accepted where a float is declared (as Python typing accepts it) and
    returned as a float. ``None`` belongs only to nullable types.
    """
    kind = expected.kind
    if value is None:
        if expected.nullable:
            return None
        raise ValueError("None in a non-nullable field")
    if isinstance(value, bool):
        if kind is ScalarKind.BOOL:
            return value
    elif isinstance(value, int):
        if kind is ScalarKind.INT64 and INT64_MIN <= value <= INT64_MAX:
            return value
        if kind is ScalarKind.INT64:
            raise ValueError(f"{value} does not fit in int64")
        if kind is ScalarKind.FLOAT64:
            return float(value)
    elif isinstance(value, float):
        if kind is ScalarKind.FLOAT64:
            return value
    elif isinstance(value, str) and kind is ScalarKind.STRING:
        return value
    raise ValueError(f"expected {expected}, got {type(value).__name__} {value!r}")
