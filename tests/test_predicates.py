"""Schema predicates and three-valued entailment.

The solver is compared with a finite-model oracle: every schema over a small
universe of names and types is enumerated, and a proof must be PROVEN exactly
when all models of the evidence satisfy the goal, DISPROVEN exactly when none
does, and UNKNOWN otherwise.
"""

from __future__ import annotations

import functools
import itertools

import pytest

from saqala import (
    And,
    Contains,
    Exact,
    ExactOrdered,
    Facts,
    Field,
    Has,
    Lacks,
    Predicate,
    ScalarKind,
    ScalarType,
    Schema,
    SchemaError,
    Verdict,
)

INT = ScalarType(ScalarKind.INT64)
FLOAT = ScalarType(ScalarKind.FLOAT64)
MAYBE_INT = ScalarType(ScalarKind.INT64, nullable=True)

# The predicates below mention only `a`, `b` and `c` with INT and FLOAT. `d` and
# the nullable type stand for "any other name" and "any other type": without a
# name that no predicate mentions, `Lacks(c)` would wrongly close the universe.
NAMES = ("a", "b", "c", "d")
TYPES = (INT, FLOAT, MAYBE_INT)
UNIVERSE = [
    Schema(tuple(Field(name, kind) for name, kind in zip(chosen, kinds)))
    for size in range(len(NAMES) + 1)
    for chosen in itertools.permutations(NAMES, size)
    for kinds in itertools.product(TYPES, repeat=size)
]

A = Schema.of(a=int)
AB = Schema.of(a=int, b=float)
BA = Schema.of(b=float, a=int)
ATOMS: list[Predicate] = [
    Has("a", int),
    Has("a", float),
    Has("b", float),
    Lacks("a"),
    Lacks("b"),
    Lacks("c"),
    Contains(A),
    Contains(AB),
    Exact(A),
    Exact(AB),
    ExactOrdered(AB),
    ExactOrdered(BA),
    Exact(Schema(())),
]
PAIRS = [And(left, right) for left, right in itertools.combinations(ATOMS, 2)]


@functools.cache
def models(predicate: Predicate) -> frozenset[Schema]:
    return frozenset(schema for schema in UNIVERSE if predicate.check(schema))


def satisfiable(predicate: Predicate) -> bool:
    try:
        predicate.facts()
    except SchemaError as error:
        assert error.code == "RSC103"
        return False
    return True


def test_the_universe_is_exhaustive() -> None:
    assert len(UNIVERSE) == 1 + 4 * 3 + 12 * 9 + 24 * 27 + 24 * 81


def test_atomic_predicates_mean_what_they_say() -> None:
    wide = Schema.of(b=float, a=int, c=int)
    assert Has("a", int).check(wide) and not Has("a", float).check(wide)
    assert not Has("a", int).check(Schema.of(a=int | None))
    assert Lacks("d").check(wide) and not Lacks("a").check(wide)
    assert Contains(AB).check(wide) and Contains(AB).check(BA)
    assert Exact(AB).check(BA) and not Exact(AB).check(wide)
    assert ExactOrdered(AB).check(AB) and not ExactOrdered(AB).check(BA)
    assert And().check(wide)


def test_contradiction_is_detected_exactly_when_no_schema_satisfies_all_parts() -> None:
    for conjunction in PAIRS:
        left, right = conjunction.parts
        assert satisfiable(conjunction) is bool(models(left) & models(right)), conjunction


def test_conjunction_is_intersection() -> None:
    for conjunction in PAIRS:
        if satisfiable(conjunction):
            left, right = conjunction.parts
            assert models(conjunction) == models(left) & models(right), conjunction


def test_entailment_agrees_with_the_finite_model_oracle() -> None:
    predicates = [predicate for predicate in ATOMS + PAIRS if satisfiable(predicate)]
    checked = 0
    for evidence in predicates:
        allowed = models(evidence)
        for goal in predicates:
            satisfying = models(goal)
            if allowed <= satisfying:
                expected = Verdict.PROVEN
            elif not allowed & satisfying:
                expected = Verdict.DISPROVEN
            else:
                expected = Verdict.UNKNOWN
            assert goal.prove(evidence).verdict is expected, (evidence, goal)
            checked += 1
    assert checked > 2000


def test_a_concrete_schema_is_never_unknown() -> None:
    predicates = [predicate for predicate in ATOMS + PAIRS if satisfiable(predicate)]
    for schema in UNIVERSE[::7]:
        for predicate in predicates:
            proof = predicate.prove(schema)
            assert proof.verdict is (Verdict.PROVEN if schema in models(predicate) else Verdict.DISPROVEN)
            assert proof.proven is (schema in models(predicate))


def test_facts_of_a_schema_hold_only_for_that_schema() -> None:
    for schema in UNIVERSE[::25]:
        facts = Facts.of(schema)
        assert [other for other in UNIVERSE if facts.holds_for(other)] == [schema]


@pytest.mark.parametrize(
    ("evidence", "goal", "verdict", "code"),
    [
        (Contains(A), Has("a", int), Verdict.PROVEN, ""),
        (Exact(AB), Lacks("tax"), Verdict.PROVEN, ""),
        (ExactOrdered(AB), Exact(BA), Verdict.PROVEN, ""),
        (Exact(A), ExactOrdered(A), Verdict.PROVEN, ""),
        (Contains(A), Has("b", float), Verdict.UNKNOWN, "RSC202"),
        (Contains(A), Lacks("tax"), Verdict.UNKNOWN, "RSC204"),
        (Contains(AB), Exact(AB), Verdict.UNKNOWN, "RSC204"),
        (Exact(AB), ExactOrdered(AB), Verdict.UNKNOWN, "RSC206"),
        (Exact(A), Has("b", float), Verdict.DISPROVEN, "RSC201"),
        (Contains(AB), Lacks("a"), Verdict.DISPROVEN, "RSC203"),
        (Contains(AB), Exact(A), Verdict.DISPROVEN, "RSC203"),
        (Contains(A), Has("a", float), Verdict.DISPROVEN, "RSC205"),
        (ExactOrdered(AB), ExactOrdered(BA), Verdict.DISPROVEN, "RSC206"),
    ],
)
def test_proofs_explain_themselves(evidence: Predicate, goal: Predicate, verdict: Verdict, code: str) -> None:
    proof = goal.prove(evidence)
    assert (proof.verdict, proof.code) == (verdict, code)
    assert bool(proof.reason) is (verdict is not Verdict.PROVEN)


def test_contradictory_declarations_are_rejected() -> None:
    for parts in (
        (Has("x", int), Lacks("x")),
        (Has("x", int), Has("x", float)),
        (Exact(A), Has("b", float)),
        (ExactOrdered(AB), ExactOrdered(BA)),
    ):
        with pytest.raises(SchemaError) as error:
            And(*parts).facts()
        assert error.value.code == "RSC103"
