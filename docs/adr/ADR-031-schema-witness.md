# ADR-031: A schema witness, when given, decides the schema of a source

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-024 (runtime schema reification for empty collections, Open).

## Context

`from_objects(records)` has to know the schema twice: statically, to give the
result a type, and at runtime, to build the relation. Python erases type
arguments, so an empty list carries no schema at runtime, and a list of plain
dicts carries no TypedDict class. The specification proposes an optional
`schema=Record` argument and leaves the policy open.

The first signature tried was `from_objects(records: Iterable[T], schema:
type[T] | None = None)`. Both arguments then take part in solving `T`.

## Alternatives considered

1. One signature in which records and witness both constrain `T`.
2. Two overloads: without a witness, the records decide `T`; with a witness,
   the witness alone decides `T` and the records are typed `Iterable[object]`.
3. A separate helper that carries the schema (`typed_records(Record, rows)`,
   suggested by the specification).

## Decision

Alternative 2.

```python
def from_objects[T](records: Iterable[T]) -> Relation[T]: ...
def from_objects[T](records: Iterable[object], *, schema: type[T]) -> Relation[T]: ...
```

At runtime:

- Without a witness, the class of the first record is the schema. An empty
  collection, or a collection of dicts, is refused with `RSC502`.
- With a witness, every record must be an instance of it (a mapping, for a
  TypedDict) with a value of the declared type in every field. Violations are
  `RSC501` and name the record index and the field.
- All records are validated before anything is handed to the runtime. The
  iterable is consumed exactly once.

`from_ibis(table, *, schema=None, assume_non_null=False)` follows the same
rule: the witness decides the static type, and the table is checked against
it from metadata when the relation is built.

## Evidence

`probe_14_sources` records what alternative 1 does:

- A contradicting witness is not rejected. The checkers widen `T` instead: to
  `object` in mypy, to a union in pyright and ty.
- Untyped literals pull `T` away from the witness: an inline dict literal is
  not inferred as the TypedDict in mypy (it becomes `Mapping[str, object]`) or
  in pyright, and an empty list becomes `Unknown` in ty.
- Letting the witness alone decide `T` (`from_witness` in the probe) is exact
  in all three checkers.

`tests/static/api_01_sources.py` asserts the adopted signatures on all three
checkers. `tests/test_relation.py` and `tests/test_records.py` cover the
runtime rules, including eleven kinds of invalid value.

## Consequences

- `from_objects([], schema=Purchase)` and `from_objects([{...}],
  schema=PurchaseDict)` have exact types everywhere.
- Under a witness the checker does not compare the records with the witness.
  `from_objects([Refund(...)], schema=Purchase)` type-checks and fails when
  the relation is built. The fixture `witness_decides` pins this down.
- `schema` is keyword-only, so the two overloads cannot be confused.
- A generic iterable (a generator) without a witness works if it is not empty.
  The specification suggests requiring the witness for general iterables; v0
  does not, because the check on the first record is the same.

## Why the others were rejected

- Alternative 1 infers wrong or useless types in exactly the cases a witness
  exists for (probe 14).
- Alternative 3 adds a public name for something a keyword argument already
  does. It can be added later without changing this decision.

## Reconsider when

- The owner wants the checker to compare records with the witness. A third
  overload `(records: Iterable[T], *, schema: type[T])` placed first would do
  it for already-typed records, at the cost of the widening shown by probe 14
  when they disagree.
- A way to recover erased type arguments at runtime appears.
