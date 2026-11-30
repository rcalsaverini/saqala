"""Core schema model: ordered fields extracted from ordinary Python record types."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any, Union, get_args, get_origin, get_type_hints, is_typeddict

SCALAR_TYPES: frozenset[type] = frozenset({bool, int, float, str})


@dataclass(frozen=True)
class Field:
    name: str
    type: type
    nullable: bool = False


@dataclass(frozen=True)
class Schema:
    fields: tuple[Field, ...]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields)

    def get(self, name: str) -> Field | None:
        for field in self.fields:
            if field.name == name:
                return field
        return None

    def project(self, names: tuple[str, ...]) -> Schema:
        projected = tuple(field for field in self.fields if field.name in names)
        return Schema(projected)

    def without(self, names: tuple[str, ...]) -> Schema:
        kept = tuple(field for field in self.fields if field.name not in names)
        return Schema(kept)


def _split_nullable(annotation: Any) -> tuple[type, bool]:
    if get_origin(annotation) is Union:
        args = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(args) == 1:
            return args[0], True
    return annotation, False


def _annotation_fields(name: str, annotation: Any) -> Field:
    inner, nullable = _split_nullable(annotation)
    if inner not in SCALAR_TYPES:
        raise ValueError(f"unsupported scalar type for field {name!r}: {inner!r}")
    return Field(name=name, type=inner, nullable=nullable)


def schema_of(record: type) -> Schema:
    hints = get_type_hints(record)
    if is_dataclass(record):
        ordered = [f.name for f in fields(record)]
        return Schema(tuple(_annotation_fields(name, hints[name]) for name in ordered))
    if is_typeddict(record):
        optional: frozenset[str] = getattr(record, "__optional_keys__", frozenset())
        required = sorted(key for key in hints if key not in optional)
        return Schema(tuple(_annotation_fields(name, hints[name]) for name in required))
    if issubclass(record, tuple) and hasattr(record, "_fields"):
        ordered = list(getattr(record, "_fields"))
        return Schema(tuple(_annotation_fields(name, hints[name]) for name in ordered))
    raise ValueError(f"unsupported record type: {record!r}")
