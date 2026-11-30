"""Schema predicates: runtime checkers doubling as annotation-position markers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar, TypeVarTuple, Unpack

from .schema import SCALAR_TYPES, Field, Schema

R = TypeVar("R")
Name = TypeVar("Name")
T = TypeVar("T")

Ps = TypeVarTuple("Ps")


class Predicate:
    def check(self, schema: Schema) -> bool:
        raise NotImplementedError


def _is_compatible(field: Field, other: Field) -> bool:
    if field.type not in SCALAR_TYPES or other.type not in SCALAR_TYPES:
        return False
    if field.type is not other.type:
        return False
    if field.nullable and not other.nullable:
        return False
    return True


@dataclass(frozen=True)
class Contains(Predicate, Generic[R]):
    record: type[R]

    def check(self, schema: Schema) -> bool:
        target = _record_fields(self.record)
        return all(
            (present := schema.get(name)) is not None and _is_compatible(present, field)
            for name, field in target.items()
        )


@dataclass(frozen=True)
class Exact(Predicate, Generic[R]):
    record: type[R]

    def check(self, schema: Schema) -> bool:
        target = _record_fields(self.record)
        if set(schema.names) != set(target):
            return False
        return Contains(self.record).check(schema)


@dataclass(frozen=True)
class ExactOrdered(Predicate, Generic[R]):
    record: type[R]

    def check(self, schema: Schema) -> bool:
        target = _record_fields(self.record)
        if schema.names != tuple(target):
            return False
        return Contains(self.record).check(schema)


@dataclass(frozen=True)
class Has(Predicate, Generic[Name, T]):
    name: str
    type: type
    nullable: bool = False

    def check(self, schema: Schema) -> bool:
        present = schema.get(self.name)
        if present is None:
            return False
        expected = Field(name=self.name, type=self.type, nullable=self.nullable)
        return _is_compatible(present, expected)


@dataclass(frozen=True)
class Lacks(Predicate, Generic[Name]):
    name: str

    def check(self, schema: Schema) -> bool:
        return schema.get(self.name) is None


class And(Predicate, Generic[Unpack[Ps]]):
    parts: tuple[Predicate, ...]

    def __init__(self, *parts: Predicate) -> None:
        self.parts = parts

    def check(self, schema: Schema) -> bool:
        return all(part.check(schema) for part in self.parts)


def _record_fields(record: type) -> dict[str, Field]:
    from .schema import schema_of

    schema = schema_of(record)
    return {field.name: field for field in schema.fields}
