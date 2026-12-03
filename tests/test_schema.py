"""Concrete schemas and the laws of the schema algebra."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

import pytest

from saqala import Field, ScalarKind, ScalarType, Schema, SchemaError, UnknownFieldError

INT = ScalarType(ScalarKind.INT64)
FLOAT = ScalarType(ScalarKind.FLOAT64)
STRING = ScalarType(ScalarKind.STRING)

PURCHASE = Schema.of(id=int, amount=float, currency=str, note=str | None)


def test_a_schema_is_an_ordered_sequence_of_typed_fields() -> None:
    assert PURCHASE.names == ("id", "amount", "currency", "note")
    assert len(PURCHASE) == 4
    assert [field.type for field in PURCHASE] == [INT, FLOAT, STRING, STRING.with_nullable(True)]
    assert PURCHASE["amount"] == Field("amount", FLOAT)
    assert "amount" in PURCHASE and "tax" not in PURCHASE
    assert str(PURCHASE) == "[id: int64, amount: float64, currency: string, note: string?]"


def test_equality_is_sensitive_to_order_type_and_nullability() -> None:
    assert Schema.of(id=int, amount=float) == Schema.of(id=int, amount=float)
    assert hash(Schema.of(id=int)) == hash(Schema.of(id=int))
    assert Schema.of(id=int, amount=float) != Schema.of(amount=float, id=int)
    assert Schema.of(id=int) != Schema.of(id=float)
    assert Schema.of(id=int) != Schema.of(id=int | None)


def test_ill_formed_schemas_are_rejected() -> None:
    not_a_name: Any = 1
    for fields in ((Field("id", INT), Field("id", FLOAT)), (Field("", INT),), (Field(not_a_name, INT),)):
        with pytest.raises(SchemaError) as error:
            Schema(fields)
        assert error.value.code == "RSC101"


def test_unknown_field_lookup_is_also_an_attribute_error() -> None:
    with pytest.raises(UnknownFieldError) as error:
        PURCHASE["tax"]
    assert error.value.code == "RSC201"
    assert isinstance(error.value, AttributeError)
    assert "id, amount, currency, note" in error.value.message


def test_project_keeps_the_requested_order() -> None:
    assert PURCHASE.project(["amount", "id"]) == Schema.of(amount=float, id=int)
    assert PURCHASE.project(PURCHASE.names) == PURCHASE


def test_add_appends_new_fields() -> None:
    assert Schema.of(id=int).add([Field("tax", FLOAT)]) == Schema.of(id=int, tax=float)
    with pytest.raises(SchemaError) as error:
        PURCHASE.add([Field("amount", FLOAT)])
    assert error.value.code == "RSC203"


def test_drop_keeps_the_order_of_the_rest() -> None:
    assert PURCHASE.drop(["amount", "note"]) == Schema.of(id=int, currency=str)
    assert len(PURCHASE.drop(PURCHASE.names)) == 0


def test_replace_changes_types_in_place() -> None:
    replaced = PURCHASE.replace([Field("amount", INT), Field("id", STRING)])
    assert replaced.names == PURCHASE.names
    assert (replaced["amount"].type, replaced["id"].type) == (INT, STRING)


def test_rename_is_simultaneous() -> None:
    pair = Schema.of(a=int, b=float)
    assert pair.rename({"a": "b", "b": "a"}) == Schema.of(b=int, a=float)
    assert pair.rename({"a": "x"}) == Schema.of(x=int, b=float)
    assert pair.rename({}) == pair
    with pytest.raises(SchemaError) as error:
        pair.rename({"a": "b"})
    assert error.value.code == "RSC101"


@pytest.mark.parametrize(
    "operation",
    [
        lambda schema: schema.project(["id", "tax"]),
        lambda schema: schema.drop(["tax"]),
        lambda schema: schema.replace([Field("tax", FLOAT)]),
        lambda schema: schema.rename({"tax": "vat"}),
    ],
)
def test_operations_on_missing_fields_are_rejected(operation: Callable[[Schema], Schema]) -> None:
    with pytest.raises(UnknownFieldError) as error:
        operation(PURCHASE)
    assert error.value.code == "RSC201"


@pytest.mark.parametrize(
    "operation",
    [lambda schema: schema.project(["id", "id"]), lambda schema: schema.drop(["id", "id"])],
)
def test_repeated_names_are_rejected(operation: Callable[[Schema], Schema]) -> None:
    with pytest.raises(SchemaError) as error:
        operation(PURCHASE)
    assert error.value.code == "RSC101"


def test_operations_never_mutate_their_input() -> None:
    before = (PURCHASE.fields, PURCHASE.names)
    PURCHASE.project(["id"])
    PURCHASE.add([Field("tax", FLOAT)])
    PURCHASE.drop(["id"])
    PURCHASE.replace([Field("id", STRING)])
    PURCHASE.rename({"id": "key"})
    assert (PURCHASE.fields, PURCHASE.names) == before


def test_algebraic_laws_hold_for_every_small_schema() -> None:
    """Checked exhaustively over all ordered schemas with up to three of four names."""
    names = ("a", "b", "c", "d")
    schemas = [
        Schema(tuple(Field(name, kind) for name, kind in zip(chosen, kinds)))
        for size in range(1, 4)
        for chosen in itertools.permutations(names, size)
        for kinds in itertools.product((INT, STRING), repeat=size)
    ]
    for schema in schemas:
        present = schema.names
        absent = next(name for name in names if name not in schema)
        fresh = Field(absent, FLOAT)
        assert schema.add([fresh]).drop([absent]) == schema
        assert schema.add([fresh]).project(present) == schema
        assert schema.project(present) == schema
        assert schema.rename({present[0]: absent}).rename({absent: present[0]}) == schema
        assert schema.replace([schema[present[0]]]) == schema
        assert schema.drop([present[0]]) == schema.project(present[1:])
        for subset in itertools.permutations(present, 2):
            assert schema.project(subset).project(subset[:1]) == schema.project(subset[:1])
            assert schema.drop(subset).names == tuple(name for name in present if name not in subset)
