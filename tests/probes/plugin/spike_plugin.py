"""Feasibility spike: what a mypy plugin adds to the specification's DSL.

Not shipped with the library. It answers one question for the design decision:
can two small hooks give the specification's symbolic rows and string-keyed
projections precise types in mypy? See `probe_15_mypy_plugin.py`.
"""

from collections.abc import Callable

from mypy.plugin import AttributeContext, MethodContext, Plugin
from mypy.types import Instance, LiteralType, Type, TypedDictType, get_proper_type

MODULE = "probe_15_mypy_plugin"
ROW = f"{MODULE}.Row"
SELECT = f"{MODULE}.Relation.select"


def _fields(schema: Type) -> dict[str, Type] | None:
    """Ordered field types of a dataclass instance type or a TypedDict type."""
    proper = get_proper_type(schema)
    if isinstance(proper, TypedDictType):
        return dict(proper.items)
    if isinstance(proper, Instance) and "dataclass" in proper.type.metadata:
        names = [attribute["name"] for attribute in proper.type.metadata["dataclass"]["attributes"]]
        fields: dict[str, Type] = {}
        for name in names:
            declared = proper.type[name].type
            if declared is None:
                return None
            fields[name] = declared
        return fields
    return None


def _row_field(ctx: AttributeContext, name: str) -> Type:
    row = ctx.type
    default = get_proper_type(ctx.default_attr_type)
    if not isinstance(row, Instance) or not isinstance(default, Instance):
        return ctx.default_attr_type
    fields = _fields(row.args[0])
    if fields is None:
        return ctx.default_attr_type
    if name not in fields:
        ctx.api.fail(f'Row has no field "{name}"; available: {", ".join(fields)}', ctx.context)
        return ctx.default_attr_type
    return default.copy_modified(args=[fields[name]])


def _literal_name(argument: Type) -> str | None:
    proper = get_proper_type(argument)
    literal = proper.last_known_value if isinstance(proper, Instance) else proper
    if isinstance(literal, LiteralType) and isinstance(literal.value, str):
        return literal.value
    return None


def _select(ctx: MethodContext) -> Type:
    relation = ctx.type
    result = get_proper_type(ctx.default_return_type)
    if not isinstance(relation, Instance) or not isinstance(result, Instance):
        return ctx.default_return_type
    fields = _fields(relation.args[0])
    if fields is None:
        return ctx.default_return_type
    items: dict[str, Type] = {}
    for argument, expression in zip(ctx.arg_types[0], ctx.args[0], strict=True):
        name = _literal_name(argument)
        if name is None:
            ctx.api.fail("select() needs literal field names", expression)
        elif name not in fields:
            ctx.api.fail(f'Unknown column "{name}"; available: {", ".join(fields)}', expression)
        elif name in items:
            ctx.api.fail(f'Duplicate result column "{name}"', expression)
        else:
            items[name] = fields[name]
    for keyword, argument in zip(ctx.arg_names[1], ctx.arg_types[1], strict=True):
        computed = get_proper_type(argument)
        returned = get_proper_type(getattr(computed, "ret_type", None))
        if keyword is None or not isinstance(returned, Instance) or not returned.args:
            continue
        if keyword in items:
            ctx.api.fail(f'Duplicate result column "{keyword}"', ctx.context)
        items[keyword] = returned.args[0]
    fallback = ctx.api.named_generic_type("typing._TypedDict", [])
    shape = TypedDictType(items, set(items), set(), fallback, is_closed=True)
    return result.copy_modified(args=[shape])


class SpikePlugin(Plugin):
    def get_attribute_hook(self, fullname: str) -> Callable[[AttributeContext], Type] | None:
        if fullname.startswith(f"{ROW}."):
            name = fullname.removeprefix(f"{ROW}.")
            return lambda ctx: _row_field(ctx, name)
        return None

    def get_method_hook(self, fullname: str) -> Callable[[MethodContext], Type] | None:
        if fullname == SELECT:
            return _select
        return None


def plugin(version: str) -> type[Plugin]:
    return SpikePlugin
