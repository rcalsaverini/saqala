# ADR-026: A row lambda is typed as receiving the record itself

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-022 (encoding of schema terms into host types, Open), ADR-007 (start with mypy plugin feasibility, Proposed).
- **Deviates from:** specification sections 8.3 to 8.6, which type a row as `Row[S]` whose fields are `Expr[T]`.

## Context

In `relation.filter(lambda p: p.amount > 100)` something has to tell a type
checker what `p.amount` is. The specification says `p` is a `Row[Purchase]` and
`p.amount` an `Expr[float]`. The question for v0 was whether that works in
mypy, pyright and ty without a plugin, and if not, whether another encoding
keeps the goal (field names and operand types checked inside lambdas) and does.

## Alternatives considered

1. `Row[S]` with `Expr[T]` fields, natively.
2. `Row[S]` with `Expr[T]` fields, resolved by a mypy plugin.
3. Type the lambda parameter as `S` itself: `filter(predicate: Callable[[T], bool])`.

## Decision

Alternative 3. Statically, a row lambda receives the record type. At runtime it
receives a symbolic `Row`, and the same Python code builds a typed expression.

```python
def filter(self, predicate: Callable[[T_co], bool]) -> Relation[T_co]: ...
```

The helpers that cannot be spelled with operators are typed over plain values
too: `lit(1) -> int`, `coalesce(x: T | None, default: T) -> T`,
`is_null(x: object) -> bool`, `not_(x: bool) -> bool`, `cast(x, float) -> float`.

## Evidence

| Probe | Hypothesis | mypy | pyright | ty |
|---|---|---|---|---|
| `probe_07_honest_row` | `Row[S]` exposes fields as `Expr[T]` natively | fails | fails | fails |
| `probe_08_record_typed_row` | Typing the parameter as `S` checks expressions | holds | holds | holds |
| `probe_09_expr_operators` | `Expr[T]` can ban truth tests statically | fails | partial | fails |
| `plugin/probe_15_mypy_plugin` | A plugin makes `Row[S]` precise | holds | not loadable | not loadable |

Probe 07: the only native link from `Row[S]` to the fields of `S` is
`__getattr__`, so every field is `Expr[Any]`. A misspelled field and a wrongly
typed operand are both accepted by all three checkers.

Probe 08: with the record as the parameter type, misspelled fields, wrong
operand types, nullable operands and non-Boolean predicates are rejected by
all three, for dataclass, NamedTuple and TypedDict rows.

Probe 15: about a hundred lines of plugin make alternative 2 work in mypy.
pyright and ty then see `Expr[Any]` and reject nothing.

The public API fixtures `tests/static/api_02_rows.py` and
`api_03_typed_projection.py` assert the resulting behavior on all three
checkers. `tests/test_expressions.py` runs 26 lambdas both on real records and
as queries on DuckDB and requires equal values and equal Python types.

## Consequences

- Field access, operators, nullability and the Boolean result of a predicate
  are checked by every checker with no plugin. This is the main reason v0
  works out of the box.
- A lambda can be unit-tested by calling it on a plain record, as long as it
  uses operators only. The helpers need a row.
- Properties and methods of the record are usable in a query, because the row
  delegates to them (`p.total` where `total` is a property).
- Operand typing follows Python: an `int` is accepted where a `float` is
  expected. The runtime rule agrees (int with float gives float64).
- `~flag` is typed `int` by Python, and `not flag` cannot be symbolic, so
  negation is `not_(flag)`.
- Null tests are functions (`is_null(p.discount)`), not the methods the
  specification shows (`p.discount.is_null()`), because the static type of
  `p.discount` is `float | None`, which has no such method.
- Constants need `lit()`: a lambda returning `1.0` is indistinguishable from a
  lambda whose expression was lost to Python semantics.
- Anything valid on a real record type-checks, including code with no symbolic
  meaning (`if`, `and`, `is None`, `str.upper`). The runtime must refuse it.
  That obligation is ADR-030, and it is the cost of this decision.

## Why the others were rejected

- Alternative 1 gives no checking at all (probe 07).
- Alternative 2 makes precision depend on a plugin that only mypy can load, for
  the most common operation in the library. It also would not ban truth tests:
  `__bool__ -> Never` is ignored by mypy and ty (probe 09).

## Reconsider when

- Python typing gains a way to map a record type to a row of expressions
  (a mapped-type or key-of operator), making alternative 1 precise natively.
- The refusal rules of ADR-030 prove to have a hole that cannot be closed and
  causes silently wrong queries in practice.
- Operations are needed whose Python typing on plain values is wrong or
  missing (window functions, aggregates over a row are candidates).
