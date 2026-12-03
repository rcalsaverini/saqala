# Public API

Everything importable from `saqala`. The static behavior described here is
asserted by `tests/static`; the runtime behavior by `tests/test_relation.py`
and `tests/test_expressions.py`.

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
)
# static type: Relation[Total]
# repr:        Relation[Total][id: int64, total: float64]

totals.to_objects()   # [Total(id=1, total=10.0), Total(id=2, total=225.0)], in no defined order
```

## Record types

A record type is a dataclass, a NamedTuple or a TypedDict whose fields are
`bool`, `int`, `float` or `str`, each optionally `| None`. Nothing has to be
imported from saqala to declare one.

Not supported (`RSC501`): dataclass fields with `init=False`; a dataclass
whose constructor needs arguments that are not fields; TypedDict keys that are
not required; any other field type.

`schema_of(Record)` returns the `Schema` a record type declares.

## Sources

| Call | Static type | Notes |
|---|---|---|
| `from_objects(records)` | `Relation[T]` for `Iterable[T]` | The class of the first record is the schema. Empty collections and dicts need a witness (`RSC502`) |
| `from_objects(records, schema=T)` | `Relation[T]` | The witness decides. Every record is validated against it (`RSC501`) |
| `from_ibis(table)` | `Relation[DynamicRow]` | Takes the schema Ibis reports. Unsupported column types are `RSC101` |
| `from_ibis(table, schema=T)` | `Relation[T]` | The table must have exactly the record's fields with compatible types. Metadata only |
| `from_ibis(table, schema=T, assume_non_null=True)` | `Relation[T]` | Also accepts nullable columns for non-nullable fields. A null is then `RSC601` at materialization |

Records are validated before anything is loaded: wrong class, missing field,
wrong value type (`bool` is not an `int`), `None` in a non-nullable field, an
integer outside 64 bits. An `int` in a `float` field is accepted and stored as
a float. The iterable is consumed once.

## Relation

`Relation[T]` is covariant in `T`, immutable and lazy.

| Member | Result | Behavior |
|---|---|---|
| `schema` | `Schema` | The ordered runtime schema |
| `record_type` | `type \| None` | The associated record class; `None` for dynamic relations and TypedDict projections |
| `filter(predicate)` | `Relation[T]` | Keeps rows where the Boolean expression is true. A null predicate drops the row |
| `project(lambda p: R(...))` | `Relation[R]` | One declared record per row. Checked against the record's field types |
| `select(*names, **computed)` | `Relation[DynamicRow]` | The named fields in the given order, then the computed ones. At least one field |
| `add_columns(**computed)` | `Relation[DynamicRow]` | Appends. Every name must be new (`RSC203`) |
| `replace_columns(**computed)` | `Relation[DynamicRow]` | Recomputes in place. Every name must exist (`RSC201`). Types may change |
| `drop(*names)` | `Relation[DynamicRow]` | Every name must exist. At least one field must remain |
| `rename({old: new})` | `Relation[DynamicRow]` | Simultaneous. Collisions are `RSC101` |
| `as_type(R)` | `Relation[R]` | Field names must be exactly `R`'s (`RSC201`, `RSC203`), types compatible (`RSC205`, `RSC501`). Reorders to `R`'s order. Does not execute |
| `require(predicate)` | the same relation | Proves a schema predicate now, or raises with the predicate's code |
| `to_objects()` | `list[T]` | Executes. Builds records through their constructors, or dicts |
| `to_ibis()` | Ibis table | The underlying expression. Leaves the typed API. Does not execute |

Computed columns all read the input relation; they cannot refer to each other.

With the mypy plugin the five operations that return `Relation[DynamicRow]`
return a relation over an anonymous TypedDict instead (see
[static typing](static-typing.md)).

## Row lambdas

A lambda receives the row. A type checker treats the row as the record type
`T`; when the query is built it is a symbolic `Row`.

| Row type | Access |
|---|---|
| dataclass | `p.amount`; the record's own properties and methods |
| NamedTuple | `p.amount`, `p[1]`, unpacking |
| TypedDict, `DynamicRow` | `p["amount"]`, `**p` |

Supported in expressions:

| Python | Meaning |
|---|---|
| `+ - * /`, unary `-` | arithmetic; `/` is always float division |
| `+` on strings | concatenation |
| `== != < <= > >=` | comparison |
| `&`, `\|` | logical and, or. Parenthesize comparisons: `(a > 1) & (b < 2)` |
| `not_(x)` | logical not |
| `lit(value)` | a constant as an expression |
| `is_null(x)`, `is_not_null(x)` | null tests; never null themselves |
| `coalesce(x, default)` | `x`, or `default` where `x` is null |
| `cast(x, float)` | int to float, bool to int, int to str |

The helpers only work inside a row lambda.

Refused when the query is built (details in
[ADR-030](../adr/ADR-030-refuse-untranslatable-python.md)): `and`, `or`,
`not`, `if`, chained comparisons, `in`, `is`, `isinstance`, `match`, `//`,
`%`, `**`, string formatting, methods of the value type, a constant result
without `lit()`, and expressions that belong to another relation.

## Contracts

Static contracts are ordinary types used as the row type of a parameter:

```python
class HasAmount(TypedDict):                 # Contains
    amount: float

class OnlyAmount(TypedDict, closed=True):   # Exact (typing_extensions.TypedDict)
    amount: float

class Untaxed(TypedDict):                   # Has amount, Lacks tax
    amount: float
    tax: NotRequired[ReadOnly[Never]]

class Priced(Protocol):                     # Contains, for dataclass and NamedTuple rows
    @property
    def amount(self) -> float: ...

def expensive[S: HasAmount](rows: Relation[S]) -> Relation[S]:   # keeps the caller's row type
    return rows.filter(lambda p: p["amount"] > 100)
```

Runtime predicates are values checked by `require`:

```python
relation.require(And(Contains(schema_of(Purchase)), Lacks("tax")))
relation.require(ExactOrdered(Schema.of(id=int, total=float)))
```

`Has(name, type)`, `Lacks(name)`, `Contains(schema)`, `Exact(schema)`,
`ExactOrdered(schema)`, `And(*parts)`. Each has `check(schema) -> bool` and
`prove(evidence) -> Proof`. See the [domain model](domain-model.md).

## Other exports

`Schema`, `Field`, `ScalarType`, `ScalarKind`, `Facts`, `Proof`, `Verdict`,
`Predicate`, `DynamicRow`, and the error classes `SaqalaError`, `SchemaError`,
`UnknownFieldError`, `ExpressionError`, `RecordError`, `ConformanceError`,
`ExecutionError`. Every error has `code` and `message`. The code table is in
the [glossary](glossary.md#error-codes).

## mypy plugin

```ini
[mypy]
plugins = saqala.adapters.mypy_plugin
```

## Known limitations

- Scalars are `bool`, `int`, `float`, `str` only.
- One relation at a time: no joins, aggregation, ordering or limits.
- Rows have no defined order.
- `x / 0` is `inf` in a query (DuckDB) and an exception on a plain record.
- A test on a plain Python value inside a lambda (`limit is None`) is refused
  too; compute it outside.
- A helper function called from a lambda is not inspected for `is None` or
  `isinstance` tests.
- A projection into a TypedDict is not checked against the TypedDict's
  declared types when the query is built; `as_type` does that.
- Only DuckDB is tested.
