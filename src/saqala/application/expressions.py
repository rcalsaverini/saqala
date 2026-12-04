"""Symbolic rows and scalar expressions: the part of the DSL a lambda touches.

A type checker sees the row lambda receive an ordinary record, so `p.amount * 1.1`
is checked as `float * float`. When the query is built the lambda receives a
`Row` instead, and the same Python code builds an `Expr`: a runtime expression
handle paired with the logical type the typing rules derive for it.

Record-typed rows let a checker accept Python that has no symbolic meaning
(`if`, `and`, `is None`, `str.upper`). Everything of that kind is rejected here
when the query is built, before anything executes.
"""

from __future__ import annotations

import dis
import inspect
import types
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from typing import Any, cast as _cast

from ..domain.errors import ExpressionError, UnknownFieldError
from ..domain.scalars import Operator, ScalarKind, ScalarType, cast_result, operator_result, scalar_of, scalar_of_value, unify
from ..domain.schema import Schema
from .ports import ExpressionHandle, RelationHandle, RelationRuntime
from .records import RecordFamily, RecordShape

_IDENTITY_TESTS = frozenset({"IS_OP", "POP_JUMP_IF_NONE", "POP_JUMP_IF_NOT_NONE"})
_PATTERN_TESTS = frozenset({"MATCH_CLASS", "MATCH_MAPPING", "MATCH_SEQUENCE", "MATCH_KEYS"})
_TYPE_TESTS = frozenset({"isinstance", "issubclass"})
_BOOL = ScalarType(ScalarKind.BOOL)


class _NoSuchOperation(ExpressionError, AttributeError):
    """An attribute of the Python value type that has no symbolic counterpart."""


class Expr:
    """A typed scalar expression over one row. Immutable."""

    __slots__ = ("handle", "row", "type")
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, handle: ExpressionHandle, type: ScalarType, row: Row) -> None:
        self.handle = handle
        self.type = type
        self.row = row

    def __repr__(self) -> str:
        return f"Expr[{self.type}]"

    def _apply(self, operator: Operator, *others: object, reflected: bool = False) -> Expr:
        """Type one operator with the domain rule, then have the runtime build it."""
        operands = [self, *(self.row.lift(other) for other in others)]
        if reflected:
            operands.reverse()
        result = operator_result(operator, *(operand.type for operand in operands))
        handle = self.row.runtime.apply(operator, *(operand.handle for operand in operands))
        return Expr(handle, result, self.row)

    def __add__(self, other: object) -> Expr:
        return self._apply(Operator.ADD, other)

    def __radd__(self, other: object) -> Expr:
        return self._apply(Operator.ADD, other, reflected=True)

    def __sub__(self, other: object) -> Expr:
        return self._apply(Operator.SUBTRACT, other)

    def __rsub__(self, other: object) -> Expr:
        return self._apply(Operator.SUBTRACT, other, reflected=True)

    def __mul__(self, other: object) -> Expr:
        return self._apply(Operator.MULTIPLY, other)

    def __rmul__(self, other: object) -> Expr:
        return self._apply(Operator.MULTIPLY, other, reflected=True)

    def __truediv__(self, other: object) -> Expr:
        return self._apply(Operator.DIVIDE, other)

    def __rtruediv__(self, other: object) -> Expr:
        return self._apply(Operator.DIVIDE, other, reflected=True)

    def __neg__(self) -> Expr:
        return self._apply(Operator.NEGATE)

    def __eq__(self, other: object) -> Expr:  # type: ignore[override]  # ty: ignore[incompatible-method-override]
        return self._apply(Operator.EQUAL, other)

    def __ne__(self, other: object) -> Expr:  # type: ignore[override]  # ty: ignore[incompatible-method-override]
        return self._apply(Operator.NOT_EQUAL, other)

    def __lt__(self, other: object) -> Expr:
        return self._apply(Operator.LESS, other)

    def __le__(self, other: object) -> Expr:
        return self._apply(Operator.LESS_EQUAL, other)

    def __gt__(self, other: object) -> Expr:
        return self._apply(Operator.GREATER, other)

    def __ge__(self, other: object) -> Expr:
        return self._apply(Operator.GREATER_EQUAL, other)

    def __and__(self, other: object) -> Expr:
        return self._apply(Operator.AND, other)

    def __rand__(self, other: object) -> Expr:
        return self._apply(Operator.AND, other, reflected=True)

    def __or__(self, other: object) -> Expr:
        return self._apply(Operator.OR, other)

    def __ror__(self, other: object) -> Expr:
        return self._apply(Operator.OR, other, reflected=True)

    def __invert__(self) -> Expr:
        return self._apply(Operator.NOT)

    def __bool__(self) -> bool:
        raise ExpressionError(
            "RSC302",
            "a symbolic expression has no truth value; use &, | and not_() instead of and, or, not, "
            "and do not use if, chained comparisons or `in`",
        )

    def __str__(self) -> str:
        raise ExpressionError("RSC301", "a symbolic expression cannot be turned into a Python string")

    def __format__(self, spec: str) -> str:
        raise ExpressionError("RSC301", "a symbolic expression cannot be formatted into a Python string")

    def __getattr__(self, name: str) -> Any:
        raise _NoSuchOperation("RSC301", f"{name!r} is not a supported operation on a {self.type} expression")


def _uncertified(symbol: str) -> Callable[[Expr, object], Expr]:
    def operator(self: Expr, other: object) -> Expr:
        raise ExpressionError("RSC301", f"operator {symbol} is not certified in this version")

    return operator


for _symbol, _names in {"//": ("floordiv", "rfloordiv"), "%": ("mod", "rmod"), "**": ("pow", "rpow")}.items():
    for _name in _names:
        setattr(Expr, f"__{_name}__", _uncertified(_symbol))


class Row:
    """The symbolic row handed to a lambda: field access yields expressions.

    It behaves like the record it stands for: attribute access for dataclasses
    and NamedTuples, item access and `**row` for TypedDicts, positional access
    and unpacking for NamedTuples, and the record's own properties and methods.

    A row is also the scope of the expressions built from it. An expression
    belongs to exactly one row and cannot be combined with, or returned for,
    another.
    """

    __slots__ = ("_fields", "_record", "runtime")

    def __init__(
        self, runtime: RelationRuntime, relation: RelationHandle, schema: Schema, record: RecordShape | None = None
    ) -> None:
        self.runtime = runtime
        self._fields = {field.name: Expr(runtime.column(relation, field.name), field.type, self) for field in schema}
        self._record = record

    def __repr__(self) -> str:
        return f"Row[{', '.join(self._fields)}]"

    def lift(self, value: object) -> Expr:
        """An expression of this row as it is, or a Python scalar as a typed literal."""
        if isinstance(value, Expr):
            if value.row is not self:
                raise ExpressionError("RSC302", "expression combines rows of different relations")
            return value
        kind = scalar_of_value(value).kind
        return Expr(self.runtime.literal(value, kind), ScalarType(kind), self)

    def _missing(self, name: object) -> UnknownFieldError:
        return UnknownFieldError("RSC201", f"no field {name!r}; available fields: {', '.join(self._fields)}")

    def _positional(self) -> bool:
        return self._record is not None and self._record.family is RecordFamily.NAMEDTUPLE

    def __getattr__(self, name: str) -> Any:
        if name in Row.__slots__:  # not initialized yet: never recurse through this method
            raise AttributeError(name)
        if name in self._fields:
            return self._fields[name]
        member = None if self._record is None or name.startswith("_") else _member(self._record.type, name)
        if isinstance(member, property) and member.fget is not None:
            _reject_constant_tests(member.fget)
            return member.fget(self)
        if isinstance(member, types.FunctionType):
            _reject_constant_tests(member)
            return types.MethodType(member, self)
        raise self._missing(name)

    def __getitem__(self, key: str | int) -> Expr:
        if isinstance(key, int) and not isinstance(key, bool) and self._positional():
            return list(self._fields.values())[key]
        if key in self._fields:
            return self._fields[key]
        raise self._missing(key)

    def keys(self) -> list[str]:
        return list(self._fields)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._fields.values() if self._positional() else self._fields)

    def __len__(self) -> int:
        return len(self._fields)

    def __bool__(self) -> bool:
        raise ExpressionError("RSC302", "a symbolic row has no truth value")


def _member(record: type, name: str) -> object:
    try:
        return inspect.getattr_static(record, name)
    except AttributeError:
        return None


_ACTIVE: ContextVar[Row | None] = ContextVar("saqala_active_row", default=None)
"""The row of the lambda being evaluated, so `lit(1)` knows which query it belongs to."""


def evaluate(function: Callable[[Any], object], row: Row) -> object:
    """Call a row lambda on a symbolic row, refusing code that cannot be symbolic."""
    _reject_constant_tests(function)
    token = _ACTIVE.set(row)
    try:
        return function(row)
    finally:
        _ACTIVE.reset(token)


def _reject_constant_tests(function: object) -> None:
    """Refuse code whose tests would be constants on a symbolic value.

    `x is None`, `isinstance(x, str)` and `match` patterns never raise on an
    expression: they are simply false, and the query would silently take the
    other branch. They cannot be intercepted, so the code of the lambda (and of
    any function defined inside it) is inspected instead. Functions it merely
    calls are not.
    """
    pending = [code for code in [getattr(function, "__code__", None)] if isinstance(code, types.CodeType)]
    while pending:
        code = pending.pop()
        instructions = {instruction.opname for instruction in dis.get_instructions(code)}
        if instructions & _IDENTITY_TESTS:
            raise ExpressionError(
                "RSC302", "`is` and `is not` cannot test a symbolic value; use is_null(), is_not_null() or coalesce()"
            )
        if instructions & _PATTERN_TESTS:
            raise ExpressionError("RSC302", "`match` cannot test a symbolic value")
        if not _TYPE_TESTS.isdisjoint(code.co_names):
            raise ExpressionError(
                "RSC302", "isinstance() cannot test a symbolic value; use is_null(), is_not_null() or coalesce()"
            )
        pending.extend(constant for constant in code.co_consts if isinstance(constant, types.CodeType))


def as_expr(value: object, row: Row, role: str) -> Expr:
    """Require the result of a row lambda to be an expression over that row."""
    if not isinstance(value, Expr):
        raise ExpressionError(
            "RSC301",
            f"{role} must be an expression over the row, got {type(value).__name__} {value!r}; "
            "wrap constants in lit()",
        )
    if value.row is not row:
        raise ExpressionError("RSC302", f"{role} uses a row of another relation")
    return value


def cast_to(expr: Expr, kind: ScalarKind) -> Expr:
    """Certified cast to another kind; the identity cast returns the expression."""
    result = cast_result(expr.type, kind)
    return expr if kind is expr.type.kind else Expr(expr.row.runtime.cast(expr.handle, kind), result, expr.row)


def _scope(*values: object) -> Row:
    """The row the operands belong to, or the row of the lambda being evaluated."""
    row = next((value.row for value in values if isinstance(value, Expr)), _ACTIVE.get())
    if row is None:
        raise ExpressionError("RSC302", "expression helpers can only be used inside a row lambda")
    return row


def lit[T: (bool, int, float, str)](value: T) -> T:
    """A constant column value. Row lambdas must return expressions, never bare constants."""
    return _cast("T", _scope(value).lift(value))


def is_null(value: object) -> bool:
    """SQL `IS NULL`. Never null itself."""
    operand = _scope(value).lift(value)
    return _cast(bool, Expr(operand.row.runtime.is_null(operand.handle), _BOOL, operand.row))


def is_not_null(value: object) -> bool:
    """SQL `IS NOT NULL`. Never null itself."""
    return not_(is_null(value))


def coalesce[T](value: T | None, default: T) -> T:
    """The value, or the default where the value is null. Null only if both are."""
    row = _scope(value, default)
    first, second = row.lift(value), row.lift(default)
    kind = unify(first.type, second.type)
    handle = row.runtime.coalesce(cast_to(first, kind).handle, cast_to(second, kind).handle)
    return _cast("T", Expr(handle, ScalarType(kind, first.type.nullable and second.type.nullable), row))


def not_(value: bool) -> bool:
    """Logical negation. Python's `not` cannot be symbolic and `~` is typed as an integer."""
    return _cast(bool, ~_scope(value).lift(value))


def cast[T: (bool, int, float, str)](value: object, to: type[T]) -> T:
    """Explicit conversion. Certified: int to float, bool to int, int to str."""
    return _cast("T", cast_to(_scope(value).lift(value), scalar_of(to).kind))
