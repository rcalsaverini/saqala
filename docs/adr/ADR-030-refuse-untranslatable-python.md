# ADR-030: Python that cannot be translated is refused when the query is built

- **Status:** Proposed. Implemented in v0, awaiting owner review.
- **Relates to:** ADR-026 (which creates the need for this decision), ADR-019 (fail closed on mismatch).

## Context

Under ADR-026 a type checker sees a row lambda receive a plain record. It
therefore accepts any Python that is valid on that record:

```python
relation.filter(lambda p: p.amount > 100 and p.currency == "BRL")   # `and`
relation.select(x=lambda p: p.discount if p.discount is not None else 0.0)
relation.select(x=lambda p: p.name.upper())
relation.select(x=lambda p: 1.0)
```

None of these can become a query. Some would raise by themselves. Others
would not: `p.discount is not None` is simply `True` on a symbolic value, so
the second lambda would silently become "select the discount". A query that
runs and means something else is the worst outcome this library can produce.

## Alternatives considered

1. Document the supported subset and trust the user.
2. Parse the source of each lambda and translate or reject its syntax tree.
3. Run the lambda on a symbolic row whose values refuse every operation that
   has no symbolic meaning, and inspect the bytecode only for the tests that
   cannot be intercepted.

## Decision

Alternative 3. Nothing executes against data; the lambda is called once, on a
symbolic row, when the operation is called.

| Python | What happens | Code |
|---|---|---|
| `and`, `or`, `not`, `if`, chained comparison, `in`, `bool()`, `max()` | `Expr.__bool__` raises | `RSC302` |
| `is`, `is not` | bytecode of the lambda is refused | `RSC302` |
| `isinstance`, `issubclass`, `match` patterns | bytecode of the lambda is refused | `RSC302` |
| `str()`, f-strings, `%` formatting | `Expr.__str__` and `__format__` raise | `RSC301` |
| methods of the value type (`.upper()`, `.is_integer()`) | `Expr.__getattr__` raises | `RSC301` |
| `//`, `%`, `**` | defined to raise "not certified" | `RSC301` |
| operands the typing rule does not allow (`name + 1`, `== None`) | the domain rule raises before anything is built | `RSC301` |
| a constant result (`lambda p: 1.0`) | the result is not an expression; the message says to use `lit()` | `RSC301` |
| an expression of another relation, or of an earlier call | every expression belongs to one row | `RSC302` |
| `abs()`, `round()`, `len()`, `int()`, hashing, indexing | Python raises `TypeError` | none |

The bytecode check covers the lambda, every function defined inside it, and
every property or method of the record that the row delegates to. It refuses
the instructions `IS_OP`, `POP_JUMP_IF_NONE`, `POP_JUMP_IF_NOT_NONE`, the
`MATCH_*` family, and any reference to the names `isinstance` or `issubclass`.

## Evidence

`tests/test_expressions.py` holds one parametrized list per row of the table
above (about 70 lambdas), each required to raise the stated code. The lists
were written from what a checker accepts: every lambda in
`PYTHON_ONLY_CONTROL_FLOW`, `IDENTITY_TESTS`, `TYPE_TESTS` and
`UNSUPPORTED_BUT_WELL_TYPED` is well typed against the record.

`test_type_tests_are_refused` first calls each lambda on real records to show
it is ordinary working Python, then requires the query to be refused.

## Consequences

- The supported expression language is defined by what the symbolic values
  allow, in one module, and each refusal names what to use instead.
- Errors appear at the line that builds the query, before any data is read.
- A test on a plain Python value inside a lambda is refused as well:
  `lambda p: p.amount > (0 if limit is None else limit)` must compute the
  bound outside the lambda. This is a false positive accepted for safety.
- The bytecode check depends on CPython instruction names. A new Python
  version can rename them. The parametrized lists fail if that happens.
- **Known gaps.** A free function called from the lambda is not inspected, so
  `lambda p: helper(p.discount)` where `helper` tests `is None` builds a wrong
  query. `repr()` of an expression returns a string, so concatenating it into
  a Python string is not caught unless that string is then returned as a
  column (which is refused as a constant). `p.x.__class__ == float` is `False`.
  These are recorded in `specs/open-questions.md`.

## Why the others were rejected

- Alternative 1 allows silently wrong queries, which the specification rules
  out (fail closed).
- Alternative 2 needs the source text, which is not always available (lambdas
  built dynamically, some interactive sessions), and it amounts to writing a
  second front end for Python expressions. It would also not see through
  record properties and helper functions any better than alternative 3 does.

## Reconsider when

- A silently wrong query is found that passes all of the rules above.
- CPython changes the instructions used for identity or pattern tests.
- The false positives on plain Python values inside lambdas become a
  frequent complaint; tracking with `sys.monitoring` would then be the
  alternative to evaluate.
