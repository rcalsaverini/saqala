"""Trace the receiver and delegate result inference to the production plugin."""

from collections.abc import Callable

from mypy.plugin import MethodContext
from mypy.types import Instance, Type, TypeVarType, get_proper_type

from saqala.adapters.mypy_plugin import RELATION, SaqalaPlugin


class TraceProjection(SaqalaPlugin):
    def get_method_hook(self, fullname: str) -> Callable[[MethodContext], Type] | None:
        hook = super().get_method_hook(fullname)
        if fullname != f"{RELATION}.select" or hook is None:
            return hook

        def trace(ctx: MethodContext) -> Type:
            receiver = ctx.type
            if isinstance(receiver, Instance):
                raw = receiver.args[0]
                row = get_proper_type(raw)
                details = f"receiver={type(receiver).__name__} row={type(raw).__name__}->{type(row).__name__}"
                if isinstance(row, TypeVarType):
                    bound = row.upper_bound
                    details += f" bound={type(bound).__name__}->{type(get_proper_type(bound)).__name__}"
                print(f"M2 line {ctx.context.line}: {details}")
            return hook(ctx)

        return trace


def plugin(version: str) -> type[TraceProjection]:
    return TraceProjection
