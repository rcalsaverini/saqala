"""Record types as schemas, and the validation of record values."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Any, NamedTuple, NotRequired, TypedDict

import pytest
import typing_extensions

from saqala import Contains, Exact, ExactOrdered, RecordError, Schema, schema_of
from saqala.application.records import RecordFamily, shape_of
from saqala.domain.scalars import INT64_MAX

EXPECTED = Schema.of(id=int, amount=float, note=str | None)


@dataclass(frozen=True)
class Frozen:
    id: int
    amount: float
    note: str | None = None


@dataclass(slots=True, kw_only=True)
class Mutable:
    id: int
    amount: float
    note: str | None


class Tuple(NamedTuple):
    id: int
    amount: float
    note: str | None = None


class Dict(TypedDict):
    id: int
    amount: float
    note: str | None


class ClosedDict(typing_extensions.TypedDict, closed=True):
    id: int
    amount: float
    note: str | None


class Extended(Dict):
    tax: Annotated[float, "currency"]


unchecked: Any = Frozen
"""Builds records the way untyped code would, with values a type checker rejects."""


@pytest.mark.parametrize(
    ("record", "family"),
    [
        (Frozen, RecordFamily.DATACLASS),
        (Mutable, RecordFamily.DATACLASS),
        (Tuple, RecordFamily.NAMEDTUPLE),
        (Dict, RecordFamily.TYPEDDICT),
        (ClosedDict, RecordFamily.TYPEDDICT),
    ],
)
def test_every_record_family_declares_the_same_schema(record: type, family: RecordFamily) -> None:
    shape = shape_of(record)
    assert (shape.type, shape.family, shape.schema, shape.name) == (record, family, EXPECTED, record.__name__)
    assert schema_of(record) == EXPECTED


def test_inherited_and_annotated_fields_are_included_in_order() -> None:
    assert schema_of(Extended) == Schema.of(id=int, amount=float, note=str | None, tax=float)


def test_a_record_type_supplies_the_schema_of_a_predicate() -> None:
    wide = Schema.of(id=int, amount=float, note=str | None, tax=float)
    assert Contains(schema_of(Frozen)).check(wide)
    assert not Exact(schema_of(Frozen)).check(wide)
    assert ExactOrdered(schema_of(Tuple)).check(wide.drop(["tax"]))


def test_unsupported_record_types_are_rejected() -> None:
    @dataclass
    class Nested:
        id: int
        tags: list[str]

    @dataclass
    class Derived:
        id: int
        double: int = field(init=False)

    class Partial(TypedDict):
        id: int
        note: NotRequired[str]

    class Plain:
        id: int

    @dataclass
    class NeedsMore:
        id: int

        def __init__(self, id: int, context: object) -> None:
            self.id = id

    unsupported: list[Any] = [Nested, Derived, Partial, Plain, NeedsMore, dict, tuple, int, Frozen(1, 2.0), EXPECTED]
    for record in unsupported:
        with pytest.raises(RecordError) as error:
            shape_of(record)
        assert error.value.code == "RSC501", record


def test_values_are_read_column_by_column() -> None:
    columns = shape_of(Frozen).columns([Frozen(1, 2.5), Frozen(2, 3, "late")])
    assert columns == {"id": [1, 2], "amount": [2.5, 3.0], "note": [None, "late"]}
    assert [type(value) for value in columns["amount"]] == [float, float]


def test_typed_dict_values_are_projected_onto_the_declared_keys() -> None:
    columns = shape_of(Dict).columns([{"id": 1, "amount": 2.0, "note": None, "extra": object()}])
    assert columns == {"id": [1], "amount": [2.0], "note": [None]}


@pytest.mark.parametrize(
    ("record", "values", "problem"),
    [
        (Frozen, [Frozen(1, 2.0), Tuple(2, 3.0)], "record 1: expected Frozen, got Tuple"),
        (Frozen, [{"id": 1, "amount": 2.0, "note": None}], "expected Frozen, got dict"),
        (Dict, [Frozen(1, 2.0)], "expected Dict, got Frozen"),
        (Dict, [{"id": 1, "note": None}], "missing field 'amount'"),
        (Frozen, [unchecked(True, 2.0)], "field 'id': expected int64, got bool"),
        (Frozen, [unchecked(1.0, 2.0)], "field 'id': expected int64, got float"),
        (Frozen, [unchecked(1, "2.0")], "field 'amount': expected float64, got str"),
        (Frozen, [unchecked(1, True)], "field 'amount': expected float64, got bool"),
        (Frozen, [unchecked(1, None)], "field 'amount': None in a non-nullable field"),
        (Frozen, [unchecked(1, 2.0, 3)], "field 'note': expected string?, got int"),
        (Frozen, [unchecked(INT64_MAX + 1, 2.0)], "does not fit in int64"),
    ],
)
def test_invalid_values_are_rejected_before_any_data_is_loaded(record: type, values: list[Any], problem: str) -> None:
    with pytest.raises(RecordError) as error:
        shape_of(record).columns(values)
    assert error.value.code == "RSC501"
    assert problem in error.value.message


def test_records_are_built_through_their_ordinary_constructor() -> None:
    row = {"amount": 2.0, "note": None, "id": 1}
    assert shape_of(Frozen).build(row) == Frozen(1, 2.0, None)
    assert shape_of(Mutable).build(row) == Mutable(id=1, amount=2.0, note=None)
    assert shape_of(Tuple).build(row) == Tuple(1, 2.0, None)
    built = shape_of(Dict).build(row)
    assert type(built) is dict and list(built.items()) == [("id", 1), ("amount", 2.0), ("note", None)]


def test_constructor_failures_propagate() -> None:
    @dataclass(frozen=True)
    class Positive:
        amount: float

        def __post_init__(self) -> None:
            if self.amount <= 0:
                raise ValueError("amount must be positive")

    with pytest.raises(ValueError, match="positive"):
        shape_of(Positive).build({"amount": -1.0})
