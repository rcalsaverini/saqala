# ADR-034: What v0 contains and what it defers

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-021 (no federation, DB-API portability or raw SQL typing in the MVP, Proposed), and the MVP column of the specification's API table (section 8).

## Context

The request for v0 was a working MVP whose shape is decided by what the type
checkers can verify. The specification's MVP list is longer than what could be
built and certified in one step, and several of its items depend on decisions
that the probes changed (ADR-026 to ADR-029).

## Decision

**In v0:**

| Area | Content |
|---|---|
| Sources | `from_objects` (dataclass, NamedTuple, TypedDict; witness), `from_ibis` (with or without a declared schema) |
| Operations | `filter`, `project`, `select`, `add_columns`, `replace_columns`, `drop`, `rename`, `as_type`, `require` |
| Expressions | `+ - * /`, comparisons, `& \| ~`, unary `-`, `lit`, `is_null`, `is_not_null`, `coalesce`, `not_`, `cast` |
| Scalars | `bool`, `int`, `float`, `str`, each optionally nullable |
| Contracts | Native structural types (static); `Has`, `Lacks`, `Contains`, `Exact`, `ExactOrdered`, `And` (runtime, three-valued proof) |
| Materialization | `to_objects` into the associated record type or dicts; `to_ibis` |
| Static checking | Native on mypy, pyright and ty; optional mypy plugin for string-keyed operations |
| Runtime | Ibis with DuckDB |

**Deferred, with the reason:**

| Item | Specification | Reason |
|---|---|---|
| `validate_as(T)` | MVP | `from_ibis(table, schema=T)` and `as_type(T)` cover the metadata check. What remains is validating data (a null scan), which needs a decision on when a scan is acceptable (ADR-033). |
| `UnknownSchema` relations | MVP | Every v0 relation has a known runtime schema, because Ibis always reports one. Statically, the unknown case is `Relation[DynamicRow]`. A separate unknown-schema state had nothing to represent. |
| Joins, aggregation, `distinct`, ordering, limits, `union_all` | Next | Each needs schema rules, a port method and contract cases. None is needed to answer the v0 questions. |
| `from_arrow`, `from_dataframe`, `from_table`, `scan_*`, `to_arrow`, `to_pandas`, `to_sql` | Next | Reachable today through `from_ibis` and `to_ibis`. |
| `to_objects(execution=...)` | MVP | See "Execution context" below. |
| `Add[S, F]` and other schema-transforming generics | Core ambition (ADR-006) | No native spelling exists (ADR-027). Needs the plugin and symbolic schema terms. |
| Static field order | ADR-012 | Checked at build time by `require(ExactOrdered(...))`. Probe 05 shows a plugin could carry it. |
| Symbolic schema terms and a constraint solver in the checker | Design document | The plugin works on concrete names only. The three-valued proof exists in the domain and is used at runtime. |
| Backends other than DuckDB | ADR-015 | Not certified. `from_ibis` accepts any Ibis table, and nothing stops a query from running elsewhere, but only DuckDB is tested. |
| Execution context (caller-supplied connection, options) | Section 12.3 | `from_objects` uses Ibis's default in-memory backend. `from_ibis` runs on whatever backend the table is bound to. |
| Decimal, dates, timestamps, UUID, nested types | ADR-013 | Staged, as the specification says. |
| `//`, `%`, `**`, string functions, `CASE` | Not listed | Not certified: backend semantics differ from Python's for negative operands and need their own rules. |
| The specification's exception names (`SchemaRequiredError`, `SourceValidationError`, ...) | Section 16.2 | v0 has seven classes and stable codes. The specification says to keep the taxonomy small. |

## Evidence

The v0 content is covered by 478 tests: the typing domain without any engine,
69 fixture checks (23 fixtures, each on three type checkers), the port
contract on a fake and on Ibis, orchestration on a fake, and end-to-end
behavior on DuckDB. mypy (strict), pyright and ty report no errors on the
package and its tests.

The specification's walkthrough (section 8.3, `q1` to `q5`) runs with one
change: a field of a dynamic row is read as `p["gross"]`, because that is
what a checker accepts on `dict[str, Any]` and on the plugin's TypedDicts
(`test_the_specification_walkthrough`, `api_07_mypy_plugin.py`).

## Consequences

- v0 is usable for single-table queries over in-memory records and over
  existing Ibis tables, end to end, with typed results.
- It is not yet a general query library. The first missing piece a user will
  hit is joins or aggregation.
- Two MVP items of the specification are absent by decision (`validate_as`,
  `UnknownSchema`) and need the owner's confirmation.

## Alternatives rejected

- **Implement the whole MVP list.** Several items depend on decisions this
  version was meant to inform, and each operation added before those are
  reviewed is one more to redo.
- **Defer the plugin.** The request asked specifically whether a plugin is
  needed. A working one, with a fixture that runs on every test run, is the
  only reliable answer.

## Reconsider when

- The owner reviews ADR-026 to ADR-033. The order of the deferred items
  depends on which of those stand.
