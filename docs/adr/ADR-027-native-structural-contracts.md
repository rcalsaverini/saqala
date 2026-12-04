# ADR-027: Schema contracts are ordinary structural types; predicates are runtime values

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-005 (structural contracts are first-class), ADR-012 (order is part of the logical schema), ADR-022 (encoding into host types, Open).
- **Deviates from:** the specification's spelling `Relation[Contains[T]]`, `Relation[And[Has['amount', float], Lacks['tax']]]`.

## Context

A function over relations must be able to say "any relation that has `amount:
float`", "exactly these fields", "no `tax` field". The specification spells
these as marker generics. v0 had to find out whether the spelling is checkable
without a plugin, and what the native equivalent is.

## Alternatives considered

1. The specification's marker generics, natively.
2. The specification's marker generics, interpreted by a mypy plugin.
3. Native structural types as the contract language, with the predicates kept
   as runtime values for checks made when a query is built.

## Decision

Alternative 3.

| Contract | Static spelling |
|---|---|
| Contains | an open `TypedDict` |
| Exact | a closed `TypedDict` (`closed=True`, PEP 728) |
| Lacks | an item typed `NotRequired[ReadOnly[Never]]` |
| Has and And | several items in one `TypedDict` |
| Contains, for dataclass and NamedTuple rows | a `Protocol` with property members |
| Preservation of the caller's fields | a bounded type variable: `def f[S: HasAmount](r: Relation[S]) -> Relation[S]` |

`Relation[T_co]` is covariant, so `Relation[Purchase]` is accepted where
`Relation[HasAmount]` is required.

`Has`, `Lacks`, `Contains`, `Exact`, `ExactOrdered` and `And` exist as values of
the typing domain. `relation.require(predicate)` proves one against the
relation's schema when the query is built. They take a `Schema`; a record type
is converted with `schema_of(Record)`.

Field order has no static spelling. `ExactOrdered` is checked by `require`.

## Evidence

| Probe | Hypothesis | mypy | pyright | ty |
|---|---|---|---|---|
| `probe_01_nominal_markers` | Marker generics are enforced natively | fails | fails | fails |
| `probe_02_typeddict_contains` | Open TypedDict is Contains with exact scalar types | holds | holds | holds |
| `probe_03_typeddict_exact` | Closed TypedDict is Exact | holds | holds | holds |
| `probe_04_typeddict_lacks` | `NotRequired[ReadOnly[Never]]` is Lacks, three-valued | holds | holds | holds |
| `probe_05_order_witness` | A tuple of literal names witnesses order | holds, if written by hand | same | same |
| `probe_06_protocol_contains` | Protocol is Contains over attribute records | holds, covariant | same | same |
| `probe_13_generic_preservation` | A bounded type variable preserves the caller's schema | holds | holds | partial |

Probe 01: the markers are unrelated nominal types, so a relation that satisfies
the contract is rejected. The spelling produces false errors in every checker
that has no plugin.

Probe 04 reproduces the three verdicts of the design document natively: a
closed source without `tax` proves absence, a source with `tax` disproves it,
and an open source cannot prove it.

Probe 13: ty keeps each caller's type and rejects a lost schema. In the probe
it does not reject an undeclared key read through a bounded TypedDict variable;
in `tests/static/api_06_generic.py` it does.

`tests/static/api_04_contracts.py` and `api_06_generic.py` assert the public
behavior. `tests/test_predicates.py` checks the runtime predicates against a
brute-force model of 2713 concrete schemas. Thirteen atomic predicates and
every satisfiable conjunction of two are used as evidence and as goal (more
than 2000 entailments). `PROVEN` must mean "holds in every schema the evidence
allows", `DISPROVEN` "in none", and `UNKNOWN` everything else.

## Consequences

- Contracts work in all three checkers with no plugin and no saqala import in
  the contract declaration.
- There are two contract families. A `TypedDict` contract accepts only
  relations whose rows are TypedDicts; a `Protocol` contract accepts dataclass
  and NamedTuple rows. A function that should accept both needs both.
- Protocol contracts are weaker: property members are covariant, so a field
  declared `int` satisfies a contract asking for `float`. Attribute members
  are exact but reject frozen dataclasses and NamedTuples (probe 06).
- `closed=True` needs `typing_extensions` until Python 3.15.
- Order is a runtime check only.
- "The input schema plus one field" (`Add[S, F]` in the specification) has no
  native spelling. A function that adds a column to an unknown schema returns
  `Relation[DynamicRow]` natively. With TypedDict rows the caller can spread
  the row into a declared target (ADR-028).
- The static contract and the runtime predicate are two expressions of the
  same idea and can be written inconsistently. Nothing links them in v0.

## Why the others were rejected

- Alternative 1 does not work (probe 01).
- Alternative 2 would make every contract annotation an error in pyright and
  ty, in user code that the library cannot fix.

## Reconsider when

- A plugin-based dual witness (design document, section on order) is wanted for
  static order checking. Probe 05 shows the encoding is available.
- Users need one contract for both dictionary and attribute rows often enough
  to justify generating one family from the other.
- PEP 728 changes before it is final.
