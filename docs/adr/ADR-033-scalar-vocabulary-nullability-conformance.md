# ADR-033: Four scalar kinds, nullability owned by the typing rules, conformance checked twice

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-013 (small scalar vocabulary, Proposed), ADR-019 (runtime schema comparison, fail closed, Proposed), ADR-023 (exact scalar mapping, nullability and record compatibility, Open).

## Context

ADR-023 leaves three policies open: which Python types map to which logical
types, how nullability is tracked, and when a column may populate a record
field. v0 had to choose, and the choices had to survive contact with what Ibis
and DuckDB actually do.

## Decisions

### 1. Vocabulary

| Python annotation | Logical type | Ibis and Arrow type |
|---|---|---|
| `bool` | `bool` | boolean |
| `int` | `int64` | int64 |
| `float` | `float64` | float64 |
| `str` | `string` | string |
| `T \| None`, `Optional[T]` | the nullable form, written `int64?` | same type, nullable |

`Annotated[T, ...]`, `ReadOnly[T]` and `Required[T]` are unwrapped. Anything
else is `RSC101`. `bool` is not an integer: `True` is refused for an `int`
field although Python accepts it. An `int` must fit in 64 bits.

### 2. Operator rules

The rules are a table in `domain/scalars.py`, not Python's or the backend's:

- `+ - *` on two `int64` give `int64`; any `float64` operand gives `float64`.
- `/` always gives `float64`.
- `+` on two `string` gives `string`.
- Comparisons need two numeric operands or two of the same kind and give
  `bool`. Booleans support only `==` and `!=`.
- `& | ~` need Boolean operands.
- The result is nullable if any operand is.
- `coalesce(a, b)` has the common kind and is nullable only if both are.
- `is_null` is never nullable.
- Certified casts: int to float, bool to int, int to string.
- `//`, `%` and `**` are not certified.

### 3. Nullability is decided by the typing rules, not read from the runtime

A relation's schema records nullability as declared by the source record and
propagated by the rules above. When a relation is compared with its runtime,
only names and kinds are compared.

`from_ibis` is where runtime nullability enters. A column that Ibis reports as
nullable cannot populate a non-nullable record field (`RSC501`) unless the
caller passes `assume_non_null=True`.

### 4. Record compatibility (`as_type`, `project`, `from_ibis(schema=)`)

A column may populate a record field when the kinds are equal or the column is
`int64` and the field `float64` (the column is then cast), and the column is
not nullable unless the field is. The field names must be exactly the
record's, in any order; columns are reordered to the record's order.

### 5. Conformance is checked twice

- **When a relation is built**, from metadata: names and kinds reported by the
  runtime against the inferred schema (`RSC601`).
- **When rows are materialized**, on values: every value must belong to its
  field's logical type before any record is constructed (`RSC601`). A null in
  a non-nullable field is found here. An integer in a float field is
  converted.

### 6. Null semantics follow SQL

An operator with a null operand is null. A filter keeps a row only when its
predicate is true, so a null predicate drops the row. Filters do not refine a
nullable field to non-nullable.

## Evidence

Observed on Ibis 12 with DuckDB 2, and asserted by tests:

- Ibis keeps a non-null marker only where a source declares one (an Arrow
  schema with `nullable=False`). A table built from plain data reports every
  column as nullable, and so does every computed column: `id + 1` over a
  non-null `id` is reported as nullable `int64`. Reading nullability from the
  runtime would make every derived field nullable. This is the reason for
  decision 3. (`test_nullability_is_decided_by_the_typing_rules_not_by_the_runtime`,
  `test_from_ibis_without_a_schema_reports_what_ibis_knows`.)
- A bare `ibis.literal(1)` is `int8`. The adapter always passes the type.
- `int / int` is float division, and `x / 0` is `inf`, not an error and not
  null. (`test_helpers_and_nulls`.)
- `string + null` is null.
- 25,000 rows materialize in full through Arrow; no default row limit applies.
  (`test_every_row_is_materialized`.)
- `tests/test_runtime_contract.py` checks every certified operator and operand
  combination against Ibis for the derived kind.
- `tests/test_expressions.py::test_a_lambda_means_the_same_on_a_record_and_in_a_query`
  runs 26 expressions on plain records and as queries and requires equal
  values and equal Python types.
- `tests/test_orchestration.py::test_materialized_values_must_belong_to_the_schema`
  feeds seven kinds of wrong value through a fake runtime.

## Consequences

- `assume_non_null=True` is a promise by the caller. It is cheap (no scan) and
  safe (a broken promise is an error at materialization, never a `None` in a
  field typed `float`), but the error comes late.
- Division by zero gives `inf` in a query and raises `ZeroDivisionError` on a
  plain record. This is the one known place where a lambda means something
  different on a record.
- Value conformance costs one pass over the materialized rows in Python.
- Decimal, dates, timestamps, UUID, bytes and nested types are not supported.
  A table with such a column cannot be adopted (`RSC101`) until the column is
  dropped or cast on the Ibis side.
- `RSC601` and `RSC701` are new codes. The design document's table stops at
  the 500 range.

## Alternatives rejected

- **Read nullability from the runtime.** Every computed field would be
  nullable (evidence above), and no derived relation could be associated with
  a record that has a non-nullable field.
- **Scan for nulls when adopting a table.** It executes a query at a point
  the specification says is metadata-only. It remains the natural
  implementation of the specification's `validate_as` (deferred, ADR-034).
- **Skip value conformance at materialization.** A null would then reach a
  field typed `float`, and static typing would be wrong about a value the
  library handed out.
- **Python semantics for `/` and integers** (arbitrary precision, raising on
  zero). Not what the backend does, and not expressible without evaluating in
  Python.

## Reconsider when

- A second backend is certified. Division, integer overflow and string
  concatenation with nulls are the first places it may differ.
- A needed type is missing; each addition needs rules, an adapter mapping and
  contract cases.
- Ibis starts propagating nullability through expressions, which would allow
  comparing it as well.
