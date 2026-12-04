# Static typing

What mypy, pyright and ty verify, as asserted by `tests/test_static_typing.py`.
Versions tested: mypy 2.4.1 (strict), pyright 1.1.414, ty 0.0.115, Python 3.14.

## The short answer

- The **typed path** works out of the box in all three checkers, with no
  plugin: sources, `filter`, `project`, `as_type`, `to_objects`, structural
  contracts and generic functions. In `tests/static/api_01` to `api_06` no
  line needs a checker-specific expectation.
- The **string-keyed operations** (`select`, `add_columns`, `replace_columns`,
  `drop`, `rename`) cannot be typed natively by any checker. They return
  `Relation[DynamicRow]` and are validated when the query is built. An
  optional mypy plugin makes them precise in mypy.
- The specification's own spellings (`Row[S]` with `Expr[T]` fields, marker
  generics such as `Relation[Contains[T]]`) do not work natively in any
  checker. v0 replaces them with encodings that do (ADR-026, ADR-027).

## Public API, no plugin

Identical in mypy, pyright and ty.

| Behavior | Verified | Fixture |
|---|---|---|
| `from_objects(list[T])` is `Relation[T]`, for all three record families | yes | `api_01_sources` |
| `from_objects(..., schema=T)` is `Relation[T]`, including `[]` and inline dicts | yes | `api_01_sources` |
| `to_objects()` is `list[T]` | yes | `api_01_sources` |
| A misspelled field in a lambda is an error | yes | `api_02_rows` |
| A wrongly typed operand is an error (`p.currency > 10`) | yes | `api_02_rows` |
| A nullable operand is an error (`p.discount > 1.0`) | yes | `api_02_rows` |
| A non-Boolean filter predicate is an error | yes | `api_02_rows` |
| Helpers have value types: `coalesce(float \| None, float)` is `float` | yes | `api_02_rows` |
| `project(lambda p: Total(...))` is `Relation[Total]`; wrong, missing and extra fields are errors | yes | `api_03_typed_projection` |
| An open TypedDict parameter accepts wider relations and rejects missing or wrongly typed fields | yes | `api_04_contracts` |
| A closed TypedDict parameter rejects extra fields | yes | `api_04_contracts` |
| A `NotRequired[ReadOnly[Never]]` item rejects relations that have the field or cannot prove its absence | yes | `api_04_contracts` |
| A Protocol parameter accepts dataclass relations | yes | `api_04_contracts` |
| A bounded type variable keeps the caller's row type | yes | `api_06_generic` |
| String-keyed operations return `Relation[DynamicRow]`, which no typed signature accepts | yes | `api_05_dynamic` |
| Lambdas passed to string-keyed operations are still checked against the input row | yes | `api_05_dynamic` |

Not verified statically by any checker (checked when the query is built):

| Behavior | Runtime code |
|---|---|
| Field names passed as strings exist | `RSC201` |
| `add_columns` names are new; `rename` does not collide | `RSC203`, `RSC101` |
| `as_type(T)` matches the relation's fields | `RSC201`, `RSC203`, `RSC205` |
| Field order | `RSC206` via `require` |
| Records agree with a `schema=` witness | `RSC501` |
| Python with no symbolic meaning inside a lambda (`and`, `is None`, ...) | `RSC301`, `RSC302` |
| A constant returned from a lambda | `RSC301` |

## With the mypy plugin

`plugins = saqala.adapters.mypy_plugin`. Fixture: `tests/static/plugin/api_07_mypy_plugin.py`.

| Behavior | mypy + plugin | pyright, ty |
|---|---|---|
| `select("id", gross=lambda p: p.amount)` | a relation over the closed anonymous TypedDict `{'id': int, 'gross': float}` | `Relation[DynamicRow]` |
| The walkthrough ends in `Relation[IdTotal]` without `as_type` | yes | no; `as_type(Total)` is needed |
| Unknown, duplicate or colliding names | error, with the runtime's code | accepted; runtime error |
| `add_columns` on an existing name; `drop` or `rename` of a missing one | error | accepted; runtime error |
| A field removed by `select` read in a later lambda | error | accepted; runtime error |
| `as_type(T)` with missing, extra or wrongly typed fields | error (`RSC201`, `RSC203`, `RSC205`) | accepted; runtime error |
| A dynamic result passed to a structural contract (`Relation[HasGross]`) | accepted when it satisfies it | error until `as_type` |
| Non-literal names | `Relation[DynamicRow]` | `Relation[DynamicRow]` |

Code that type-checks with the plugin also type-checks in pyright and ty if it
calls `as_type` before handing a dynamic relation to a typed signature.

The plugin produces a closed TypedDict only when every column is known (after
`select`, or when the input is closed), because a row type is a lower bound
(ADR-029).

## Hypotheses tested

`tests/probes` records what the type system does on its own. Each probe states
a hypothesis and a verdict, and its expectations are asserted on every run.

| Probe | Hypothesis | mypy | pyright | ty |
|---|---|---|---|---|
| 01 | The specification's marker generics are enforced natively | fails | fails | fails |
| 02 | An open TypedDict is a Contains contract with exact scalar types | holds | holds | holds |
| 03 | A closed TypedDict is an Exact contract | holds | holds | holds |
| 04 | An optional read-only `Never` item is a Lacks contract | holds | holds | holds |
| 05 | A tuple of literal names witnesses field order | holds if written by hand | same | same |
| 06 | A Protocol is a Contains contract over attribute records | holds; property members are covariant | same | same |
| 07 | `Row[S]` exposes fields as `Expr[T]` natively | fails | fails | fails |
| 08 | Typing the lambda parameter as the record checks expressions | holds | holds | holds |
| 09 | `Expr[T]` supports operators and bans truth tests statically | operators hold; ban fails | ban partial (`if`, `not`) | ban fails |
| 10 | Constructing a declared record infers the output schema | holds | holds | holds |
| 11 | `select('id')` can be typed against the fields of `S` | fails | fails | fails |
| 12 | Spreading a TypedDict row gives a checked add-a-column | holds | holds | holds |
| 13 | A bounded type variable preserves the caller's schema | holds | holds | holds, except one undeclared-key case |
| 14 | Sources infer the record type; a witness is respected | holds only when the witness alone decides | same | same |
| 15 | A small mypy plugin makes `Row[S]` and string projections precise | holds | cannot load plugins | cannot load plugins |
| 16 | One overloaded `select` serves both projection forms | fails for TypedDict spread | holds | holds |

## Differences between checkers that affect users

- pyright and ty cannot load the plugin. Everything in the plugin table is
  mypy-only.
- `closed=True` TypedDicts need `typing_extensions.TypedDict` on Python 3.14.
- ty is pre-release. In probe 13 it accepts an undeclared key read through a
  bounded TypedDict type variable; in the public API fixture it rejects it.
- pyright localizes its messages. The test harness pins English.

## Costs of the native encoding

- Operands follow Python's rules: `int` is accepted where `float` is expected.
- `~flag` is typed `int`; use `not_(flag)`.
- Null tests are functions, not methods.
- Anything valid on a real record type-checks, so the runtime refuses what it
  cannot translate (ADR-030).
- Protocol contracts are covariant in field types: an `int` field satisfies a
  `float` contract.
- TypedDict contracts and Protocol contracts are separate families.
