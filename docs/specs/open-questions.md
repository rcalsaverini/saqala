# Open questions

Things the v0 implementation decided provisionally, could not decide, or knows
to be incomplete. Per the constitution, changes in meaning need the owner's
approval; nothing here should be read as settled.

## Decisions that change the specification

Each is implemented and has an ADR. Each needs a yes, a no, or a change.

| # | Question | v0 answer | ADR |
|---|---|---|---|
| 1 | Is it acceptable that a row lambda is typed as receiving the record, instead of `Row[S]` with `Expr[T]` fields? | Yes. It is what makes the DSL check natively in three checkers | 026 |
| 2 | Is it acceptable that null tests and negation are functions (`is_null(p.x)`, `not_(p.x)`) instead of methods (`p.x.is_null()`)? | Yes; a consequence of 1 | 026 |
| 3 | Is it acceptable that contracts are written as TypedDicts and Protocols instead of `Relation[Contains[T]]`? | Yes. The specification's spelling is rejected by every checker without a plugin | 027 |
| 4 | Should typed projection be a separate method, and is `project` the right name? | Separate, named `project` | 028 |
| 5 | Is `Relation[DynamicRow]` an acceptable result for string-keyed operations without the plugin? | Yes, with `as_type` as the way back | 029 |
| 6 | Should the plugin stay optional and limited to string-keyed operations? | Yes | 029 |
| 7 | Is `validate_as` needed in addition to `from_ibis(schema=)` and `as_type`? | Deferred | 034 |
| 8 | Is a separate `UnknownSchema` state needed, given that Ibis always reports a schema? | Not implemented | 034 |

## New vocabulary

Terms introduced by the implementation. The [glossary](glossary.md) marks them
"proposed".

- `project` (operation), `DynamicRow` (row type)
- `lit`, `not_`, `cast` (helper names); `is_null`, `is_not_null`, `coalesce` as functions
- `assume_non_null` (argument of `from_ibis`)
- `ingest`, `adopt` (use-case names; not exported from `saqala`)
- `RecordFamily`, `ObservedField`, `Operator`, `conform`, `fits`
- Error codes `RSC601` (conformance) and `RSC701` (execution)
- The error class names (`SaqalaError` and six subclasses). The specification
  suggests a longer list under `RelationalError`.

## Judgment calls in the architecture

| Question | v0 answer | Where |
|---|---|---|
| Should record introspection sit in `adapters/`, as the specification's layout shows, behind a port? | It is direct standard-library functions in `application/records.py`, with no port | ADR-032 |
| May the domain map Python annotations (`float \| None`) to scalar types? | Yes, in `domain/scalars.scalar_of` | ADR-032 |
| Should `select`, `add_columns`, `drop`, ... each have a port method, as in the specification's illustrative port? | They all delegate one `project` | ADR-032 |
| Should the fake runtime evaluate queries so that result tests run without DuckDB? | No. The specification rules out a second evaluator | ADR-032 |

## Known gaps

**Silently wrong queries that are still possible.** These get past
[ADR-030](../adr/ADR-030-refuse-untranslatable-python.md):

- A free function called from a lambda that tests `is None` or `isinstance`
  on its argument. Only the lambda's own code, functions defined inside it,
  and the record's properties and methods are inspected.
- `repr(expr)` returns a string. Concatenated into another Python string and
  not returned as a column, it is not caught.
- `expr.__class__ == float` is `False`.

**Behavior that differs between a record and a query.**

- `x / 0` is `inf` in DuckDB and `ZeroDivisionError` in Python.
- Integer overflow: Python integers do not overflow; int64 arithmetic in the
  backend does. Not tested.

**Typing gaps.**

- A projection into a TypedDict is checked statically but not against the
  TypedDict's declared field types when the query is built. `record_type` is
  `None` afterwards.
- The static contract (`Relation[HasAmount]`) and the runtime predicate
  (`Contains(...)`) are written separately and nothing links them.
- Protocol contracts accept an `int` field for a `float` requirement.
- Under a `schema=` witness the checker does not compare the records with the
  witness.
- With the plugin, a relation typed by an open row type stays open after
  `add_columns` and `drop`, so it cannot be passed to a closed contract.

**Fragile mechanisms.**

- The bytecode check in `application/expressions.py` depends on CPython
  instruction names (tested on 3.14).
- The mypy plugin depends on mypy internals (tested on 2.4.1).
- `closed=True` TypedDicts depend on PEP 728 through `typing_extensions`.

## Not started

Joins, aggregation, ordering, limits, set operations; more scalar types;
`Add[S, F]` and symbolic schema terms in the checker; static field order;
other backends; a caller-supplied execution context. See
[ADR-034](../adr/ADR-034-v0-scope.md).

## Specification ADRs this work touches

| Spec ADR | Status in the specification | What v0 adds |
|---|---|---|
| ADR-007 Start with mypy plugin feasibility | Proposed | Feasibility shown (probe 15, the shipped plugin). The probes also show most of the DSL needs no plugin |
| ADR-017 Minimal hexagonal runtime port | Proposed | Implemented as one port; see ADR-032 |
| ADR-019 Runtime schema comparison, fail closed | Proposed | Implemented in `Relation.__init__` and `to_objects`; see ADR-033 |
| ADR-022 Encoding of schema terms into host types | Open | Proposed answer: ADR-026, 027, 028, 029 |
| ADR-023 Scalar mapping, nullability, record compatibility | Open | Proposed answer: ADR-033 |
| ADR-024 Schema reification for empty collections | Open | Proposed answer: ADR-031 |
| ADR-025 Evaluate reuse of `ibis-typing` | Open | Not evaluated |
