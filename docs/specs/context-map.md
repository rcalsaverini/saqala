# Subdomains, bounded contexts and context map

## Subdomains

| Subdomain | Kind | What it is | Where the effort goes |
|---|---|---|---|
| Relational typing | **Core** | Deciding the schema of every query and what can be proven about it | All original modeling: schema algebra, operator rules, predicates, proofs |
| Typed queries over records | **Core** | The user-facing language: relations, row lambdas, association with record types | The encoding into Python typing (ADR-026 to ADR-029) and the fail-closed rules (ADR-030) |
| Query execution | Generic | Building, optimizing and running queries | None. Delegated to Ibis and DuckDB (specification ADR-001 to ADR-003) |
| Python type checking | Generic | Analyzing user code | None. Delegated to mypy, pyright and ty; one optional plugin |
| Record introspection | Supporting | Reading dataclass, NamedTuple and TypedDict declarations | Small, standard library only |

## Bounded contexts

The two contexts are the ones the specification names in its section 10.3.

**Relational Typing Context** (`saqala.domain`). Schemas, scalar types, typing
rules, predicates, proofs. Its words are *field, schema, predicate, proven*.
It has no notion of a row, a query, a record class or an engine. It is pure:
values in, values or errors out.

**Typed Relation Context** (`saqala.application`). Relations, rows,
expressions, record types, sources, materialization. Its words are *relation,
row, filter, project, associate, materialize*. It asks the typing context what
every operation means, and it reaches the engine through a port it owns.

## Context map

```mermaid
flowchart TB
    subgraph saqala
        TR["Typed Relation Context<br/>saqala.application"]
        RT["Relational Typing Context<br/>saqala.domain"]
        TR -- "customer of (uses its model directly)" --> RT
    end

    IR["adapters.ibis_runtime"]
    MP["adapters.mypy_plugin"]
    IBIS[("Ibis + DuckDB")]
    MYPY[("mypy")]
    PY[("Python typing:<br/>dataclass, NamedTuple, TypedDict")]

    TR -- "owns port RelationRuntime" --> IR
    IR -- "anti-corruption layer" --> IBIS
    MYPY -- "calls hooks" --> MP
    MP -- "anti-corruption layer; drives" --> RT
    TR -- "conformist, via application.records" --> PY
    RT -- "conformist, via scalar_of" --> PY
```

| Relationship | Kind | Agreement |
|---|---|---|
| Typed Relation to Relational Typing | Customer and supplier, same team. The application imports the domain's types directly | The application never decides a schema or an expression type itself |
| Typed Relation to Ibis | The application owns a port (`RelationRuntime`); `IbisRuntime` is an anti-corruption layer | No Ibis type or term crosses the port. Handles are opaque. Only `rows` executes. Contract cases in `tests/test_runtime_contract.py` |
| mypy to Relational Typing | mypy is upstream; the plugin is an anti-corruption layer and a driving adapter | The plugin translates mypy types to field names, calls the schema algebra, and translates the result back. No mypy type enters the domain |
| saqala to Python typing | Conformist | Record classes and annotations are used as Python defines them. The library requires nothing of user classes |
| User code to saqala | Published language | The names in `saqala/__init__.py`, the error codes, and the static behavior asserted by `tests/static` |

## What does not cross a boundary

- Ibis and Arrow names appear only in `adapters/ibis_runtime.py`.
- mypy names appear only in `adapters/mypy_plugin.py`.
- The domain's errors are the only errors the application and adapters raise
  on purpose. Execution failures of the engine are wrapped in `ExecutionError`
  with the original as the cause. Failures of user code (a record constructor
  that raises) pass through unchanged.
- One name leaks by design: `Relation.to_ibis()` and `from_ibis()`. They are
  the specification's interop boundary, and naming the engine there is the
  point.
