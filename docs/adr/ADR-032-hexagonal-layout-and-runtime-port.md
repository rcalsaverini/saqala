# ADR-032: Three layers and one runtime port with opaque handles

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-003 (no independent executable query IR, Established), ADR-008 (pure host-neutral core, Proposed), ADR-017 (minimal hexagonal runtime port, Proposed), ADR-020 (no pure-Python evaluator, Proposed).
- **Follows:** `constitution.md` (dependencies point inward, the caller owns the port, adapters implement mechanisms, test the boundary).

## Context

The first working version of v0 was a flat package in which `Relation` and
`Expr` held Ibis expressions directly. It passed its tests. It did not follow
the constitution: the rules that decide what an operation means were mixed
with calls into Ibis, and nothing stopped the schema code from importing a
query engine.

Restructuring raised one real choice: what crosses the boundary between the
library's own logic and Ibis.

## Alternatives considered

1. Keep the flat package.
2. **Plan as a value.** The application builds a pure description of the query
   (a tree of operations). Adapters interpret it: one compiles it to Ibis, and
   an in-memory one evaluates it for tests.
3. **Opaque handles.** The application owns a port whose methods build
   expressions one at a time. Relations and expressions are handles that only
   the adapter understands. There is no query description on the application
   side.

## Decision

Alternative 3, in the layout the specification proposes in its section 12.7.

```text
src/saqala/
  domain/          Relational Typing Context. Standard library only.
    errors.py      error taxonomy and codes
    scalars.py     scalar kinds, operator typing rules, value conformance
    schema.py      Field, Schema and the schema algebra
    predicates.py  Has, Lacks, Contains, Exact, ExactOrdered, And; three-valued proof
  application/     Typed Relation Context. Imports the domain only.
    ports.py       RelationRuntime (the one port), ObservedField
    records.py     RecordShape: record classes as schemas and codecs
    expressions.py Row, Expr, lit, coalesce, is_null, is_not_null, not_, cast
    relation.py    Relation and the use cases ingest, adopt
  adapters/
    ibis_runtime.py  IbisRuntime implements the port
    mypy_plugin.py   drives the domain from mypy
  bootstrap.py     composition root: from_objects, from_ibis bound to Ibis
  __init__.py      public names
```

The port (`application/ports.py`):

```python
class RelationRuntime(Protocol):
    def from_columns(self, schema, columns) -> RelationHandle: ...
    def adopt(self, source) -> RelationHandle: ...
    def describe(self, relation) -> Sequence[ObservedField]: ...
    def export(self, relation) -> object: ...
    def column(self, relation, name) -> ExpressionHandle: ...
    def literal(self, value, kind) -> ExpressionHandle: ...
    def apply(self, operator, *operands) -> ExpressionHandle: ...
    def is_null(self, operand) -> ExpressionHandle: ...
    def coalesce(self, value, default) -> ExpressionHandle: ...
    def cast(self, operand, kind) -> ExpressionHandle: ...
    def project(self, relation, columns) -> RelationHandle: ...
    def filter(self, relation, predicate) -> RelationHandle: ...
    def rows(self, relation) -> Sequence[Mapping[str, object]]: ...
```

Further decisions inside this one:

- **The domain decides, the runtime builds.** Every operator is typed by a
  domain rule (`operator_result`) before the runtime is asked to build it. The
  result schema of every relational operation comes from the schema algebra.
- **One relational primitive besides filter.** `select`, `add_columns`,
  `replace_columns`, `drop`, `rename`, `as_type` and `project` all reach the
  runtime as `project(relation, [(name, expression), ...])`. The specification's
  illustrative port has one method per operation; here the differences between
  those operations are schema rules, so they stay in the domain and the
  adapter has nothing to decide.
- **The runtime is checked after every step.** `Relation.__init__` compares
  `describe(handle)` (names and kinds, in order) with the inferred schema and
  raises `ConformanceError` otherwise. A relation that disagrees with its
  runtime cannot exist.
- **Only `rows` executes.** The port's contract says so, and adapters wrap
  execution failures in `ExecutionError` with the original as the cause.
- **Records are not behind a port.** `application/records.py` is direct
  functions over the standard library (`dataclasses`, `typing`, `inspect`).
- **Lazy engine import.** `bootstrap.default_runtime()` imports
  `adapters.ibis_runtime` on first use. Importing `saqala`, or the mypy
  plugin, does not import Ibis or Arrow.

## Evidence

- `tests/test_architecture.py` parses every module and fails on an import that
  points outward: the domain may import the standard library and itself; the
  application may add the domain; adapters import inward only and never each
  other; third-party packages appear only in adapters. It also starts fresh
  interpreters to check that importing `saqala`, `saqala.bootstrap` and
  `saqala.adapters.mypy_plugin` loads no query engine.
- `tests/test_runtime_contract.py` runs the same cases against `FakeRuntime`
  and `IbisRuntime`: for every certified operator and every operand
  combination the typing rule allows, the kind the runtime reports must be the
  kind the rule derives. The same holds for literals, null tests, `coalesce`
  and casts.
- `tests/test_orchestration.py` uses the fake to show that building a
  ten-step pipeline executes nothing, that each operation delegates exactly
  one expression, that a refused operation delegates nothing, and that a
  runtime which misreports a column is refused with `RSC601`.
- The specification forbids alternative 2 in three places: ADR-003 ("no
  independent executable query IR"), ADR-020 ("no pure-Python evaluator"), and
  section 12.3 ("must not accumulate requests as a second executable plan").
  Section 17.1 limits fakes to "use-case orchestration and no-execution
  invariants".

## Consequences

- The typing rules can be read, tested and reused (by the mypy plugin) with no
  engine installed. The domain tests do not import Ibis.
- Adding an operator needs a domain rule, a line in the `Operator` enum, and
  one entry in the adapter's table. The contract test then requires the
  adapter's kind to match the rule for every operand combination.
- The fake cannot evaluate queries, so every test of what a query returns runs
  on DuckDB. The constitution asks that fakes and real adapters share
  behavioral contract cases; they do for everything a fake can answer, which
  is metadata. This is a deliberate limit, set by the specification.
- Handles are typed `Any` at the port. The application cannot misuse what it
  cannot inspect, but a checker cannot catch a handle passed to the wrong
  runtime either.
- `Relation.to_ibis()` names a mechanism in the application layer. It is the
  specification's public name for the interop boundary; the method itself only
  calls `runtime.export`.
- **Judgment call: records in the application layer.** The specification lists
  record introspection as adapter logic (`adapters/python_records`) and also
  says "prefer direct functions and standard-library implementations" and "use
  a Protocol only if multiple codecs genuinely need the same calling contract
  or tests require a seam". Neither condition holds, and the constitution asks
  for the smallest model that works, so v0 has no record port. The dependency
  rule is intact because the module imports only the standard library and the
  domain. The rule about which values belong to a logical type moved into the
  domain (`conform`).
- **Judgment call: annotations in the domain.** `scalar_of(float | None)` maps
  a Python annotation to a logical type inside the domain. It uses only
  `typing` introspection, and `bool`, `int`, `float`, `str` and `| None` are
  how the specification itself writes field types.

## Why the others were rejected

- Alternative 1 has no enforced dependency direction, and its typing rules
  could not be used by the plugin without importing Ibis.
- Alternative 2 would be the more conventional hexagonal design and would give
  fast in-memory tests of results. It is a second query representation and a
  second engine, both of which the specification rules out explicitly, and it
  would make this library responsible for semantics that Ibis already owns.

## Reconsider when

- A second runtime adapter is wanted. That is the specification's own trigger
  for ADR-017, and it would test whether the port is in the right vocabulary.
- A second record codec appears (pydantic, attrs, msgspec), which is the
  condition for giving records a port.
- Relational operations arrive that `project` and `filter` cannot express
  (joins, aggregation, ordering). Each needs a port method and contract cases.
- Tests on DuckDB become slow enough to hurt. At about 480 tests the whole
  suite, including three type checkers, runs in under ten seconds.
