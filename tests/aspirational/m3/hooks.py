"""Isolate anonymous TypedDict lowering from the Saqala runtime and plugin."""

from collections.abc import Callable

from mypy.plugin import AnalyzeTypeContext, Plugin
from mypy.types import LiteralType, Type, TypedDictType, UninhabitedType, get_proper_type


def lower(ctx: AnalyzeTypeContext) -> Type:
    args = [get_proper_type(ctx.api.analyze_type(arg)) for arg in ctx.type.args]
    name = args[0]
    assert isinstance(name, LiteralType) and isinstance(name.value, str)
    fallback = ctx.api.named_type("typing._TypedDict", [])
    if len(args) == 1:
        return TypedDictType({name.value: UninhabitedType()}, set(), {name.value}, fallback)
    return TypedDictType({name.value: args[1]}, {name.value}, set(), fallback)


class Probe(Plugin):
    def get_type_analyze_hook(self, fullname: str) -> Callable[[AnalyzeTypeContext], Type] | None:
        return lower if fullname in {"markers.Has", "markers.Lacks"} else None


def plugin(version: str) -> type[Probe]:
    return Probe
