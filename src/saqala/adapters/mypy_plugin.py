"""Optional mypy plugin: precise types for the string-keyed operations.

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
from mypy.plugin import MethodContext, MethodSigContext, Plugin
from mypy.subtypes import is_subtype
from mypy.types import (
    CallableType,
    Instance,
    LiteralType,
    TupleType,
    Type,
    TypedDictType,
    UninhabitedType,
    get_proper_type,
)

from ..domain.errors import SchemaError
from ..domain.predicates import Facts
from ..domain.scalars import ScalarKind, ScalarType
from ..domain.schema import Field, Schema

RELATION = "saqala.application.relation.Relation"
_ANY_SCALAR = ScalarType(ScalarKind.BOOL)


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


def _forbidden_keys(shape: TypedDictType) -> frozenset[str]:
    return frozenset(
        name
        for name in shape.readonly_keys - shape.required_keys
        if isinstance(get_proper_type(shape.items[name]), UninhabitedType)
    )


def _row(row: Type) -> _Row | None:
    """Columns of a TypedDict, NamedTuple or dataclass row type; None when they are not known."""
    proper = get_proper_type(row)
    if isinstance(proper, TypedDictType):
        absent = _forbidden_keys(proper)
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


def _receiver(ctx: MethodContext) -> _Row | None:
    relation = get_proper_type(ctx.type)
    return _row(relation.args[0]) if isinstance(relation, Instance) and relation.args else None


def _callback_signature(ctx: MethodSigContext) -> CallableType:
    """Hide absence witnesses from TypedDict indexing inside row callbacks."""
    signature = ctx.default_signature
    relation = ctx.type
    if not isinstance(relation, Instance) or not relation.args:
        return signature
    shape = get_proper_type(relation.args[0])
    if not isinstance(shape, TypedDictType) or not (forbidden := _forbidden_keys(shape)):
        return signature
    readable = TypedDictType(
        {name: value for name, value in shape.items.items() if name not in forbidden},
        set(shape.required_keys),
        shape.readonly_keys.difference(forbidden),
        ctx.api.named_generic_type("typing._TypedDict", []),
        is_closed=shape.is_closed,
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


def _checked(operation: Callable[[MethodContext, _Row], Type]) -> Callable[[MethodContext], Type]:
    """Run a hook only when the columns are known, and report algebra errors as mypy errors."""

    def hook(ctx: MethodContext) -> Type:
        row = _receiver(ctx)
        if row is None:
            return ctx.default_return_type
        try:
            return operation(ctx, row)
        except SchemaError as error:
            ctx.api.fail(str(error), ctx.context)
            return ctx.default_return_type

    return hook


@_checked
def _select(ctx: MethodContext, row: _Row) -> Type:
    names, computed = _literal_names(ctx, 0), _computed(ctx, 1)
    if names is None or computed is None:
        return ctx.default_return_type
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
    f"{RELATION}.select": _select,
    f"{RELATION}.add_columns": _add_columns,
    f"{RELATION}.replace_columns": _replace_columns,
    f"{RELATION}.drop": _drop,
    f"{RELATION}.rename": _rename,
    f"{RELATION}.as_type": _as_type,
}

_CALLBACK_METHODS = {f"{RELATION}.{name}" for name in ("filter", "project", "select", "add_columns", "replace_columns")}


class SaqalaPlugin(Plugin):
    def get_method_hook(self, fullname: str) -> Callable[[MethodContext], Type] | None:
        return _HOOKS.get(fullname)

    def get_method_signature_hook(self, fullname: str) -> Callable[[MethodSigContext], CallableType] | None:
        return _callback_signature if fullname in _CALLBACK_METHODS else None


def plugin(version: str) -> type[Plugin]:
    return SaqalaPlugin
