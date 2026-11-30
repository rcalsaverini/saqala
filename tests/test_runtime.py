"""Runtime behavior of the skeleton: schemas, predicates and the relation facade."""

from dataclasses import dataclass
from typing import NamedTuple, TypedDict

import pytest

from saqala import (
    And,
    Contains,
    Exact,
    ExactOrdered,
    Field,
    Has,
    Lacks,
    Relation,
    Schema,
    from_objects,
    schema_of,
)


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


class Labeled(NamedTuple):
    id: int
    label: str


class Point(TypedDict):
    x: int
    y: float | None


def test_schema_of_dataclass() -> None:
    schema = schema_of(Purchase)
    assert schema.names == ("id", "amount", "currency")
    assert schema.get("amount") == Field(name="amount", type=float, nullable=False)


def test_schema_of_namedtuple() -> None:
    schema = schema_of(Labeled)
    assert schema.names == ("id", "label")
    assert schema.get("id") == Field(name="id", type=int, nullable=False)


def test_schema_of_typeddict_with_nullable() -> None:
    schema = schema_of(Point)
    assert schema.names == ("x", "y")
    assert schema.get("y") == Field(name="y", type=float, nullable=True)


def test_contains_allows_extra_fields() -> None:
    schema = schema_of(Purchase)
    wider = Schema(schema.fields + (Field(name="tax", type=float),))
    assert Contains(Purchase).check(schema)
    assert Contains(Purchase).check(wider)


def test_exact_requires_same_field_set() -> None:
    schema = schema_of(Purchase)
    wider = Schema(schema.fields + (Field(name="tax", type=float),))
    assert Exact(Purchase).check(schema)
    assert not Exact(Purchase).check(wider)


def test_exact_ordered_rejects_reordering() -> None:
    fields = schema_of(Purchase).fields
    reordered = Schema((fields[1], fields[0], fields[2]))
    assert not ExactOrdered(Purchase).check(reordered)
    assert Exact(Purchase).check(reordered)


def test_has_and_lacks() -> None:
    schema = schema_of(Purchase)
    assert Has("amount", float).check(schema)
    assert not Has("amount", int).check(schema)
    assert Lacks("tax").check(schema)
    assert not Lacks("amount").check(schema)


def test_and_combines_predicates() -> None:
    schema = schema_of(Purchase)
    combined: And[Has[str, float], Lacks[str]] = And(Has("amount", float), Lacks("tax"))
    assert combined.check(schema)
    with_tax = Schema(schema.fields + (Field(name="tax", type=float),))
    assert not combined.check(with_tax)


def test_from_objects_select_as_type_to_objects() -> None:
    rows = [
        Purchase(id=1, amount=10.0, currency="USD"),
        Purchase(id=2, amount=20.0, currency="EUR"),
    ]
    relation = from_objects(rows)
    assert relation.schema.names == ("id", "amount", "currency")
    result = relation.as_type(Purchase).to_objects()
    assert result == rows


def test_select_projects_and_rejects_unknown_columns() -> None:
    relation = from_objects([Purchase(id=1, amount=1.5, currency="BRL")])
    projected = relation.select("amount")
    assert projected.schema.names == ("amount",)
    assert projected.to_objects()[0].amount == 1.5
    with pytest.raises(KeyError):
        relation.select("tax")


def test_filter_keeps_schema() -> None:
    relation = from_objects([Purchase(id=1, amount=1.5, currency="BRL")])
    kept = relation.filter(lambda row: row.amount > 1.0)
    assert kept.schema.names == relation.schema.names
    assert kept.to_objects() == relation.to_objects()


def test_as_type_rejects_field_set_mismatch() -> None:
    relation = from_objects([Purchase(id=1, amount=1.5, currency="BRL")])
    with pytest.raises(ValueError):
        relation.select("id", "amount").as_type(Purchase)


def test_relation_drop() -> None:
    relation = from_objects([Purchase(id=1, amount=1.5, currency="BRL")])
    dropped = relation.drop("currency")
    assert dropped.schema.names == ("id", "amount")
