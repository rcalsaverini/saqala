"""The contract of the runtime port, run against the fake and against Ibis.

These cases cover what the relation use cases rely on without executing a
query: what a runtime reports about the expressions it builds. For every
certified operator the kind a runtime derives must be the kind the typing rules
derive; otherwise every relation built with it would be refused.

What a query returns is covered on DuckDB by `test_relation` and
`test_expressions`; the fake does not evaluate queries.
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest
from fakes import FakeRuntime

from saqala import ExpressionError, ScalarKind, ScalarType, Schema
from saqala.adapters.ibis_runtime import IbisRuntime
from saqala.application.ports import RelationRuntime
from saqala.domain.scalars import Operator, cast_result, operator_result, unify

KINDS = tuple(ScalarKind)
VALUES: dict[ScalarKind, list[object]] = {
    ScalarKind.BOOL: [True, False],
    ScalarKind.INT64: [1, 2],
    ScalarKind.FLOAT64: [0.5, 1.5],
    ScalarKind.STRING: ["a", "b"],
}
# Two columns of every kind, so that binary operators can combine any pair.
SCHEMA = Schema.of(
    **{f"{side}_{kind.value}": ScalarType(kind) for side in ("left", "right") for kind in KINDS},
)
COLUMNS = {field.name: VALUES[field.type.kind] for field in SCHEMA}


@pytest.fixture(params=[FakeRuntime, IbisRuntime], ids=["fake", "ibis"])
def runtime(request: pytest.FixtureRequest) -> RelationRuntime:
    created: RelationRuntime = request.param()
    return created


def described(runtime: RelationRuntime, relation: Any) -> list[tuple[str, ScalarKind | None]]:
    return [(column.name, column.type.kind if column.type else None) for column in runtime.describe(relation)]


def kind_of(runtime: RelationRuntime, relation: Any, expression: Any) -> ScalarKind | None:
    """Kind the runtime reports for one expression once it is a column."""
    return described(runtime, runtime.project(relation, [("out", expression)]))[0][1]


def test_a_source_has_exactly_the_declared_columns(runtime: RelationRuntime) -> None:
    expected = [(field.name, field.type.kind) for field in SCHEMA]
    assert described(runtime, runtime.from_columns(SCHEMA, COLUMNS)) == expected
    empty = runtime.from_columns(SCHEMA, {name: [] for name in SCHEMA.names})
    assert described(runtime, empty) == expected
    assert list(runtime.rows(empty)) == []


def test_a_source_returns_its_rows(runtime: RelationRuntime) -> None:
    schema = Schema.of(id=int, note=str | None, amount=float)
    relation = runtime.from_columns(schema, {"id": [1, 2], "note": [None, "x"], "amount": [0.5, 2.0]})
    rows = sorted((dict(row) for row in runtime.rows(relation)), key=lambda row: repr(row["id"]))
    assert rows == [{"id": 1, "note": None, "amount": 0.5}, {"id": 2, "note": "x", "amount": 2.0}]


@pytest.mark.parametrize("operator", list(Operator), ids=lambda operator: operator.name.lower())
def test_an_operator_has_the_kind_the_typing_rule_derives(runtime: RelationRuntime, operator: Operator) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    arity = 1 if operator in (Operator.NEGATE, Operator.NOT) else 2
    certified = 0
    for kinds in itertools.product(KINDS, repeat=arity):
        try:
            expected = operator_result(operator, *(ScalarType(kind) for kind in kinds))
        except ExpressionError:
            continue
        names = [f"{side}_{kind.value}" for side, kind in zip(("left", "right"), kinds)]
        expression = runtime.apply(operator, *(runtime.column(relation, name) for name in names))
        assert kind_of(runtime, relation, expression) is expected.kind, (operator, kinds)
        certified += 1
    assert certified, f"{operator} is certified for no operand kinds"


@pytest.mark.parametrize("operator", [Operator.ADD, Operator.DIVIDE, Operator.LESS, Operator.EQUAL])
def test_literals_combine_with_columns_like_columns(runtime: RelationRuntime, operator: Operator) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    for column, literal in itertools.product((ScalarKind.INT64, ScalarKind.FLOAT64), repeat=2):
        expected = operator_result(operator, ScalarType(column), ScalarType(literal))
        operands = runtime.column(relation, f"left_{column.value}"), runtime.literal(VALUES[literal][0], literal)
        assert kind_of(runtime, relation, runtime.apply(operator, *operands)) is expected.kind
        assert kind_of(runtime, relation, runtime.apply(operator, *reversed(operands))) is expected.kind


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.value)
def test_literals_tests_and_alternatives_have_the_declared_kind(runtime: RelationRuntime, kind: ScalarKind) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    column = runtime.column(relation, f"left_{kind.value}")
    literal = runtime.literal(VALUES[kind][0], kind)
    assert kind_of(runtime, relation, literal) is kind
    assert kind_of(runtime, relation, runtime.is_null(column)) is ScalarKind.BOOL
    assert kind_of(runtime, relation, runtime.coalesce(column, literal)) is unify(ScalarType(kind), ScalarType(kind))
    assert kind_of(runtime, relation, runtime.coalesce(column, runtime.column(relation, f"right_{kind.value}"))) is kind


def test_a_certified_cast_has_the_target_kind(runtime: RelationRuntime) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    certified = []
    for source, target in itertools.permutations(KINDS, 2):
        try:
            cast_result(ScalarType(source), target)
        except ExpressionError:
            continue
        expression = runtime.cast(runtime.column(relation, f"left_{source.value}"), target)
        assert kind_of(runtime, relation, expression) is target, (source, target)
        certified.append((source, target))
    assert len(certified) == 3


def test_a_projection_has_exactly_the_named_columns_in_order(runtime: RelationRuntime) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    text, number = runtime.column(relation, "left_string"), runtime.column(relation, "left_int64")
    projected = runtime.project(relation, [("b", text), ("a", number), ("again", text)])
    assert described(runtime, projected) == [
        ("b", ScalarKind.STRING),
        ("a", ScalarKind.INT64),
        ("again", ScalarKind.STRING),
    ]
    swapped = runtime.project(relation, [("left_string", number), ("left_int64", text)])
    assert described(runtime, swapped) == [("left_string", ScalarKind.INT64), ("left_int64", ScalarKind.STRING)]


def test_a_filter_keeps_the_columns(runtime: RelationRuntime) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    filtered = runtime.filter(relation, runtime.column(relation, "left_bool"))
    assert described(runtime, filtered) == described(runtime, relation)


def test_only_its_own_expressions_are_adopted(runtime: RelationRuntime) -> None:
    relation = runtime.from_columns(SCHEMA, COLUMNS)
    adopted = runtime.adopt(runtime.export(relation))
    assert described(runtime, adopted) == described(runtime, relation)
    for foreign in (object(), "purchases", [1, 2], None):
        with pytest.raises(TypeError):
            runtime.adopt(foreign)
