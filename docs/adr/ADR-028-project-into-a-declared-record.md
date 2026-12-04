# ADR-028: `project` builds a declared record; `select` stays string-keyed

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-022 (encoding into host types, Open).
- **Adds to the specification:** a public operation, `Relation.project`, that the specification does not have. The name is a proposal.

## Context

The specification's projection is `select('id', gross=lambda p: ...)`: names
as strings, an anonymous result schema. Python typing cannot relate a string
to a field of `S` (probe 11), so natively that form cannot produce a typed
result. v0 needed a projection whose output schema a checker can infer.

## Alternatives considered

1. Only the string-keyed `select`; typed results come from a plugin or from
   `as_type` afterwards.
2. A projection whose lambda constructs a declared record:
   `lambda p: Total(id=p.id, total=p.amount * 1.15)`.
   - 2a. As an overload of `select`.
   - 2b. As a separate method.

## Decision

Alternative 2b. `project(lambda p: Record(...)) -> Relation[Record]` is a
separate method. `select(*names, **computed)` keeps the specification's form.

The record constructor is the output schema. The checker verifies names and
types through the ordinary call rules of the record type and infers
`Relation[Total]`.

When the query is built:

- A dataclass or NamedTuple result is associated with its class, and every
  expression is checked against the declared field: wrong kind is `RSC205`, a
  nullable expression for a non-nullable field is `RSC501`, an integer for a
  float field is cast.
- A TypedDict constructor returns a plain `dict`, which carries no class. The
  schema is then the one derived from the expressions, and rows materialize as
  dicts. `as_type(TheTypedDict)` attaches the class and checks its field types.

## Evidence

| Probe | Hypothesis | mypy | pyright | ty |
|---|---|---|---|---|
| `probe_10_select_into_record` | Constructing a record infers the output schema | holds | holds | holds |
| `probe_11_string_projection` | String names can be typed against `S` natively | fails | fails | fails |
| `probe_12_typeddict_spread` | `Taxed(**p, tax=...)` is a checked "add a column" | holds | holds | holds |
| `probe_16_overloaded_select` | One `select` can serve both forms | fails | holds | holds |

Probe 16: to resolve an overload, mypy first checks each lambda with an
untyped parameter. A TypedDict spread is then reported as missing every spread
key. mypy is the primary target, so the two forms cannot share a name.

`tests/static/api_03_typed_projection.py` asserts the behavior of `project` on
all three checkers. `tests/test_relation.py` covers the three record families,
the spread, and every rejection.

## Consequences

- There is a fully typed path through a query with no plugin: `from_objects`,
  `filter`, `project`, `to_objects`.
- The public API has one more operation than the specification, and "project"
  is a new term next to "select".
- Every typed projection needs a declared record. That is more to write than
  an anonymous schema and gives a named type to the result.
- A TypedDict target is checked statically but not against its declaration at
  build time (see above). This asymmetry between record families is visible:
  `record_type` is `None` after projecting into a TypedDict.
- With TypedDict rows, `Taxed(**p, tax=...)` is a natively checked way to add
  a column. There is no equivalent for dataclass rows.

## Why the others were rejected

- Alternative 1 leaves pyright and ty with no typed projection at all.
- Alternative 2a breaks mypy for TypedDict spreads (probe 16).

## Reconsider when

- mypy stops checking lambdas with untyped parameters during overload
  resolution, which would allow merging the two methods.
- The owner prefers another name. `project` was chosen because the operation is
  relational projection and the name was free; `select_as` and `map` were the
  other candidates.
