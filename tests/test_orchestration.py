"""How the relation use cases drive a runtime, observed through a fake.

No query runs here. The cases pin down what is delegated and when, and that
the use cases fail closed when a runtime disagrees with the inferred schema or
returns values outside it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import pytest
from fakes import FakeRelation, FakeRuntime

from saqala import ExecutionError, Has, Relation, SaqalaError, ScalarKind, ScalarType, Schema, lit
from saqala.application.relation import adopt, ingest


@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str


@dataclass(frozen=True)
class Total:
    id: int
    total: float


@dataclass(frozen=True)
class Note:
    id: int
    text: str | None


PURCHASES = [Purchase(1, 10.0, "BRL"), Purchase(2, 250.0, "USD")]


def purchases(runtime: FakeRuntime) -> Relation[Any]:
    """Untyped on purpose: several cases build queries a type checker would reject."""
    return ingest(runtime, PURCHASES)


def fails(code: str, build: Callable[[], object]) -> SaqalaError:
    with pytest.raises(SaqalaError) as error:
        build()
    assert error.value.code == code, error.value
    return error.value


def test_nothing_executes_until_materialization() -> None:
    runtime = FakeRuntime(results=[{"id": 2, "total": 287.5}])
    query = (
        ingest(runtime, PURCHASES)
        .filter(lambda p: p.amount > 50)
        .select("id", gross=lambda p: p.amount)
        .add_columns(tax=lambda p: p["gross"] * 0.15)
        .replace_columns(gross=lambda p: p["gross"] + p["tax"])
        .drop("tax")
        .rename({"gross": "total"})
        .as_type(Total)
        .project(lambda t: Total(t.id, t.total * 1.0))
        .require(Has("total", float))
    )
    assert repr(query) == "Relation[Total][id: int64, total: float64]"
    assert query.schema == Schema.of(id=int, total=float)
    assert runtime.executions == 0
    assert query.to_objects() == [Total(2, 287.5)]
    assert runtime.executions == 1
    assert query.to_objects() == [Total(2, 287.5)]
    assert runtime.executions == 2


@pytest.mark.parametrize(
    ("operation", "delegated"),
    [
        (lambda r: r.filter(lambda p: p.amount > 50), ["filter"]),
        (lambda r: r.project(lambda p: Total(p.id, p.amount)), ["project"]),
        (lambda r: r.select("id", gross=lambda p: p.amount * 2), ["project"]),
        (lambda r: r.add_columns(tax=lambda p: p.amount * 0.15, flag=lambda p: lit(True)), ["project"]),
        (lambda r: r.replace_columns(amount=lambda p: p.amount > 1), ["project"]),
        (lambda r: r.drop("currency"), ["project"]),
        (lambda r: r.rename({"amount": "total", "id": "key"}), ["project"]),
        (lambda r: r.select("currency", "amount", "id").as_type(Purchase), ["project", "project"]),
        (lambda r: r.as_type(Purchase), []),
        (lambda r: r.require(Has("amount", float)), []),
        (lambda r: r.schema, []),
        (lambda r: r.to_ibis(), []),
    ],
)
def test_an_operation_delegates_one_expression(operation: Callable[[Relation[Any]], object], delegated: list[str]) -> None:
    runtime = FakeRuntime()
    relation = purchases(runtime)
    assert runtime.delegated == ["from_columns"]
    operation(relation)
    assert runtime.delegated == ["from_columns", *delegated]
    assert runtime.executions == 0


@pytest.mark.parametrize(
    ("code", "operation"),
    [
        ("RSC201", lambda r: r.select("amout")),
        ("RSC101", lambda r: r.drop("id", "amount", "currency")),
        ("RSC203", lambda r: r.add_columns(amount=lambda p: p.amount)),
        ("RSC201", lambda r: r.replace_columns(tax=lambda p: p.amount)),
        ("RSC101", lambda r: r.rename({"amount": "id"})),
        ("RSC301", lambda r: r.filter(lambda p: p.amount)),
        ("RSC301", lambda r: r.filter(lambda p: True)),
        ("RSC302", lambda r: r.filter(lambda p: p.amount > 1 and p.id > 1)),
        ("RSC301", lambda r: r.select(total=lambda p: p.amount + p.currency)),
        ("RSC205", lambda r: r.project(lambda p: Total(p.id, p.currency))),
        ("RSC201", lambda r: r.as_type(Total)),
        ("RSC201", lambda r: r.require(Has("tax", float))),
    ],
)
def test_a_refused_operation_delegates_nothing(code: str, operation: Callable[[Relation[Any]], object]) -> None:
    runtime = FakeRuntime()
    relation = purchases(runtime)
    fails(code, lambda: operation(relation))
    assert runtime.delegated == ["from_columns"]
    assert runtime.executions == 0


def test_invalid_records_never_reach_the_runtime() -> None:
    runtime = FakeRuntime()
    records: list[Any] = [Purchase(1, 10.0, "BRL"), Total(2, 1.0)]
    fails("RSC501", lambda: ingest(runtime, records))
    fails("RSC502", lambda: ingest(runtime, []))
    assert runtime.delegated == []


@pytest.mark.parametrize("reported", [ScalarType(ScalarKind.INT64), ScalarType(ScalarKind.STRING, True), None])
def test_a_runtime_that_disagrees_with_the_inferred_schema_is_refused(reported: ScalarType | None) -> None:
    """Fail closed: a schema is only as good as the expression that carries it."""
    runtime = FakeRuntime(misreported={"gross": reported})
    relation = purchases(runtime)
    builds: list[Callable[[], object]] = [
        lambda: relation.select("id", gross=lambda p: p.amount),
        lambda: relation.add_columns(gross=lambda p: p.amount),
        lambda: relation.rename({"amount": "gross"}),
    ]
    for build in builds:
        error = fails("RSC601", build)
        assert "gross: float64" in error.message
        assert f"gross: {'blob' if reported is None else reported}" in error.message
    assert relation.select("id", net=lambda p: p.amount).schema == Schema.of(id=int, net=float)
    assert runtime.executions == 0


def test_nullability_is_decided_by_the_typing_rules_not_by_the_runtime() -> None:
    """Runtimes report most columns as nullable whatever they hold, so only names and kinds are compared."""
    runtime = FakeRuntime(misreported={"amount": ScalarType(ScalarKind.FLOAT64, nullable=True)})
    assert str(purchases(runtime).schema) == "[id: int64, amount: float64, currency: string]"


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ({"id": 1, "text": 5}, "row 1, field 'text': expected string?, got int 5"),
        ({"id": None, "text": "x"}, "row 1, field 'id': None in a non-nullable field"),
        ({"id": True, "text": "x"}, "row 1, field 'id': expected int64, got bool True"),
        ({"id": 1.0, "text": "x"}, "row 1, field 'id': expected int64, got float 1.0"),
        ({"id": 2**63, "text": "x"}, "row 1, field 'id': 9223372036854775808 does not fit in int64"),
        ({"id": 1}, "row 1 has fields ['id']"),
        ({"id": 1, "text": "x", "extra": 0}, "row 1 has fields ['extra', 'id', 'text']"),
    ],
)
def test_materialized_values_must_belong_to_the_schema(row: Mapping[str, object], problem: str) -> None:
    runtime = FakeRuntime(results=[{"id": 0, "text": None}, row])
    relation = ingest(runtime, [Note(0, None)])
    assert problem in fails("RSC601", relation.to_objects).message
    assert problem in fails("RSC601", relation.select("id", "text").to_objects).message


def test_materialized_values_are_normalized_before_records_are_built() -> None:
    runtime = FakeRuntime(results=[{"total": 3, "id": 1}])
    relation = ingest(runtime, [Total(1, 1.0)])
    (total,) = relation.to_objects()
    assert total == Total(1, 3.0) and type(total.total) is float
    (row,) = relation.select("total", "id").to_objects()
    assert list(row.items()) == [("total", 3.0), ("id", 1)]


def test_an_execution_failure_reaches_the_caller_with_its_cause() -> None:
    runtime = FakeRuntime()
    derived = purchases(runtime).select("id")
    with pytest.raises(ExecutionError) as error:
        derived.to_objects()
    assert error.value.code == "RSC701"
    assert isinstance(error.value.__cause__, NotImplementedError)
    assert runtime.executions == 1


def test_adopting_reads_metadata_only() -> None:
    runtime = FakeRuntime()
    nullable = ScalarType(ScalarKind.FLOAT64, nullable=True)
    source = FakeRelation((("total", nullable), ("id", ScalarType(ScalarKind.INT64))))
    assert str(adopt(runtime, source).schema) == "[total: float64?, id: int64]"
    assert "nullable" in fails("RSC501", lambda: adopt(runtime, source, Total)).message
    trusted = adopt(runtime, source, Total, assume_non_null=True)
    assert (trusted.schema, trusted.record_type) == (Schema.of(id=int, total=float), Total)
    fails("RSC201", lambda: adopt(runtime, source, Purchase, assume_non_null=True))
    assert runtime.executions == 0
    with pytest.raises(TypeError):
        adopt(runtime, object())


def test_a_column_outside_the_vocabulary_cannot_be_adopted() -> None:
    runtime = FakeRuntime(misreported={"payload": None})
    source = FakeRelation((("id", ScalarType(ScalarKind.INT64)), ("payload", ScalarType(ScalarKind.STRING))))
    error = fails("RSC101", lambda: adopt(runtime, source))
    assert "'payload'" in error.message and "blob" in error.message
