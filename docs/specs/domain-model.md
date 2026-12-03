# Domain model

The Relational Typing Context (`saqala.domain`). Everything here is a value or
a pure function. Decision records: [ADR-027](../adr/ADR-027-native-structural-contracts.md),
[ADR-033](../adr/ADR-033-scalar-vocabulary-nullability-conformance.md).

## Scalar types

`ScalarKind` is a closed enumeration: `BOOL`, `INT64`, `FLOAT64`, `STRING`.
`ScalarType(kind, nullable=False)` is a value object, printed as `float64` or
`float64?`.

`scalar_of(annotation)` maps `bool`, `int`, `float`, `str`, and each of them
with `| None`, unwrapping `Annotated`, `ReadOnly` and `Required`. Anything else
raises `RSC101`.

`scalar_of_value(value)` gives the type of a Python literal. `bool` is checked
before `int`. An integer outside 64 bits and `None` raise `RSC301`.

## Operator typing rules

`Operator` is a closed enumeration. `operator_result(operator, *operand_types)`
is the single entry point. The result is nullable if any operand is.

| Operators | Operands | Result kind |
|---|---|---|
| `+ - *` | int64, int64 | int64 |
| `+ - *` | numeric, numeric, at least one float64 | float64 |
| `/` | numeric, numeric | float64 |
| `+` | string, string | string |
| unary `-` | int64 | int64 |
| unary `-` | float64 | float64 |
| `== !=` | numeric with numeric, or two of the same kind | bool |
| `< <= > >=` | numeric with numeric, or string with string | bool |
| `& \|` | bool, bool | bool |
| `~` | bool | bool |

Every other combination raises `RSC301`. Booleans are not numeric. There is no
implicit conversion between strings and numbers.

Other rules:

| Function | Rule |
|---|---|
| `unify(a, b)` | The common kind of two alternatives: equal kinds, or float64 for int64 with float64 |
| `cast_result(source, kind)` | Certified casts: identity, int64 to float64, bool to int64, int64 to string. Nullability is kept |
| `fits(source, target)` | Same kind, or int64 into float64; a nullable source never fits a non-nullable target |
| `conform(value, type)` | The Python value as a member of the type, or `ValueError`. `bool` is not an integer; integers must fit 64 bits; an integer becomes a float where a float is declared; `None` only for nullable types |

## Schema

`Field(name, type)` and `Schema(fields)` are immutable values.

**Invariants of a schema**, checked on construction (`RSC101`):

- every name is a non-empty string;
- names are unique.

An empty schema is a valid value (predicates need it); a *relation* may not
have one.

Order is part of a schema: `Schema.of(a=int, b=float) != Schema.of(b=float, a=int)`.

**Schema algebra.** Each function returns a new schema or raises.

| Function | Result | Refuses |
|---|---|---|
| `project(names)` | The named fields, in the order given | unknown name `RSC201`; repeated name `RSC101` |
| `add(fields)` | The fields appended | a name already present `RSC203`; duplicates `RSC101` |
| `drop(names)` | The rest, order kept | unknown `RSC201`; repeated `RSC101` |
| `replace(fields)` | Same names and positions, new types | unknown `RSC201`; repeated `RSC101` |
| `rename(mapping)` | Same positions and types, new names, applied simultaneously | unknown `RSC201`; a resulting duplicate `RSC101` |
| `assume_non_null(names)` | The named fields made non-nullable | unknown `RSC201` |
| `associate(target, record)` | Nothing; checks that rows of this schema can become records of the target | missing `RSC201`; extra `RSC203`; kind mismatch `RSC205`; nullable into non-nullable `RSC501` |

`rename` being simultaneous means `{"a": "b", "b": "a"}` swaps two names.

These functions are the single authority on names and order. The relation use
cases call them at runtime, and the mypy plugin calls the same functions on
the names it sees in the source.

## Predicates

A predicate denotes a set of schemas. Each one normalizes to `Facts`:

| Part of `Facts` | Meaning |
|---|---|
| `required` | field name to exact scalar type |
| `absent` | names that must not exist |
| `closed` | no field outside `required` may exist |
| `order` | the exact field order, when it is determined |

| Predicate | Facts |
|---|---|
| `Has(name, type)` | required `{name: type}` |
| `Lacks(name)` | absent `{name}` |
| `Contains(schema)` | required: every field of the schema |
| `Exact(schema)` | the same, closed |
| `ExactOrdered(schema)` | the same, closed, with the schema's order |
| `And(*parts)` | the merge of the parts |

Types are matched exactly, nullability included: `Has("a", float)` is not
satisfied by a field of type `float64?` or `int64`.

**Merging** raises `RSC103` when the parts contradict each other: a field
required with two types, a field both required and absent, a closed set that
lacks a field another part requires, or two different orders. A closed set
with at most one field has a determined order.

**Checking** a concrete schema: `predicate.check(schema)` is a Boolean.

**Proving** from evidence: `goal.prove(evidence)` returns a `Proof`. The
evidence is a schema, `Facts`, or another predicate.

| Verdict | Meaning |
|---|---|
| `PROVEN` | every schema the evidence allows satisfies the goal |
| `DISPROVEN` | none does |
| `UNKNOWN` | some do and some do not |

`Proof.proven` is true only for `PROVEN`. A proof that is not proven carries
the code of the first failed obligation:

| Obligation | Disproven | Unknown |
|---|---|---|
| a required field is present | `RSC201` | `RSC202` |
| it has the required type | `RSC205` | |
| a forbidden field is absent | `RSC203` | `RSC204` |
| no other field exists (closed) | `RSC203` | `RSC204` |
| the order matches | `RSC206` | `RSC206` |

From a concrete schema the verdict is never `UNKNOWN`.

Examples, with `A = Schema.of(a=int)` and `AB = Schema.of(a=int, b=float)`.
The goal is the receiver and the evidence is the argument:

```python
Has("a", int).prove(Contains(A))        # PROVEN
Lacks("tax").prove(Contains(A))         # UNKNOWN, RSC204: an open contract cannot prove absence
Lacks("tax").prove(Exact(A))            # PROVEN
ExactOrdered(AB).prove(Exact(AB))       # UNKNOWN, RSC206
Has("a", float).prove(Contains(A))      # DISPROVEN, RSC205 (a is int)
```

## Errors

`SaqalaError(code, message)` is the base; `str(error)` is `"CODE: message"`.

| Class | Raised for |
|---|---|
| `SchemaError` | an ill-formed schema or an unmet obligation of an operation |
| `UnknownFieldError` | a missing field; also an `AttributeError`, so `hasattr(row, name)` works |
| `ExpressionError` | an ill-typed or untranslatable expression |
| `RecordError` | a record type, record value or association that does not fit |
| `ConformanceError` | the runtime disagreeing with the inferred schema or values |
| `ExecutionError` | the runtime failing while executing; the cause is chained |

The code table is in the [glossary](glossary.md#error-codes).
