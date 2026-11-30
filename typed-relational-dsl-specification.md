# Typed Relational DSL for Python

## Product requirements, language specification and architectural design

**Version:** 0.1.0 · **Status:** Proposed engineering baseline · **Date:** 2026-11-30

**Working title:** Typed Relational DSL (TRDSL). The illustrative import name `relational` is a placeholder, not a package-name or trademark decision.

**Purpose of this document:** establish the requirements, domain model, API contracts, architectural boundaries, decisions, validation strategy and initial delivery plan for a Python library that provides static relational schema typing and a plain-old-Python-object (POPO) oriented interface over existing query technology.

**Reading convention:** MUST denotes a mandatory requirement at the specified delivery stage; SHOULD denotes a default that needs justification to depart from; MAY denotes optional behavior. All code examples are proposed API contracts and typing test fixtures, not runnable examples of an existing package. Decisions marked **Established** capture direction agreed in the design discussion; **Proposed** are recommendations introduced here; **Open** are unresolved and require evidence. MVP means the first usable release, not merely a proof of concept. The initial spike is intentionally smaller.

---

## Contents

1. Executive summary and product thesis
2. Problem, goals, stakeholders and scope
3. Requirements and prioritization
4. Ubiquitous language and semantic foundations
5. Schema type system and constraint calculus
6. Expression and relational typing rules
7. POPO model and boundary semantics
8. High-level public API specification
9. SQL and external data integration
10. Strategic domain-driven design
11. Tactical domain-driven design
12. Hexagonal architecture, ports and adapters
13. Static checker integration and feasibility gates
14. Runtime delegation and conformance
15. Non-functional requirements
16. Error model and developer experience
17. Testing and acceptance criteria
18. Delivery plan and scope gates
19. Architectural decision records
20. Risks, unresolved questions and evolution rules
21. References and traceability

---

# 1. Executive summary and product thesis

Python data-processing libraries routinely know the names and types of columns at runtime. Ordinary Python type checkers, however, do not generally infer the evolving schema of an arbitrary query as a first-class type. They cannot reliably express contracts such as “accept any relation containing a non-nullable numeric `amount` field, forbid a field named `tax`, and return the input schema extended by a non-nullable `tax` field.” A function can therefore type-check while containing misspelled columns, invalid scalar operations, incompatible joins, or an incorrect result shape.

The proposed library treats a relational program as a statically typed program embedded in Python. It gives schemas their own small algebra, allows predicates over schemas, infers the schema produced by operations, and connects relational schemas with ordinary typed Python objects. The project is a language and type-system project. Query execution is infrastructure to be purchased with dependencies rather than rebuilt.

The initial runtime target is Ibis. Ibis already exposes immutable table expressions, ordered runtime schemas, scalar expressions, relational transformations, compilation, and multiple execution backends [R1–R4]. DuckDB is the initial local execution target. PostgreSQL is a later integration target for actual application queries. Arrow and existing Ibis conversion mechanisms provide interchange and materialization. Mypy is the initial candidate host for static integration, subject to a strict feasibility experiment [R5].

The project does not need an independent logical query IR, query optimizer, query planner, SQL compiler, vectorized execution engine, distributed runtime, storage subsystem, or general Python type checker. It does need a representation for *schema types and symbolic type-level transformations*. That representation is an original domain model, but it is not an executable query plan.

The defining property is the ability to reason about a relational function without evaluating data and without knowing the storage backend. A function over a structurally constrained relation should be callable with lists of dataclasses, typed dictionaries, database tables, Parquet data, or other supported sources, once a schema has been established. The same static relation contract should apply regardless of the physical representation.

A successful MVP demonstrates the following end-to-end experience:

```python
@dataclass(frozen=True)
class Product:
    id: int
    price: float
    quantity: int

@dataclass(frozen=True)
class InventoryValue:
    product_id: int
    value: float

def inventory_value(
    products: Relation[Contains[Product]],
) -> Relation[InventoryValue]:
    return products.select(
        product_id=lambda p: p.id,
        value=lambda p: p.price * p.quantity,
    ).as_type(InventoryValue)

rows: list[Product] = ...
query = inventory_value(from_objects(rows))
result = query.to_objects()  # inferred list[InventoryValue]
```

The checker should reject a missing `price`, an incompatible `quantity`, a reference to an undeclared column, or a result that cannot be materialized as `InventoryValue`. The query is constructed without reading rows. Actual execution and physical type mapping follow the documented runtime contract.

There is one important distinction in the product thesis: a known schema is not proof that a source actually conforms to it. Static correctness is conditional on the truth of source contracts and on backend semantics. Runtime validation and explicit trust boundaries are therefore essential. They complement, rather than replace, static checking.

# 2. Problem, goals, stakeholders and scope

## 2.1 Problem statements

- Python's ordinary nominal typing does not model the structural evolution of a relation's fields across arbitrary operations.
- Runtime schema frameworks catch some errors only after the program is executed or source data is available.
- SQL query builders and dataframes often return expression objects whose Python types are much less precise than the runtime relation schema.
- Data processing functions are frequently coupled to full nominal record types or backend-specific dataframe classes even when they need only two fields.
- Traditional ORM abstractions impose object lifecycle, persistence mapping, identity management and mutation tracking that are unnecessary for functional query construction.
- Reimplementing backend execution to obtain better typing would duplicate mature work and obscure the project's differentiating feature.

## 2.2 Product goals

| ID | Goal | Evidence of achievement |
|---|---|---|
| G01 | Statically known, well-formed schemas | Named fields, exact order, scalar types and nullability are represented and checked. |
| G02 | Schema inference | Intermediate query schemas are inferred from source types and operations without user repetition. |
| G03 | Expressive schema contracts | Open, exact, ordered and negative constraints are checked; generic transformations preserve unknown fields. |
| G04 | POPO-first development | Dataclasses, NamedTuples and TypedDicts can be used without library inheritance or database annotations. |
| G05 | Functional composition | Immutable relational transformations can be composed and reused independently of data origin. |
| G06 | Runtime reuse | Ibis constructs and executes queries; the project owns no physical execution machinery. |
| G07 | Incremental adoption | Unknown input schemas can be explicitly validated, or used through a clearly dynamic API. |
| G08 | Sound, understandable diagnostics | Unsupported, invalid and unproven constructs are distinguished instead of silently losing type precision. |

## 2.3 Stakeholders and representative jobs

**Application developer:** write a query in an infrastructure adapter, receive a list of domain-owned dataclasses or DTOs, and detect incompatible selections before running the application. Use plain Python types for inputs and outputs; avoid leaking SQL/ORM abstractions into business objects.

**Data engineer:** declare a minimum input contract for a reusable transformation, preserve unrelated fields, catch schema drift before deployment when metadata is versioned, and execute using an existing backend.

**Data scientist:** work with Arrow, pandas, Polars or lists of typed records; use incremental schemas for experimentation and strict schemas for reusable production pipelines.

**Library author:** define a transformation once with a precise return-schema expression and compose it with other typed transformations. Do not write checker hooks for every user-defined helper.

**Maintainer:** evolve the type calculus independently from Ibis or checker upgrades. Evaluate new runtime adapters without rewriting the domain rules.

## 2.4 In scope, phased

The first feasibility spike covers schema extraction, concrete projection, open/negative constraints, lambda contextual typing and a generic schema transformation. The MVP covers typed sources, essential projections and scalar expressions, filtering, schema changes, materialization, and an explicit Ibis escape hatch with DuckDB integration. Joins and aggregation are targeted for the first expansion unless their type rules and runtime correspondence are already validated during MVP development.

The wider product includes joins, grouping, nullability-aware aggregation, compatible set/bag operations, ordering, selected file adapters and read-only database queries. Support for arbitrary Ibis operations is deliberately incremental.

| Integration | MVP commitment | Longer-term direction |
|---|---|---|
| Typed Python collections | Required | Streaming/iterator improvements where supported |
| DuckDB | Required local reference integration | Production analytical usage |
| Ibis expressions | Required import/export | Wider operation coverage |
| pandas, Polars, Arrow | Candidate thin conversions; certify individually | Native Ibis engines where appropriate |
| PostgreSQL and other databases | No initial certification beyond DuckDB | Ibis backend integration and schema drift tooling |
| CSV and Parquet | Candidate thin source adapters | Predicate pushdown delegated to backend |
| HDF5 and Avro | Deferred | External reader or existing backend, no custom parser |
| NumPy structured arrays | Deferred | Explicit row mapping |
| NumPy named dimensions / xarray | Deferred | Dense relational view or separate extension |
| Spark | Deferred | Existing Ibis backend, tested supported subset |
| Arbitrary DB-API drivers | Deferred | Driver support is not implied by Ibis portability |
| Raw SQL static analysis | Deferred | Separate frontend, if justified |
| Inserts, updates, deletes | Deferred | Separate typed command semantics |

## 2.5 Explicit non-goals

The project MUST NOT introduce a general Python checker, fork Ibis as a matter of course, write a query optimizer, implement SQL execution, design a new storage format, implement Arrow or dataframe kernels, build a distributed scheduler, or create bespoke adapters for every SQL dialect. It is not a replacement for an ORM's persistence lifecycle or migration system. It does not promise static verification of arbitrary runtime Python code, arbitrary raw SQL, data values, referential integrity, authorization, performance, row counts, transaction isolation or business correctness.

A backend-specific operation MAY be exposed through an escape hatch, but that does not make it part of the portable typed DSL. Backend support is a certified operation-by-operation property, not a blanket claim.

# 3. Requirements and prioritization

Priorities: **Gate** = must be demonstrated before architectural commitment; **MVP** = mandatory first release; **Next** = planned extension; **Later** = explicit backlog, no commitment. Requirement IDs are stable identifiers for tests and future ADRs. An MVP release cannot advertise an unimplemented requirement as satisfied.

## 3.1 Functional requirements: schema declaration and inference

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-S01 | MVP | Represent ordered unique named fields with logical scalar types and explicit nullability. Construction rejects duplicate names and unsupported field types. |
| FR-S02 | MVP | Extract schemas from typed dataclasses, NamedTuples and required-key TypedDicts without modifying their classes. |
| FR-S03 | MVP | Infer `from_objects(xs)` from a statically known homogeneous typed collection, including empty collections whose element type is known; runtime reification is a separate boundary requirement. |
| FR-S04 | MVP | Provide an explicit schema declaration independent of a Python record class. Invalid names and conflicting declarations produce diagnostics. |
| FR-S05 | MVP | Represent a schema independently of its eventual output record class. Two structurally equal schemas may have distinct materializers. |
| FR-S06 | MVP | Distinguish an unknown schema from a concrete empty schema, from a concrete nullable schema, and from an open schema constraint. |
| FR-S07 | MVP | Infer named intermediate schemas for every certified operation. Static inference cannot depend on executing Ibis or inspecting data. |
| FR-S08 | Gate | Represent a schema variable, its constraints and a symbolic return-schema transformation. A generic function must be verifiable without enumerating its callers. |
| FR-S09 | Next | Support additional POPO shapes, nested records, explicit scalar annotations and composite types under documented conversion rules. |
| FR-S10 | MVP | Render inferred schemas in human-readable ordered form in diagnostics and checker reveal output where feasible. |

## 3.2 Functional requirements: contracts and constraints

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-C01 | MVP | Require that named fields exist with specified types. Reject absent and incompatible fields. |
| FR-C02 | MVP | Accept additional fields under an open structural constraint. A caller's unrelated fields are not discarded at runtime. |
| FR-C03 | MVP | Require exact field membership and optionally exact field ordering. Reject any missing, additional or wrongly ordered field as specified. |
| FR-C04 | MVP | Express field absence explicitly. A known present field fails; an unconstrained open schema cannot prove absence. |
| FR-C05 | MVP | Compose supported constraints with conjunction. Contradictory constraints are rejected when detectable within the supported fragment. |
| FR-C06 | Gate | Check entailment from generic declared assumptions to constraints needed by a function body, including absence. |
| FR-C07 | Gate | Preserve unknown fields and their order through generic transformations that promise preservation. |
| FR-C08 | Next | Support relative order, general disjunction and restricted negation when solver behavior is defined. |
| FR-C09 | MVP | Distinguish a disproved constraint from an unproven constraint. Both fail a strict proof obligation, with different diagnostics. |
| FR-C10 | MVP | Explicitly validate an unknown source against a concrete schema contract and return a typed relation after successful validation. |

## 3.3 Functional requirements: DSL and expressions

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-E01 | Gate | Provide contextual symbolic row access in a lambda; valid fields resolve to typed expressions and invalid fields fail checking. |
| FR-E02 | MVP | Support literal expressions, column references, documented arithmetic, comparisons and explicit Boolean combinators. |
| FR-E03 | MVP | Reject incompatible operand types, implicit lossy coercions outside the approved type matrix, and expressions referencing unrelated bindings. |
| FR-E04 | MVP | Enforce Boolean filter predicates, including documented nullable Boolean semantics. |
| FR-E05 | MVP | Support explicit null checks, coalesce and casts for certified scalar types. |
| FR-E06 | MVP | Make symbolic expression truth testing fail at runtime; reject Python `and`, `or`, `not` and conditional truth tests statically where feasible. |
| FR-E07 | Next | Support typed aggregations with context-specific result types and nullability. Reject aggregation in inappropriate contexts. |
| FR-E08 | MVP | Avoid evaluating arbitrary Python user code during static checking. Runtime lambdas construct expressions only; arbitrary unsupported functions are rejected or use an explicit unsafe extension. |
| FR-E09 | Next | Support reusable expression helpers with minimum row requirements and binding-safe composition. |

## 3.4 Functional requirements: relational transformations

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-R01 | MVP | `select` projects, computes and reorders fields; output schema follows explicit selection order. |
| FR-R02 | MVP | `filter` preserves the exact input schema and record association when still valid. |
| FR-R03 | MVP | `add_columns` adds only absent names, appends them in argument order, and preserves all existing fields. |
| FR-R04 | MVP | `replace_columns` replaces only present fields, preserves their positions, and updates their types. |
| FR-R05 | MVP | `drop` removes specified present fields; missing or duplicate requested names fail. |
| FR-R06 | MVP | `rename` simultaneously renames known fields without changing their positions; collisions fail. |
| FR-R07 | Next | Inner and left joins infer result fields and enforce binding, type compatibility, collision and nullability rules. |
| FR-R08 | Next | Grouping and aggregation infer group keys and result fields, reject illegal expressions, and model empty-input behavior. |
| FR-R09 | Next | Union/union-all require compatible schemas under explicit alignment policy. |
| FR-R10 | Next | Distinct, order and limit preserve schema; row-order semantics remain separate from field ordering. |
| FR-R11 | MVP | All transformations are immutable with respect to the relation descriptor and do not mutate the underlying source. |
| FR-R12 | MVP | Certified schema rules agree with the runtime expression schema or fail closed with a conformance error. |
| FR-R13 | Later | Additional operations are introduced only through a documented type rule, runtime mapping and conformance tests. |

## 3.5 Functional requirements: POPOs and execution boundaries

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-P01 | MVP | Accept ordinary POPOs and typed records as source data without imposing a framework base class or persistence metadata. |
| FR-P02 | MVP | Associate a relation with a compatible record type via `as_type(T)` without executing it. |
| FR-P03 | MVP | `to_objects()` for an associated relation returns `list[T]` and constructs records through a defined mapping. |
| FR-P04 | MVP | Reject incompatible result shapes, nullable-to-nonnullable assignments, unsupported constructors and missing required constructor fields. |
| FR-P05 | MVP | Define exact mapping for field names and type compatibility; no silent dropping of extra fields in strict materialization. |
| FR-P06 | MVP | Permit an explicit schema for inputs that cannot be inferred statically, and validate the source before treating it as trusted. |
| FR-P07 | Next | Support dynamic duck-typed object sources with explicit field selection or documented runtime discovery. |
| FR-P08 | MVP | Separate query construction from execution and record materialization; no hidden execution in a transformation. |
| FR-P09 | MVP | Expose `to_ibis` and `from_ibis` as deliberate interop boundaries. The latter validates a declared schema or returns an unknown-schema relation. |
| FR-P10 | MVP | Allow explicit execution context/connection configuration; no credentials or live database needed for static checking. |
| FR-P11 | Next | Convert results through existing Ibis/Arrow facilities into supported dataframes and files. |
| FR-P12 | Next | Read typed database tables and supported file sources using existing Ibis backends and readers. |
| FR-P13 | Later | Typed raw SQL and typed mutation commands are optional independent extensions, not part of the initial DSL. |

# 4. Ubiquitous language and semantic foundations

DDD requires language grounded in the problem. The core domain here is a formal language, not an e-commerce domain. The terms below refer to the library's own domain, not its users' entities or an Ibis implementation class.

| Term | Meaning |
|---|---|
| Field name | A case-sensitive string identifying a column within a schema. |
| Scalar type | A logical value domain, including explicit nullability and, where relevant, precision/width metadata. |
| Field | A name and scalar type in an ordered schema. |
| Concrete schema | A finite ordered sequence of distinct fields; it describes the entire known shape. |
| Schema constraint | A predicate that identifies a set of admissible concrete schemas. |
| Schema variable | An unknown but fixed concrete schema for one generic instantiation. |
| Schema term | A concrete schema, schema variable or symbolic transformation of schema terms. |
| Relation | A deferred, immutable description of a collection of rows with a schema contract. |
| Row scope | The bindings and fields visible to an expression at a particular DSL position. |
| Binding | The identity of a relation occurrence in a query scope, distinct from a field name. |
| Scalar expression | A symbolic computation over values in a row scope; not an evaluated Python scalar. |
| Aggregate expression | A symbolic computation over a group or an entire relation, with its own scope rules. |
| Record type | A supported Python object shape used as schema declaration, input codec or output materializer. |
| Record association | A checked relationship between a relation shape and a concrete Python record type. |
| Proof obligation | A proposition about schemas/types that must hold before an operation is accepted. |
| Constraint environment | Assumptions available when checking a generic function or expression. |
| Unknown schema | Explicit lack of a known static field set; not an unconstrained proof of any schema. |
| Validation | Runtime evidence that an external source, schema or value conforms to a declared contract at a boundary. |
| Conformance | Agreement between the static rule and the delegated runtime expression's documented behavior. |
| Execution context | Backend binding, connection and execution options, outside the static domain. |

## 4.1 Relational model

A schema is written `S = [(k1, t1), ..., (kn, tn)]`. For each concrete schema, a row is a total record over exactly those fields. SQL NULL is a value-level absence marker within a field type, not absence of a field from a schema. Relations have bag semantics by default, as SQL and dataframes commonly do. Duplicate rows are permitted. Field order is meaningful for projection, explicit schema checks and materialization; row order is not guaranteed without explicit ordering.

This is an extended relational model, not a claim that every API operation is classical relational algebra. Classical selection and projection motivate the typing rules; Ibis supplies the executable representation. A relation's schema is not a database catalog, a table's primary-key declaration, a graph of ORM objects, or a claim about row cardinality.

## 4.2 Distinguish four types of information

1. **Static logical schema:** the fields and types proven by the checker.
2. **Runtime logical schema:** the fields and types inferred by the Ibis expression, mapped into the library's declared type vocabulary.
3. **Physical representation:** actual SQL types, Arrow types, arrays, file encodings or Python values.
4. **Record construction shape:** Python class, constructor, defaults and conversion policies.

The first two must agree according to a defined mapping. The third and fourth require explicit boundary conversions. For example, `int` in Python is unbounded; an Ibis `int64` is not. A Python annotation alone cannot establish arbitrary-precision integer computation. A `Decimal` annotation alone cannot establish SQL decimal precision and scale.

## 4.3 Proposed logical scalar vocabulary

MVP starts with a closed, small vocabulary: Boolean, signed Int64, Float64, String and nullable variants. Python `bool`, `int`, `float` and `str` map to these by a documented default policy; Python ints outside Int64 range fail source conversion rather than overflow silently. Dates, timestamps, UUID, Decimal, smaller integer widths and nested/composite fields are staged extensions until mapping rules are verified. This is deliberately narrower than the motivating examples in our discussion.

A future exact scalar vocabulary may distinguish `Int32`, `Int64`, `UInt64`, `Float32`, `Float64`, `Decimal[p,s]`, `Timestamp[unit,timezone]`, `Date`, `UUID`, binary and nested records. Use `Annotated` metadata or explicit type tokens only after an API decision. Native Python annotations remain ergonomic aliases under the default mapping, not promises about all backend physical types.

Do not treat `bool` as integer merely because of Python inheritance. Do not accept `int` as an exact float schema merely because ordinary Python typing permits numeric widening. Define separate relations for exact dtype equality, safe assignment/conversion, scalar operand compatibility and record construction compatibility.

# 5. Schema type system and constraint calculus

This is the core intellectual domain. It must be specified independently of mypy's internal classes and Ibis schemas. Its data model is small, immutable and serializable for tests. It is not a second runtime table schema subsystem: runtime metadata remains owned by Ibis and mapped at the boundary as needed.

## 5.1 Type constructors

Proposed public notation, using ordinary Python type argument syntax wherever possible:

```python
Relation[S]                   # a relation with a schema or schema contract
Schema[Field[Literal['id'], int], Field[Literal['amount'], float]]
Contains[S]                   # structural minimum
Exact[S]                      # exact field set, order ignored
ExactOrdered[S]               # exact field set and order
Has[Literal['amount'], float]
Lacks[Literal['tax']]
And[P, Q]
Add[S, Field[Literal['tax'], float]]
Drop[S, Literal['amount']]
SchemaOf[T]
```

Examples later use a mix of `Literal` and compact mathematical notation. Python permits string literals in annotations as forward references, so bare string type arguments must not be advertised as working without a verified parser/plugin treatment. `Literal[...]` is the conservative baseline. In ordinary runtime call arguments such as `.select('id')`, string literals are natural and their literal identity is available to the checker when it can prove it.

`Relation[Product]` is a convenience spelling for a relation with the schema of `Product` and an exact record association. The static model conceptually contains two independent components: `RelationType(schema_term, record_association | None)`. The plugin may encode this with existing Python generic arguments or another host representation. An intermediate projection normally loses its association until explicitly restored with `as_type(T)`. A schema constraint such as `Relation[Contains[Product]]` is not itself a record association and does not license `.to_objects()` as `list[Product]` without an exact mapping check.

`Row[S]` is a symbolic row proxy for DSL context; it is not the Python type of a materialized row. Its attribute `amount` has a symbolic expression type such as `Expr[float]`. Scope identity is tracked separately. An eventual `Expr[Requirements, T]` public notation for reusable expressions is optional; scope and scalar type are required in the domain model even if hidden in the first API.

## 5.2 Concrete schema invariants

- Every field name is a nonempty string. MVP permits arbitrary nonempty names through index-based access; attribute access is limited to valid, unambiguous Python identifiers. Unicode handling is case-sensitive; backend case folding is checked at integration boundaries.
- Field names are unique. Duplicate names are never silently overwritten or automatically suffixed by the type system.
- Field order is stored and compared independently of unordered membership.
- Each field type is well-formed and supported by the active language version.
- Nullable type construction is idempotent. `Nullable(Nullable(T)) = Nullable(T)`.
- An absent field is different from a nullable field, an optional key in a TypedDict, a default constructor value or an unknown field type.
- Schema equality is structural and ordered by default. Nominal origin and record association do not affect structural equality.
- The empty schema is a legitimate mathematical schema, but zero-column physical relations may be unsupported. MVP rejects empty projection and zero-field sources with an explicit unsupported-feature diagnostic, rather than pretending empty schemas are unknown.

## 5.3 Primitive schema algebra

Keep the primitive set small. The following operators are logical operations on schema terms, not backend operations.

| Primitive | Result and preconditions |
|---|---|
| `SchemaOf(T)` | Normalize a supported record type into an ordered concrete schema. |
| `Keys(S)` | Ordered sequence of names, possibly symbolic. |
| `Lookup(S,k)` | Scalar type; requires known membership or an entailed `Has` assumption. |
| `Project(S,K)` | Select fields in the explicit sequence K; K contains no duplicates and is a subset of Keys(S). |
| `Concat(S,R)` | Append fields of R to S, requiring disjoint names. |
| `Rename(S,M)` | Apply a simultaneous injective name mapping to selected fields; final names must be unique. |
| `Nullable(S)` | Lift every field's scalar type to its nullable counterpart, preserving order. |

Constructing concrete schemas from typed computed fields is a basic constructor, not a separate algebraic engine. Sequence operations such as filter, concatenation and map are internal helpers. Operations `Add`, `Drop`, `Replace`, `Reorder` and `Intersection` may be exposed as derived type operators if useful. For example:

```text
Add(S, fields)        = Concat(S, Schema(fields))
Drop(S, keys)         = Project(S, Keys(S) minus keys, preserving order)
Replace(S, k, type)   = map over S, replacing the type at k
Reorder(S, keys)      = Project(S, keys), requiring equal key sets
```

`Replace` needs a type-changing map over existing fields; it cannot be expressed with a name-only projection without a constructor or symbolic field mapping. Keep symbolic nodes when concrete expansion is impossible. Do not claim a solver can implement arbitrary recursion over Python types merely because these operators are mathematically defined.

## 5.4 Constraint language

The proposed MVP fragment is a conjunction of atomic field-presence, field-absence and shape predicates. General Boolean negation/disjunction, quantified predicates and arbitrary user-defined type computation are not necessary for the first usable system.

| Predicate | Truth condition for concrete S |
|---|---|
| `Has[K,T]` | S contains K and its logical type is exactly T under the default exact matching policy. |
| `Lacks[K]` | K is not among the names of S. |
| `Contains[R]` | Every field of R is in S with the required exact type; order ignored. |
| `Exact[R]` | S and R have the same named field/type mapping; order ignored. |
| `ExactOrdered[R]` | S and R have equal ordered field sequences. |
| `ContainsOrdered[R]` | R is a type-compatible ordered subsequence of S; proposed extension. |
| `And[P,Q]` | Both predicates hold. |
| `Or[P,Q]` | At least one holds; deferred until a useful solver fragment is specified. |
| `Not[P]` | Complement; deferred, except explicit `Lacks`. |

Exact matching includes nullability. If a function intentionally accepts either a nonnullable or nullable amount, introduce an explicit compatible/nullability predicate later; do not quietly weaken `Has`. `Contains` is width-subtyping-like at the level of relational capabilities, not automatic covariance of arbitrary mutable Python containers.

A static constraint is not a runtime filter. Applying `Has` does not add a missing column, and `Lacks` does not remove one. A predicate is evidence needed to accept an operation. A dynamic schema may be validated against a predicate, but the return type must preserve what that check actually establishes.

## 5.5 Three-valued proof results

The solver returns `Proven`, `Disproven` or `Unknown`, with a structured reason. These are epistemic results about type information, not SQL truth values.

| Environment | Obligation | Result |
|---|---|---|
| Concrete `{id:int, amount:float}` | `Has[amount,float]` | Proven |
| Same | `Lacks[tax]` | Proven |
| Same | `Has[amount,str]` | Disproven |
| `Contains[amount:float]` | `Has[amount,float]` | Proven |
| Same | `Lacks[tax]` | Unknown |
| `Has[amount,float] AND Lacks[tax]` | `Lacks[tax]` | Proven |
| `Exact[{amount:float}]` | `Lacks[tax]` | Proven |
| `UnknownSchema` | `Has[amount,float]` | Unknown |

Strict checking accepts an operation only if its proof obligations are Proven. An Unknown result must not be treated as success. Disproven reports an actual contradiction; Unknown reports insufficient information and suggests adding a constraint, narrowing a dynamic boundary, or choosing an explicitly dynamic operation.

Contradictory assumptions such as `Has[x,int] AND Lacks[x]`, `Has[x,int] AND Has[x,str]`, or exact shapes inconsistent with required fields should produce a declaration error. The checker need not implement an unrestricted theorem prover. A normalized conjunction can be represented by required types, forbidden names and optional exact or order information. Symbolic transformations then propagate facts using targeted rewrite and entailment rules.

## 5.6 Schema polymorphism and the preservation problem

The central distinction between a fixed input contract and a generic schema variable is preservation of information. Consider:

```python
type TaxInput = And[Has[Literal['amount'], float], Lacks[Literal['tax']]]

# Proposed extended typing, subject to the checker feasibility gate.
def add_tax[S: TaxInput](rows: Relation[S]) -> Relation[
    Add[S, Field[Literal['tax'], float]]
]:
    return rows.add_columns(tax=lambda r: r.amount * 0.15)
```

The type-level interpretation is `forall S satisfying TaxInput, Relation[S] -> Relation[Add(S, tax:float)]`.

This is not merely a method returning a concrete record with `amount` and `tax`. It states that all fields originally present in S survive with their original types and positions. The `tax` field is appended. The absence precondition prevents duplicate names. A function returning `Relation[Contains[TaxOutput]]` would be weaker and could discard all unknown extra fields without a type error.

Checking has two steps: verify the body using only its declared assumptions; at a concrete call site, instantiate S with the actual schema, prove its constraints, and normalize the return term. Do not accept a body merely because observed callers happened to provide the fields it used. Do not silently reduce `S` to its constraint's minimal schema.

### Symbolic inference example

```text
S: Has(amount,float) AND Lacks(tax)
Lookup(S,amount) = Float64
Multiply(Float64, Float64) = Float64
Add(S,[tax:Float64]) is well-formed because Lacks(tax) is proven
result term = Add(S,[tax:Float64])

instantiate S = [id:Int64, amount:Float64, currency:String]
result = [id:Int64, amount:Float64, currency:String, tax:Float64]
```

A generic function using `r.currency` without declaring that field is rejected. A function promising preservation but dropping `id` fails even if the particular call in a test never reads it. The same reasoning applies to generic `Drop`, `Rename` and `Replace` terms. Proving equality of arbitrary symbolic programs is out of scope; canonical normal forms and restricted rewrite rules should be enough for supported expressions. The gate must test return-type equality in both positive and negative cases.

## 5.7 Types that are not interchangeable

- `Relation[Exact[S]]` describes an exact unordered shape contract, not necessarily a materializer.
- `Relation[Contains[S]]` describes a relation whose actual schema may contain more fields. A function body sees only guaranteed capabilities; no unknown field lookup is allowed.
- `Relation[UnknownSchema]` supplies no static field proofs. Strict operations require validation or explicit dynamic escape.
- `Relation[Schema[...]]` describes a concrete ordered structural type without a nominal materializer.
- `Relation[T]` for a POPO record type is associated with T only if the relation meets its exact documented mapping contract.
- A bare `Any` imported from untyped code does not count as evidence. Strict mode treats lost type information as an explicit unknown boundary, insofar as the host checker permits detection.

# 6. Expression and relational typing rules

The following rules specify the supported language. They are mathematical descriptions of typing, not a proposal to implement a relational executor or independent executable IR.

## 6.1 Scalar expressions and bindings

A typing judgment `Gamma |- e : T` means expression e has scalar type T in row scope Gamma. Gamma maps binding identifiers to schema terms. A reference `(binding, name)` requires a visible binding and a field-presence proof; its result type comes from Lookup. A single-relation lambda receives one proxy, and a join predicate receives two separately bound proxies. Two occurrences of the same table in a self-join have distinct binding identities.

A literal has a type selected by the documented logical scalar mapping. Supported operations consult a small signature table. For the MVP numeric subset, additions and multiplications over Int64 preserve Int64; mixed Int64/Float64 produce Float64 when the operation is certified. True division produces Float64 under a documented runtime mapping. Booleans are not numeric operands. String concatenation uses an explicit operation if backend behavior differs. Comparison requires compatible operands and yields Boolean or nullable Boolean according to nullability. Equality with `None` is not a substitute for SQL `IS NULL`; the DSL supplies `is_null()` and `is_not_null()`.

For nullable input, most scalar operations propagate nullability. Explicit null-eliminating operations such as `coalesce` can yield a nonnullable result if the fallback is nonnullable and all input types admit the chosen result type. Static rules may be conservative; a result may be declared nullable even if a particular dataset has no nulls. Filters do not automatically refine a field type to nonnullable in the MVP.

Runtime numeric failures (overflow, divide by zero, unsupported backend conversion, invalid casts) remain possible. Type correctness does not imply totality. Nullability and overflow semantics must be tested against the selected backend. Operations whose result type or semantics cannot be certified are excluded or clearly backend-specific.

## 6.2 Lambda semantics

A lambda in the DSL is an expression builder. At runtime it receives symbolic row proxies and returns an Ibis-backed symbolic expression. It does not run for each row. The static checker analyzes a restricted, documented subset or uses host contextual typing plus targeted checks; it must not execute the lambda to infer a type.

Allowed in MVP: field references, scalar literals, certified symbolic methods, supported arithmetic/comparison operations and certified helper calls. Python boolean operators and truth tests are forbidden on symbolic expressions. Use `&`, `|`, `~` with parentheses or `and_`, `or_`, `not_` helpers. Captured values require a known supported scalar type and must be converted to Ibis literals or bound parameters through the runtime adapter. Arbitrary Python control flow, Python functions expecting native values, data-dependent list comprehensions, I/O and side effects are outside the certified DSL. The runtime cannot prove Python callbacks are pure; this is a restricted-language contract and diagnostic target, not a sandbox.

## 6.3 Relational rules

| Operation | Static result | Obligations and semantics |
|---|---|---|
| Filter(R,p) | S | p is Boolean or nullable Boolean in R scope. SQL-style selection retains true rows only. |
| Project(R, named expressions) | Construct ordered schema from names and result types | Unique output names, valid expressions and bindings. |
| Add(R, fields) | Add(S,F) | Each new name is absent. Expressions refer to original input scope; no sequential dependency between additions. |
| Replace(R, fields) | Replace(S,F) | Each name is present. Output positions unchanged. Expressions refer to original input. |
| Drop(R, keys) | Drop(S,K) | Keys distinct and proven present. Empty outputs unsupported initially. |
| Rename(R,map) | Rename(S,M) | Sources present; simultaneous rename produces no duplicate name. |
| Inner join(L,R,p) | Concat(L,R) after explicit name resolution | Predicate typed in joint scope; result fields have unique names; nullability conservatively preserved. |
| Left join(L,R,p) | Concat(L,Nullable(R)) after explicit resolution | Unmatched right fields can be null. Left field types unchanged. |
| Group(R,keys,aggs) | Schema(keys followed by aggregates) | Keys are row expressions, aggregates valid in group scope, no ungrouped row references. |
| Union all(L,R) | S | MVP extension requires exact ordered compatibility; explicit projection aligns differently ordered inputs. |
| Distinct(R) | S | Field types support equality under chosen backend. |
| Sort/Limit(R) | S | Valid ordering expressions/nonnegative limit; row order separate from schema. |

A join can be expressed as product and selection mathematically, but the library simply invokes Ibis join operations. It need not synthesize Cartesian products or define query rewrites. Extended projection is a common schema rule behind several convenient methods, which may share a domain implementation without forcing a common runtime algorithm.

## 6.4 Aggregation and nullability details (Next)

Group scope is distinct from row scope. A grouping key expression is evaluated on input rows. An aggregation consumes rows in a group and produces one scalar per group. The output record cannot contain arbitrary ungrouped fields. For `count`, define a nonnullable integer return under certified backend semantics; `count(*)` counts rows, while `count(column)` counts nonnull values. For `sum`, `min`, `max` and `mean`, use conservative nullable result types unless nonemptiness and nonnullability can be established and the backend guarantees the result. A global aggregation on an empty relation may still yield one row with a null aggregate. A grouped relation with no rows can yield no groups. Avoid encoding cardinality refinements in the first implementation.

Result scalar promotion must follow the adopted logical rules and mapping, not the Python input annotation blindly. PostgreSQL, DuckDB and Ibis may expose different physical aggregate types. A supported operation needs tests for empty, nullable and mixed inputs. Unsupported precision or overflow guarantees are outside the language contract. This is a reason to stage aggregation after concrete projections.

# 7. POPO model and boundary semantics

## 7.1 Ordinary records are owned by the caller

The library MUST NOT require domain classes to inherit from its classes, adopt persistence-aware descriptors, contain Ibis expressions, or import database libraries. A record type belongs to the application defining it. It can represent a domain value object, a read model, a DTO or a simple analytical record. The library does not decide which of those roles it has.

A domain entity may have invariants or identity that cannot be reconstructed merely by matching a set of fields. The library's job is to establish structural and constructor compatibility, not to circumvent the domain model. Use an infrastructure DTO and a domain factory when materialization requires business validation or coordinated construction. `as_type` cannot prove an arbitrary `__post_init__` invariant. Constructors may raise and must be called normally; the library must not bypass them using low-level object construction.

## 7.2 Supported record families

| Family | Input behavior | Output behavior | MVP restrictions |
|---|---|---|---|
| Dataclass | Read declared instance fields in dataclass order | Call constructor by keyword | Required constructor fields must match; special init-only, computed and non-init fields restricted until defined |
| NamedTuple | Read declared fields in tuple order | Call typed constructor with names or ordered values | Homogeneous supported field types; no implicit reordering |
| TypedDict | Read required keys by declared order | Construct plain dict | Required keys only; optional keys deferred; validate unknown actual keys according to policy |
| Ordinary annotated class | Possible explicit codec | Possible explicit factory | Deferred automatic support; annotations alone do not establish constructibility |
| Untyped object or dict | Explicit field list or runtime discovery | Plain mappings or explicit target | Dynamic/validated boundary, not static inference |
| Heterogeneous union of records | Potential normalization | Explicit target | Deferred, except identical provable shape if a future rule is added |

Use standard Python introspection for runtime extraction (`dataclasses.fields`, supported annotation introspection, TypedDict metadata and NamedTuple fields) and host-checker metadata for static extraction. Both must implement the same published extraction semantics. A static checker must not import arbitrary target application modules or run their annotation expressions to obtain schemas. Runtime annotation resolution may execute user-controlled Python in its ordinary process; it is not a security boundary.

ClassVars and methods are not relational fields. Optional value types and optional keys are distinct: `amount: float | None` means a required column whose values may be null. A `NotRequired[float]` TypedDict key means a row may omit the attribute altogether. The MVP rejects optional-key record schemas instead of silently treating them as nullable fields. A later conversion can explicitly normalize missing keys to null. TypedDict openness is not treated as evidence of exact runtime keys. Record codecs must define which keys are consumed, and extra key rejection or explicit projection is required before an exact input schema is established.

## 7.3 Schema inference does not equal runtime type reification

The Python checker can infer `list[Product]` even if a runtime list has no surviving element annotation. An empty list contains no record from which the runtime can recover `Product`. This is a key design issue from the original conversation.

```python
products: list[Product] = []
from_objects(products, schema=Product)  # fully specified at runtime and statically
from_objects(products)                  # static schema inferable; runtime cannot infer it
```

The first is guaranteed to work for an empty collection. The second must either fail with a precise `SchemaRequiredError` at runtime or use an explicit mechanism that carries the schema at runtime. Proposed MVP policy: infer the type statically from the element type; allow runtime discovery only for a nonempty supported homogeneous collection; recommend `schema=Product` whenever emptiness is possible; require it for general iterables. Do not generate hidden runtime code to recover erased Python annotations. A future `typed_records(Product, rows)` helper could carry the schema without requiring repeated declarations. This is a usability trade-off that needs a dedicated spike. Static correctness concerns the query shape, not the existence of data or erased runtime metadata.

For explicitly declared input types, materialize or validate input records through the corresponding codec. For nonempty inferred objects, compare all participating records against the chosen shape, not just the first row. Empty inputs with a concrete runtime schema should create an Ibis memtable with explicit column types. Data ingestion can be eager; construction of relational transformations remains lazy. One-shot iterators must be consumed explicitly, once, with documented ownership. No implicit repeated scans of a generator.

## 7.4 Strict materialization

The default target contract is exact membership by field name and logical type compatibility, with order checked when the record codec is positional or the user explicitly asks for exact ordered matching. Keyword dataclass construction need not require equal order, because field-name mapping is unambiguous. The proposed rule is that `.as_type(T)` checks an exact field set and safe record conversion, then canonicalizes the projection into T's declared field order if necessary. This prevents the `Relation[T]` convenience notation from losing actual order information. It does not silently discard extra fields.

```python
@dataclass(frozen=True)
class Result:
    id: int
    amount: float

q.select('amount', 'id').as_type(Result)  # accepted; reordered to id, amount
q.select('id', 'amount', 'tax').as_type(Result)  # rejected: unexpected tax
q.select('id').as_type(Result)  # rejected: missing amount
```

If the user wants only a subset, explicit `.select` expresses that intent. Default values do not authorize omitting result fields in MVP. A nullable logical field cannot be materialized as a nonnullable Python field. A nonnullable field may be materialized as `float | None` under safe assignment, with a conservative widening of the associated relation contract; alternatively require exact matching if this complicates the initial implementation. This particular widening policy is open until the representation spike, and examples use exact types. Runtime conversion of Ibis/Arrow values into Python types must verify ranges, nullability and constructor requirements. No arbitrary coercion by calling `str`, `int` or `float` on incompatible values to make a target fit.

`as_type` creates an associated relation descriptor and does not execute the query. `to_objects` is an execution boundary. Materialized objects are ordinary Python objects and do not retain a live backend binding or identity-map membership. A source record class and a result record class can differ even when their schemas are identical.

# 8. High-level public API specification

The following design is a target interface, not an instruction to freeze syntax before testing it. The public API should be small and compositional, consistent with normal Python. The primary interface is a fluent, functional builder; a function-oriented facade is optional sugar. Operations returning a relation are immutable. Execution context is explicit when needed.

## 8.1 API surface and stages

| API | Meaning | Stage |
|---|---|---|
| `from_objects(records, *, schema=None)` | Establish source from typed or validated records | MVP |
| `from_ibis(expr, *, schema=None)` | Import existing Ibis table; unknown or validated concrete schema | MVP |
| `from_dataframe(frame, *, schema=None)` | Thin conversion via Ibis, if certified | Next |
| `from_arrow(table, *, schema=None)` | Thin conversion via Ibis, if certified | Next |
| `from_table(connection, name, *, schema)` | Bind existing backend table to a validated contract | Next |
| `scan_parquet(path, *, schema=None, connection=None)` | Delegate file source and metadata | Next |
| `scan_csv(path, *, schema=None, connection=None)` | Delegate file source and parse options | Next |
| `Relation.schema` | Read-only runtime schema description in library vocabulary | MVP |
| `Relation.select(*fields, **computed)` | Ordered projection, aliasing and computed fields | MVP |
| `Relation.filter(predicate)` | Row selection | MVP |
| `Relation.add_columns(**fields)` | Strict extension, no overwrite | MVP |
| `Relation.replace_columns(**fields)` | Strict replacement, no implicit addition | MVP |
| `Relation.drop(*fields)` | Strict removal | MVP |
| `Relation.rename(mapping)` | Explicit old-to-new simultaneous name mapping | MVP |
| `Relation.as_type(T)` | Associate/reorder to compatible record type | MVP |
| `Relation.validate_as(T)` | Check an unknown source against a declared concrete schema | MVP |
| `Relation.to_ibis()` | Expose existing Ibis expression without execution | MVP |
| `Relation.to_objects(*, execution=None)` | Execute and materialize associated type | MVP |
| `Relation.to_arrow/to_pandas/to_polars` | Delegate supported result conversion | Next |
| `Relation.to_sql(*, dialect=None)` | Delegate compilation, SQL backends only | Next |
| `Relation.join/left_join` | Bind two scopes, explicit field collision policy | Next |
| `Relation.group_by(...).aggregate(...)` | Typed grouped computation | Next |
| `Relation.distinct/order_by/limit/union_all` | Additional certified relational operations | Next |

No separate `collect()` is necessary merely to call a materializer. Direct `to_objects()` or `to_arrow()` makes the execution boundary apparent. A future `collect` may be added if caching or repeated materialization has demonstrated value. No global backend switch should silently change the execution of a relation with an already bound source.

## 8.2 Representative usage: exact and open contracts

```python
from dataclasses import dataclass
from typing import Literal
from relational import Relation, Contains, Exact, ExactOrdered, Has, Lacks, And

@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str

@dataclass(frozen=True)
class AmountOnly:
    amount: float

@dataclass(frozen=True)
class Label:
    id: int
    currency: str

def label(rows: Relation[Contains[Purchase]]) -> Relation[Label]:
    return rows.select('id', 'currency').as_type(Label)

def amounts(rows: Relation[Contains[AmountOnly]]) -> Relation[AmountOnly]:
    return rows.select('amount').as_type(AmountOnly)

def strict(rows: Relation[Exact[Purchase]]) -> None:
    ...

def strict_order(rows: Relation[ExactOrdered[Purchase]]) -> None:
    ...

def unprocessed(rows: Relation[And[
    Has[Literal['amount'], float],
    Lacks[Literal['tax']],
]]) -> None:
    ...
```

`amounts` accepts any compatible relation with `amount: float`; unrelated fields are permitted. `strict` rejects extra or missing fields but accepts different field orders. `strict_order` rejects differing order. `unprocessed` cannot be called with a statically known `tax` column or with an open contract that cannot prove `tax` absent.

## 8.3 Query construction and return inference

```python
rows: list[Purchase] = ...
r = from_objects(rows, schema=Purchase)

q1 = r.filter(lambda p: p.amount > 0.0)
# schema: id:int, amount:float, currency:str; associated Purchase

q2 = q1.select('id', gross=lambda p: p.amount)
# schema: id:int, gross:float; anonymous structural relation

q3 = q2.add_columns(tax=lambda p: p.gross * 0.15)
# schema: id:int, gross:float, tax:float

q4 = q3.replace_columns(gross=lambda p: p.gross + p.tax)
# schema: id:int, gross:float, tax:float

q5 = q4.drop('tax').rename({'gross': 'total'})
# schema: id:int, total:float

@dataclass(frozen=True)
class Total:
    id: int
    total: float

result = q5.as_type(Total).to_objects()
# list[Total]
```

All computed fields in one call are interpreted against the original input. To compute `tax` using a newly added `gross` field, use two calls. This eliminates ambiguous evaluation order and is consistent with a simple extended-projection rule. Explicit positional field arguments precede keyword computed fields in the output. Duplicate positional names, repeated output names and collisions between selected and computed names are rejected. `select(amount=lambda p: ...)` is legal because projection creates an entirely new output schema. `add_columns(amount=...)` is illegal if `amount` already exists; use `replace_columns` instead. A convenience upsert-like `with_columns` may be added later with its own clear semantics; it must not blur strict absence and presence constraints.

`rename` accepts a statically inspectable literal old-to-new mapping. The implementation may offer keyword helpers, but mapping orientation is explicit. A dynamic dict cannot produce a precise static output type without further evidence. Rename swaps, e.g. `{'a':'b','b':'a'}`, are valid if the final schema has unique names; the adapter must ensure the delegated operation implements simultaneous rather than sequential rename. If the runtime cannot implement this faithfully without a modest expression rewrite, reject the swap in the certified subset until supported.

## 8.4 Example diagnostics as part of the API contract

```python
r.select('amout')                          # unknown column
r.filter(lambda p: p.amount + 1.0)          # not a Boolean predicate
r.add_columns(amount=lambda p: p.amount)   # already present
r.drop('tax')                              # absent
r.rename({'amount': 'id'})                 # name collision
r.select('id', 'id')                       # duplicate result column
r.select(total=lambda p: p.amount + 'x')   # incompatible scalar types
r.select('id').as_type(Purchase)            # missing fields
```

Type diagnostics should point to the offending argument or expression, not only the entire chained query. The runtime raises equivalent structured errors for cases outside static verification, including dynamic code, explicit bypasses and drift between static contracts and Ibis results.

## 8.5 Dynamic use and validation

```python
unknown = from_ibis(existing_ibis_table)
# Relation[UnknownSchema]

# Strict API rejects unknown.select('amount') until a schema is proven.
known = unknown.validate_as(Purchase)
# Relation[Purchase], only after successful runtime validation

# Explicitly dynamic path remains useful for exploration:
raw = unknown.to_ibis()
raw_result = raw.select('amount')
known_amounts = from_ibis(raw_result, schema=AmountOnly)
```

Validation must specify whether it compares runtime schema metadata, scans source values, or both. For a database table with reliable NOT NULL metadata, metadata checking can establish some properties. For CSV parsing or object input, value validation may be necessary. The initial strict path accepts trusted backend-provided type/nullability metadata only where the adapter's mapping has been certified; an ambiguous nullable/nonnullable mapping is not proof. Validation against a minimum open constraint is a later operation: it proves only the minimum, not the exact unknown schema.

An optional convenience dynamic DSL can be introduced if users need it, but it must have a distinguishable static return type and cannot masquerade as the strict API. `Any` is not the default schema representation. Dynamic names such as `r.select(user_supplied_name)` either fail strict inference or go through an explicitly dynamic route returning `UnknownSchema`. Literal tuples and dictionaries may be inferred if the checker can establish their contents and order.

## 8.6 Expression and scope examples

```python
r.filter(lambda p: (p.amount > 0.0) & (p.currency == 'BRL'))
r.filter(lambda p: p.amount.is_not_null())
r.select(net=lambda p: p.amount.coalesce(0.0))
r.select('id', amount=lambda p: p.amount.cast(float))
```

`p['some-field']` is supported for a nonidentifier field name, while `p.some_field` is the ergonomic default for ordinary names. A collision between a column name and a reserved proxy attribute requires index access. An expression object has `Expr[T]` rather than native T, so `isinstance`, native math functions and truth testing cannot be assumed to work. Explicit scalar combinators bridge only supported operations. Proposed reusable helpers may take `Expr[float]` and return `Expr[float]`, e.g. `def tax(amount: Expr[float]) -> Expr[float]: return amount * 0.15`. The checker must retain the argument's binding dependencies; a helper cannot launder an expression from another unrelated query scope.

## 8.7 Joins and aggregation API (planned extension)

The API must handle ambiguous column names explicitly. A common case is two tables both having `id`. Rather than introduce silent name suffixes, prefer projection/rename of one input before the join, or a join operation requiring an explicit output mapping. The first certified API may be the former, because it is simpler.

```python
@dataclass(frozen=True)
class Customer:
    id: int
    name: str

@dataclass(frozen=True)
class Order:
    id: int
    customer_id: int
    amount: float

orders_for_join = orders.rename({'id': 'order_id'})
joined = customers.join(
    orders_for_join,
    on=lambda c, o: c.id == o.customer_id,
)
# id:int, name:str, order_id:int, customer_id:int, amount:float

left = customers.left_join(
    orders_for_join,
    on=lambda c, o: c.id == o.customer_id,
)
# id:int, name:str, order_id:int|None, customer_id:int|None, amount:float|None

revenue = orders.group_by('customer_id').aggregate(
    revenue=lambda o: o.amount.sum(),
    count=lambda o: o.count(),
)
# customer_id:int, revenue:float|None, count:int (conservative rule)
```

The runtime adapter supplies actual Ibis bindings; the static checker supplies equivalent scope identifiers. A relation with the same schema is not automatically the same scope. For now, no natural join, automatic key inference, correlated subquery or arbitrary group expression translation. Later additions require explicit typing rules. Row count and uniqueness are not inferred merely from names such as `id`.

# 9. SQL and external data integration

## 9.1 Read-only SQL use case

The product is relevant to application development because a relational DSL can compile to SQL without an ORM. The application may own POPOs and repository interfaces; its persistence adapter chooses the library. No domain object needs to know about Ibis, SQL, schemas or query expressions.

```python
@dataclass(frozen=True)
class CustomerRecord:
    id: int
    name: str
    active: bool

@dataclass(frozen=True)
class CustomerSummary:
    id: int
    name: str


def active_customers(
    customers: Relation[Contains[CustomerRecord]],
) -> Relation[CustomerSummary]:
    return customers.filter(lambda c: c.active).select(
        'id', 'name'
    ).as_type(CustomerSummary)

# In the application's persistence adapter (planned table integration):
source = from_table(connection, 'customers', schema=CustomerRecord)
result: list[CustomerSummary] = active_customers(source).to_objects()
```

A schema-typed table declaration is an assumption until validated against metadata or a trusted versioned catalog. Static checking cannot inspect a production database. Runtime connection selection, schema qualification, transactions and permissions remain caller/backend concerns. Ibis compiles the query; the library should not concatenate user values into SQL text. Parameters and literals use delegated expression APIs. Any future raw-SQL facility must preserve safe parameter binding independently from static SQL analysis.

A typed repository in a user application may call this DSL. It is not a repository implemented by the library itself. Do not conflate DDD repositories for domain aggregates with a relational query expression. An application should choose explicitly between domain entity reconstruction and read-model materialization.

## 9.2 Sources, physical representations and engines

These concepts must not be collapsed into one backend abstraction. CSV is a source format; Arrow is a representation and interchange format; Spark is an engine; a dataclass is a record type. Ibis may provide a direct path from file to engine, avoiding needless conversion. The project does not need a separate adapter per listed data technology if existing Ibis APIs already provide that path.

| User capability | Delegation plan | Limitation |
|---|---|---|
| Lists of typed objects | POPO codec to Ibis memtable | Runtime type erasure, conversion/ingestion cost, no pure-Python executor |
| pandas | Existing Ibis source/result conversion | Not a promise of a native pandas execution engine |
| Polars | Existing Ibis backend/conversion | Operation support varies |
| Arrow records | Existing Ibis/Arrow conversion | Arrow data may require mapping to logical types |
| DuckDB | Ibis local backend | Initial tested engine; no direct engine implementation |
| PostgreSQL | Ibis backend | Catalog drift, credentials, dialect support |
| Spark | Ibis PySpark backend | Requires integration tests and supported operations |
| Arbitrary DB-API drivers | Existing supported connector if available | DB-API alone is not sufficient for portable SQL or Ibis support |
| CSV and Parquet | Existing backend readers | Parse/schema policy and nullability must be established |
| Avro/HDF5 | External existing reader into supported format | No bespoke parser or storage layer; deferred |
| NumPy structured arrays | Existing conversion or thin codec | Dtype mapping and range checks |
| NumPy named dimensions/xarray | Explicit relational view | Coordinate/axis semantics are not ordinary tabular schemas |

NumPy arrays with named dimensions can often be interpreted as dense relations with coordinate fields and a value field. This does not imply that tensor contraction should be physically executed through joins. The project should avoid inventing a tensor algebra or runtime until a real type-level requirement justifies it.

## 9.3 Backend portability is not federation

A function written against `Relation[S]` should be reusable on different supported backends, one execution context at a time. A join of two expressions already bound to incompatible backends is not automatically supported. MVP must reject mixed bindings or require the caller to move data explicitly through a supported representation. Automatic federation, cost models, distributed optimization and cross-engine transfer are non-goals.

`to_sql()` compiles an expression for a SQL-capable backend or a supported dialect; it does not guarantee that SQL can execute against a different database with different catalogs or semantics. An Ibis expression imported from raw SQL is opaque to static inference unless a schema contract is established. Raw SQL static typing, including parameter inference, dialect parsing and name resolution, is a separate potential frontend, not required to ship this library.

# 10. Strategic domain-driven design

## 10.1 Why DDD here

The project's most complex business-like knowledge is the semantics of relational schema typing: what a schema means, what constraints establish, how typed operations transform schemas, and what evidence licenses materialization. DDD helps isolate and evolve that knowledge independently of vendor-specific implementation detail. The bounded contexts below describe semantic boundaries in a small library, not independently deployed services. Strategic and tactical terminology follows the DDD Distilled approach [R9]; application boundaries follow ports and adapters [R10].

## 10.2 Subdomains

A subdomain is a problem-space classification. A bounded context is a solution-space boundary within which a model is coherent. They need not correspond one-to-one.

| Subdomain | Classification | Rationale / ownership |
|---|---|---|
| Relational schema typing and generic constraint solving | Core | Distinctive capability: sound inference and preservation across arbitrary well-typed schemas. |
| Relational scalar and scope typing | Core | Necessary for schema inference and invalid expression diagnostics; no scalar evaluator. |
| Python record interoperability | Supporting | Essential POPO user experience; reuse Python introspection and existing checker metadata. |
| Typed DSL authoring and developer feedback | Supporting | Public syntax, contextual typing, useful diagnostics and type rendering. |
| Runtime correspondence and source validation | Supporting | Maintains trust at the boundary between static contracts and actual data. |
| General Python static analysis | Generic | Delegate to mypy or another host; no independent Python checker. |
| Relational query construction/compilation/execution | Generic | Delegate to Ibis and existing engines. |
| Database/file/columnar interchange | Generic | Existing Ibis integrations, Arrow and reader libraries. |

Protect the core subdomains first. Time spent implementing an optimizer or supporting an exotic file reader does not advance the core differentiator. Time spent clarifying `Lacks`, structural type equality and generic return-schema entailment does.

## 10.3 Bounded contexts and context map

Initial recommendation: one in-process modular library with two internal model boundaries and external upstream contexts. A separate internal bounded context should be introduced only if the ubiquitous language and invariants diverge enough to justify translation. Do not make every Python module a bounded context.

**Relational Typing Context (core):** owns schema terms, scalar type rules, constraints, scope, inference, proofs and diagnostics. Its published language is the small type algebra, operation signatures and structured results. It does not own actual rows, backend handles or query expressions. It accepts normalized Python-record descriptions from the host adapter; it does not import mypy classes. This is the authoritative model for static guarantees.

**Typed Relation Context (supporting):** owns public typed relation handles, source establishment, validation, record association, DSL operation orchestration and execution/materialization boundaries. It consumes the core's published language for runtime contract checking. It delegates executable query expressions to Ibis. It does not duplicate the solver or implement a second query plan. Its concepts `RelationHandle`, `ExecutionContext` and `RecordCodec` are distinct from the core concepts `RelationType`, `Scope` and `SchemaTerm`.

POPO codec and checker integration are modules/adapters rather than separate bounded contexts initially. A future typed SQL command model might deserve its own context if it introduces transactions, writable schemas and command invariants. Do not precreate it.

```mermaid
flowchart LR
    U[Consumer Python application]
    M[External Python checker / mypy]
    T[Relational Typing Context]
    R[Typed Relation Context]
    I[External Ibis expression and backend context]
    E[External execution engines and data formats]
    U -->|Public DSL and annotations| R
    M -->|Checker adapter / normalized types| T
    R -->|Published schema and operation contracts| T
    R -->|Ibis adapter / anti-corruption mapping| I
    I -->|Existing backend integrations| E
```

Context relationships:

- The typing context is upstream of the typed relation context for schema semantics. The latter conforms to the published domain contracts; changes to semantics require versioning and conformance tests.
- Mypy is an external upstream tool for host typing. The checker adapter forms an anti-corruption layer (ACL), translating mypy types and AST evidence into domain concepts and domain diagnostics back into mypy errors. The core never adopts mypy `TypeInfo` or `Instance` as its domain types.
- Ibis is an external upstream provider of executable relational semantics. A thin ACL maps Ibis schemas, values and operations to the library contract. Use Ibis directly inside the adapter; do not implement an elaborate mirror of every Ibis class.
- User Python classes are external models. A record codec boundary translates supported shapes without imposing the library's language on user domain models.
- The public DSL is the published language for users; internal types may change without breaking this contract, subject to version policy.

This is a logical context map, not an organization chart, dependency injection container or microservice deployment plan. A single package, a single repository and a single release cadence are appropriate until empirical reasons demand otherwise.

## 10.4 Ownership and model evolution

The typing context owns decisions about field identity, schema equality, nullability and proof results. Neither the mypy adapter nor the Ibis adapter may weaken these semantics to make a test pass. If Ibis has an operation whose physical result is incompatible, restrict that operation or define an explicit safe mapping. If mypy cannot encode a type relationship, report the unsupported construct and reconsider the checker strategy. Do not quietly alter the public semantics to fit an adapter without a documented language decision.

New behavior must first be described in the ubiquitous language and modeled as a concrete rule with positive and negative examples. The core implementation and tests come next, then the checker and runtime adapter mappings. Avoid prematurely generalizing a schema operator into an unrestricted type-level programming language.

# 11. Tactical domain-driven design

## 11.1 Model values rather than artificial entities

Most domain concepts here are immutable mathematical values. DDD does not require an aggregate, repository or domain event for every concept. There is no business transaction that mutates a schema in place, no lifecycle of a persistent schema entity, and no domain repository required to retrieve schemas by identity. An artificial `SchemaAggregate` would create mutable state and identity where structural equality is the correct semantics.

The main tactical patterns are value objects, pure domain services, factories for invariant-preserving construction, and explicit boundary translation. Entity-like identities occur only when a semantic occurrence must be distinguished from another, such as a scoped relation binding. A binding ID is a local token, not a persistent DDD aggregate identity. The runtime relation handle is an application-facing immutable descriptor; its Ibis expression is an opaque infrastructure handle, not a domain entity.

## 11.2 Core model catalog

| Concept | Tactical classification | State and invariants |
|---|---|---|
| `FieldName` | Value object, or validated string if sufficient | Nonempty, exact case-sensitive identity |
| `ScalarType` | Immutable value / tagged union | Supported base type and valid parameters, nullability normalized |
| `Field` | Value object | Name plus logical scalar type |
| `ConcreteSchema` | Value object | Ordered fields, unique names; structural equality |
| `SchemaVariable` | Scoped symbolic value | Fresh identity within generic declaration, not global name identity |
| `SchemaTerm` | Immutable algebraic data type | Concrete, variable or well-formed symbolic operation |
| `Constraint` | Immutable algebraic data type | Atomic predicate or supported conjunction |
| `ConstraintEnvironment` | Immutable value | Scoped assumptions, normalized, no known contradictions |
| `ProofObligation` | Value object | Proposition plus semantic context |
| `ProofResult` | Sum type | Proven, Disproven or Unknown; explanation/evidence |
| `BindingId` | Scoped identity token | Distinguishes relation occurrences including self-joins |
| `RowScope` | Immutable value | Visible bindings mapped to schema terms |
| `ExpressionType` | Value object | Logical scalar result plus scope dependencies and expression category |
| `RelationType` | Value object | Schema term/contract plus optional record association |
| `RecordShape` | Value object | Normalized fields and constructor/materialization capabilities, no host checker object |
| `Diagnostic` | Value object | Stable code, semantic reason and structured details; source location attached by adapter |
| `SchemaSolver` | Pure domain service | Normalize terms, prove obligations, preserve soundness |
| `OperationTyping` | Pure domain service | Compute result types and required proofs for supported DSL operations |
| `ScalarTyping` | Pure domain service | Operand compatibility, result type and nullability |
| `SchemaFactory` | Factory function or value constructor | Reject invalid concrete schemas and unsupported declarations |

A class is not required for every table row. Prefer simple immutable dataclasses, enums, tagged unions and functions where they clearly express semantics. Introduce a domain service only where an operation spans concepts or is awkward on a single value. A method such as `schema.lookup(name)` is appropriate for concrete schemas; general symbolic lookup with assumptions belongs to a solver or pure domain function. Do not hide domain logic in procedural application orchestrators.

## 11.3 Example domain vocabulary in pseudocode

```python
@dataclass(frozen=True)
class Field:
    name: str
    dtype: ScalarType

@dataclass(frozen=True)
class ConcreteSchema:
    fields: tuple[Field, ...]

    def __post_init__(self):
        # Validate names, uniqueness, well-formed logical types.
        ...

@dataclass(frozen=True)
class AddFields:
    base: SchemaTerm
    fields: tuple[Field, ...]

@dataclass(frozen=True)
class Has:
    name: str
    dtype: ScalarType

@dataclass(frozen=True)
class Lacks:
    name: str

@dataclass(frozen=True)
class Proven:
    explanation: ProofEvidence

@dataclass(frozen=True)
class Unknown:
    missing_fact: Constraint
```

These are illustrative internal value types, not necessarily the runtime generic marker classes exported in annotations. A `SchemaTerm` variant such as `AddFields` records a type-level transformation. It contains no relation rows, SQL, Ibis expression, executable closure, source connection, cost estimate or physical query operator. This distinction is essential to keep the project small.

## 11.4 Invariants and enforcement locations

| Invariant | Owner | Enforcement |
|---|---|---|
| No duplicate field names | Concrete schema / schema solver | Construction and symbolic proof obligations |
| Known field lookup | Solver / operation typing | Must prove Has before returning field type |
| No accidental replacement on add | Operation typing | Lacks obligations for new names |
| No accidental creation on replace | Operation typing | Presence obligations; output type computed explicitly |
| Scope-safe expressions | Scalar/operation typing | Dependencies subset of visible bindings |
| Immutable relation descriptors | Typed Relation Context | API returns new handle; no in-place schema mutation |
| Runtime schema matches promised static contract | Runtime correspondence use case | Map actual Ibis schema, compare, fail closed |
| Materialization uses compatible constructor | Record codec + typing service | Structural check, conversion and constructor validation |
| Unknown information never proves a constraint | Solver | Three-valued proof result, strict acceptance only for Proven |
| No hidden execution in schema inference | Checker adapter and architectural dependency rule | Core purity, no runtime engine imports or source access |

## 11.5 Aggregates, repositories, events and transactions

No aggregate is needed for the core calculus. A concrete schema is a self-validating value, not a root coordinating a mutable object graph. A generic function's constraint environment is an immutable checking context, not a transaction boundary. A relation expression may contain many upstream operations internally in Ibis; that does not make it a DDD aggregate.

There is no domain repository for schemas because they are constructed, compared and transformed by value. There is no event bus or event sourcing because no persistent domain state changes. Diagnostics are results, not business domain events. If a future schema catalog has long-lived versioned schema declarations, identity, governance and persistence may then justify entities, aggregates and repositories in a separate context. That feature is not implied by this specification.

Database transactions are outside the initial core; future command execution might coordinate multiple effects. If introduced, transaction boundaries must follow the actual persistence use case, not be manufactured by adding a synthetic aggregate pointing at all tables. The user's domain aggregates remain the user's responsibility.

# 12. Hexagonal architecture, ports and adapters

## 12.1 Dependency rule and component design

The dependency direction points inward toward the semantic model. The core must be importable with the Python standard library alone, subject to a decision about small annotation utilities. It cannot import Ibis, DuckDB, pandas, Arrow, mypy, Pyright, SQLGlot, database drivers or application domain classes. This is an architectural requirement, not a request to build generic interfaces for every external function.

There are two driving paths: a static checker invocation and an ordinary Python runtime invocation. Both use the domain contracts, but only the runtime path uses execution infrastructure. The static path must never instantiate a live query engine. A runtime DSL call can use concrete schema rules before delegating, then compare the Ibis result to the expected schema. Both paths share the same pure core rules where possible; they do not have to share the same adapter object or execution lifecycle.

```mermaid
flowchart TB
    subgraph Driving[Driving adapters]
        MY[mypy plugin]
        PY[Public Python DSL]
        TEST[Pure domain tests]
    end
    subgraph Inside[Application and domain boundary]
        CHECK[Static inference use cases]
        BUILD[Runtime relation use cases]
        CORE[Pure relational type calculus]
        PORT[Driven port contracts]
        CHECK --> CORE
        BUILD --> CORE
        BUILD --> PORT
    end
    MY --> CHECK
    PY --> BUILD
    TEST --> CORE
    subgraph Driven[Driven adapters]
        IB[Ibis adapter]
        REC[Python record codecs]
    end
    IB -. implements .-> PORT
    REC -. implements .-> PORT
    IB --> EN[Ibis / DuckDB / supported engines]
    REC --> OBJ[User record objects and conversion APIs]
```

The diagram distinguishes source-code dependency from invocation: a driven adapter implements the port defined at the application boundary; the use case invokes the adapter through that port at runtime. Pure domain tests can call core functions directly without a mock framework. The checker adapter is a driving adapter, not a secondary persistence implementation. Mypy itself remains external.

## 12.2 Driving application contracts

Use-case names below describe responsibilities. They can be ordinary functions, not one class per verb. Application services orchestrate domain calculations and adapter calls; domain decisions live in the core.

| Use case | Input | Output / side effects |
|---|---|---|
| NormalizeRecordType | Host-neutral record description | Concrete schema and record association capability, or diagnostic |
| InferRelationOperation | Operation kind, operand schema terms, typed arguments and scope | Result relation type plus diagnostics/obligations |
| CheckSchemaContract | Actual schema term, expected predicate and assumptions | Structured proof result |
| InstantiateGenericTransformation | Generic signature and concrete argument schemas | Normalized result term or diagnostic |
| EstablishSource | Source specification and declared schema | Typed or unknown relation handle; source conversion/validation may occur |
| TransformRelation | Existing handles and typed/normalized arguments | New delegated relation handle, validated runtime schema |
| AssociateRecord | Relation handle and target record shape | Compatible associated handle; canonical projection if needed |
| ValidateRelation | Relation handle and concrete expected schema | Typed handle if validated, otherwise error |
| MaterializeRelation | Relation handle, target representation and execution context | Data or typed Python objects; explicit execution |
| ExportExpression | Relation handle | Ibis expression at interop boundary; no execution |

Static use cases are deterministic and pure except host adapter bookkeeping. Runtime use cases may access metadata or consume sources when establishing/validating a source, and execute data only at documented boundaries. Application-level validation does not imply every transformation must scan data; runtime schema comparison should use expression metadata wherever reliable.

## 12.3 Driven ports: minimal, not speculative

The goal is a narrow seam around capabilities that the project actually delegates. Do not introduce a `QueryPlannerPort`, `OptimizerPort`, `SqlCompilerPort`, `BackendRegistryPort` or `StorageRepository` in MVP. We have no use case requiring those abstractions independently of Ibis. A single Ibis runtime adapter may implement several cohesive ports; extracting more interfaces later is preferable to speculative generalization.

**Relation runtime port:** owns the lifecycle of opaque relation/expression handles and the capabilities actually needed by the typed facade. It accepts normalized operation arguments and delegates directly to Ibis. The port does not prescribe an internal query plan representation. The Ibis adapter wraps actual Ibis expressions; passing a handle across the port does not copy its AST. One method per certified operation or a small dispatch method is acceptable, provided adding an operation requires a domain rule. No backend-specific classes in the core.

```python
# Illustrative application port, simplified. Handle and expression types
# are adapter-owned opaque values, not an independent executable IR.
class RelationRuntime(Protocol):
    def from_records(self, records, schema: ConcreteSchema) -> RelationHandle: ...
    def describe(self, relation: RelationHandle) -> ConcreteSchema: ...
    def project(self, relation: RelationHandle, items) -> RelationHandle: ...
    def filter(self, relation: RelationHandle, predicate) -> RelationHandle: ...
    def add(self, relation: RelationHandle, items) -> RelationHandle: ...
    def replace(self, relation: RelationHandle, items) -> RelationHandle: ...
    def drop(self, relation: RelationHandle, names) -> RelationHandle: ...
    def rename(self, relation: RelationHandle, mapping) -> RelationHandle: ...
    def materialize(self, relation: RelationHandle, target, context): ...
```

The pseudocode deliberately leaves handle and argument representations unspecified until the prototype proves which abstraction is smallest. Runtime scalar wrappers may delegate operators directly within the Ibis adapter. The core operates on `ExpressionType` information, not the runtime expression handle. The application may use a small operation request value to call a domain rule, but it must not accumulate requests as a second executable plan.

**Record codec boundary:** inspect a supported runtime record type, encode records to a representation accepted by Ibis, and decode results into ordinary Python objects. Prefer direct functions and standard-library implementations before defining a general plugin system. Use a Protocol only if multiple codecs genuinely need the same calling contract or tests require a seam. Field extraction semantics belong to the published language; Python introspection is adapter logic.

**Execution context:** a value/handle identifying a caller-supplied backend or connection and documented options. Connection lifecycle and transactions are caller-owned unless an explicit library convenience owns them. The port uses the existing backend's mechanisms; it is not a custom connection pool or driver abstraction. The MVP default local path is DuckDB through Ibis; explicit execution configuration overrides defaults only where compatible with the relation binding.

No outbound port is required for the pure schema solver. Host-specific type translation is the responsibility of the checker driving adapter, not a port through which the core calls mypy. Diagnostics do not need an event bus: return values or domain errors are enough.

## 12.4 Static checking sequence

```mermaid
sequenceDiagram
    participant M as mypy
    participant A as Checker adapter
    participant U as Inference use case
    participant D as Type calculus
    M->>A: Method/signature hook + host types/AST evidence
    A->>A: Decode schema term and literal arguments
    A->>U: Infer operation with normalized inputs
    U->>D: Prove obligations and compute result
    D-->>U: Result schema term or diagnostic
    U-->>A: Host-neutral inference result
    A->>A: Encode result in supported mypy types
    A-->>M: Updated return type / diagnostic
```

Contextual lambda typing may require signature hooks before argument analysis, followed by method hooks to inspect actual inferred expression results. Ordinary Python typing (e.g. `list[Product]` or a native float argument) remains the host's responsibility. The bridge must retain literal keys and field ordering, and it must not rely on untracked side tables to preserve types across serialization or incremental builds. The feasibility experiment determines the exact representation.

## 12.5 Runtime transformation sequence

```mermaid
sequenceDiagram
    participant P as Python caller
    participant F as DSL facade/use case
    participant D as Type calculus
    participant I as Ibis adapter
    P->>F: select / filter / add_columns
    F->>I: Obtain symbolic row proxies and actual expressions
    I-->>F: Expression handles and logical types
    F->>D: Check concrete operation rule and scope
    D-->>F: Expected result schema or error
    F->>I: Delegate one operation on Ibis expressions
    I-->>F: New expression and runtime schema
    F->>F: Verify mapped schema against expectation
    F-->>P: New immutable relation handle
```

The runtime callback constructs symbolic expressions, not row results. The sequence may interleave checking and Ibis expression construction to avoid double evaluation; never call a callback twice merely for inference. The schema comparison should be metadata-only when available. If the adapter cannot faithfully construct the promised expression, fail with an unsupported/conformance error, not a successful return of a falsely typed relation.

## 12.6 Materialization sequence

1. Check that a record association or explicit supported output representation exists.
2. Resolve the compatible execution context without silently moving data between engines.
3. Delegate execution and extraction to Ibis; choose Arrow or native result conversion based on supported semantics.
4. Apply record codec conversion and constructor rules, including nullability/ranges where needed.
5. Return ordinary objects or a backend-native result. Propagate execution/constructor errors with structured context, preserving the original cause.

The application layer coordinates these steps. No query optimization or physical planning is performed in the core.

## 12.7 Proposed package layout

```text
pyproject.toml
src/relational/
    __init__.py                    # stable public imports
    annotations.py                 # public generic markers and syntax
    typing_domain/
        schema.py                  # values, schema terms
        scalar_types.py            # logical scalar vocabulary
        constraints.py             # predicates, environments, proof results
        solver.py                  # normalization and entailment
        operations.py              # relational and scalar typing rules
        diagnostics.py             # structured diagnostics
    application/
        inference.py               # host-neutral inference use cases
        relation_use_cases.py      # validation, transform, materialize
        ports.py                   # narrow runtime/codec interfaces as needed
    adapters/
        mypy_plugin.py             # host integration
        mypy_codec.py              # host type <-> core model
        ibis_runtime.py            # direct Ibis expression delegation
        python_records.py          # POPO codecs and introspection
    api/
        relation.py                # public fluent interface
        expression.py              # symbolic row/expr facade
        sources.py                 # typed constructors
    bootstrap.py                   # default wiring; explicit overrides
    py.typed
tests/
    domain/
    typing/
    runtime/
    architecture/
    integration/
docs/
    adr/
```

This is a high-level proposal, not a mandate for dozens of files. Small modules should be combined when that improves cohesion. `typing_domain` cannot depend on `application`, `api` or `adapters`. `application` can depend on core values and its own ports; `adapters` can depend inward on application and domain, not on sibling adapter internals. The public facade invokes application services and exposes stable marker types; it must not implement constraint-solving logic itself. Composition/wiring may import concrete adapters. Use lazy imports or optional extras so checker-only tests do not load Ibis. The actual package name and supported Python version are open decisions.

# 13. Static checker integration and feasibility gates

## 13.1 Why a checker extension rather than a general checker

Ordinary Python typing already handles classes, dataclasses, generics, literal types, callable signatures and much of the infrastructure needed by the DSL. Mypy exposes plugin hooks for type annotation analysis, function/method return inference, signature adjustment and attribute handling [R5]. The same documentation explicitly limits plugins to the host's existing kinds of types. This prevents treating a general row-polymorphic calculus as an already solved integration problem.

We should implement the domain calculus first and explore the smallest encoding into host types. The plugin is an adapter, not the owner of the type language. Its duties are to obtain static evidence, invoke domain rules, encode results, and report diagnostics. It is not permitted to silently substitute `Any` for a failed proof or an unrepresentable symbolic term.

Mypy is the first candidate, not an irrevocable dependency. Python's standard typing specification already supports structural TypedDict relationships, closed dictionaries and typed extra items [R6–R7]. Those features are useful host primitives, but do not by themselves implement ordered schema transformations or row-preserving return types. PEP 827 is relevant potential future infrastructure, but is not a production prerequisite [R8].

## 13.2 Candidate host representation strategies

| Strategy | Strengths | Risks / required evidence |
|---|---|---|
| Variadic tuple of field-marker types | Naturally encodes order and names as literals; existing generic primitives | Constraint subtyping, arbitrary name lookup and symbolic generic operations may exceed host inference capabilities |
| Synthetic TypedDict type | Existing structural typing and convenient field typing | Order not a structural type property; generic symbolic schema operations still difficult |
| Synthetic record/proxy types | May enable contextual lambda attribute typing | TypeInfo synthesis and incremental cache correctness; dynamic type creation complexity |
| Generic marker terms with plugin normalization | Can carry symbolic Add/Drop/Concat terms through signatures | Host may resolve bounds, type variables and assignability before custom semantics can act |
| Separate relation schema and record association in internal generic parameters | Preserves order and nominal materializer independently | Public annotation ergonomics and host representation may diverge |
| Dedicated relational checker pass integrated with a host checker | More control over generic body verification and constraint solving | Must recover host type information without building a duplicate Python checker; editor/CI integration cost |
| Generated stubs | Portable for fixed nominal schemas and a finite operation set | Cannot provide general inferred anonymous schemas or generic constraint calculus by itself |

No strategy is selected as final. A small prototype should test each candidate against the same specification fixtures. The encoding must preserve semantic information across module boundaries, type aliases, type variables and incremental checker runs. A global mapping keyed by temporary AST object identity is not an acceptable mechanism for persistent type information.

## 13.3 Expected mypy hooks and their limits

| Hook / integration point | Candidate use |
|---|---|
| `get_type_analyze_hook` | Parse public marker types and normalize supported schema declarations/operators |
| `get_function_hook` | Infer the schema and association from `from_objects`, `from_ibis` and constructors |
| `get_method_signature_hook` | Supply receiver-dependent contextual callback types and expected argument types |
| `get_method_hook` | Infer precise operation result types and emit invalid argument diagnostics |
| `get_attribute_hook` | Resolve symbolic row proxy fields where the host permits the necessary handling |
| Host diagnostic API | Attach stable DSL errors to source locations and preserve surrounding Python diagnostics |

These hooks are opportunities, not proof of feasibility. In particular, signature hooks must run early enough to contextualize unannotated lambda parameters; attribute hooks may not be invoked for certain unknown attributes; user-defined generic functions may be checked through ordinary host assignability, not a library method hook. A successful library must check *calls to ordinary user functions* annotated with schema constraints, not merely its own builtin DSL methods.

Do not assume that the plugin can intercept all assignments, subtype checks, casts, arbitrary generic bounds or overload resolution. The spike must test exactly those paths on supported host versions. The integration must be robust against host caching, daemon mode and rechecking changed record types. Pin a compatible mypy range and report unsupported versions clearly. Plugin internals are not a stable public language specification.

## 13.4 Feasibility experiment (P0)

Use stubbed runtime functions and test files. No Ibis import, database connection or data ingestion is required. Each test must include both an accepted example and a rejected counterexample. A pass requires the precise inferred type or specific expected diagnostic; absence of errors alone is insufficient.

| Gate | Experiment | Failure implication |
|---|---|---|
| P0-A | Extract ordered schema from dataclass, NamedTuple, TypedDict and explicit schema terms | Revise host encoding or reduce supported record shapes |
| P0-B | Infer anonymous schema after select/add/drop, preserve exact field order in reveal output | Core concrete inference cannot be delivered using this encoding |
| P0-C | Contextually type `lambda r: r.amount` as Expr[float] and reject `r.amout` | Try alternate proxy or explicit expression syntax before sacrificing soundness |
| P0-D | Ordinary user function accepts open compatible schema and rejects exact/order/absence violations | A method-only plugin is insufficient for the desired contract |
| P0-E | Generic `add_tax[S: TaxInput]` body verifies with declared assumptions; two different concrete call sites retain their own extras | Generic preservation is not proven; choose fallback checker route or explicitly revise scope |
| P0-F | Reject a generic function implementation that uses an undeclared field or lies about preserving S | Call-site evaluation alone is unsound for the intended guarantee |
| P0-G | Preserve schema terms across aliases, imports, incremental rechecking and cached types | Host representation must change; avoid fragile side-channel caches |
| P0-H | Check incompatible POPO materialization and compatible `list[T]` output inference | Public API cannot yet meet its central promise |
| P0-I | Detect unsupported dynamic arguments and lost type information instead of introducing untracked Any | Define an explicit strict/dynamic boundary before runtime work |

The proof of concept can take the form of a tiny library with generic markers, a domain-level schema model, three transformation methods and a mypy plugin. Do not implement joins, aggregation, runtime backend abstraction or a dataframe converter during this phase.

### Fallback decisions if the spike fails

1. If ergonomic lambda typing fails but concrete type transformations work, evaluate an explicit `col('amount')` or typed proxy syntax. It is better to expose a more explicit well-typed API than an attractive lambda interface that cannot be checked.
2. If ordinary function constraint assignability or generic preservation fails, evaluate a dedicated relational static analysis pass that consumes host type information, using the same domain rules. A small checker for the embedded DSL is acceptable; a new general Python checker is not.
3. If symbolic generic terms cannot be represented, a concrete-schema MVP could still be useful, but it must be labeled as a scope reduction. The core product ambition includes schema polymorphism; do not redefine success without an explicit decision.
4. If native Python type manipulation becomes usable, migrate the adapter selectively after tests. Do not tie the project to a future PEP release schedule.

## 13.5 Static guarantees and unavoidable limits

Python users can bypass typing with `Any`, `cast`, `# type: ignore`, dynamic monkeypatching, reflection, untyped libraries and arbitrary callbacks. The library promises strong static checks for a documented supported subset under configured strict checking, not a sound type system for all Python programs. Runtime validation remains necessary. The checker must not claim it can prove user-code purity, data values or the future schema of a live database.

The public contract should clearly indicate which syntax is normal Python typing, which syntax requires the extension, and what an unsupported checker sees. IDE completion and diagnostics may differ from CI. An unsupported host should not be described as enforcing the full library contract. A runtime-only import path remains useful if it checks actual schemas and operations.

# 14. Runtime delegation and conformance

## 14.1 Build-versus-reuse ledger

| Capability | Owner | Decision |
|---|---|---|
| Schema type terms and symbolic constraints | This library | Build; central product |
| Concrete and symbolic type inference | This library | Build; central product |
| Ordinary Python type analysis | Mypy candidate | Reuse; adapter only |
| Static POPO extraction | Host checker + normalized mapping | Reuse host metadata; build mapping |
| Runtime POPO extraction and reconstruction | Python stdlib + thin codecs | Build only necessary conversion |
| Runtime relational expression trees | Ibis | Reuse existing expressions |
| Runtime scalar expression trees | Ibis | Reuse, with thin typed proxy |
| SQL translation and compilation | Ibis / underlying SQLGlot | Reuse through Ibis |
| Logical rewrites and query optimization | Ibis / execution backend | Reuse; no optimizer in this library |
| Physical planning and data processing | DuckDB, PostgreSQL, Spark, other engines | Reuse |
| Source scans and file parsing | Ibis and existing reader libraries | Reuse |
| Columnar interchange and conversions | Arrow / Ibis / existing libraries | Reuse |
| Backend capability discovery | Ibis support information and integration tests | Reuse, record certified subset |
| Cross-engine federation | Nobody in MVP | Explicit non-goal |
| Raw SQL analysis | Future separate frontend | Defer |
| Database mutation and transactions | Backend/caller | Defer typed DSL extension |

Ibis is a deliberately chosen primary runtime dependency, not one of many equal candidates in MVP. Its API already models table expressions with ordered names/types and immutable transformations [R1], runtime schema construction [R2], and backend compilation [R3]. Its operation support matrix makes clear that portability has limits [R4]. We must test our particular subset rather than infer universal backend support from the dependency choice.

`ibis-typing` is a relevant existing effort with typed Ibis table wrappers, attrs-based schema declarations and related typed extensions [R11]. Before building similar adapters, inspect its implementation, license, version compatibility, and ability to represent ordered/negative/generic constraints and unmodified dataclasses. Reuse compatible pieces if they reduce scope without dictating the core type model. Do not patch installed Ibis files as an architectural default; this can make environments irreproducible and couple checker behavior to installation order. The package has not yet been evaluated at implementation level in this specification.

## 14.2 Static and runtime schema correspondence

The core is authoritative for language-level typing rules. Ibis owns its runtime expression schema. The adapter maps runtime field types into the supported logical vocabulary and compares them with the expected result. This is a single boundary, not two independently evolving typing systems for the same problem.

A runtime mismatch is a product defect or unsupported input, depending on its cause. For example, if a certified addition is specified to return Float64 and Ibis returns an unmappable type, the adapter must fail rather than construct a relation whose static type lies. If an expression is conservatively nullable while the backend proves it nonnullable, a documented safe refinement/widening policy may accept the stronger fact; if the declared logical type is nonnullable while actual metadata cannot prove it, do not accept it by default.

The comparison must distinguish logical type equivalence from physical representation compatibility. A backend string encoding, floating point width or decimal precision may not match the Python annotation. Only certified, lossless or explicitly allowed conversions can bridge differences. Any operation-specific discrepancy should produce a conformance test and a decision: restrict the operation, map it safely, or change the language specification with versioning.

## 14.3 Representative adapter acceptance sequence

```text
Input schema     = [id:Int64, amount:Float64]
Operation        = add_columns(tax = amount * 0.15)
Core expectation = [id:Int64, amount:Float64, tax:Float64]
Ibis operation   = existing table/column expression API
Observed schema  = mapped Ibis expression schema
Check            = equality or documented safe mapping
Output           = new relation handle or structured conformance error
```

No physical query is executed to obtain the result schema in the normal case. A source operation may need metadata or input conversion. `to_objects()` is the intentional execution boundary. Execution defaults must not truncate results: Ibis has configuration around default backend and limits [R12]. The adapter must explicitly verify the semantics of all-row materialization and any requested limit. A query intended to return all records cannot silently return a default preview-sized subset.

## 14.4 Conformance policy

A supported operation has three layers of evidence:

1. The pure domain rule is tested on concrete and, where applicable, symbolic schemas.
2. Static checker fixtures prove that users can exercise the rule through the public API, including rejection cases.
3. Runtime integration tests prove that the delegated expression produces matching schemas and correct representative results on a certified backend.

DuckDB is the first certified engine. Additional engines inherit no certification automatically. Test nullable values, empty inputs, field order, numeric conversion, name collisions and result materialization before adding an operation/backend combination to the support table. Keep a small versioned capability matrix in documentation. Query portability requires common semantics for the certified subset, not an independent reference executor. Use small manually specified expected results and optional differential tests between existing engines; do not build a pure Python query engine solely for testing.

## 14.5 Runtime trust model

A relation handle carries a runtime expression and established schema status. Static type evidence and runtime evidence are related but distinct. Sources can be established by explicit record codecs, verified metadata, or an explicitly unsafe assumption API if later justified. An unsafe assumption must be visible in code and must not be the default constructor behavior. A mutable external database can change after metadata validation; the library cannot guarantee snapshot consistency without appropriate caller-owned transaction isolation. Input list mutation after ingestion follows the documented Ibis memtable/source ownership behavior; do not promise a snapshot unless conversion establishes one.

The project must not open connections, load data, install runtime extensions, execute user callbacks or import database credentials during static analysis. Runtime source and execution failures are separate from static schema failures and should retain their original underlying exception.

# 15. Non-functional requirements

All thresholds below are proposed initial engineering budgets, not measured results. Tune them with a recorded benchmark on a declared reference environment. The emphasis is on preserving correctness and minimal ownership rather than optimizing engine internals.

| ID | Priority | Requirement / measurable acceptance |
|---|---|---|
| NFR-01 | MVP | Core independence: importing and testing `typing_domain` requires no Ibis, DuckDB, mypy, dataframe or database package. Enforce dependency restrictions in CI. |
| NFR-02 | MVP | Static determinism: same source, dependency versions and configuration produce the same type result and diagnostic codes, without data access or network calls. |
| NFR-03 | MVP | Fail closed: an unknown or disproven obligation cannot silently produce a certified precise schema. Deliberate unsafe/dynamic paths are explicit. |
| NFR-04 | MVP | No hidden execution: transformation methods do not execute a query or materialize rows; source ingestion/validation and explicit output methods document exceptions. Verify with adapter spies. |
| NFR-05 | MVP | Runtime non-mutation: transformations do not mutate the prior relation descriptor or change its declared schema. |
| NFR-06 | MVP | Minimal delegation overhead: no additional executable query IR, data copy, full scan or materialization solely to infer a static schema. Runtime metadata checks should be O(number of fields) where possible. |
| NFR-07 | MVP | Schema solver complexity: concrete field lookup and membership use efficient indexes; projection/add/rename scale at most linearly in field count plus output size for common cases. Symbolic solver bounded to supported fragment. |
| NFR-08 | MVP | Checker performance: publish cold/warm benchmarks on fixtures with 20, 100 and 1,000 fields and pipelines with 10, 100 and 1,000 operations. Proposed target for the common 100-field/100-operation case: no more than 2x baseline checker time after warm caches, or document and approve the variance. |
| NFR-09 | MVP | Actionable diagnostics: each intentional negative test identifies the offending field, operation, expected contract and cause; stable DSL error code independent of wording. |
| NFR-10 | MVP | Environment reproducibility: declare and test supported Python, mypy and Ibis ranges; lock CI dependencies; no mutation of installed upstream source or stubs as default behavior. |
| NFR-11 | MVP | Testability: domain tests use plain values, no infrastructure; checker tests run offline; DuckDB tests need no external network or production credentials. |
| NFR-12 | MVP | Compatibility: maintain a public API change log and a versioned type semantics specification. Breaking inference changes require release notes and regression fixtures. |
| NFR-13 | MVP | Data handling: do not log entire rows or credentials by default. Errors identify schemas/fields, with sensitive values excluded. Delegate SQL literal/parameter construction safely. |
| NFR-14 | MVP | Resource ownership: explicit behavior for iterators, connections, large materializations, result limits and memory use. No implicit connection closure for caller-owned connections. |
| NFR-15 | MVP | Maintainability: a new certified operation requires a documented type rule, positive/negative tests and a direct adapter mapping; no unrelated backend code changes. |
| NFR-16 | Next | Portability: publish tested backend/operation combinations and version compatibility; unsupported combinations fail explicitly. |
| NFR-17 | Next | Developer ergonomics: CI diagnostics and editor setup documented, with reveal-type examples and concise contracts. Do not promise editor integration unsupported by the selected checker. |
| NFR-18 | MVP | License and dependency due diligence: verify dependency licenses and redistribution terms; choose a project license before publication. Do not copy external code without review. |
| NFR-19 | MVP | Observability: optionally expose schema diagnostics and delegated expression/SQL inspection without collecting telemetry or requiring a logging infrastructure. |
| NFR-20 | MVP | Accessibility of API: names and examples remain normal Python idioms where possible; nonidentifier fields and reserved names have an index-access path. |

## 15.1 Quality trade-offs

A more expressive solver may support disjunction, recursive type operators or arbitrary user-defined predicates, but can make inference undecidable, expensive or difficult to diagnose. Favor a small decidable fragment and deterministic proof results. A broader backend-independent logical type vocabulary gives a nicer API but increases mapping and conformance work. Start with a narrow scalar set and expand only with tests. POPO inference reduces ceremony but cannot defeat runtime type erasure; explicit schemas are an acceptable cost at dynamic boundaries.

Ports and adapters introduce indirection. The benefit is isolating the core from host checker and execution libraries. The cost is additional interfaces and conversion code. A port is justified by an actual boundary that needs isolation, not by the possibility of an imagined backend. Preserve the ability to replace an adapter without constructing a competing runtime ecosystem.

# 16. Error model and developer experience

## 16.1 Static diagnostics

Proposed diagnostic families:

| Code | Meaning | Example message |
|---|---|---|
| REL101 | Unknown field | `amountt` is not present in schema [id:int, amount:float]. |
| REL102 | Incompatible field type | Required amount:float; actual amount:str. |
| REL103 | Forbidden field | Cannot add `tax`: it is already present. |
| REL104 | Unproven constraint | Cannot prove absence of `tax` from open input contract. Add Lacks[tax]. |
| REL105 | Invalid schema order | Expected [id, amount]; actual [amount, id]. |
| REL106 | Unexpected field / exact mismatch | Exact contract does not permit `currency`. |
| REL107 | Duplicate name / rename collision | Projection produces `id` twice. |
| REL108 | Inconsistent declaration | Has[amount,float] contradicts Lacks[amount]. |
| REL201 | Invalid scalar operation | Addition is undefined for float and str. |
| REL202 | Invalid predicate | Filter requires Boolean expression, got Float64. |
| REL203 | Scope violation | Expression references a relation not bound in this operation. |
| REL204 | Invalid expression context | Aggregate expression used in row filter. |
| REL205 | Unsupported symbolic Python construct | Python truth test on symbolic expression; use a Boolean combinator. |
| REL301 | Record association mismatch | Target dataclass requires a nonnullable amount; actual field is nullable. |
| REL302 | Unsupported record shape | Optional TypedDict keys require explicit normalization. |
| REL303 | Unproven generic result | Function promises preservation of S but returns Drop(S,id). |
| REL401 | Dynamic schema or name | Static result cannot be inferred from runtime-dependent column name. |
| REL402 | Unsupported checker/language construct | Schema term cannot be represented by selected host adapter. |

These codes are proposed, not final. The domain diagnostic carries a reason code and structured arguments; the host adapter attaches source position and renders messages. Avoid formatting host-specific internal names such as generated TypeInfo identifiers into user-facing errors. A `reveal_schema` debugging helper or integration with `reveal_type` may display canonical schemas; it should never read actual data during checking.

## 16.2 Runtime exceptions

Suggested hierarchy: `RelationalError`, with subtypes `SchemaError`, `SchemaRequiredError`, `ConstraintError`, `ExpressionError`, `UnsupportedOperationError`, `BackendBindingError`, `ConformanceError`, `SourceValidationError`, `RecordMaterializationError`, and `ExecutionError`. Keep the taxonomy small in code; exception classes need not correspond one-to-one with static codes. Preserve underlying exception causes via ordinary Python exception chaining.

Static diagnostics are not exceptions in the user's program. Runtime exceptions defend the actual interface even when users run without a checker. Error messages must distinguish a type contract problem from a database timeout, permission denial, missing file, bad input value or domain constructor failure. A source error should not misleadingly suggest that a schema predicate was disproved if the source could not be read.

## 16.3 Progressive adoption and setup

A project should be able to install the runtime DSL and use it with runtime validation. Static integration is a development dependency/configuration step. Proposed configuration (actual package names subject to finalization):

```toml
[tool.mypy]
plugins = ["relational.adapters.mypy_plugin"]
strict = true
```

Document what strict mode adds, which checker versions are certified, and how to migrate a dynamic query to a statically typed one. Examples should include explicit input schema, inferred schema, negative constraint, generic preservation and POPO output. If static support is absent, runtime functionality should not claim compile-time guarantees. The same API should not change its actual query semantics depending on whether a checker is installed.

# 17. Testing and acceptance criteria

## 17.1 Test pyramid for this project

**Domain tests** are the largest and fastest suite. They use pure schema terms, constraints, scalar types and scope values. They verify construction, normalization, entailment, operation inference and diagnostic content. They do not mock Ibis or mypy because neither is involved.

**Static integration fixtures** test public code against the chosen host checker, including ordinary user functions. Run with pinned versions and explicit plugin configuration. Compare both diagnostics and revealed semantic types, not only exit codes. Use subprocess or a supported test harness, rather than relying on undocumented checker APIs when unnecessary. Include modules imported from other files, aliases and incremental checking.

**Runtime contract tests** test thin adapters using the actual Ibis expression APIs and DuckDB for execution. Compare inferred runtime schema with core expectations and materialized rows with small expected outputs. Use a fake adapter only to verify use-case orchestration and no-execution invariants, not as a substitute for integration tests.

**Architecture tests** enforce inward dependencies and checker-only import isolation. Do not introduce a framework solely for architecture tests if a simple AST/import test is adequate.

**Property-based tests** are useful for algebraic laws and solver correctness over generated finite schemas. Use Hypothesis if justified; generating small schemas with the standard library is sufficient to begin. No randomized test should depend on unspecified backend row ordering. Preserve failing examples as deterministic regressions.

## 17.2 Domain properties

| ID | Property |
|---|---|
| TP01 | Ordered schema equality is reflexive, symmetric and transitive; changing order changes ordered equality. |
| TP02 | `Project(S, Keys(S)) = S` for concrete S. |
| TP03 | `Concat(S,R)` preserves the sequence of S followed by R when disjoint; overlapping keys fail. |
| TP04 | `Drop(Add(S,f), f.name) = S` when f.name is absent. |
| TP05 | `Nullable(Nullable(S)) = Nullable(S)`. |
| TP06 | Renaming a field to a fresh name and back restores S; simultaneous swaps preserve field order. |
| TP07 | `Contains[S]` holds for S and disjoint schema extension of S; `Exact[S]` does not hold for a proper extension. |
| TP08 | A proven Has obligation and proven Lacks obligation for the same name cannot coexist in a consistent environment. |
| TP09 | A symbolic result normalized after a valid concrete substitution agrees with concrete evaluation of the same operation. |
| TP10 | Solver soundness for the supported fragment: whenever a generated assumption set holds for a concrete schema and the solver proves a consequence, that consequence holds for the concrete schema. |
| TP11 | Scope binding identity, not schema equality, determines reference validity. |
| TP12 | Pure domain operations never mutate input objects. |

Properties TP09 and TP10 are particularly valuable. They connect symbolic generic reasoning to concrete schema evaluation. Testing a finite set of generated examples is not a formal proof of soundness, but it helps detect unsound rewrite and entailment rules. The supported inference rules should also be inspectable in the specification.

## 17.3 Static acceptance fixture matrix

| Test | Requirement | Accepted / rejected example |
|---|---|---|
| ST01 | FR-S02, S03 | `from_objects(list[Product])` reveals Product schema; wrong explicit schema rejected. |
| ST02 | FR-S01, S04 | Explicit ordered schema accepted; duplicate field names rejected. |
| ST03 | FR-C01, C02 | Extra-field source accepted by Contains; wrong required dtype rejected. |
| ST04 | FR-C03 | Exact accepts different order; ExactOrdered rejects it; both reject extra fields. |
| ST05 | FR-C04, C09 | Concrete absent name accepted; present name rejected; open unknown absence rejected with distinct reason. |
| ST06 | FR-C05 | Compatible conjunction accepted; contradictory predicates rejected. |
| ST07 | FR-E01 | `lambda r: r.amount` inferred as expression; typo rejected. |
| ST08 | FR-E02, E03 | Numeric multiplication inferred correctly; float + str rejected. |
| ST09 | FR-E04, E06 | Boolean predicate accepted; scalar numeric or Python truth testing rejected where supported. |
| ST10 | FR-R01 | Projection and reordered output reveal exact ordered fields and types. |
| ST11 | FR-R02 | Filter preserves schema and association. |
| ST12 | FR-R03, R04 | Add fresh field, replace existing field; wrong presence conditions rejected. |
| ST13 | FR-R05, R06 | Drop and rename infer precise output; duplicates/collisions rejected. |
| ST14 | FR-S08, C06, C07 | Generic add preserves distinct extra fields for two concrete callers; invalid body rejected. |
| ST15 | FR-P02, P03, P04 | Compatible `as_type` yields `list[Target]`; missing or incompatible field rejected. |
| ST16 | FR-P09, S06 | `from_ibis` without schema remains Unknown; validation establishes typed boundary. |
| ST17 | FR-E03 | An expression captured from unrelated relation fails scope check. |
| ST18 | FR-S07, S10 | Cross-module schema terms preserve inference and readable reveal output. |
| ST19 | FR-R07 | Inner/left join output and nullable right fields; invalid join comparison rejected. (Next) |
| ST20 | FR-R08, E07 | Aggregation output types and invalid row/group scope. (Next) |
| ST21 | FR-S06, C09 | Dynamic column names, Any and optional keys do not silently produce certified types. |

## 17.4 Runtime acceptance fixture matrix

| Test | Requirement | Evidence |
|---|---|---|
| RT01 | FR-P01, P06 | Nonempty dataclasses, NamedTuples, required-key TypedDicts ingested; actual schema validated. |
| RT02 | FR-S03, P06 | Empty typed records with explicit schema produce valid zero-row relation; without reified schema raises documented error. |
| RT03 | FR-R01–R06, R12 | Each concrete operation has expected mapped Ibis schema and expected rows on DuckDB. |
| RT04 | FR-R11 | Original relation remains unchanged after transformations. |
| RT05 | FR-P08 | Adapter spy confirms no query execution during normal construction and `.as_type`. |
| RT06 | FR-P03–P05 | Materialization returns genuine target POPOs, exact names, valid types, normal constructor behavior. |
| RT07 | FR-P09 | Ibis export preserves expression semantics; import with incompatible schema fails. |
| RT08 | FR-C10 | Unknown source becomes typed only after successful validation. |
| RT09 | FR-R12 | Runtime mismatch deliberately induced by fake/fixture raises ConformanceError, not successful typed handle. |
| RT10 | NFR-14 | All-row materialization returns more than preview/default-limit count; explicit limit returns requested count. |
| RT11 | NFR-13, 14 | Conversion/connection failures retain cause; caller-owned connections not closed; credentials omitted in errors. |
| RT12 | FR-E06 | Symbolic truth testing raises clear runtime error. |
| RT13 | FR-E05 | Nullable values, null predicate, coalesce and safe casts behave as specified. |
| RT14 | FR-S01 | Out-of-range Python ints and unsupported scalar values fail explicit source mapping. |
| RT15 | FR-E03 | Runtime proxy rejects cross-scope reference even without static checker. |
| RT16 | FR-R07, R08 | Left join unmatched rows, grouped and empty-input aggregates agree with type and value contracts. (Next) |

## 17.5 Definition of done for a new typed operation

An operation is complete only when its semantic rule, scope, field order, type promotion, nullability, invalid arguments and backend limitations are documented; pure domain tests pass; public checker fixtures prove accepted and rejected cases; the Ibis mapping uses existing operations; runtime schema and representative results agree; and it appears in the support matrix. If any layer is missing, classify it as experimental or omit it from the certified DSL.

# 18. Delivery plan and scope gates

The following is a dependency-ordered plan, not a calendar commitment. The goal is to resolve the most consequential uncertainty before building runtime plumbing.

## Stage P0: type-system feasibility

Deliver a host-independent schema model, a small constraint solver fragment, a tiny public marker vocabulary and an experimental checker adapter. Implement static fixtures P0-A through P0-I. Stub runtime methods. Check whether generic function contracts and lambda typing can be represented without a new Python checker. Investigate `ibis-typing` for reusable work and verify license/compatibility. Record the chosen host representation and failure cases in an ADR.

**Exit gate:** concrete schema inference, exact/order/negative constraints, normal function-call checking, generic preservation and materialization typing are demonstrated, or a documented decision explicitly revises the approach. If generic verification fails, do not spend weeks adding backends to avoid the core problem.

## Stage P1: core semantics and public static API

Complete the MVP schema/constraint/scalar vocabulary, normalization and inference rules. Implement exact `select`, `filter`, `add_columns`, `replace_columns`, `drop`, `rename` and record association types. Stabilize diagnostics and static test fixtures. Add cross-module/incremental checker regression tests. Define the public typing syntax based on P0 evidence, not on the most attractive pseudocode in this document.

**Exit gate:** all MVP static acceptance tests pass for the chosen checker and supported syntax; known limitations are documented. Domain rules and host adapter are independent.

## Stage P2: thin runtime and POPO pipeline

Wire the Ibis adapter and Python record codecs. Use an existing Ibis memtable path for Python objects and the DuckDB backend for execution. Verify concrete schema mappings, nullability behavior, execution defaults and normal POPO construction. Provide Ibis escape hatch and explicit validation. Do not create a query plan or backend engine abstraction beyond the narrow runtime seam needed.

**Exit gate:** an end-to-end query from typed Python records through schema-preserving/computed transformations to typed POPO output succeeds, with all corresponding negative static/runtime tests and no hidden execution. The certified MVP scalar vocabulary and record families are listed. The engine version matrix is recorded.

## Stage P3: usable MVP packaging

Package the API, checker integration and runtime dependencies; provide setup docs, examples, constraints tutorial, unsupported-feature list and architecture tests. Publish the minimal backend/operation matrix. Run CI on supported Python and dependency versions. Decide project/package name and license. Document optional runtime/checker dependency installation paths.

**Exit gate:** external developers can reproduce the positive and negative examples in a clean environment. All MVP requirements are passed or explicitly revised before release. The package is usable without development-only engine modifications.

## Stage P4: relational completeness for common SQL use

Extend the language with inner and left joins, group/aggregate, selected union/order/limit operations, richer logical scalar types (including Decimal and UUID), and a supported PostgreSQL table path. Each extension follows the definition of done. Introduce Arrow/pandas/Polars and file source/result conversions as thin existing Ibis integrations, prioritizing actual demand. Add schema drift verification for database metadata as needed.

**Exit gate:** a read-only repository adapter using ordinary application record types can construct and execute a typed SQL query with projections, joins and aggregations without ORM lifecycle machinery. Backend support is tested, not inferred from a list of Ibis integrations.

## Stage P5: optional future extensions

Only after core adoption: raw SQL frontend, mutation commands, generated catalog schema declarations, richer row constraints, native type manipulation adapter, named-array views, additional record codecs and other backends already supported through Ibis. Each requires its own value proposition and scope review. Federation, general-purpose query optimization and arbitrary Python checker implementation remain excluded unless the project thesis is explicitly changed.

# 19. Architectural decision records

These summaries capture the current decision baseline. Established indicates direction agreed in the discussion; Proposed indicates a specification recommendation pending acceptance; Open indicates a feasibility question. None of the proposed API choices are claimed to have been implemented or benchmarked.

| ADR | Status | Decision | Rationale and trade-off |
|---|---|---|---|
| ADR-001 | Established | The core product is a typed relational DSL, not an execution engine. | Concentrate original work on schema inference, contracts and POPOs; dependency quality matters. |
| ADR-002 | Established direction | Use Ibis as the initial runtime target. | Reuse existing expressions and backends; accept its supported operation subset and version coupling. |
| ADR-003 | Established | No independent executable query IR, query optimizer, SQL compiler or physical planner. | Duplicating Ibis adds cost with little type-system value. Internal schema terms remain necessary and are not query plans. |
| ADR-004 | Established | Plain Python record classes remain framework-independent. | Avoid ORM persistence coupling; record introspection and validation become boundary responsibilities. |
| ADR-005 | Established | Structural schema contracts, including exact order and negative constraints, are first-class. | Supports reusable functions beyond nominal class matching; requires a custom calculus. |
| ADR-006 | Established direction | Generic preservation of unknown fields is a core ambition. | Open structural subtyping alone loses return information; host checker feasibility is the main risk. |
| ADR-007 | Proposed | Start with mypy plugin feasibility, not a standalone Python checker. | Reuse host analysis, but plugin limits may require a dedicated DSL pass. |
| ADR-008 | Proposed | Core type model is pure and host-neutral. | Enables domain testing and adapter replacement; requires small translation layer. |
| ADR-009 | Proposed | Immutable relation descriptors and functional operations. | Stable schema types, easy composition; underlying sources may still be mutable externally. |
| ADR-010 | Proposed | Separate `add_columns` and `replace_columns` rather than implicit upsert. | Clear presence/absence contracts; slightly larger API. |
| ADR-011 | Proposed | UnknownSchema is explicit and strict checks fail on unproven facts. | Prevents false safety; users must validate or use dynamic escape routes. |
| ADR-012 | Proposed | Logical schema includes order; constraints choose ordered vs unordered matching. | Meets explicit order requirements; careful POPO association rules needed. |
| ADR-013 | Proposed | Start with restricted conjunction-based solver and small scalar vocabulary. | Limits complexity and semantic mapping; Decimal, UUID and richer constraints staged. |
| ADR-014 | Proposed | `as_type` checks exact field set and normalizes order; `to_objects` executes. | Keeps typed POPO association distinct from execution and avoids silent field loss. |
| ADR-015 | Proposed | DuckDB first; add engines through Ibis after conformance tests. | Reproducible local tests; does not certify every advertised Ibis backend. |
| ADR-016 | Proposed | No fabricated aggregates, repositories, domain events or distributed services. | Mathematical value domain lacks persistence lifecycle; DDD used for meaningful boundaries. |
| ADR-017 | Proposed | Minimal hexagonal runtime port, checker as driving adapter. | Protects semantic core without mirroring all upstream APIs; revisit if multiple adapters create demand. |
| ADR-018 | Proposed | Static checks never inspect live data or run application code. | Deterministic and safe CI; source schemas must be declared or derived from static types. |
| ADR-019 | Proposed | Runtime Ibis schema comparison at supported boundaries, fail closed on mismatch. | Detects adapter/semantic drift; metadata overhead accepted, no extra scans unless required for validation. |
| ADR-020 | Proposed | Use Ibis/Arrow conversions; no pure-Python evaluator. | Lists of POPOs are input/output representations, not a reason to implement an engine. |
| ADR-021 | Proposed | No automatic backend federation, arbitrary DB-API portability or raw SQL typing in MVP. | Existing Ibis capabilities are leveraged without promising functionality not yet tested. |
| ADR-022 | Open | Choose encoding of schema terms and constraints into host types. | P0 tests must establish generic body checks, normal call checking and contextual lambda typing. |
| ADR-023 | Open | Exact logical scalar mapping, nullability and record compatibility policies. | Backend type semantics and Python ranges differ; certify the narrow initial subset first. |
| ADR-024 | Open | Runtime schema reification for empty collections and optional `typed_records` helper. | Type erasure cannot be solved by a checker alone; explicit schema is the safe baseline. |
| ADR-025 | Open | Evaluate reuse of `ibis-typing` implementation. | Possible reduction of wrapper/code generation work; avoid compromising core constraints or reproducibility. |

Each future ADR should record context, considered alternatives, chosen decision, evidence, consequences, rejected alternatives, and a trigger for reconsideration. Do not use ADRs to retroactively present speculative code sketches as agreed design.

# 20. Risks, unresolved questions and evolution rules

## 20.1 Risk register

| Risk | Severity | Mitigation / decision trigger |
|---|---|---|
| Host checker cannot represent general schema polymorphism | Critical | P0 gate; dedicated relational pass or explicit scope revision. Do not proceed as if solved. |
| Contextual lambda attribute inference fails | High | Test early; use explicit typed column/proxy API fallback. |
| Plugin checks methods but cannot enforce ordinary user function constraints | Critical | Test user function calls, assignments, bounds and generic bodies. Consider alternate integration. |
| Static and runtime schemas disagree due to physical dtype/nullability | High | Narrow scalar vocabulary, conformance tests, fail closed, explicit mappings. |
| Runtime type erasure loses empty collection schema | High | Require explicit runtime schema where needed; document distinction; investigate typed carrier. |
| Backend support differs despite common Ibis API | Medium–high | Certify operation/backend combinations; no universal support claim. |
| Existing library duplicates parts of project | Medium | Inspect ibis-typing before implementing; reuse where compatible. |
| Scope creep into engines, catalog management, raw SQL or ORM commands | High | Build/reuse ledger and stage gates; reject additions not serving typed DSL needs. |
| Diagnostics and checker speed degrade with wide schemas | Medium | Benchmark wide/deep fixtures, memoize canonical terms where necessary, restrict solver fragment. |
| User model invariants bypassed by POPO reconstruction | High | Use normal constructors; explicit DTO/domain factory boundaries; no ORM-like entity reconstruction assumptions. |
| External source changes after validation | Medium | Document trust/snapshot limits; metadata checking and caller-managed transactions. |
| Mypy or Ibis upgrade breaks integration | Medium–high | Version ranges, pinned CI, adapter isolation, regression tests. |
| Untracked dynamic features undermine guarantee | High | UnknownSchema, explicit escape hatch, strict fixtures and runtime validation. |

## 20.2 Open product questions

1. Which syntax for schema generic bounds is actually expressible and pleasant in the chosen host? Does `S: TaxInput` work, or should an explicit constrained signature notation be used?
2. Can `Relation[S]` encode schema plus record association without a public second type parameter? If not, what concise alternative preserves both?
3. Can lambda contextual types be synthesized safely using mypy's existing types? If not, is explicit `col` syntax acceptable?
4. Which scalar types and operations are the smallest useful MVP? The proposed float/int/string/bool vocabulary may be too narrow for SQL use requiring UUID and Decimal; this is a staging decision, not an abandonment.
5. Should record association permit safe nullable widening or require exact dtype matching first? How is order normalization reflected in the type?
6. What metadata guarantees are enough to validate nonnullability at source boundaries? Which adapters must scan values or require stronger declarations?
7. How can scope dependencies survive arbitrary supported helper calls and multiple aliases across modules without an unsound global side channel?
8. Which runtime source constructors can remain thin enough that they do not require owning a conversion subsystem? What existing Ibis and Arrow facilities suffice?
9. Should untyped duck-typed records expose a convenience `dynamic` API beyond the Ibis escape hatch, and what would it return statically?
10. What license and public package name should be chosen? What subset of upstream functionality and Python/checker versions will be maintained?

## 20.3 Model evolution and architectural constitution

The following rules govern implementation and changes to the domain model:

- **Domain-first changes.** A new concept needs a demonstrated language requirement. Name it in the ubiquitous language, define its invariants, supply positive and negative examples, and add tests before expanding adapters.
- **Protect the core model.** Host checker types, backend schemas, file handles and Ibis expressions remain external representations. Translate them at boundaries; do not make core equality depend on vendor object identity.
- **Prefer existing capabilities.** Before implementing an infrastructure capability, identify the existing Ibis, Arrow, Python or checker feature that could satisfy it. Build only the missing semantics or mapping. Require an ADR if choosing to own new execution infrastructure.
- **Preserve semantics over ergonomics.** A convenient API must not silently accept an unproven obligation, change result schema order, replace existing columns or claim portability beyond the certified subset.
- **Use DDD patterns selectively.** Do not introduce aggregates, repositories, events or persistence solely because the architecture uses DDD. Introduce identity and consistency boundaries when a real lifecycle or invariant demands them.
- **Respect hexagonal dependencies.** Core is independent; application orchestrates; adapters translate; composition wires concrete dependencies. Ports describe meaningful capabilities, not wrappers around every library method.
- **Separate published contract from experimental syntax.** Breaking changes to certified type rules, scalar mappings, nullability and materialization semantics require documented migration guidance and a regression fixture. Experimental interfaces can evolve more freely if clearly labeled.
- **Treat type-checking errors as product behavior.** Test what must be rejected and the reason, not only successful execution. An increase in false acceptance is a regression even when runtime tests pass.
- **No imaginary guarantees.** Do not promise static proof of runtime values, backend operation support, source snapshots, cross-engine federation or business invariants without evidence.
- **Keep the product deployable as a library.** No mandatory server, database for schema metadata, global registry service, task scheduler or code generation pipeline in MVP. External code generation may be optional for catalogs if later valuable.

## 20.4 Completion criterion for the original idea

The project achieves its thesis when a developer can express a structurally constrained relational function over ordinary Python record types, obtain precise inferred intermediate and output schemas, and receive useful type errors for missing, mistyped, forbidden or incorrectly ordered columns before loading or querying data. A generic schema-preserving function should retain unknown fields correctly. The same supported function should execute through existing Ibis infrastructure and return plain Python objects, without the developer implementing an ORM model or this project implementing a query engine.

Everything else is secondary. Backend breadth is valuable only after the type system demonstrates the promised guarantees.

# 21. References and traceability

These sources were checked during preparation on 2026-11-30. They support external capability and architectural background claims. The requirements, proposed semantics, examples and architecture in this document are original design proposals, not claims that the referenced projects already implement them. No runtime experiments or checker prototypes were executed in preparing this specification.

- **[R1] Ibis, Table expressions.** Ordered named fields, runtime schemas, immutable expression construction and relational methods. https://ibis-project.org/reference/expression-tables.html
- **[R2] Ibis, Schemas.** Runtime schema API and ordered input forms. https://ibis-project.org/reference/schemas.html
- **[R3] Ibis, Generic expressions.** Compilation and backend-specific expression behavior. https://ibis-project.org/reference/expression-generic
- **[R4] Ibis, Operation support matrix.** Backend-dependent operation availability. https://ibis-project.org/backends/support/matrix
- **[R5] Mypy, Extending and integrating mypy.** Plugin hooks and limits on new type kinds. https://mypy.readthedocs.io/en/stable/extending_mypy.html
- **[R6] Python typing specification, Typed dictionaries.** Structural TypedDict semantics, required/read-only items and extra items. https://typing.python.org/en/latest/spec/typeddict.html
- **[R7] PEP 728, TypedDict with Typed Extra Items.** Closed TypedDict and extra-item typing. https://peps.python.org/pep-0728/
- **[R8] PEP 827, Type Manipulation.** Potential future Python typing direction; proposal status and implementation must be reevaluated before adoption. https://peps.python.org/pep-0827/
- **[R9] Vaughn Vernon, Domain-Driven Design Distilled.** Strategic subdomains, bounded contexts, ubiquitous language, context mapping and tactical patterns. https://www.informit.com/store/domain-driven-design-distilled-9780134434964
- **[R10] Alistair Cockburn, Hexagonal Architecture (Ports and Adapters).** Original description of separating application behavior from external technology. https://alistair.cockburn.us/hexagonal-architecture/
- **[R11] ibis-typing package documentation.** Existing typed Ibis wrapper and related schema/typing tooling; implementation-level evaluation pending. https://pypi.org/project/ibis-typing/
- **[R12] Ibis, Configuration basics.** Backend and result limit configuration. https://ibis-project.org/how-to/configure/basics

## Traceability summary

| Product goal | Primary requirements | Architectural owners | Acceptance gates |
|---|---|---|---|
| G01 well-formed schemas | FR-S01–S06, FR-C03 | Relational Typing Context / schema values | P0-A, ST01–ST04, TP01 |
| G02 inference | FR-S07, FR-R01–R06, FR-E01–E05 | Solver and operation typing; checker adapter | P0-B/C, ST07–ST13 |
| G03 schema constraints and polymorphism | FR-C01–C09, FR-S08 | Constraint solver and host integration | P0-D/E/F, ST03–ST06, ST14, TP09–TP10 |
| G04 POPOs | FR-P01–P06 | Record codec and materialization use cases | P0-H, ST15, RT01–RT06 |
| G05 functional composition | FR-R11, FR-P08, FR-E03 | Relation facade, scope model | ST11, ST17, RT04–RT05 |
| G06 reuse | FR-R12, FR-P09–P12, NFR-01/06 | Ibis runtime adapter | P2, RT03, RT07, RT09 |
| G07 incremental adoption | FR-S06, FR-C10, FR-P06/07 | Source validation and unknown-schema handling | ST16, ST21, RT08 |
| G08 diagnostics | FR-S10, FR-C09, NFR-02/03/09 | Domain diagnostics and checker bridge | P0-I, all negative fixtures |

---

**End of specification.** The next engineering artifact should be a P0 feasibility test repository or a narrowly scoped design of the schema calculus and checker encoding, not a query engine.
