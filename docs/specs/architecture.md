# Architecture

Decision record: [ADR-032](../adr/ADR-032-hexagonal-layout-and-runtime-port.md).

## Layers

```text
src/saqala/
  domain/            pure rules; standard library only
    errors.py
    scalars.py
    schema.py
    predicates.py
  application/       use cases; imports the domain only
    ports.py
    records.py
    expressions.py
    relation.py
  adapters/          mechanisms; import inward only
    ibis_runtime.py
    mypy_plugin.py
  bootstrap.py       composition root
  __init__.py        public names
```

```mermaid
flowchart LR
    user["user code"] --> init["saqala (public names)"]
    init --> boot["bootstrap"]
    boot --> app["application"]
    boot -. "lazy import" .-> ibis["adapters.ibis_runtime"]
    app --> dom["domain"]
    ibis --> app
    ibis --> dom
    mypy["mypy"] --> plugin["adapters.mypy_plugin"]
    plugin --> dom
```

## Dependency rules

Enforced by `tests/test_architecture.py`, which parses every module.

| Layer | May import |
|---|---|
| `domain` | the standard library, `saqala.domain` |
| `application` | the standard library, `saqala.domain`, `saqala.application` |
| `adapters` | anything third-party, `saqala.domain`, `saqala.application`. Not each other, not `bootstrap` |
| `bootstrap`, `__init__` | `application`, `domain`, and `adapters` lazily |

Third-party packages (`ibis`, `pyarrow`, `mypy`) are imported only in
`adapters`. Importing `saqala`, `saqala.bootstrap` or
`saqala.adapters.mypy_plugin` does not import a query engine; the first
relation does.

## The runtime port

`application/ports.py` defines `RelationRuntime`, the only port.

| Method | Purpose | Executes |
|---|---|---|
| `from_columns(schema, columns)` | An in-memory relation with exactly the fields of the schema; valid for zero rows | no |
| `adopt(source)` | Accept an expression that already exists in the runtime, or raise `TypeError` | no |
| `describe(relation)` | The ordered columns as `ObservedField(name, type, native)`, from metadata | no |
| `export(relation)` | The relation in the runtime's own representation | no |
| `column`, `literal`, `apply`, `is_null`, `coalesce`, `cast` | Build one scalar expression | no |
| `project(relation, [(name, expression), ...])` | A relation with exactly those columns, in order | no |
| `filter(relation, predicate)` | The rows for which the predicate is true | no |
| `rows(relation)` | Execute and return every row as a mapping, nulls as `None` | **yes** |

Rules of the port:

- Relation and expression handles are opaque. The application passes them
  back and never inspects them.
- There is no query description on the application side. Each call builds one
  expression in the runtime.
- Scalar semantics are SQL's: a null operand makes an operator null; a filter
  keeps a row only when the predicate is true.
- Execution failures are raised as `ExecutionError` (`RSC701`) with the
  original exception as `__cause__`.

`IbisRuntime` implements it in about a hundred lines: handles are Ibis table
and column expressions, used as they are.

## How an operation runs

`relation.add_columns(tax=lambda p: p.amount * 0.15)`:

```mermaid
sequenceDiagram
    participant U as user
    participant R as Relation (application)
    participant E as Row / Expr (application)
    participant D as domain rules
    participant P as RelationRuntime

    U->>R: add_columns(tax=lambda)
    R->>P: column(handle, name) for each field
    R->>E: call the lambda on a symbolic Row
    E->>D: operator_result(MULTIPLY, float64, float64)
    D-->>E: float64
    E->>P: apply(MULTIPLY, amount, literal)
    R->>D: schema.add([tax: float64])
    D-->>R: result schema, or SchemaError
    R->>P: project(handle, all fields + tax)
    R->>P: describe(new handle)
    R->>R: names and kinds equal the result schema? else ConformanceError
    R-->>U: Relation[DynamicRow] with the new schema
```

Nothing is read from the data. The order matters: the domain rule runs before
the runtime is asked to build anything, so an ill-typed operation delegates
nothing.

`relation.to_objects()` is the only use case that calls `rows`. It checks that
every row has exactly the schema's fields and that every value conforms to its
field's type, then builds records through their ordinary constructors.

## Invariants the application maintains

1. A `Relation` always has a non-empty schema that its runtime handle agrees
   with (names and kinds, in order). The constructor enforces it.
2. A relation is immutable. Every operation returns a new one.
3. If a relation has an associated record type, the record's schema equals the
   relation's schema.
4. An expression belongs to exactly one row, and a row to one operation call.
5. Nothing executes before `to_objects`.
6. No value leaves `to_objects` without having been checked against its type.

## Records

`application/records.py` reads dataclass, NamedTuple and TypedDict classes
into a `RecordShape` (class, family, schema), turns records into validated
columns, and builds records from rows. It is direct functions over the
standard library; there is no port (ADR-032 explains why).

Supported: dataclasses whose fields are all `init=True` and whose constructor
needs no other argument; NamedTuples; TypedDicts with only required keys.
TypedDict rows materialize as plain dicts.

## Composition

`bootstrap.py` is the only module that names a concrete adapter.
`default_runtime()` creates one `IbisRuntime` on first use. `from_objects` and
`from_ibis` are the two public entry points that need it; they call the use
cases `ingest` and `adopt` with that runtime. There is no dependency-injection
container and no global configuration.

To use another runtime, call `saqala.application.relation.ingest(runtime, ...)`
or `adopt(runtime, ...)` directly. The tests do this with a fake.

## Test strategy

| Suite | Scope | Engine |
|---|---|---|
| `test_scalars`, `test_schema`, `test_predicates` | Domain rules. Predicates are checked against a brute-force model of 2713 schemas | none |
| `test_records` | Record shapes, value validation, construction | none |
| `test_runtime_contract` | The port's contract, the same cases on `FakeRuntime` and `IbisRuntime` | fake and Ibis |
| `test_orchestration` | What the use cases delegate and when; fail-closed behavior on a misreporting runtime and on wrong values | fake |
| `test_expressions`, `test_relation` | What queries return; every refusal | DuckDB |
| `test_static_typing` | Fixtures in `tests/probes` and `tests/static`, each on mypy, pyright and ty | none |
| `test_architecture` | Import directions; lazy engine import | none |

`tests/fakes.py` holds `FakeRuntime`. Its handles remember only their types.
It records which operations were delegated and how often it was asked to
execute, can be told to misreport a column, and can be given rows to return.
It does not evaluate queries: the specification rules out a second engine,
so what a query returns is tested on DuckDB only.

Static fixtures carry their expectations inline: `# E` means every checker
must report an error on that line, `# E[mypy,ty]: text` names checkers and a
required substring, and a line without a marker must be clean.
