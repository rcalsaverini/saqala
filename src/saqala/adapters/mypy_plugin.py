"""Optional mypy plugin for schema annotations and string-keyed operations.

Enable it in the mypy configuration::

    [mypy]
    plugins = saqala.adapters.mypy_plugin

Without the plugin `select`, `add_columns`, `replace_columns`, `drop` and
`rename` return `Relation[DynamicRow]`. With it they return a relation over an
anonymous TypedDict computed from the literal names in the call, misspelled
names are reported, and `as_type` is checked against the target record.

The plugin uses the runtime's schema algebra for known names and the domain
predicate solver to require proof of absence on open inputs.

A row type is a lower bound, because relations are covariant: a
`Relation[Purchase]` may hold more columns than `Purchase` declares. The
result is therefore a closed TypedDict only when the columns are fully known,
which is after `select` or when the input is itself closed.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from mypy.nodes import DictExpr, StrExpr
from mypy.plugin import AnalyzeTypeContext, MethodContext, MethodSigContext, Plugin
from mypy.semanal_shared import has_placeholder
from mypy.subtypes import is_subtype
from mypy.types import (
    AnyType,
    CallableType,
    Instance,
    LiteralType,
    NoneType,
    PlaceholderType,
    ProperType,
    TupleType,
    Type,
    TypeOfAny,
    TypedDictType,
    TypeVarType,
    UnionType,
    UninhabitedType,
    get_proper_type,
)

from ..domain.errors import SchemaError
from ..domain.predicates import Facts
from ..domain.scalars import ScalarKind, ScalarType, scalar_of
from ..domain.schema import Field, Schema

RELATION = "saqala.application.relation.Relation"
_ANY_SCALAR = ScalarType(ScalarKind.BOOL)


# Annotation analysis

_FIELD_TERM = "saqala._FieldAnnotation"
_SCALAR_TYPES = {f"builtins.{typ.__name__}": scalar_of(typ) for typ in (bool, int, float, str)}
_SCALAR_NAMES = {scalar.kind: name for name, scalar in _SCALAR_TYPES.items()}


def _is_pending(typ: ProperType) -> bool:
    """Incomplete names can arrive as a placeholder or an analyzer sentinel."""
    if isinstance(typ, AnyType):
        return typ.type_of_any == TypeOfAny.special_form
    if isinstance(typ, UnionType):
        return any(_is_pending(get_proper_type(item)) for item in typ.items)
    return has_placeholder(typ)


def logical_scalar(typ: Type) -> ScalarType | None:
    """Decode an exact scalar spelling, without host subtyping or promotion."""
    scalar = get_proper_type(typ)
    if isinstance(scalar, UnionType) and len(scalar.items) == 2:
        left, right = scalar.items
        if isinstance(get_proper_type(right), NoneType):
            left, right = right, left
        if isinstance(get_proper_type(left), NoneType) and (base := logical_scalar(right)) is not None:
            return base.with_nullable(True)
    if isinstance(scalar, Instance):
        return _SCALAR_TYPES.get(scalar.type.fullname)
    return None


def forbidden_keys(shape: TypedDictType) -> frozenset[str]:
    return frozenset(
        name
        for name in shape.readonly_keys - shape.required_keys
        if isinstance(get_proper_type(shape.items[name]), UninhabitedType)
    )


def _field_name(typ: ProperType) -> str:
    if (
        isinstance(typ, LiteralType)
        and typ.fallback.type.fullname == "builtins.str"
        and isinstance(typ.value, str)
        and typ.value
    ):
        return typ.value
    raise SchemaError("RSC101", "expected a single non-empty string Literal for the field name")


def _scalar(typ: Type) -> ScalarType:
    scalar = logical_scalar(typ)
    if scalar is None:
        raise SchemaError("RSC101", f"unsupported scalar type {typ}; expected bool, int, float or str, optionally nullable")
    return scalar


def _shape(
    ctx: AnalyzeTypeContext,
    fields: Mapping[str, Type],
    *,
    closed: bool = False,
    absent: frozenset[str] = frozenset(),
) -> TypedDictType:
    witnesses = {name: UninhabitedType() for name in sorted(absent)}
    return TypedDictType(
        {**fields, **witnesses},
        set(fields),
        set(witnesses),
        ctx.api.named_type("typing._TypedDict", []),
        line=ctx.context.line,
        column=ctx.context.column,
        is_closed=closed,
    )


def _host_scalar(ctx: AnalyzeTypeContext, scalar: ScalarType) -> Type:
    base = ctx.api.named_type(_SCALAR_NAMES[scalar.kind], [])
    return UnionType.make_union([base, NoneType()]) if scalar.nullable else base


def _facts(shape: ProperType, operator: str) -> Facts:
    if not isinstance(shape, TypedDictType):
        raise SchemaError("RSC101", f"{operator} expects schema predicates or a closed schema shape")
    absent = forbidden_keys(shape)
    if shape.required_keys != shape.items.keys() - absent or shape.required_keys & shape.readonly_keys:
        raise SchemaError("RSC101", f"{operator} requires exact scalar evidence from required writable fields")
    if "" in shape.items:
        raise SchemaError("RSC101", "field names must be non-empty strings")
    return Facts.build(
        {name: _scalar(shape.items[name]) for name in shape.required_keys}, absent, closed=shape.is_closed
    )


def _schema_fields(args: list[ProperType]) -> dict[str, Type]:
    fields: list[Field] = []
    types: dict[str, Type] = {}
    for arg in args:
        if not isinstance(arg, Instance) or arg.type.fullname != _FIELD_TERM:
            raise SchemaError("RSC101", "Schema expects Field annotations")
        name = _field_name(get_proper_type(arg.args[0]))
        host_type = arg.args[1]
        fields.append(Field(name, _scalar(host_type)))
        types[name] = host_type
    Schema(tuple(fields))  # Validate names and duplicates before exposing the shape.
    return types


def _lower(ctx: AnalyzeTypeContext, operator: str, args: list[ProperType]) -> Type:
    if operator == "Schema":
        return _shape(ctx, _schema_fields(args), closed=True)
    if operator == "And":
        facts = Facts.build({})
        for arg in args:
            facts = facts.merge(_facts(arg, operator))
        return _shape(
            ctx, {name: _host_scalar(ctx, scalar) for name, scalar in facts.required},
            closed=facts.closed, absent=facts.absent,
        )
    if operator in {"Contains", "Exact"}:
        shape = args[0]
        if not isinstance(shape, TypedDictType) or not shape.is_closed:
            raise SchemaError("RSC101", f"{operator} expects a closed Schema shape")
        _facts(shape, operator)
        return _shape(
            ctx, {name: value for name, value in shape.items.items() if name in shape.required_keys},
            closed=operator == "Exact",
        )
    name = _field_name(args[0])
    if operator == "Lacks":
        return _shape(ctx, {}, absent=frozenset({name}))
    _scalar(args[1])
    if operator == "Field":
        return ctx.api.named_type(_FIELD_TERM, list(args))
    return _shape(ctx, {name: args[1]})


def _annotation(fullname: str, operator: str, arity: int | None) -> Callable[[AnalyzeTypeContext], Type]:
    def analyze(ctx: AnalyzeTypeContext) -> Type:
        args = ctx.type.args
        if not args and not ctx.type.empty_tuple_index:
            # Bare annotations still refer to the existing runtime classes.
            return ctx.api.named_type(fullname, [])
        try:
            if arity is not None and len(args) != arity:
                raise SchemaError("RSC101", f"{operator} expects {arity} type argument(s)")
            if operator == "And" and len(args) < 2:
                raise SchemaError("RSC101", "And expects at least two predicates")
            analyzed = [get_proper_type(ctx.api.analyze_type(arg)) for arg in args]
            if any(_is_pending(arg) for arg in analyzed):
                # Analyzing the argument schedules another semantic pass.
                # Keep the enclosing alias incomplete until it can be lowered.
                return PlaceholderType(fullname, [], ctx.context.line)
            if any(isinstance(arg, AnyType) and arg.type_of_any == TypeOfAny.from_error for arg in analyzed):
                return AnyType(TypeOfAny.from_error)
            return _lower(ctx, operator, analyzed)
        except SchemaError as error:
            ctx.api.fail(str(error), ctx.context)
            return AnyType(TypeOfAny.from_error)

    return analyze


TYPE_ANALYZERS = {
    f"saqala.domain.{module}.{operator}": _annotation(f"saqala.domain.{module}.{operator}", operator, arity)
    for module, operator, arity in (
        ("schema", "Field", 2),
        ("schema", "Schema", None),
        ("predicates", "Has", 2),
        ("predicates", "Lacks", 1),
        ("predicates", "And", None),
        ("predicates", "Contains", 1),
        ("predicates", "Exact", 1),
    )
}


# Method checking

@dataclass(frozen=True)
class _Row:
    """The statically known columns of a relation."""

    fields: Mapping[str, Type]
    exact: bool
    absent: frozenset[str] = frozenset()

    @property
    def schema(self) -> Schema:
        return _names_only(self.fields)

    def require_absent(self, destinations: frozenset[str]) -> None:
        """Prove absence after the schema algebra has ruled out known collisions."""
        assert destinations.isdisjoint(self.fields)
        # Restrict evidence to these destinations. None is a required field, so
        # the proof needs only explicit absence and closure, with no scalar types.
        evidence = Facts.build({}, self.absent, closed=self.exact)
        proof = evidence.prove(Facts.build({}, destinations))
        if not proof.proven:
            raise SchemaError(proof.code, proof.reason)


def _names_only(names: Sequence[str] | Mapping[str, Type]) -> Schema:
    """The schema algebra works on names; scalar types stay with mypy."""
    return Schema(tuple(Field(name, _ANY_SCALAR) for name in names))


def _row(row: Type) -> _Row | None:
    """Columns of a TypedDict, NamedTuple or dataclass row type; None when they are not known."""
    proper = get_proper_type(row)
    if isinstance(proper, TypedDictType):
        absent = forbidden_keys(proper)
        if proper.required_keys != proper.items.keys() - absent:
            return None
        fields = {name: item for name, item in proper.items.items() if name not in absent}
        return _Row(fields, proper.is_closed, absent)
    if isinstance(proper, TupleType) and proper.partial_fallback.type.is_named_tuple:
        names = proper.partial_fallback.type.metadata.get("namedtuple", {}).get("fields")
        return None if names is None else _Row(dict(zip(names, proper.items, strict=True)), False)
    if isinstance(proper, Instance) and "dataclass" in proper.type.metadata and not proper.args:
        fields = {}
        for attribute in proper.type.metadata["dataclass"]["attributes"]:
            node = proper.type.get(attribute["name"])
            if node is None or node.type is None:
                return None
            fields[attribute["name"]] = node.type
        return _Row(fields, False)
    return None


def _row_argument(receiver: ProperType) -> ProperType | None:
    return get_proper_type(receiver.args[0]) if isinstance(receiver, Instance) and receiver.args else None


def _receiver(ctx: MethodContext) -> _Row | None:
    shape = _row_argument(ctx.type)
    return _row(shape) if shape is not None else None


def _projection_receiver(ctx: MethodContext) -> _Row | None:
    """Read a native bound as evidence only for a projection that discards S."""
    shape = _row_argument(ctx.type)
    if not isinstance(shape, TypeVarType):
        return _receiver(ctx)
    bound = get_proper_type(shape.upper_bound)
    if not isinstance(bound, TypedDictType):
        return None
    absent = forbidden_keys(bound)
    fields = {name: value for name, value in bound.items.items() if name in bound.required_keys}
    for name in _literal_names(ctx, 0) or ():
        if name in absent or (bound.is_closed and name not in bound.items):
            raise SchemaError("RSC201", f"field {name!r} is absent from the schema bound")
        if name not in fields:
            raise SchemaError("RSC202", f"schema bound does not establish field {name!r}")
        if name in bound.readonly_keys:
            raise SchemaError("RSC202", f"schema bound does not establish an exact type for read-only field {name!r}")
        if logical_scalar(fields[name]) is None:
            raise SchemaError("RSC202", f"schema bound does not establish a supported scalar type for field {name!r}")
    return _Row(fields, exact=False, absent=absent)


def _callback_signature(ctx: MethodSigContext) -> CallableType:
    """Hide absence witnesses from TypedDict indexing inside row callbacks."""
    shape = _row_argument(ctx.type)
    if isinstance(shape, TypeVarType):
        bound = get_proper_type(shape.upper_bound)
        if isinstance(bound, TypedDictType):
            return _readable_callback_signature(ctx, bound, bound.items.keys() - bound.required_keys)
    return _readable_callback_signature(ctx, shape)


def _projection_signature(ctx: MethodSigContext) -> CallableType:
    shape = _row_argument(ctx.type)
    if isinstance(shape, TypeVarType):
        bound = get_proper_type(shape.upper_bound)
        if isinstance(bound, TypedDictType):
            # A native optional item may be indexed by mypy even though the
            # bound does not establish that it is a column in every input.
            readable = {
                name
                for name in bound.required_keys - bound.readonly_keys
                if logical_scalar(bound.items[name]) is not None
            }
            unreadable = bound.items.keys() - readable
            return _readable_callback_signature(ctx, bound, unreadable)
    return _readable_callback_signature(ctx, shape)


def _readable_callback_signature(
    ctx: MethodSigContext, shape: ProperType | None, unreadable: set[str] | None = None
) -> CallableType:
    signature = ctx.default_signature
    if not isinstance(shape, TypedDictType):
        return signature
    hidden = forbidden_keys(shape) if unreadable is None else unreadable
    if not hidden:
        return signature
    readable = TypedDictType(
        {name: value for name, value in shape.items.items() if name not in hidden},
        shape.required_keys.difference(hidden),
        shape.readonly_keys.difference(hidden),
        ctx.api.named_generic_type("typing._TypedDict", []),
        is_closed=shape.is_closed and hidden <= forbidden_keys(shape),
    )
    args = []
    for arg in signature.arg_types:
        callback = get_proper_type(arg)
        if isinstance(callback, CallableType):
            arg = callback.copy_modified(arg_types=[readable])
        args.append(arg)
    return signature.copy_modified(arg_types=args)


def _literal_names(ctx: MethodContext, index: int) -> list[str] | None:
    """Positional string arguments, or None if any of them is not a literal."""
    names = []
    for argument in ctx.arg_types[index]:
        proper = get_proper_type(argument)
        literal = proper.last_known_value if isinstance(proper, Instance) else proper
        if not isinstance(literal, LiteralType) or not isinstance(literal.value, str):
            return None
        names.append(literal.value)
    return names


def _computed(ctx: MethodContext, index: int) -> dict[str, Type] | None:
    """Result types of the keyword lambdas, or None if a name or type is not known."""
    columns: dict[str, Type] = {}
    for name, argument in zip(ctx.arg_names[index], ctx.arg_types[index], strict=True):
        function = get_proper_type(argument)
        if name is None or not isinstance(function, CallableType):
            return None
        returned = get_proper_type(function.ret_type)
        if isinstance(returned, UninhabitedType):
            raise SchemaError("RSC301", f"computed column {name!r} has no value (Never)")
        if isinstance(returned, Instance) and returned.last_known_value is not None:
            returned = returned.copy_modified(last_known_value=None)
        columns[name] = returned
    return columns


def _relation(
    ctx: MethodContext, fields: Mapping[str, Type], exact: bool, absent: frozenset[str] = frozenset()
) -> Type:
    result = get_proper_type(ctx.default_return_type)
    if not isinstance(result, Instance):
        return ctx.default_return_type
    if exact and not fields:
        ctx.api.fail("RSC101: a relation needs at least one field", ctx.context)
        return ctx.default_return_type
    fallback = ctx.api.named_generic_type("typing._TypedDict", [])
    forbidden = {} if exact else {name: UninhabitedType() for name in sorted(absent)}
    shape = TypedDictType({**fields, **forbidden}, set(fields), set(forbidden), fallback, is_closed=exact)
    return result.copy_modified(args=[shape])


def _checked(
    operation: Callable[[MethodContext, _Row], Type],
    receiver: Callable[[MethodContext], _Row | None] = _receiver,
) -> Callable[[MethodContext], Type]:
    """Run a hook only when the columns are known, and report algebra errors as mypy errors."""

    def hook(ctx: MethodContext) -> Type:
        try:
            row = receiver(ctx)
            if row is not None:
                return operation(ctx, row)
        except SchemaError as error:
            ctx.api.fail(str(error), ctx.context)
        return ctx.default_return_type

    return hook


def _select(ctx: MethodContext, row: _Row) -> Type:
    names, computed = _literal_names(ctx, 0), _computed(ctx, 1)
    if names is None or computed is None:
        return ctx.default_return_type
    if isinstance(_row_argument(ctx.type), TypeVarType):
        for name, scalar in computed.items():
            if logical_scalar(scalar) is None:
                raise SchemaError("RSC202", f"cannot establish a supported scalar type for computed field {name!r}")
    kept = row.schema.project(names)
    Schema(kept.fields + _names_only(computed).fields)  # selected and computed names must not collide
    return _relation(ctx, {**{name: row.fields[name] for name in names}, **computed}, True)


@_checked
def _add_columns(ctx: MethodContext, row: _Row) -> Type:
    computed = _computed(ctx, 0)
    if computed is None:
        return ctx.default_return_type
    row.schema.add(_names_only(computed).fields)
    row.require_absent(frozenset(computed))
    return _relation(ctx, {**row.fields, **computed}, row.exact, row.absent.difference(computed))


@_checked
def _replace_columns(ctx: MethodContext, row: _Row) -> Type:
    computed = _computed(ctx, 0)
    if computed is None:
        return ctx.default_return_type
    row.schema.replace(_names_only(computed).fields)
    return _relation(ctx, {**row.fields, **computed}, row.exact, row.absent)


@_checked
def _drop(ctx: MethodContext, row: _Row) -> Type:
    names = _literal_names(ctx, 0)
    if names is None:
        return ctx.default_return_type
    remaining = row.schema.drop(names)
    return _relation(ctx, {name: row.fields[name] for name in remaining.names}, row.exact, row.absent.union(names))


@_checked
def _rename(ctx: MethodContext, row: _Row) -> Type:
    mapping = ctx.args[0][0] if ctx.args[0] else None
    if not isinstance(mapping, DictExpr):
        return ctx.default_return_type
    renames: dict[str, str] = {}
    for old, new in mapping.items:
        if not isinstance(old, StrExpr) or not isinstance(new, StrExpr):
            return ctx.default_return_type
        renames[old.value] = new.value
    renamed = row.schema.rename(renames)
    destinations = frozenset(renames.values())
    row.require_absent(destinations.difference(renames))
    absent = row.absent.union(renames) - destinations
    return _relation(ctx, dict(zip(renamed.names, row.fields.values(), strict=True)), row.exact, absent)


@_checked
def _as_type(ctx: MethodContext, row: _Row) -> Type:
    result = get_proper_type(ctx.default_return_type)
    target = _row(result.args[0]) if isinstance(result, Instance) and result.args else None
    if target is None or not row.exact:
        return ctx.default_return_type
    missing = [name for name in target.fields if name not in row.fields]
    extra = [name for name in row.fields if name not in target.fields]
    if missing:
        ctx.api.fail(f"RSC201: as_type() target needs missing fields: {', '.join(missing)}", ctx.context)
    elif extra:
        ctx.api.fail(f"RSC203: as_type() target has no fields: {', '.join(extra)}", ctx.context)
    for name, expected in target.fields.items():
        found = row.fields.get(name)
        if found is not None and not is_subtype(found, expected):
            ctx.api.fail(f'RSC205: field "{name}": expected "{expected}", found "{found}"', ctx.context)
    return ctx.default_return_type


_HOOKS: dict[str, Callable[[MethodContext], Type]] = {
    f"{RELATION}.select": _checked(_select, _projection_receiver),
    f"{RELATION}.add_columns": _add_columns,
    f"{RELATION}.replace_columns": _replace_columns,
    f"{RELATION}.drop": _drop,
    f"{RELATION}.rename": _rename,
    f"{RELATION}.as_type": _as_type,
}

_CALLBACK_METHODS = {f"{RELATION}.{name}" for name in ("filter", "project", "add_columns", "replace_columns")}


class SaqalaPlugin(Plugin):
    def get_type_analyze_hook(self, fullname: str) -> Callable[[AnalyzeTypeContext], Type] | None:
        return TYPE_ANALYZERS.get(fullname)

    def get_method_hook(self, fullname: str) -> Callable[[MethodContext], Type] | None:
        return _HOOKS.get(fullname)

    def get_method_signature_hook(self, fullname: str) -> Callable[[MethodSigContext], CallableType] | None:
        if fullname == f"{RELATION}.select":
            return _projection_signature
        return _callback_signature if fullname in _CALLBACK_METHODS else None


def plugin(version: str) -> type[Plugin]:
    return SaqalaPlugin
