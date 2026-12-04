# ADR-029: String-keyed operations are dynamic natively and precise with an optional mypy plugin

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-007 (start with mypy plugin feasibility, Proposed), ADR-011 (unknown schema is explicit, Proposed).

## Context

`select('id', gross=...)`, `add_columns`, `replace_columns`, `drop` and
`rename` take field names as strings or keywords and produce a schema that no
declared class describes. Python typing has no operator to pick, omit or add
keys of a type, so no checker can compute the result natively (probe 11).

The user's question for v0 was: does the DSL work out of the box, or does it
need a mypy plugin?

## Alternatives considered

1. Require the plugin: without it these operations are unusable or return `Any`.
2. Return a visibly dynamic row type natively; no plugin.
3. Return a visibly dynamic row type natively, and ship an optional mypy plugin
   that replaces it with the precise schema.

## Decision

Alternative 3.

**Natively**, the five operations return `Relation[DynamicRow]`, where
`DynamicRow = dict[str, Any]`. Fields are read as `p["name"]`. Names and types
are validated when the query is built. A `Relation[DynamicRow]` is not
assignable to any typed relation; `as_type(Record)` is the way back and is
checked when the query is built.

**With `plugins = saqala.adapters.mypy_plugin`**, mypy computes an anonymous
`TypedDict` for the result from the literal names in the call, using the same
schema algebra as the runtime. It reports unknown, duplicate and colliding
names with the runtime's error codes, and checks `as_type` against the target
record (`RSC201`, `RSC203`, `RSC205`). Non-literal names fall back to
`DynamicRow`.

**Exactness rule.** A row type is a lower bound: because relations are
covariant, a `Relation[Purchase]` may hold more columns than `Purchase`
declares. The plugin therefore produces a closed TypedDict only when the full
column set is known, which is after `select` or when the input is itself
closed. `add_columns`, `drop` and the others keep the openness of their input.

## Evidence

| Fixture | What it shows |
|---|---|
| `probe_11_string_projection` | No checker relates literal names to the fields of `S` |
| `plugin/probe_15_mypy_plugin` | About a hundred lines of plugin give string-keyed projections a schema |
| `tests/static/api_05_dynamic.py` | Native behavior, identical on mypy, pyright and ty |
| `tests/static/plugin/api_07_mypy_plugin.py` | Plugin behavior on mypy; the same file on pyright and ty |

`api_07` runs the specification's walkthrough (`select`, `add_columns`,
`replace_columns`, `drop`, `rename`, `as_type`). With the plugin, mypy infers
`Relation[IdTotal]` at the end and rejects 17 erroneous calls statically.
pyright and ty accept the same file; the lines where they differ are marked
`# E[pyright,ty]`. One difference matters: without the plugin a dynamic
relation satisfies no structural contract, so `needs_gross(q2)` is an error
until `as_type` names a record.

## Consequences

- The answer to "out of the box or plugin": the typed path (ADR-026, 027, 028)
  works out of the box on all three checkers. The string-keyed operations work
  out of the box at runtime and are precise statically only with the plugin,
  and only in mypy.
- Code written against the plugin is still accepted by pyright and ty, as long
  as it goes through `as_type` before meeting a typed signature.
- Static and runtime name checks cannot disagree, because both call the
  domain's schema algebra.
- The plugin relies on mypy internals (`TypedDictType`, method hooks). It is
  the part of the library most exposed to mypy version changes. The fixture
  suite runs it on every test run.
- The plugin does not type field access inside lambdas; it does not need to
  (ADR-026). It is about 230 lines.

## Why the others were rejected

- Alternative 1 gives pyright and ty users `Any` or false errors.
- Alternative 2 leaves mypy, the primary target, without static checking of
  the specification's own walkthrough.

## Reconsider when

- Python typing gains key-of, pick or omit operators over TypedDicts.
- pyright or ty gain an extension mechanism.
- A mypy release breaks the plugin API it uses.
- The exactness rule proves too conservative: users expect
  `add_columns` on a record-typed relation to produce a closed result.
