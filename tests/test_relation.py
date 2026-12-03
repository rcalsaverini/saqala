"""Relations end to end on DuckDB: sources, operations, materialization, interop."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, NamedTuple, TypedDict

import ibis
import pyarrow as pa
import pytest
from ibis.common.exceptions import IbisError

from saqala import (
    And,
    ConformanceError,
    Contains,
    Exact,
    ExactOrdered,
    ExecutionError,
    Has,
    Lacks,
    Relation,
    SaqalaError,
    Schema,
    coalesce,
    from_ibis,
    from_objects,
    lit,
    schema_of,
)
from saqala.adapters.ibis_runtime import IbisRuntime
from saqala.application.records import shape_of


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


class PurchaseTuple(NamedTuple):
    id: int
    amount: float
    currency: str


class PurchaseDict(TypedDict):
    id: int
    amount: float
    currency: str


@dataclass(frozen=True)
class Total:
    id: int
    total: float


class TotalTuple(NamedTuple):
    id: int
    total: float


class TotalDict(TypedDict):
    id: int
    total: float


@dataclass(frozen=True)
class Measurement:
    id: int
    value: float | None
    label: str | None = None


PURCHASES = [Purchase(1, 10.0, "BRL"), Purchase(2, 250.0, "USD"), Purchase(3, 99.5, "BRL")]
PURCHASE_SCHEMA = Schema.of(id=int, amount=float, currency=str)


def purchases() -> Relation[Purchase]:
    return from_objects(PURCHASES)


def rows(relation: Relation[Any]) -> list[Any]:
    """Materialized rows in a stable order: relations are unordered."""
    return sorted(relation.to_objects(), key=repr)


def memtable(**columns: list[Any]) -> Any:
    """An Ibis table that does not come from saqala."""
    return ibis.memtable(pa.table(columns))


def fails(code: str, build: Callable[[], object]) -> SaqalaError:
    with pytest.raises(SaqalaError) as error:
        build()
    assert error.value.code == code, error.value
    return error.value


# Sources


def test_dataclass_records_round_trip() -> None:
    relation = from_objects(PURCHASES)
    assert relation.schema == PURCHASE_SCHEMA
    assert relation.record_type is Purchase
    assert rows(relation) == PURCHASES
    assert all(type(row) is Purchase for row in relation.to_objects())


def test_namedtuple_records_round_trip() -> None:
    records = [PurchaseTuple(1, 10.0, "BRL"), PurchaseTuple(2, 250.0, "USD")]
    relation = from_objects(records)
    assert (relation.schema, relation.record_type) == (PURCHASE_SCHEMA, PurchaseTuple)
    assert rows(relation) == records
    assert all(type(row) is PurchaseTuple for row in relation.to_objects())


def test_typeddict_records_round_trip_as_plain_dicts() -> None:
    records: list[PurchaseDict] = [{"id": 1, "amount": 10.0, "currency": "BRL"}]
    relation = from_objects(records, schema=PurchaseDict)
    assert (relation.schema, relation.record_type) == (PURCHASE_SCHEMA, PurchaseDict)
    assert relation.to_objects() == records
    assert type(relation.to_objects()[0]) is dict


def test_any_iterable_is_consumed_exactly_once() -> None:
    consumed = 0

    def generate() -> Iterator[Purchase]:
        nonlocal consumed
        for purchase in PURCHASES:
            consumed += 1
            yield purchase

    relation = from_objects(generate())
    assert consumed == 3
    assert rows(relation) == rows(relation) == PURCHASES
    assert consumed == 3


def test_an_empty_collection_needs_a_schema_witness() -> None:
    empty = from_objects([], schema=Purchase)
    assert (empty.schema, empty.record_type, empty.to_objects()) == (PURCHASE_SCHEMA, Purchase, [])
    assert empty.filter(lambda p: p.amount > 0).project(lambda p: Total(p.id, p.amount)).to_objects() == []
    fails("RSC502", lambda: from_objects([]))
    fails("RSC502", lambda: from_objects([{"id": 1, "amount": 10.0, "currency": "BRL"}]))


def test_the_witness_decides_the_schema() -> None:
    fails("RSC501", lambda: from_objects(PURCHASES, schema=Total))
    fails("RSC501", lambda: from_objects([*PURCHASES, PurchaseTuple(4, 1.0, "EUR")]))
    fails("RSC501", lambda: from_objects([{"id": 1, "amount": 10.0}], schema=PurchaseDict))
    fails("RSC501", lambda: from_objects([1, 2, 3]))
    fails("RSC501", lambda: from_objects(PURCHASES, schema=dict))


def test_nulls_and_integer_widening_survive_a_round_trip() -> None:
    records = [Measurement(1, None), Measurement(2, 3, "x"), Measurement(3, 0.5, None)]
    relation = from_objects(records)
    assert str(relation.schema) == "[id: int64, value: float64?, label: string?]"
    result = rows(relation)
    assert result == records
    assert type(result[1].value) is float


def test_bag_semantics_keep_duplicates() -> None:
    assert rows(from_objects([PURCHASES[0]] * 3)) == [PURCHASES[0]] * 3


def test_every_row_is_materialized() -> None:
    """No default row limit of the backend may truncate a result."""
    relation = from_objects([Total(index, index / 2) for index in range(25_000)])
    result = relation.filter(lambda t: t.id >= 5_000).to_objects()
    assert len(result) == 20_000
    assert {total.id for total in result} == set(range(5_000, 25_000))


# Operations


def test_filter_keeps_schema_and_association() -> None:
    brazilian = purchases().filter(lambda p: (p.currency == "BRL") & (p.amount > 50))
    assert (brazilian.schema, brazilian.record_type) == (PURCHASE_SCHEMA, Purchase)
    assert rows(brazilian) == [Purchase(3, 99.5, "BRL")]
    assert rows(purchases().filter(lambda p: p.amount < 0)) == []
    assert rows(purchases().filter(lambda p: lit(True))) == PURCHASES


def test_a_null_predicate_drops_the_row() -> None:
    relation = from_objects([Measurement(1, None), Measurement(2, 3.0), Measurement(3, 0.5)])
    assert [m.id for m in rows(relation.filter(lambda m: coalesce(m.value, 0.0) > 1))] == [2]
    assert [m.id for m in rows(relation.filter(lambda m: m.id > 0))] == [1, 2, 3]
    untyped: Relation[Any] = relation
    assert [m.id for m in rows(untyped.filter(lambda m: m.value > 1))] == [2]
    assert [m.id for m in rows(untyped.filter(lambda m: m.value <= 1))] == [3]


def test_project_into_a_dataclass() -> None:
    totals = purchases().project(lambda p: Total(id=p.id, total=p.amount * 1.1))
    assert (totals.schema, totals.record_type) == (Schema.of(id=int, total=float), Total)
    assert rows(totals) == [Total(p.id, p.amount * 1.1) for p in PURCHASES]


def test_project_into_a_namedtuple() -> None:
    totals = purchases().project(lambda p: TotalTuple(p.id, p.amount))
    assert totals.record_type is TotalTuple
    assert rows(totals) == [TotalTuple(p.id, p.amount) for p in PURCHASES]


def test_project_into_a_typeddict_yields_dicts() -> None:
    totals = purchases().project(lambda p: TotalDict(id=p.id, total=p.amount))
    assert (totals.schema, totals.record_type) == (Schema.of(id=int, total=float), None)
    assert rows(totals) == [{"id": p.id, "total": p.amount} for p in PURCHASES]


def test_project_spreads_a_typeddict_row() -> None:
    class Taxed(PurchaseDict):
        tax: float

    records: list[PurchaseDict] = [{"id": 1, "amount": 10.0, "currency": "BRL"}]
    taxed = from_objects(records, schema=PurchaseDict).project(lambda p: Taxed(**p, tax=p["amount"] * 0.5))
    assert taxed.schema == Schema.of(id=int, amount=float, currency=str, tax=float)
    assert taxed.to_objects() == [{"id": 1, "amount": 10.0, "currency": "BRL", "tax": 5.0}]


def test_project_checks_the_declared_record() -> None:
    measurements: Relation[Any] = from_objects([Measurement(1, None), Measurement(2, 3.0)])
    widened = measurements.project(lambda m: Total(id=m.id, total=m.id))
    assert widened.schema == Schema.of(id=int, total=float)
    assert [type(total.total) for total in widened.to_objects()] == [float, float]
    kept = measurements.project(lambda m: Measurement(id=m.id, value=m.id * 0.5, label=m.label))
    assert str(kept.schema) == "[id: int64, value: float64?, label: string?]"
    assert rows(kept) == [Measurement(1, 0.5, None), Measurement(2, 1.0, None)]
    assert "nullable" in fails("RSC501", lambda: measurements.project(lambda m: Total(m.id, m.value))).message
    fails("RSC205", lambda: measurements.project(lambda m: Total(m.value, m.value)))
    fails("RSC205", lambda: measurements.project(lambda m: Total(m.id, m.label)))
    fails("RSC301", lambda: measurements.project(lambda m: Total(m.id, 1.0)))
    fails("RSC501", lambda: measurements.project(lambda m: m.id))
    fails("RSC501", lambda: measurements.project(lambda m: (m.id, m.value)))
    fails("RSC101", lambda: measurements.project(lambda m: {}))
    fails("RSC301", lambda: measurements.project(lambda m: {"id": 1}))


def test_select_orders_named_then_computed_columns() -> None:
    selected = purchases().select("currency", "id", gross=lambda p: p.amount * 2, big=lambda p: p.amount > 100)
    assert selected.schema == Schema.of(currency=str, id=int, gross=float, big=bool)
    assert selected.record_type is None
    assert rows(selected) == [
        {"currency": "BRL", "id": 1, "gross": 20.0, "big": False},
        {"currency": "BRL", "id": 3, "gross": 199.0, "big": False},
        {"currency": "USD", "id": 2, "gross": 500.0, "big": True},
    ]
    assert list(selected.to_objects()[0]) == ["currency", "id", "gross", "big"]


def test_select_creates_a_new_output_schema() -> None:
    reused = purchases().select("id", amount=lambda p: p.currency)
    assert reused.schema == Schema.of(id=int, amount=str)
    fails("RSC201", lambda: purchases().select("amout"))
    fails("RSC101", lambda: purchases().select("id", "id"))
    fails("RSC101", lambda: purchases().select("id", id=lambda p: p.amount))
    fails("RSC101", lambda: purchases().select())
    untyped: Relation[Any] = purchases()
    fails("RSC301", lambda: untyped.select(total=lambda p: p.amount + "x"))


def test_add_columns_appends_and_requires_new_names() -> None:
    taxed = purchases().add_columns(tax=lambda p: p.amount * 0.15, local=lambda p: p.currency == "BRL")
    assert taxed.schema == Schema.of(id=int, amount=float, currency=str, tax=float, local=bool)
    assert rows(taxed)[0] == {"id": 1, "amount": 10.0, "currency": "BRL", "tax": 1.5, "local": True}
    fails("RSC203", lambda: purchases().add_columns(amount=lambda p: p.amount))
    assert purchases().add_columns().schema == PURCHASE_SCHEMA


def test_computed_columns_read_the_input_not_each_other() -> None:
    untyped: Relation[Any] = purchases()
    fails("RSC201", lambda: untyped.add_columns(gross=lambda p: p.amount * 2, tax=lambda p: p.gross * 0.15))
    two_steps = untyped.add_columns(gross=lambda p: p.amount * 2).add_columns(tax=lambda p: p["gross"] * 0.5)
    assert rows(two_steps.select("id", "tax")) == [{"id": p.id, "tax": p.amount} for p in PURCHASES]
    swapped = untyped.replace_columns(id=lambda p: p.amount, amount=lambda p: p.id)
    assert rows(swapped.select("id", "amount")) == [{"id": p.amount, "amount": p.id} for p in PURCHASES]


def test_replace_columns_keeps_positions_and_may_change_types() -> None:
    replaced = purchases().replace_columns(amount=lambda p: p.amount > 100, id=lambda p: p.id * 10)
    assert replaced.schema == Schema.of(id=int, amount=bool, currency=str)
    assert rows(replaced)[0] == {"id": 10, "amount": False, "currency": "BRL"}
    fails("RSC201", lambda: purchases().replace_columns(tax=lambda p: p.amount))


def test_drop_removes_existing_columns() -> None:
    assert purchases().drop("amount").schema == Schema.of(id=int, currency=str)
    assert rows(purchases().drop("amount", "id")) == [{"currency": "BRL"}, {"currency": "BRL"}, {"currency": "USD"}]
    assert purchases().drop().schema == PURCHASE_SCHEMA
    fails("RSC201", lambda: purchases().drop("tax"))
    fails("RSC101", lambda: purchases().drop("id", "id"))
    fails("RSC101", lambda: purchases().drop("id", "amount", "currency"))


def test_rename_is_simultaneous_and_moves_the_data() -> None:
    renamed = purchases().rename({"amount": "total"})
    assert renamed.schema == Schema.of(id=int, total=float, currency=str)
    assert rows(renamed)[0] == {"id": 1, "total": 10.0, "currency": "BRL"}
    swapped = purchases().rename({"id": "amount", "amount": "id"})
    assert swapped.schema == Schema.of(amount=int, id=float, currency=str)
    assert rows(swapped)[0] == {"amount": 1, "id": 10.0, "currency": "BRL"}
    fails("RSC101", lambda: purchases().rename({"amount": "id"}))
    fails("RSC201", lambda: purchases().rename({"tax": "vat"}))


def test_as_type_requires_exactly_the_fields_and_normalizes_order() -> None:
    reordered = purchases().select("amount", "currency", "id").as_type(Purchase)
    assert (reordered.schema, reordered.record_type) == (PURCHASE_SCHEMA, Purchase)
    assert rows(reordered) == PURCHASES
    assert rows(purchases().as_type(PurchaseTuple)) == [PurchaseTuple(p.id, p.amount, p.currency) for p in PURCHASES]
    as_dicts = purchases().select("currency", "id", "amount").as_type(PurchaseDict)
    assert as_dicts.record_type is PurchaseDict
    assert list(as_dicts.to_objects()[0]) == ["id", "amount", "currency"]
    fails("RSC201", lambda: purchases().select("id").as_type(Purchase))
    fails("RSC201", lambda: purchases().as_type(Total))
    fails("RSC203", lambda: purchases().add_columns(tax=lambda p: p.amount).as_type(Purchase))
    fails("RSC501", lambda: purchases().as_type(dict))


def test_as_type_checks_field_types() -> None:
    measurements = from_objects([Measurement(1, 2.0), Measurement(2, None)])
    fails("RSC501", lambda: measurements.select("id", total=lambda m: m.value).as_type(Total))
    fails("RSC205", lambda: purchases().select("id", total=lambda p: p.currency).as_type(Total))
    fails("RSC205", lambda: purchases().select(id=lambda p: p.amount, total=lambda p: p.amount).as_type(Total))
    widened = purchases().select("id", total=lambda p: p.id * 2).as_type(Total)
    assert rows(widened) == [Total(1, 2.0), Total(2, 4.0), Total(3, 6.0)]
    assert all(type(total.total) is float for total in widened.to_objects())
    relaxed = purchases().select("id", value=lambda p: p.amount, label=lambda p: p.currency).as_type(Measurement)
    assert str(relaxed.schema) == "[id: int64, value: float64?, label: string?]"
    assert rows(relaxed)[0] == Measurement(1, 10.0, "BRL")


def test_require_asserts_a_schema_predicate() -> None:
    relation = purchases()
    assert relation.require(Has("amount", float)) is relation
    exactly = And(Exact(schema_of(Purchase)), ExactOrdered(schema_of(PurchaseTuple)), Lacks("tax"))
    assert relation.require(exactly) is relation
    assert relation.require(Contains(Schema.of(currency=str, id=int))) is relation
    fails("RSC203", lambda: relation.require(Lacks("amount")))
    fails("RSC201", lambda: relation.require(Has("tax", float)))
    mismatch = fails("RSC205", lambda: relation.require(Has("amount", int)))
    assert "does not satisfy Has('amount', int64): field 'amount' is float64 and int64" in mismatch.message
    unordered = Exact(Schema.of(amount=float, id=int, currency=str))
    assert repr(unordered) == "Exact(shape=Schema[amount: float64, id: int64, currency: string])"
    assert relation.require(unordered) is relation
    fails("RSC203", lambda: relation.require(Exact(Schema.of(id=int, amount=float))))
    reordered = relation.select("amount", "id", "currency")
    fails("RSC206", lambda: reordered.require(ExactOrdered(schema_of(Purchase))))


def test_the_specification_walkthrough() -> None:
    relation = from_objects(PURCHASES, schema=Purchase)
    q1 = relation.filter(lambda p: p.amount > 50.0)
    q2 = q1.select("id", gross=lambda p: p.amount)
    q3 = q2.add_columns(tax=lambda p: p["gross"] * 0.5)
    q4 = q3.replace_columns(gross=lambda p: p["gross"] + p["tax"])
    q5 = q4.drop("tax").rename({"gross": "total"})
    assert [str(q.schema) for q in (q2, q3, q4, q5)] == [
        "[id: int64, gross: float64]",
        "[id: int64, gross: float64, tax: float64]",
        "[id: int64, gross: float64, tax: float64]",
        "[id: int64, total: float64]",
    ]
    assert rows(q5.as_type(Total)) == [Total(2, 375.0), Total(3, 149.25)]


# Immutability and laziness


def test_operations_never_change_their_input() -> None:
    relation = purchases()
    table = relation.to_ibis()
    derived = [
        relation.filter(lambda p: p.amount > 50),
        relation.project(lambda p: Total(p.id, p.amount)),
        relation.select("id"),
        relation.add_columns(tax=lambda p: p.amount),
        relation.replace_columns(amount=lambda p: p.amount * 2),
        relation.drop("currency"),
        relation.rename({"id": "key"}),
        relation.as_type(PurchaseTuple),
    ]
    assert all(other is not relation for other in derived)
    assert relation.to_ibis() is table
    assert (relation.schema, relation.record_type) == (PURCHASE_SCHEMA, Purchase)
    assert rows(relation) == PURCHASES
    assert [len(other.to_objects()) for other in derived] == [2, 3, 3, 3, 3, 3, 3, 3]


def test_a_query_is_built_without_a_backend() -> None:
    """An unbound table cannot execute, so building the whole pipeline proves nothing ran."""
    unbound = ibis.table({"id": "int64", "amount": "float64", "currency": "string"}, name="purchases")
    query = (
        from_ibis(unbound, schema=Purchase, assume_non_null=True)
        .filter(lambda p: p.amount > 50)
        .select("id", gross=lambda p: p.amount)
        .add_columns(tax=lambda p: p["gross"] * 0.15)
        .replace_columns(gross=lambda p: p["gross"] + p["tax"])
        .drop("tax")
        .rename({"gross": "total"})
        .as_type(Total)
        .project(lambda t: TotalTuple(t.id, t.total))
    )
    assert (query.schema, query.record_type) == (Schema.of(id=int, total=float), TotalTuple)
    sql = ibis.to_sql(query.to_ibis(), dialect="duckdb")
    assert '"purchases"' in sql and '"total"' in sql
    with pytest.raises(ExecutionError) as error:
        query.to_objects()
    assert error.value.code == "RSC701"
    assert isinstance(error.value.__cause__, IbisError)


def test_only_to_objects_executes(monkeypatch: pytest.MonkeyPatch) -> None:
    executions: list[Any] = []
    execute = IbisRuntime.rows

    def spy(runtime: IbisRuntime, table: Any) -> list[dict[str, Any]]:
        executions.append(table)
        return execute(runtime, table)

    monkeypatch.setattr(IbisRuntime, "rows", spy)
    query = purchases().filter(lambda p: p.amount > 50).rename({"amount": "total"}).drop("currency").as_type(Total)
    assert repr(query) == "Relation[Total][id: int64, total: float64]"
    assert query.to_ibis() is not None
    assert executions == []
    assert len(query.to_objects()) == 2
    assert len(executions) == 1


# Materialization


def test_objects_are_built_by_their_constructors() -> None:
    @dataclass(frozen=True)
    class Positive:
        id: int
        amount: float

        def __post_init__(self) -> None:
            if self.amount > 100:
                raise ValueError("too expensive")

    cheap = purchases().filter(lambda p: p.amount <= 100).drop("currency").as_type(Positive)
    assert [type(row) for row in cheap.to_objects()] == [Positive, Positive]
    with pytest.raises(ValueError, match="too expensive"):
        purchases().drop("currency").as_type(Positive).to_objects()


def test_materialized_objects_are_detached_values() -> None:
    relation = purchases()
    first, second = relation.to_objects(), relation.to_objects()
    assert first == second and first is not second
    dicts = relation.select("id").to_objects()
    dicts[0]["id"] = -1
    assert -1 not in [row["id"] for row in relation.select("id").to_objects()]


def test_a_null_in_a_non_nullable_field_is_a_conformance_error() -> None:
    table = memtable(id=[1, 2], total=[1.5, None])
    trusted = from_ibis(table, schema=Total, assume_non_null=True)
    assert trusted.schema == Schema.of(id=int, total=float)
    assert "total" in fails("RSC601", trusted.to_objects).message
    assert rows(trusted.filter(lambda t: t.id == 1)) == [Total(1, 1.5)]


# Interop


def test_to_ibis_exposes_the_expression() -> None:
    table = purchases().select("id", gross=lambda p: p.amount * 2).to_ibis()
    assert list(table.columns) == ["id", "gross"]
    assert table.gross.sum().to_pyarrow().as_py() == 719.0


def test_from_ibis_without_a_schema_reports_what_ibis_knows() -> None:
    relation = from_ibis(memtable(id=[1, 2], name=["a", None], ok=[True, False], x=[0.5, 1.5]))
    assert str(relation.schema) == "[id: int64?, name: string?, ok: bool?, x: float64?]"
    assert relation.record_type is None
    assert rows(relation.filter(lambda p: p["ok"]).select("id", "name")) == [{"id": 1, "name": "a"}]


def test_from_ibis_validates_a_declared_schema() -> None:
    table = memtable(total=[1.5, 2.5], id=[1, 2])
    assert rows(from_ibis(table, schema=Total, assume_non_null=True)) == [Total(1, 1.5), Total(2, 2.5)]
    assert "nullable" in fails("RSC501", lambda: from_ibis(table, schema=Total)).message
    fails("RSC201", lambda: from_ibis(table, schema=Purchase, assume_non_null=True))
    fails("RSC203", lambda: from_ibis(table.mutate(extra=table.id), schema=Total, assume_non_null=True))
    fails("RSC205", lambda: from_ibis(memtable(id=["a"], total=[1.5]), schema=Total, assume_non_null=True))
    nullable = from_ibis(memtable(id=[1, 2], value=[None, 0.5], label=["x", None]))
    measured = nullable.replace_columns(id=lambda p: coalesce(p["id"], 0)).as_type(Measurement)
    assert rows(measured) == [Measurement(1, None, "x"), Measurement(2, 0.5, None)]


def test_from_ibis_rejects_types_outside_the_vocabulary() -> None:
    narrow = pa.table({"id": pa.array([1], pa.int32()), "total": [1.0]})
    assert "int32" in fails("RSC101", lambda: from_ibis(ibis.memtable(narrow))).message
    fails("RSC101", lambda: from_ibis(memtable(id=[1], tags=[["a"]])))
    widened = from_ibis(ibis.memtable(narrow).cast({"id": "int64"}), schema=Total, assume_non_null=True)
    assert rows(widened) == [Total(1, 1.0)]


def test_relations_round_trip_through_ibis() -> None:
    relation = purchases().filter(lambda p: p.amount > 50)
    assert rows(from_ibis(relation.to_ibis(), schema=Purchase, assume_non_null=True)) == rows(relation)


def test_a_relation_that_disagrees_with_ibis_cannot_be_built() -> None:
    runtime, table = IbisRuntime(), purchases().to_ibis()
    assert Relation(runtime, table, PURCHASE_SCHEMA, shape_of(Purchase)).schema == PURCHASE_SCHEMA
    for wrong in (
        Schema.of(id=int, amount=int, currency=str),
        Schema.of(id=int, total=float, currency=str),
        Schema.of(amount=float, id=int, currency=str),
        Schema.of(id=int, amount=float),
    ):
        with pytest.raises(ConformanceError, match="RSC601: the runtime produced"):
            Relation(runtime, table, wrong)
    fails("RSC101", lambda: Relation(runtime, table, Schema(())))
    fails("RSC501", lambda: Relation(runtime, table, PURCHASE_SCHEMA, shape_of(Total)))


def test_repr_shows_the_record_and_schema() -> None:
    assert repr(purchases()) == "Relation[Purchase][id: int64, amount: float64, currency: string]"
    assert repr(purchases().select("id")) == "Relation[DynamicRow][id: int64]"
