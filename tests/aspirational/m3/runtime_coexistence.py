"""Run with Python to check coexistence of lazy syntax and runtime values."""

from __future__ import annotations

from typing import Literal, get_type_hints

from saqala import Contains, Has, Relation, Schema

type HasSku = Has[Literal["sku"], str]


def annotations_only(rows: Relation[HasSku]) -> None:
    pass


schema = Schema.of(sku=str)
assert Has("sku", str).check(schema)
assert Contains(schema).check(schema)
assert "rows" in annotations_only.__annotations__

# The plugin does not implement a runtime counterpart to the static operator.
# Force the alias and the direct spelling separately.
def direct(rows: Relation[Has[Literal["sku"], str]]) -> None:
    pass


for resolve in (lambda: HasSku.__value__, lambda: get_type_hints(direct)):
    try:
        resolve()
    except TypeError as error:
        print(error)
    else:
        raise AssertionError("expected plugin-only subscription syntax")
