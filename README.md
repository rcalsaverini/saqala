# saqala

ṣaqala, from the Arabic صَقَلَ, meaning to polish, burnish, smooth, or refine.

A typed relational DSL for Python. See `typed-relational-dsl-specification.md`
(product requirements and language specification) and
`typed-relational-schema-inference-design.md` (schema inference and checker
integration design).

## Skeleton

This repository currently contains a spike skeleton for experimenting with
schema type inference, not a working library.

- **Tooling:** [uv](https://docs.astral.sh/uv/) for dependency and build
  management, Python 3.14 (`uv python install`, `uv sync`).
- **Static checkers:** [mypy](https://mypy-lang.org/),
  [ty](https://docs.astral.sh/ty/) and
  [pyright](https://microsoft.github.io/pyright/) run on every commit (see
  `.github/workflows/ci.yml`) and over type-inference fixtures.
- **Package:** `src/saqala` holds a barebones runtime (`Relation`,
  `from_objects`, `select`/`filter`/`drop`, `as_type`, `to_objects`, the
  `Contains`/`Exact`/`ExactOrdered`/`Has`/`Lacks`/`And` predicates and
  `schema_of` record extraction).
- **Type-inference tests:** `tests/types/fixtures/*.py` are checked by all
  three checkers through `tests/types/test_type_inference.py`. Expectations
  are inline: `# E: substring` (every checker must flag the line) and
  `# E[mypy]: substring` / `# E[ty]: ...` / `# E[pyright]: ...` for
  checker-specific behavior. Run with `uv run pytest`.

```sh
uv sync                # create .venv on Python 3.14 and install dev tools
uv run pytest          # runtime tests + per-checker inference fixtures
uv run mypy src tests
uv run ty check
uv run pyright
```
