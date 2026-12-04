"""Symbolic expressions: derived types, computed values, and what is refused.

A type checker sees row lambdas receive plain records, so it accepts Python
that cannot be translated to a query. Those cases must fail when the query is
built; none may silently produce a different query.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

import pytest

from saqala import (
    ExpressionError,
    Relation,
    SaqalaError,
    UnknownFieldError,
    cast,
    coalesce,
    from_objects,
    is_not_null,
    is_null,
    lit,
    not_,
)


@dataclass(frozen=True)
class Item:
    id: int
    qty: int
    price: float
    name: str
    ok: bool
    discount: float | None
    note: str | None

    @property
    def total(self) -> float:
        return self.price * self.qty

    def scaled(self, factor: float) -> float:
        return self.total * factor


ITEMS = [
    Item(1, 2, 10.0, "pen", True, None, None),
    Item(2, 0, 2.5, "ink", False, 0.5, "x"),
    Item(3, 7, 1.0, "cap", True, 0.0, None),
]


def items() -> Relation[Item]:
    return from_objects(ITEMS)


def untyped() -> Any:
    """The same relation as untyped code sees it, for queries a type checker would reject."""
    return from_objects(ITEMS)


unchecked_lit: Any = lit


def column(expression: Callable[[Any], object]) -> tuple[str, list[Any]]:
    """Type and values (in id order) of one computed column."""
    relation = untyped().select("id", value=expression)
    rows = sorted(relation.to_objects(), key=lambda row: row["id"])
    return str(relation.schema["value"].type), [row["value"] for row in rows]


PURE_PYTHON: list[tuple[Callable[[Item], object], str]] = [
    (lambda p: p.qty + 1, "int64"),
    (lambda p: p.qty - p.id, "int64"),
    (lambda p: p.qty * p.id, "int64"),
    (lambda p: -p.qty, "int64"),
    (lambda p: 2 * p.qty - 1, "int64"),
    (lambda p: p.qty / p.id, "float64"),
    (lambda p: 10 / p.id, "float64"),
    (lambda p: p.price * p.qty, "float64"),
    (lambda p: 1 - p.price, "float64"),
    (lambda p: -p.price / 4, "float64"),
    (lambda p: (p.price + p.qty) * (p.id - 0.5), "float64"),
    (lambda p: p.name + "!", "string"),
    (lambda p: "<" + p.name + ">", "string"),
    (lambda p: p.price > 2, "bool"),
    (lambda p: p.qty >= p.id, "bool"),
    (lambda p: 2 <= p.qty, "bool"),
    (lambda p: p.qty == p.id, "bool"),
    (lambda p: p.name != "ink", "bool"),
    (lambda p: p.name < "d", "bool"),
    (lambda p: p.ok != (p.qty > 1), "bool"),
    (lambda p: (p.price > 2) & p.ok, "bool"),
    (lambda p: (p.price > 2) | p.ok, "bool"),
    (lambda p: p.ok & True, "bool"),
    (lambda p: False | p.ok, "bool"),
    (lambda p: p.total, "float64"),
    (lambda p: p.scaled(0.5) + 1, "float64"),
]


@pytest.mark.parametrize(("expression", "expected_type"), PURE_PYTHON)
def test_a_lambda_means_the_same_on_a_record_and_in_a_query(
    expression: Callable[[Item], object], expected_type: str
) -> None:
    derived, values = column(expression)
    assert derived == expected_type
    assert values == [expression(item) for item in ITEMS]
    assert [type(value) for value in values] == [type(expression(item)) for item in ITEMS]


@pytest.mark.parametrize(
    ("expression", "expected_type", "expected"),
    [
        (lambda p: p.price + p.discount, "float64?", [None, 3.0, 1.0]),
        (lambda p: p.discount > 0.1, "bool?", [None, True, False]),
        (lambda p: p.note + "!", "string?", [None, "x!", None]),
        (lambda p: (p.discount > 0.1) & p.ok, "bool?", [None, False, False]),
        (lambda p: is_null(p.discount), "bool", [True, False, False]),
        (lambda p: is_not_null(p.note), "bool", [False, True, False]),
        (lambda p: is_null(p.price), "bool", [False, False, False]),
        (lambda p: coalesce(p.discount, 0.25), "float64", [0.25, 0.5, 0.0]),
        (lambda p: coalesce(p.discount, p.qty), "float64", [2.0, 0.5, 0.0]),
        (lambda p: coalesce(p.note, p.name), "string", ["pen", "x", "cap"]),
        (lambda p: coalesce(p.discount, p.discount), "float64?", [None, 0.5, 0.0]),
        (lambda p: not_(p.ok), "bool", [False, True, False]),
        (lambda p: not_(p.discount > 0.1), "bool?", [None, False, True]),
        (lambda p: ~(p.qty > 1), "bool", [False, True, False]),
        (lambda p: cast(p.qty, float), "float64", [2.0, 0.0, 7.0]),
        (lambda p: cast(p.ok, int), "int64", [1, 0, 1]),
        (lambda p: cast(p.id, str), "string", ["1", "2", "3"]),
        (lambda p: cast(p.price, float), "float64", [10.0, 2.5, 1.0]),
        (lambda p: cast(p.discount, float), "float64?", [None, 0.5, 0.0]),
        (lambda p: lit(5), "int64", [5, 5, 5]),
        (lambda p: lit(1.5), "float64", [1.5, 1.5, 1.5]),
        (lambda p: lit("x"), "string", ["x", "x", "x"]),
        (lambda p: lit(True), "bool", [True, True, True]),
        (lambda p: lit(2) * 3 + p.id, "int64", [7, 8, 9]),
        (lambda p: 1 / p.qty, "float64", [0.5, math.inf, 1 / 7]),
    ],
)
def test_helpers_and_nulls(expression: Callable[[Any], object], expected_type: str, expected: list[object]) -> None:
    derived, values = column(expression)
    assert (derived, values) == (expected_type, expected)
    assert [type(value) for value in values] == [type(value) for value in expected]


PYTHON_ONLY_CONTROL_FLOW: list[Callable[[Item], object]] = [
    lambda p: p.price > 1 and p.ok,
    lambda p: p.ok or p.price > 1,
    lambda p: not p.ok,
    lambda p: p.price if p.ok else 0.0,
    lambda p: 1 < p.qty < 5,
    lambda p: p.name in ("pen", "ink"),
    lambda p: bool(p.ok),
    lambda p: all([p.ok]),
    lambda p: max(p.price, 1.0),
]


@pytest.mark.parametrize("expression", PYTHON_ONLY_CONTROL_FLOW)
def test_truth_tests_are_refused(expression: Callable[[Item], object]) -> None:
    with pytest.raises(ExpressionError) as error:
        items().select(value=expression)
    assert error.value.code == "RSC302"


IDENTITY_TESTS: list[Callable[[Item], object]] = [
    lambda p: p.note is None,
    lambda p: p.note is not None,
    lambda p: p.discount if p.discount is not None else 0.0,
    lambda p: (p.note is None) | p.ok,
    lambda p: [p.discount is None for _ in range(1)][0] | p.ok,
    lambda p: (lambda: p.discount is None)() | p.ok,
]


@pytest.mark.parametrize("expression", IDENTITY_TESTS)
def test_identity_tests_are_refused(expression: Callable[[Item], object]) -> None:
    """`x is None` is constant False on a symbolic value and would rewrite the query silently."""
    with pytest.raises(ExpressionError) as error:
        items().select(value=expression)
    assert error.value.code == "RSC302"
    assert "is_null" in error.value.message


@dataclass(frozen=True)
class Labelled:
    """A record whose own members narrow a nullable field the way plain Python does."""

    id: int
    note: str | None

    @property
    def label(self) -> str:
        return "none" if self.note is None else self.note

    @property
    def text(self) -> str:
        return self.note if isinstance(self.note, str) else "none"

    def described(self, default: str) -> str:
        match self.note:
            case str() as note:
                return note
            case _:
                return default

    def tagged(self, tag: str) -> str:
        return coalesce(self.note, "none") + tag


TYPE_TESTS: list[Callable[[Labelled], object]] = [
    lambda p: p.note if isinstance(p.note, str) else "none",
    lambda p: p.label,
    lambda p: p.text,
    lambda p: p.described("none"),
]


@pytest.mark.parametrize("expression", TYPE_TESTS)
def test_type_tests_are_refused(expression: Callable[[Labelled], object]) -> None:
    """Narrowing a nullable field is well typed and always false on a symbolic value."""
    relation = from_objects([Labelled(1, None), Labelled(2, "x")])
    assert [expression(record) for record in relation.to_objects()] == ["none", "x"]
    with pytest.raises(ExpressionError) as error:
        relation.select(value=expression)
    assert error.value.code == "RSC302"


def test_record_members_without_python_tests_are_translated() -> None:
    relation = from_objects([Labelled(1, None), Labelled(2, "x")])
    tagged = relation.select("id", value=lambda p: p.tagged("!"))
    assert sorted(row["value"] for row in tagged.to_objects()) == ["none!", "x!"]


UNSUPPORTED_BUT_WELL_TYPED: list[Callable[[Item], object]] = [
    lambda p: p.qty // 2,
    lambda p: p.qty % 2,
    lambda p: p.qty**2,
    lambda p: 2**p.qty,
    lambda p: 7 // p.qty,
    lambda p: p.name.upper(),
    lambda p: p.price.is_integer(),
    lambda p: p.qty.bit_length(),
    lambda p: f"{p.name}!",
    lambda p: str(p.id),
    lambda p: "%s" % p.name,
]


@pytest.mark.parametrize("expression", UNSUPPORTED_BUT_WELL_TYPED)
def test_operations_outside_the_certified_subset_are_refused(expression: Callable[[Item], object]) -> None:
    with pytest.raises(ExpressionError) as error:
        items().select(value=expression)
    assert error.value.code == "RSC301"


OTHER_PYTHON: list[Callable[[Item], object]] = [
    lambda p: abs(p.price),
    lambda p: round(p.price),
    lambda p: int(p.price),
    lambda p: float(p.qty),
    lambda p: len(p.name),
    lambda p: math.floor(p.price),
    lambda p: math.sqrt(p.price),
    lambda p: {p.id: 1},
    lambda p: p.name[0],
    lambda p: p.name.startswith("p"),
    lambda p: sorted([p.price, 1.0])[0],
    lambda p: p.price.real,
]


@pytest.mark.parametrize("expression", OTHER_PYTHON)
def test_any_other_python_fails_loudly(expression: Callable[[Item], object]) -> None:
    with pytest.raises((SaqalaError, TypeError)):
        items().select(value=expression)


@pytest.mark.parametrize(
    "expression",
    [
        lambda p: p.name + 1,
        lambda p: p.ok + 1,
        lambda p: p.ok * p.price,
        lambda p: p.name - p.name,
        lambda p: -p.name,
        lambda p: -p.ok,
        lambda p: p.name > 1,
        lambda p: p.ok < p.ok,
        lambda p: p.ok == 1,
        lambda p: p.price & p.ok,
        lambda p: p.qty | p.qty,
        lambda p: ~p.qty,
        lambda p: not_(p.price),
        lambda p: coalesce(p.name, 1),
        lambda p: coalesce(p.ok, 1),
        lambda p: cast(p.name, int),
        lambda p: cast(p.price, int),
        lambda p: cast(p.price, str),
        lambda p: cast(p.qty, bool),
        lambda p: p.discount == None,  # noqa: E711
        lambda p: p.discount != None,  # noqa: E711
        lambda p: coalesce(None, p.price),
        lambda p: p.id + 2**63,
        lambda p: p.price + [1.0],
        lambda p: unchecked_lit(None),
        lambda p: unchecked_lit(b"x"),
    ],
)
def test_ill_typed_expressions_are_refused(expression: Callable[[Any], object]) -> None:
    with pytest.raises(ExpressionError) as error:
        untyped().select(value=expression)
    assert error.value.code == "RSC301"


@pytest.mark.parametrize("constant", [1, 1.5, "x", True, None, [1], (1, 2)])
def test_bare_constants_are_refused(constant: object) -> None:
    """A lambda that ignores its row usually lost its expression to Python semantics."""
    builds: list[Callable[[], object]] = [
        lambda: untyped().select(value=lambda p: constant),
        lambda: untyped().add_columns(value=lambda p: constant),
        lambda: untyped().replace_columns(price=lambda p: constant),
        lambda: untyped().filter(lambda p: constant),
    ]
    for build in builds:
        with pytest.raises(ExpressionError) as error:
            build()
        assert error.value.code == "RSC301"
        assert "lit()" in error.value.message


def test_a_filter_predicate_must_be_boolean() -> None:
    for predicate in (lambda p: p.price, lambda p: p.price + 1.0, lambda p: p.name, lambda p: lit(1)):
        with pytest.raises(ExpressionError) as error:
            untyped().filter(predicate)
        assert error.value.code == "RSC301"
        assert "Boolean" in error.value.message


def capture_row(relation: Relation[Any]) -> Any:
    captured: list[Any] = []

    def spy(row: Any) -> Any:
        captured.append(row)
        return row.ok

    relation.filter(spy)
    return captured[0]


def test_expressions_cannot_cross_relations() -> None:
    foreign = capture_row(items())
    relation = untyped()
    builds: list[Callable[[], object]] = [
        lambda: relation.filter(lambda p: foreign.price > 1),
        lambda: relation.filter(lambda p: p.price > foreign.price),
        lambda: relation.select(value=lambda p: foreign.price),
        lambda: relation.select(value=lambda p: coalesce(p.discount, foreign.price)),
        lambda: relation.project(lambda p: Pair(foreign.id, p.price)),
    ]
    for build in builds:
        with pytest.raises(ExpressionError) as error:
            build()
        assert error.value.code == "RSC302"


def test_a_row_does_not_outlive_its_operation() -> None:
    relation = untyped()
    earlier = capture_row(relation)
    with pytest.raises(ExpressionError) as error:
        relation.filter(lambda p: earlier.price > p.price)
    assert error.value.code == "RSC302"


class Pair(NamedTuple):
    id: int
    price: float


def test_a_row_behaves_like_its_record() -> None:
    row = capture_row(items())
    assert repr(row) == "Row[id, qty, price, name, ok, discount, note]"
    assert repr(row.price) == "Expr[float64]" and repr(row["discount"]) == "Expr[float64?]"
    assert row.keys() == ["id", "qty", "price", "name", "ok", "discount", "note"]
    assert len(row) == 7
    assert repr(row.total) == "Expr[float64]" and repr(row.scaled(2)) == "Expr[float64]"
    accesses: list[Callable[[], object]] = [
        lambda: row.amuont,
        lambda: row["amuont"],
        lambda: row[0],
        lambda: row._private,
    ]
    for access in accesses:
        with pytest.raises(UnknownFieldError) as error:
            access()
        assert error.value.code == "RSC201"
    assert not hasattr(row, "amuont")
    with pytest.raises(ExpressionError):
        bool(row)


def test_a_namedtuple_row_supports_positions_and_unpacking() -> None:
    pairs = from_objects([Pair(1, 2.0), Pair(2, 4.0)])

    def swap_sign(row: Pair) -> Pair:
        identifier, price = row
        return Pair(identifier, -price + row[1] * 0)

    assert sorted(pairs.project(swap_sign).to_objects()) == [Pair(1, -2.0), Pair(2, -4.0)]
    assert sorted(pairs.project(lambda p: Pair(*p)).to_objects()) == [Pair(1, 2.0), Pair(2, 4.0)]
    assert sorted(pairs.project(lambda p: Pair(p[0] + 1, p[-1])).to_objects()) == [Pair(2, 2.0), Pair(3, 4.0)]


def test_an_expression_is_not_a_python_value() -> None:
    price = capture_row(items()).price
    for misuse in (lambda: bool(price), lambda: str(price), lambda: f"{price}", lambda: hash(price), lambda: {price}):
        with pytest.raises((ExpressionError, TypeError)):
            misuse()
    assert not hasattr(price, "upper")
