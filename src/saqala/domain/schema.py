"""Concrete schemas and the schema algebra.

A schema is an ordered sequence of uniquely named, typed fields. The algebra
(`project`, `add`, `drop`, `replace`, `rename`) is the authority for what each
relational operation produces; it never touches data or a backend.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from .errors import RecordError, SchemaError, UnknownFieldError
from .scalars import ScalarType, fits, scalar_of


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    type: ScalarType

    def __str__(self) -> str:
        return f"{self.name}: {self.type}"

    def accept(self, source: ScalarType) -> None:
        """Require that a column of type ``source`` may populate this field of a record."""
        if not fits(source.with_nullable(False), self.type):
            raise SchemaError("RSC205", f"field {self.name!r}: expected {self.type}, found {source}")
        if not fits(source, self.type):
            raise RecordError("RSC501", f"field {self.name!r}: nullable {source} cannot populate {self.type}")


def _duplicates(names: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for name in names:
        if name in seen and name not in repeated:
            repeated.append(name)
        seen.add(name)
    return repeated


@dataclass(frozen=True)
class Schema:
    """An ordered sequence of fields with unique, non-empty names."""

    fields: tuple[Field, ...]

    def __post_init__(self) -> None:
        for field in self.fields:
            if not isinstance(field.name, str) or not field.name:
                raise SchemaError("RSC101", f"field names must be non-empty strings, got {field.name!r}")
        repeated = _duplicates(self.names)
        if repeated:
            raise SchemaError("RSC101", f"duplicate field names: {', '.join(repeated)}")

    @classmethod
    def of(cls, **fields: object) -> Schema:
        """Declare a schema without a record class: ``Schema.of(id=int, note=str | None)``."""
        return cls(tuple(Field(name, scalar_of(annotation)) for name, annotation in fields.items()))

    @cached_property
    def names(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields)

    @cached_property
    def _by_name(self) -> dict[str, Field]:
        return {field.name: field for field in self.fields}

    def __iter__(self) -> Iterator[Field]:
        return iter(self.fields)

    def __len__(self) -> int:
        return len(self.fields)

    def __contains__(self, name: object) -> bool:
        return name in self._by_name

    def __getitem__(self, name: str) -> Field:
        field = self._by_name.get(name)
        if field is None:
            raise UnknownFieldError("RSC201", f"unknown field {name!r}; available: {', '.join(self.names)}")
        return field

    def __str__(self) -> str:
        return f"[{', '.join(str(field) for field in self.fields)}]"

    def __repr__(self) -> str:
        return f"Schema{self}"

    def _require_present(self, names: Sequence[str]) -> None:
        repeated = _duplicates(names)
        if repeated:
            raise SchemaError("RSC101", f"duplicate field names: {', '.join(repeated)}")
        for name in names:
            self[name]

    def project(self, names: Sequence[str]) -> Schema:
        """Keep the named fields, in the order given."""
        self._require_present(names)
        return Schema(tuple(self[name] for name in names))

    def add(self, fields: Sequence[Field]) -> Schema:
        """Append new fields; every name must be absent."""
        present = [field.name for field in fields if field.name in self]
        if present:
            raise SchemaError("RSC203", f"fields already present: {', '.join(present)}")
        return Schema(self.fields + tuple(fields))

    def drop(self, names: Sequence[str]) -> Schema:
        """Remove the named fields, keeping the order of the rest."""
        self._require_present(names)
        return Schema(tuple(field for field in self.fields if field.name not in names))

    def replace(self, fields: Sequence[Field]) -> Schema:
        """Change the type of existing fields without moving them."""
        self._require_present([field.name for field in fields])
        replacements = {field.name: field for field in fields}
        return Schema(tuple(replacements.get(field.name, field) for field in self.fields))

    def rename(self, mapping: Mapping[str, str]) -> Schema:
        """Rename fields simultaneously (old name to new name), keeping positions."""
        self._require_present(list(mapping))
        return Schema(tuple(Field(mapping.get(field.name, field.name), field.type) for field in self.fields))

    def assume_non_null(self, names: Collection[str]) -> Schema:
        """Declare the named fields non-nullable on the caller's word. Kinds do not change."""
        self._require_present(list(names))
        return Schema(
            tuple(Field(field.name, field.type.with_nullable(False)) if field.name in names else field for field in self)
        )

    def associate(self, target: Schema, record: str) -> None:
        """Require that rows of this schema can become records of ``target``.

        The field names must be exactly the target's, in any order, and every
        column must be acceptable to its target field.
        """
        missing = [name for name in target.names if name not in self]
        if missing:
            raise SchemaError("RSC201", f"{record} needs missing fields: {', '.join(missing)}")
        extra = [name for name in self.names if name not in target]
        if extra:
            raise SchemaError("RSC203", f"{record} has no fields: {', '.join(extra)}")
        for field in target:
            field.accept(self[field.name].type)
