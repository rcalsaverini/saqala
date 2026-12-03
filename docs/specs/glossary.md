# Glossary

The vocabulary used in code, tests and documents, by bounded context.

**Origin** says where a term comes from:

- **spec**: used with this meaning in `typed-relational-dsl-specification.md`
  or `typed-relational-schema-inference-design.md`.
- **proposed**: introduced during the v0 implementation. Per the constitution
  these are proposals until the owner approves them.

## Relational Typing Context (`saqala.domain`)

The language of schemas and of what can be proven about them. No rows, no
queries, no records, no engine.

| Term | Meaning | In code | Origin |
|---|---|---|---|
| Scalar kind | One of the four value domains: bool, int64, float64, string | `ScalarKind` | spec (vocabulary), proposed (name) |
| Scalar type | A scalar kind plus a nullability flag. Written `float64` or `float64?` | `ScalarType` | spec |
| Nullable | The type admits the null value. A flag, never a union of types | `ScalarType.nullable` | spec |
| Field | A name with a scalar type | `Field` | spec |
| Schema | An ordered sequence of fields with unique, non-empty names. Order is part of it | `Schema` | spec ("logical schema") |
| Schema algebra | The functions that give the result schema of an operation: project, add, drop, replace, rename | methods of `Schema` | spec |
| Operator | One of the certified scalar operators | `Operator` | proposed (name) |
| Certified | Supported with a typing rule and tested against the runtime. Everything else is refused | | spec |
| Typing rule | The function from operand types to result type for an operator | `operator_result`, `unify`, `cast_result` | spec ("signature table") |
| Fits | A column type may populate a record field: same kind or int64 into float64, and not nullable into non-nullable | `fits`, `Field.accept` | proposed (name); the rule answers ADR-023 |
| Conform | A Python value belongs to a scalar type | `conform` | proposed |
| Predicate | A proposition about a schema. It never changes the schema | `Predicate` | spec ("constraint", "contract") |
| Has | The field exists with exactly this type | `Has` | spec |
| Lacks | No field has this name | `Lacks` | spec |
| Contains | Every field of a shape exists with its exact type; other fields are allowed | `Contains` | spec |
| Exact | The fields are exactly those of a shape, in any order | `Exact` | spec |
| ExactOrdered | The fields are exactly those of a shape, in the same order | `ExactOrdered` | spec |
| And | All parts hold | `And` | spec |
| Facts | The normal form of a predicate: required field types, forbidden names, whether the field set is closed, and the order if known | `Facts` | spec (design document: "facts") |
| Closed | Nothing but the listed fields may exist | `Facts.closed` | spec |
| Verdict | Proven, disproven or unknown | `Verdict` | spec (three-valued result) |
| Proof | A verdict with the code and reason of the first obligation that failed. Unknown is never a success | `Proof` | spec |
| Contradiction | A conjunction no schema can satisfy (`RSC103`) | raised by `Facts.merge` | spec |

## Typed Relation Context (`saqala.application`)

The language of queries: what the user of the library writes.

| Term | Meaning | In code | Origin |
|---|---|---|---|
| Relation | A lazy, immutable query whose rows have a known schema. A bag: duplicates are kept, order is not defined | `Relation[T]` | spec |
| Row type | The static type parameter `T` of `Relation[T]`: a record type or a structural contract | `T_co` | proposed (see ADR-026, ADR-027) |
| Record | A plain Python value of a record type | | spec ("POPO") |
| Record type | A dataclass, NamedTuple or TypedDict class with supported field types | | spec |
| Record family | Which of the three a record type is | `RecordFamily` | proposed |
| Record shape | A record type normalized to its schema, with its codec | `RecordShape`, `shape_of` | spec (`RecordShape`) |
| Associated record type | The record type a relation's rows materialize into. Absent for dynamic relations | `Relation.record_type` | spec ("associated") |
| Dynamic row | The row type of a relation whose schema is known only when the query is built: `dict[str, Any]` | `DynamicRow` | proposed |
| Row | The symbolic row a lambda receives when a query is built. Field access yields expressions | `Row` | spec |
| Expression | A typed symbolic scalar over one row | `Expr` | spec |
| Row lambda | A function from a row to an expression, written by the user | `Column[T]`, predicate arguments | spec |
| Scope | The row an expression belongs to. Expressions of different rows cannot be combined | `Expr.row` | spec ("scope") |
| Literal | A constant as an expression | `lit` | spec (concept), proposed (function name) |
| Source | A relation not derived from another: from records or from an existing Ibis table | `from_objects`, `from_ibis` | spec |
| Witness | A record type passed as `schema=` to say what the schema of a source is | `schema=` | spec (design document) |
| Ingest | Establish a relation over in-memory records | `ingest` | proposed |
| Adopt | Establish a relation over an expression that already exists in the runtime | `adopt`, `RelationRuntime.adopt` | proposed |
| Filter | Keep the rows where a Boolean expression is true | `Relation.filter` | spec |
| Project | Build one declared record per row | `Relation.project` | proposed (ADR-028) |
| Select | Keep named fields and append computed ones | `Relation.select` | spec |
| Add columns | Append computed fields; every name must be new | `Relation.add_columns` | spec |
| Replace columns | Recompute existing fields in place | `Relation.replace_columns` | spec |
| Drop | Remove fields | `Relation.drop` | spec |
| Rename | Rename fields simultaneously, old name to new name | `Relation.rename` | spec |
| Associate | Attach a record type whose fields match exactly; reorders to the record's order | `Relation.as_type` | spec |
| Require | Assert a predicate about a relation's schema when the query is built | `Relation.require` | spec (design document) |
| Materialize | Execute the query and build one object per row | `Relation.to_objects` | spec |
| Assume non-null | The caller's promise that columns reported as nullable hold no nulls | `assume_non_null=` | proposed (ADR-033) |
| Conformance | Agreement between what was inferred and what the runtime reports or returns | `ConformanceError` | spec |
| Runtime | Whatever builds and executes the delegated query. In v0, Ibis | `RelationRuntime` | spec |
| Handle | A relation or expression of the runtime, opaque to this context | `RelationHandle`, `ExpressionHandle` | spec |
| Observed field | A column as the runtime reports it | `ObservedField` | proposed |

## Checker adapter (`saqala.adapters.mypy_plugin`)

| Term | Meaning | Origin |
|---|---|---|
| String-keyed operation | `select`, `add_columns`, `replace_columns`, `drop`, `rename`: field names are strings or keywords | proposed |
| Exact (of a row type) | The row type lists every column. True after `select` or for a closed TypedDict | proposed (ADR-029) |

## Translations at the boundaries

| Outside term | Inside term | Where |
|---|---|---|
| Python annotation `float \| None` | scalar type `float64?` | `domain.scalars.scalar_of` |
| Ibis `dt.Int64`, Arrow `int64` | scalar kind `INT64` | `adapters.ibis_runtime` |
| Ibis table expression | relation handle | `adapters.ibis_runtime` |
| mypy `TypedDictType`, dataclass metadata | field names of a row type | `adapters.mypy_plugin` |
| open TypedDict | Contains | by the type checker (ADR-027) |
| closed TypedDict | Exact | by the type checker |
| `NotRequired[ReadOnly[Never]]` | Lacks | by the type checker |

## Terms deliberately not used

- **Table, column, dataframe** for the library's own concepts. The domain says
  relation and field. "Column" appears in two operation names taken from the
  specification (`add_columns`, `replace_columns`) and in the adapter.
- **Entity, aggregate, repository, domain event.** The model is values and
  functions (specification ADR-016).

## Error codes

Codes up to the 500 range come from the design document. `RSC601` and `RSC701`
are proposed.

| Code | Meaning | Class |
|---|---|---|
| `RSC101` | Ill-formed schema: duplicate or empty names, no fields, unsupported type | `SchemaError` |
| `RSC103` | Contradictory predicate | `SchemaError` |
| `RSC201` | Required field is missing | `SchemaError`, `UnknownFieldError` |
| `RSC202` | Presence or type cannot be proven | `SchemaError` |
| `RSC203` | A field exists that must not | `SchemaError` |
| `RSC204` | Absence cannot be proven | `SchemaError` |
| `RSC205` | Field type mismatch | `SchemaError` |
| `RSC206` | Field order mismatch | `SchemaError` |
| `RSC301` | Invalid scalar expression | `ExpressionError` |
| `RSC302` | Truth, identity or type test on a symbolic value; expression used outside its row | `ExpressionError` |
| `RSC501` | Record type, record value or association does not fit | `RecordError` |
| `RSC502` | A source carries no schema and no witness was given | `RecordError` |
| `RSC601` | The runtime disagrees with the inferred schema, or returned a value outside it | `ConformanceError` |
| `RSC701` | The runtime failed while executing | `ExecutionError` |
