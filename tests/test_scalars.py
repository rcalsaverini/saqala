"""The scalar vocabulary and the typing rules of scalar operators."""

from __future__ import annotations

from typing import Annotated, Optional

import pytest

from saqala import ExpressionError, ScalarKind, ScalarType, SchemaError
from saqala.domain.scalars import (
    INT64_MAX,
    INT64_MIN,
    arithmetic,
    cast_result,
    comparison,
    fits,
    logical,
    scalar_of,
    scalar_of_value,
    unify,
)

BOOL = ScalarType(ScalarKind.BOOL)
INT = ScalarType(ScalarKind.INT64)
FLOAT = ScalarType(ScalarKind.FLOAT64)
STRING = ScalarType(ScalarKind.STRING)
ALL = (BOOL, INT, FLOAT, STRING)


def nullable(scalar: ScalarType) -> ScalarType:
    return scalar.with_nullable(True)


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        (bool, BOOL),
        (int, INT),
        (float, FLOAT),
        (str, STRING),
        (int | None, nullable(INT)),
        (Optional[str], nullable(STRING)),  # noqa: UP045
        (Annotated[float, "meters"], FLOAT),
        (Annotated[float | None, "meters"], nullable(FLOAT)),
        (nullable(BOOL), nullable(BOOL)),
    ],
)
def test_annotations_map_to_scalars(annotation: object, expected: ScalarType) -> None:
    assert scalar_of(annotation) == expected


@pytest.mark.parametrize("annotation", [bytes, list[int], int | str, object, None, type(None), "int", complex])
def test_unsupported_annotations_are_rejected(annotation: object) -> None:
    with pytest.raises(SchemaError) as error:
        scalar_of(annotation)
    assert error.value.code == "RSC101"


def test_nullable_is_displayed_with_a_question_mark() -> None:
    assert (str(FLOAT), str(nullable(FLOAT))) == ("float64", "float64?")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(True, BOOL), (0, INT), (INT64_MAX, INT), (INT64_MIN, INT), (1.5, FLOAT), ("x", STRING)],
)
def test_literal_types(value: object, expected: ScalarType) -> None:
    assert scalar_of_value(value) == expected


@pytest.mark.parametrize("value", [None, INT64_MAX + 1, INT64_MIN - 1, b"x", [1], 1j])
def test_unsupported_literals_are_rejected(value: object) -> None:
    with pytest.raises(ExpressionError) as error:
        scalar_of_value(value)
    assert error.value.code == "RSC301"


@pytest.mark.parametrize(
    ("symbol", "left", "right", "expected"),
    [
        ("+", INT, INT, INT),
        ("-", INT, INT, INT),
        ("*", INT, INT, INT),
        ("/", INT, INT, FLOAT),
        ("+", INT, FLOAT, FLOAT),
        ("*", FLOAT, INT, FLOAT),
        ("/", FLOAT, FLOAT, FLOAT),
        ("+", STRING, STRING, STRING),
        ("+", nullable(INT), INT, nullable(INT)),
        ("*", FLOAT, nullable(INT), nullable(FLOAT)),
        ("+", STRING, nullable(STRING), nullable(STRING)),
    ],
)
def test_arithmetic_result(symbol: str, left: ScalarType, right: ScalarType, expected: ScalarType) -> None:
    assert arithmetic(symbol, left, right) == expected


@pytest.mark.parametrize(
    ("symbol", "left", "right"),
    [
        ("+", BOOL, BOOL),
        ("+", BOOL, INT),
        ("*", INT, BOOL),
        ("-", STRING, STRING),
        ("*", STRING, INT),
        ("+", STRING, INT),
        ("/", STRING, STRING),
    ],
)
def test_arithmetic_rejects(symbol: str, left: ScalarType, right: ScalarType) -> None:
    with pytest.raises(ExpressionError) as error:
        arithmetic(symbol, left, right)
    assert error.value.code == "RSC301"


def test_comparison_is_defined_for_numbers_and_equal_kinds() -> None:
    for symbol in ("==", "!=", "<", "<=", ">", ">="):
        assert comparison(symbol, INT, FLOAT) == BOOL
        assert comparison(symbol, STRING, STRING) == BOOL
        assert comparison(symbol, nullable(INT), INT) == nullable(BOOL)
    assert comparison("==", BOOL, BOOL) == BOOL
    assert comparison("!=", BOOL, nullable(BOOL)) == nullable(BOOL)


@pytest.mark.parametrize(
    ("symbol", "left", "right"),
    [("==", INT, STRING), ("<", STRING, FLOAT), ("==", BOOL, INT), ("<", BOOL, BOOL), (">=", BOOL, BOOL)],
)
def test_comparison_rejects(symbol: str, left: ScalarType, right: ScalarType) -> None:
    with pytest.raises(ExpressionError) as error:
        comparison(symbol, left, right)
    assert error.value.code == "RSC301"


def test_logical_operators_need_booleans() -> None:
    assert logical("&", BOOL, BOOL) == BOOL
    assert logical("|", BOOL, nullable(BOOL)) == nullable(BOOL)
    assert logical("~", nullable(BOOL)) == nullable(BOOL)
    for operands in ((INT, BOOL), (BOOL, STRING), (FLOAT,)):
        with pytest.raises(ExpressionError):
            logical("&", *operands)


def test_unify_finds_the_common_kind() -> None:
    assert unify(INT, INT) is ScalarKind.INT64
    assert unify(INT, FLOAT) is ScalarKind.FLOAT64
    assert unify(nullable(FLOAT), INT) is ScalarKind.FLOAT64
    for left, right in ((INT, STRING), (BOOL, INT), (STRING, FLOAT)):
        with pytest.raises(ExpressionError):
            unify(left, right)


def test_only_certified_casts_are_accepted() -> None:
    certified = {(INT, FLOAT), (BOOL, INT), (INT, STRING)} | {(scalar, scalar) for scalar in ALL}
    for source in ALL:
        for target in ALL:
            if (source, target) in certified:
                assert cast_result(source, target.kind) == target
                assert cast_result(nullable(source), target.kind) == nullable(target)
            else:
                with pytest.raises(ExpressionError):
                    cast_result(source, target.kind)


def test_fits_mirrors_what_a_record_constructor_accepts() -> None:
    for source in ALL:
        for target in ALL:
            expected = source == target or (source, target) == (INT, FLOAT)
            assert fits(source, target) is expected
            assert fits(source, nullable(target)) is expected
            assert fits(nullable(source), nullable(target)) is expected
            assert fits(nullable(source), target) is False
