# saqala

ṣaqala, from the Arabic صَقَلَ, meaning to polish, burnish, smooth, or refine.

Typed relational queries over plain Python records. The schema of every query
is inferred and checked, by your type checker where Python typing allows it
and when the query is built otherwise. Execution is delegated to
[Ibis](https://ibis-project.org/) (DuckDB by default).

```python
from dataclasses import dataclass
from saqala import coalesce, from_objects

@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str
    discount: float | None = None

@dataclass(frozen=True)
class Total:
    id: int
    total: float

purchases = from_objects([Purchase(1, 10.0, "BRL"), Purchase(2, 250.0, "USD", 0.1)])

totals = (
    purchases
    .filter(lambda p: (p.currency == "BRL") | (p.amount > 100))
    .project(lambda p: Total(id=p.id, total=p.amount * (1 - coalesce(p.discount, 0.0))))
)                      # Relation[Total]; nothing has executed yet
totals.to_objects()    # list[Total]
```

mypy, pyright and ty all reject `p.amuont`, `p.currency > 100`,
`p.discount > 1.0` (nullable) and `Total(id=p.id)` in that code, with no plugin.

Record types are ordinary dataclasses, NamedTuples and TypedDicts. They import
nothing from saqala.

## Why Saqala?

Relational queries often lose the connection between a Python record type and the schema produced by an expression. Saqala investigates how far ordinary Python typing can preserve that connection: a projection into a declared record can be checked by a general-purpose type checker before any database work happens. Unlike a schema validator alone, the typed path also carries the output record type into downstream Python code. Ibis supplies execution rather than being replaced by another query engine.

This is also a type-system experiment: computed string-keyed schemas require a mypy extension today, while the record-based path works with multiple checkers. See the [static typing matrix](docs/specs/static-typing.md) for the evidence and boundaries.

## Status

**Maturity: Active development (experimental API).** Not a stable release.

Version 0: one relation at a time (`filter`, `project`, `select`,
`add_columns`, `replace_columns`, `drop`, `rename`, `as_type`), four scalar
types (`bool`, `int`, `float`, `str`, each optionally nullable), DuckDB. No
joins or aggregation yet.

The design decisions made for v0 are proposals awaiting review. Several depart
from the specification because of what the type checkers turned out to
support. Start with [docs/README.md](docs/README.md).

## Does it need a mypy plugin?

No for the typed path, yes for precise string-keyed operations.

- **Out of the box, on mypy, pyright and ty:** sources, `filter`, `project`,
  `as_type`, `to_objects`, structural contracts (`TypedDict`, `Protocol`) and
  schema-preserving generic functions.
- **Only when the query is built, unless the plugin is on:** `select('id',
  gross=...)`, `add_columns`, `replace_columns`, `drop` and `rename` return
  `Relation[DynamicRow]`. Python typing cannot compute a type from field names
  given as strings.
- **With `plugins = saqala.adapters.mypy_plugin`:** mypy computes the exact
  result schema of those five operations and reports wrong names statically.

Details and the evidence: [docs/specs/static-typing.md](docs/specs/static-typing.md).

## Documentation

- [docs/specs](docs/specs): the library as it is. Public API, domain model,
  architecture, glossary, static typing matrix, open questions.
- [docs/adr](docs/adr): why. ADR-026 to ADR-034, continuing the numbering of
  the specification.
- `typed-relational-dsl-specification.md` and
  `typed-relational-schema-inference-design.md`: the product requirements and
  the original design.
- `constitution.md`: the design principles the code follows.

## Development

Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync                # create .venv and install dev tools
uv run pytest          # domain, contract, DuckDB and type-checker fixture tests
uv run mypy
uv run pyright
uv run ty check
```

Layout:

```text
src/saqala/domain        schemas, typing rules, predicates; standard library only
src/saqala/application   relations, rows, records, the runtime port
src/saqala/adapters      Ibis runtime, mypy plugin
tests/probes             hypotheses about what type checkers do on their own
tests/static             the public API under mypy, pyright and ty
```

Type-checker fixtures carry inline expectations: `# E` (every checker must
report an error on this line), `# E: text`, `# E[mypy,ty]: text`. A line
without a marker must be clean. `tests/test_static_typing.py` runs them.
