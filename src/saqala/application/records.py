"""Record types as schema declarations, input codecs and output materializers.

Dataclasses, NamedTuples and required-key TypedDicts are supported as they
are; none has to inherit from or import anything in this library. This module
translates those classes into the typing domain's language (a `Schema`) and
moves values in and out of them. Whether a value belongs to a logical type is a
domain rule (`conform`), not decided here.
"""

from __future__ import annotations

import dataclasses
import inspect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Annotated, Any, NotRequired, ReadOnly, Required, get_args, get_origin, get_type_hints

from ..domain.errors import RecordError, SchemaError
from ..domain.scalars import conform, scalar_of
from ..domain.schema import Field, Schema


class RecordFamily(Enum):
    DATACLASS = "dataclass"
    NAMEDTUPLE = "NamedTuple"
    TYPEDDICT = "TypedDict"


def _family(record: object) -> RecordFamily | None:
    if not isinstance(record, type):
        return None
    if dataclasses.is_dataclass(record):
        return RecordFamily.DATACLASS
    if issubclass(record, tuple) and hasattr(record, "_fields"):
        return RecordFamily.NAMEDTUPLE
    # Duck-typed so that typing_extensions.TypedDict (needed for closed=True) is recognized.
    if issubclass(record, dict) and hasattr(record, "__required_keys__"):
        return RecordFamily.TYPEDDICT
    return None


def _field_names(record: type, family: RecordFamily) -> list[str]:
    if dataclasses.is_dataclass(record):
        fields = dataclasses.fields(record)
        hidden = [field.name for field in fields if not field.init]
        if hidden:
            raise RecordError("RSC501", f"{record.__name__}: fields with init=False are not supported: {hidden}")
        return [field.name for field in fields]
    if family is RecordFamily.NAMEDTUPLE:
        return list(getattr(record, "_fields"))
    # With stringified annotations `__optional_keys__` misses NotRequired, so the hints are inspected too.
    hints = get_type_hints(record, include_extras=True)
    declared = set(getattr(record, "__optional_keys__"))
    optional = sorted(name for name, hint in hints.items() if name in declared or _not_required(hint))
    if optional:
        raise RecordError("RSC501", f"{record.__name__}: optional keys are not supported: {optional}")
    return list(hints)


def _not_required(hint: object) -> bool:
    while get_origin(hint) in (ReadOnly, Required, Annotated):
        hint = get_args(hint)[0]
    return get_origin(hint) is NotRequired


_NAMED = (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY, inspect.Parameter.POSITIONAL_ONLY)


def _check_constructor(record: type, names: Sequence[str]) -> None:
    """A dataclass or NamedTuple must be constructible from exactly its fields."""
    parameters = inspect.signature(record).parameters.values()
    extra = [p.name for p in parameters if p.name not in names and p.default is p.empty and p.kind in _NAMED]
    if extra:
        raise RecordError("RSC501", f"{record.__name__}: constructor needs arguments that are not fields: {extra}")


@dataclass(frozen=True)
class RecordShape:
    """A record type normalized to its schema, with the codec between records and rows."""

    type: type
    family: RecordFamily
    schema: Schema

    @property
    def name(self) -> str:
        return self.type.__name__

    def columns(self, records: Sequence[Any]) -> dict[str, list[object]]:
        """Validate every record and return its values column by column."""
        columns: dict[str, list[object]] = {name: [] for name in self.schema.names}
        by_key = self.family is RecordFamily.TYPEDDICT
        for index, record in enumerate(records):
            matches = isinstance(record, Mapping) if by_key else isinstance(record, self.type)
            if not matches:
                raise RecordError("RSC501", f"record {index}: expected {self.name}, got {type(record).__name__}")
            for field in self.schema:
                try:
                    value = record[field.name] if by_key else getattr(record, field.name)
                    columns[field.name].append(conform(value, field.type))
                except (KeyError, AttributeError) as error:
                    raise RecordError("RSC501", f"record {index}: missing field {field.name!r}") from error
                except ValueError as error:
                    raise RecordError("RSC501", f"record {index}, field {field.name!r}: {error}") from error
        return columns

    def build(self, row: Mapping[str, object]) -> Any:
        """Construct one record from a row through its ordinary constructor."""
        values = {name: row[name] for name in self.schema.names}
        return values if self.family is RecordFamily.TYPEDDICT else self.type(**values)


def shape_of(record: type) -> RecordShape:
    """Normalize a dataclass, NamedTuple or TypedDict class."""
    family = _family(record)
    if family is None:
        raise RecordError("RSC501", f"unsupported record type {record!r}; expected a dataclass, NamedTuple or TypedDict")
    names = _field_names(record, family)
    hints = get_type_hints(record)
    try:
        schema = Schema(tuple(Field(name, scalar_of(hints[name])) for name in names))
    except SchemaError as error:
        raise RecordError("RSC501", f"{record.__name__}: {error.message}") from error
    if family is not RecordFamily.TYPEDDICT:
        _check_constructor(record, names)
    return RecordShape(record, family, schema)


def schema_of(record: type) -> Schema:
    """The schema a record type declares."""
    return shape_of(record).schema
