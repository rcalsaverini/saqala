# Typed Relational DSL for Python
## Technical design: schema types, constraint solving and static inference

**Version:** 0.1.0 | **Date:** 2026-11-30 | **Status:** Proposed implementation design / pre-spike

**Companion specification:** `typed-relational-dsl-specification.md`, especially chapters 5–8, 10–14, 17–20 and ADR-022. This document elaborates that specification rather than replacing it. The illustrative package name is `relational`.

**Evidence convention:** **Established** means a product direction already specified; **Proposed** means a concrete implementation choice to validate; **Open** means a checker or semantic feasibility question. Code is executable-looking pseudocode, proposed public syntax or a test fixture unless explicitly stated otherwise. The implementation proposals have not been run against mypy. The external interfaces and typing rules cited in §19 were checked against published documentation. No runtime engine or checker fork is supplied by this document.

---

## Contents

1. Decision summary and the fundamental typing problem
2. Formal kinds and type representations
3. Public annotations and record association
4. Schema terms and canonicalization
5. Constraint algebra and three-valued entailment
6. A concrete constraint solver
7. Symbolic transformations and backward/forward reasoning
8. Schema polymorphism and function inference
9. Record extraction and materialization inference
10. Scalar expressions, row proxies and scope
11. Operation inference and dataflow
12. Proposal A: a mypy plugin with structural witnesses
13. Proposal B: a focused checker extension
14. Alternative strategies and selection criteria
15. Architecture, module boundaries and diagnostics
16. Runtime correspondence and trust boundaries
17. Test matrix and proof obligations
18. Implementation sequence and decision gates
19. Sources, risks and remaining decisions

---

# 1. Decision summary and the fundamental typing problem

## 1.1 What we are implementing

We need to establish, without examining records, that a relational program is schema-correct, and infer the resulting schema. The type checker must reason about names, logical scalar types, nullability, presence, absence, order, and preservation of fields not mentioned by the function. Ordinary Python typing already provides the machinery for classes, overloads, callables and generic functions. Ibis already provides the runtime relational expression language. Neither should be duplicated.

The proposed solution has three layers:

1. A small **host-independent schema calculus**: immutable schema terms, predicates, equality, entailment, substitution, and rules for scalar/relational operators. It can be tested using ordinary Python data structures with no mypy or Ibis imports.
2. A **checker adapter** encoding these terms into mypy's existing type system wherever possible, and using plugin callbacks to infer concrete transformations and contextual expression types. A fork or dedicated DSL analysis pass is a fallback, not the initial deliverable.
3. A **runtime adapter** that delegates relation construction and execution to Ibis and checks agreement with the logical typing contract. No executable query AST, optimizer, SQL compiler, new engine or per-backend interpreter is introduced.

The central decision in this document is to test a *dual witness encoding*: the schema is represented as a structural mapping for ordinary assignability plus an ordered tuple for order. It is derived mechanically from the canonical domain schema. The representation is intended to solve a specific checker integration problem, not to introduce a second domain model.

## 1.2 The distinction that determines the design

These signatures have three different meanings:

```python
def f(r: Relation[Purchase]) -> Relation[AmountOnly]: ...
def g(r: Relation[Contains[Purchase]]) -> Relation[AmountOnly]: ...
def h[S: TaxInput](r: Relation[S]) -> Relation[Add[S, TaxField]]: ...
```

`f` expects a record-associated exact schema; `g` accepts any schema satisfying a minimum contract but makes no promise to preserve extra fields; `h` must work for *every* admissible schema and preserve all unnamed fields. A plugin that infers the result of `r.select('amount')` does not necessarily implement either open constraints at arbitrary user-function call sites or generic preservation in `h`.

A major anti-goal is claiming type safety because a plugin can type library calls while it silently accepts invalid calls to user-defined functions. Ordinary assignments, return statements, callbacks and aliases must also respect the schema rules.

## 1.3 Recommended initial target

| Area | Proposed initial approach | Exit criterion |
|---|---|---|
| Concrete schema representation | Ordered immutable field sequence | Exact type/order equality |
| Scalar types | Closed MVP vocabulary; nullable bit | No accidental Python numeric widening in schema equality |
| Predicate solver | Conjunction of named field and shape facts | Proven / Disproven / Unknown |
| Generic inference | Direct schema-variable capture, symbolic forward transforms | Generic body checking and per-call specialization |
| Host encoding | Structural witness + order witness + association witness | Standard mypy call/assignment checks work |
| Callback typing | Receiver-dependent signature hooks, symbolic row proxy | Missing fields and invalid operations rejected |
| Runtime | Ibis; DuckDB conformance first | Inferred schema agrees with runtime metadata |
| Fallback | Focused mypy extension if host subtyping/substitution cannot express core semantics | No general Python checker reimplementation |

This selection is provisional. In particular the dual witness is attractive for concrete and existential/open contracts, but it is unlikely to be sufficient by itself for full dependent schema transformations. We should not let a successful concrete prototype conceal that gap.

# 2. Formal kinds and type representations

## 2.1 Types versus kinds

Use a many-sorted term language internally. A type argument of the wrong sort is an error even if Python's annotation syntax would otherwise accept it.

| Kind | Examples | Role |
|---|---|---|
| Name | `Literal['amount']` | Unique field label |
| Scalar | `float`, `float | None` | Logical value type |
| Field | `Field[Literal['amount'], float]` | Name and scalar pair |
| Schema | `Schema[Field[...], ...]`, S, Add(S,F) | Ordered relation shape |
| NameSequence | `('id','amount')` at type level | Order/projection arguments |
| Predicate | `Has[...]`, `And[...]` | Proposition about a schema |
| Record | `Purchase` | Python materialization type |
| Relation | `Relation[S]` | Schema-parameterized relation |
| Expression | `Expr[T]` | Symbolic scalar computation |

A predicate is not a concrete schema. `Relation[Contains[Purchase]]` is public shorthand for a relation view over an unknown schema satisfying a predicate. Its field facts are available but the exact shape is existentially hidden. By contrast `S` in a generic signature is universally quantified and retains its identity in the result.

Formally:

```
Relation[Contains[R]] ~ exists s: Schema. Contains(s,R) and Relation(s)
forall s: Schema where C(s). Relation(s) -> Relation(Add(s,F))
```

These are explanatory interpretations, not claims that Python has native existential or dependent types. A fixed open relation view can lose information. A generic function must not replace a universally quantified schema with its minimum witness.

## 2.2 Logical scalars

Start with `Bool`, `Int64`, `Float64`, `String`, each optionally nullable. The annotations `bool`, `int`, `float`, `str` are mapped to these logical types at the relational boundary. Python integers are unbounded, so `int` is a declaration of the logical mapping and does not prove that all values fit in Int64. Validate range on ingestion where required. Decimal, dates, timestamps, UUIDs, bytes and nested values require explicit mapping and operation tests before being certified. Support for nullable scalars means a value may be null, not that the column may be missing.

```python
from dataclasses import dataclass
from enum import Enum

class ScalarKind(Enum):
    BOOL = 'bool'
    INT64 = 'int64'
    FLOAT64 = 'float64'
    STRING = 'string'

@dataclass(frozen=True, slots=True)
class ScalarType:
    kind: ScalarKind
    nullable: bool = False

@dataclass(frozen=True, slots=True)
class FieldType:
    name: str
    scalar: ScalarType

@dataclass(frozen=True, slots=True)
class ConcreteSchema:
    fields: tuple[FieldType, ...]
    # Validate uniqueness and well-formedness in a factory or __post_init__.
```

Keep nullability as a canonical flag, rather than an arbitrary Python union graph. The mapping `float | None -> Float64(nullable=True)` is straightforward. `int | str`, `Any`, `object`, `Never`, arbitrary forward references that cannot be resolved and unsupported types are not valid concrete field declarations in the strict initial language. `Never` is useful as an internal absence witness in host encoding, not as a materializable column type. A standalone `None` has no inferable base dtype; a typed null helper can supply it explicitly.

Do not call Python's `issubclass` or mypy assignability to implement logical scalar equality. Python's `int`-to-`float` promotion and `bool`-as-`int` inheritance would weaken the user's exact schema contract. Scalar expression promotion is a separate relation defined by an operator table. Record compatibility can initially require exact logical equality after mapping, avoiding an implicit cast policy.

## 2.3 Concrete shape invariants

A schema is an ordered sequence of fields with unique, nonempty names. The same field mapping in a different order is a different concrete schema. It can satisfy an unordered `Exact` constraint without being equal as an ordered schema. Attribute syntax is a convenience for valid identifiers that do not collide with proxy members; indexed access covers all other names. Empty schema is representable algebraically but zero-field physical relations are not part of the MVP.

Do not store a mutable dictionary as the canonical value. A transient name-to-index map can be constructed once for an inference operation or cached by structural key. For n fields, lookup by index map is expected O(1), construction and shape checks are O(n), and explicit projection of k fields is O(n+k) including construction. Avoid O(n²) by repeatedly scanning the field list in joins and validation. For ordinary small schemas this is a correctness/clarity concern more than a performance optimization.

# 3. Public annotations and record association

## 3.1 Public marker types

Provide regular generic marker classes usable in annotations. They are not runtime schema containers and should not implement query execution.

```python
from typing import Generic, TypeVar, TypeVarTuple, Unpack

N = TypeVar('N', bound=str)
T = TypeVar('T')
S = TypeVar('S')
F = TypeVar('F')
Ps = TypeVarTuple('Ps')
Fs = TypeVarTuple('Fs')

class Field(Generic[N, T]): ...
class Schema(Generic[Unpack[Fs]]): ...
class Has(Generic[N, T]): ...
class Lacks(Generic[N]): ...
class Contains(Generic[S]): ...
class Exact(Generic[S]): ...
class ExactOrdered(Generic[S]): ...
class And(Generic[Unpack[Ps]]): ...
class Add(Generic[S, F]): ...
class SchemaOf(Generic[T]): ...
```

In this sketch `Add[S,F]` appends a single Field or an explicit Schema fragment according to the domain grammar. Decide on one normalized representation; multiple additions lower to a fragment. Public type operators are understood by the checker extension. Unmodified type checkers may see nominal markers and cannot be advertised as enforcing their semantics. Prefer `Literal['name']` to raw string type arguments, which ordinary Python tools can interpret as forward references. Generic class markers and PEP 695 aliases do not themselves implement the proposed algebra.

```python
from typing import Literal

type PurchaseShape = Schema[
    Field[Literal['id'], int],
    Field[Literal['amount'], float],
]

type TaxInput = And[
    Has[Literal['amount'], float],
    Lacks[Literal['tax']],
]

type TaxField = Field[Literal['tax'], float]
```

The parser must check arity, kind, duplicates, unsupported scalar types, nonliteral keys and bound-variable scope. `SchemaOf[Purchase]` is structural and does not carry a nominal association by itself.

## 3.2 Association is independent from the schema

```python
@dataclass(frozen=True)
class RelationType:
    schema: SchemaTerm
    record: RecordRef | None
```

`RecordRef` identifies a resolved Python record type, including generic type arguments if supported. It is a logical reference, not a runtime Python object or a mypy TypeInfo in the core. Host references that cannot yet be translated to the supported vocabulary remain in the adapter.

`Relation[Purchase]` specifies both the exact ordered logical schema and an association with `Purchase`. `Relation[SchemaOf[Purchase]]` specifies the shape only. `Relation[Exact[Purchase]]` says nothing about column order or how rows will be constructed. Two dataclasses with the same fields may have different constructors and domain semantics; having an equal shape does not license replacing one record association with another implicitly.

Proposed association propagation:

| Operation | Association policy |
|---|---|
| `from_objects` of homogeneous typed records | Associate input record if its codec is supported |
| `from_ibis(..., schema=Purchase)` | Associate after source schema validation |
| `filter`, `sort`, `limit` | Preserve association |
| `select`, `add_columns`, `replace_columns`, `drop`, `rename` | Clear by default, even if shape happens to be equal |
| `.as_type(Purchase)` | Verify mapping, reorder to declaration order and associate |
| `.to_objects()` | Requires a proven association; return `list[Purchase]` |
| `.to_objects(Purchase)` | Optional convenience equivalent to association followed by materialization |

The conservative clearing rule avoids dependence on brittle symbolic equality and keeps construction intent explicit. If later evidence justifies preserving association on an identity projection, this is an API refinement, not a schema-calculus change.

# 4. Schema terms and canonicalization

## 4.1 The term grammar

The following is a proposed abstract syntax for *types*, not an executable relational plan.

```text
SchemaTerm := Concrete(fields)
            | Var(binder_id)
            | Opaque(view_id)
            | Unknown
            | Project(term, literal_keys)
            | Add(term, concrete_fields)
            | Drop(term, literal_keys)
            | Replace(term, concrete_fields)
            | Rename(term, literal_mapping)
            | Concat(left, right)
            | Nullable(term)

Predicate  := Has(name, scalar)
            | Present(name)
            | Lacks(name)
            | Contains(concrete_schema)
            | Exact(concrete_schema)
            | ExactOrdered(concrete_schema)
            | And(predicates)
```

`Present` is an internal predicate needed for Drop and Replace without knowing the old type. It can later become public if user cases justify it. `Opaque(view_id)` denotes an existential open view: its facts may establish properties, but its identity is not a generic type parameter that can be returned in a signature. `Unknown` is a dynamic boundary with no established facts. An opaque view with no facts and a fully unknown source are equivalent for field proofs but differ in provenance and diagnostics.

In the initial grammar, keys, rename maps and new fields are statically known. Arbitrary name variables, dependent expressions over field names, quantified predicates, general recursion and union-of-schemas inference are deferred. `Keys` and `Lookup` are evaluators; the implementation need not represent a generalized type-level list processing language just to implement Drop. Operations with missing required information produce diagnostics instead of inventing a schema.

For a generic `S`, `Drop(S, ('tax',))` is representable without enumerating its fields. `Project(S, ('amount',))` can often reduce to a concrete shape if the environment proves the type of `amount`. A general `Lookup(S,'x')` returning a symbolic scalar variable is not required in the MVP unless the corresponding scalar type is known through a `Has` fact. This restriction still supports many useful generic data transformations.

## 4.2 Concrete evaluator

```python
def project(s: ConcreteSchema, keys: tuple[str, ...]) -> ConcreteSchema:
    require_unique(keys)
    index = {f.name: f for f in s.fields}
    require(all(k in index for k in keys), code='RSC201')
    return schema(tuple(index[k] for k in keys))


def add(s: ConcreteSchema, new: tuple[FieldType, ...]) -> ConcreteSchema:
    # The factory checks duplicate names across both inputs.
    return schema(s.fields + new)


def drop(s: ConcreteSchema, keys: tuple[str, ...]) -> ConcreteSchema:
    require_unique(keys)
    removed = set(keys)
    require(removed <= names(s), code='RSC201')
    return schema(tuple(f for f in s.fields if f.name not in removed))


def replace(s: ConcreteSchema, fields: tuple[FieldType, ...]) -> ConcreteSchema:
    replacements = checked_index(fields)
    require(replacements.keys() <= names(s), code='RSC201')
    return schema(tuple(replacements.get(f.name, f) for f in s.fields))


def rename(s: ConcreteSchema, mapping: Mapping[str, str]) -> ConcreteSchema:
    require(mapping.keys() <= names(s), code='RSC201')
    return schema(tuple(FieldType(mapping.get(f.name, f.name), f.scalar)
                        for f in s.fields))
```

`schema`, `checked_index`, `names`, `require` are domain helpers. Rename is simultaneous; swapping `x` and `y` is legal if the resulting names remain unique. No sequential rename or automatic suffixing. Order is never reconstructed by sorting names or by a set iteration.

## 4.3 Canonical normal forms

Normalize aliases and scalars, recursively normalize child terms, check operation well-formedness, and reduce concrete operations. Add safe rewrites only when their preconditions have already been established. Examples:

```text
Nullable(Nullable(S)) -> Nullable(S)
Add(S, []) -> S
Drop(S, []) -> S
Add(Add(S, A), B) -> Add(S, A ++ B)
Drop(Add(S, [x:T]), [x]) -> S
Project(Add(S, [x:T]), [x]) -> Concrete([x:T])
```

The last two rules assume the append was valid, i.e. x was absent from S. Do not normalize away a duplicate append or missing drop before checking its obligations. `Rename(Rename(S,M),N)` is only composable if both maps are well formed relative to their inputs; a naive union of dictionaries is not the composed map. `Drop(Add(S,[x:T]),[x,y])` is only reducible to `Drop(S,[y])` if y was proven present and the input key list is distinct.

Term equality initially means structural equality after conservative normalization. Do not promise complete semantic equivalence of arbitrary symbolic compositions. If equality is unproven, reject the return-type claim or require the programmer to express the transformation in a supported normal form. The bounded rewrite system must have a termination measure, such as decreasing node count, and tests for idempotence. No e-graphs or general theorem-prover dependency are warranted initially.

# 5. Constraint algebra and three-valued entailment

## 5.1 Denotational interpretation

A predicate denotes a set of admissible concrete schemas. For a consistent environment Γ, the proof engine answers whether all, none, or only some of those schemas satisfy a requested property.

```
Proven     iff for every s in models(Γ), p(s)
Disproven  iff for every s in models(Γ), not p(s)
Unknown    otherwise (or when the supported solver cannot establish either)
```

In an incomplete solver, Unknown is intentionally conservative: it includes cases that are true or false but not recognized by the current proof rules. It is never a successful proof. A contradictory environment has no models; do not exploit vacuous truth to approve arbitrary operations. Diagnose the contradiction at its declaration and suppress downstream cascades.

### Matching is not mutation

`Has[amount,float]` does not add or cast a column. `Lacks[tax]` does not remove it. `ExactOrdered` does not reorder data. These are claims or requirements, not execution. A runtime checked conversion is a separate operation that establishes evidence.

## 5.2 Presence, absence and order

| Evidence | `Has[x,int]` | `Lacks[x]` | `Present[x]` |
|---|---|---|---|
| Concrete x:int | Proven | Disproven | Proven |
| Concrete x:float | Disproven | Disproven | Proven |
| Concrete with no x | Disproven | Proven | Disproven |
| Open with required x:int | Proven | Disproven | Proven |
| Open with no information on x | Unknown | Unknown | Unknown |
| Open with forbidden x | Disproven | Proven | Disproven |
| Unknown schema | Unknown | Unknown | Unknown |

An exact field mapping permits proof of absence for every other name. A required field map without closure does not. An exact unordered shape proves membership and absence but generally does not prove order. For zero/one fields there is only one possible order; the solver can implement this simple special case later without changing the semantics.

`Contains[R]` expands to `Has` for every field in R. `Exact[R]` establishes closure, exact field types and membership. `ExactOrdered[R]` additionally establishes an ordered key sequence. `ContainsOrdered` is deferred in the plugin-first design: arbitrary subsequence comparison is not represented by simple tuple subtyping. If added, store ordered-subsequence facts and define entailment separately from exact order. General Or and Not are deferred; explicit Lacks covers the main negative requirement.

# 6. A concrete constraint solver

## 6.1 Normalized evidence state

The MVP solver can be implemented as a small data structure, not a SAT/SMT engine.

```python
@dataclass(frozen=True, slots=True)
class Facts:
    # Immutable canonical maps represented here as tuples of pairs.
    typed: tuple[tuple[str, ScalarType], ...]
    present: frozenset[str]
    absent: frozenset[str]
    closed: bool
    order: tuple[str, ...] | None
```

Invariant: `typed.keys()` is a subset of `present`; `present` and `absent` are disjoint; if `closed`, `present` is the complete set of names; if `order` is exact, it contains each present name exactly once and implies closure. For the initial concrete/exact contracts, all present names have known scalar types. A future `Present`-only closed shape would allow unknown scalar types and must not be decoded as a fully concrete schema.

A conjunction is compiled by collecting required types, presence and absence; merging exact field maps; and checking order consistency. Canonical ordering of the `typed` map for caching is independent of schema order. It is permissible to store facts sorted by name while retaining `order` separately. Contradictions include differing types for the same key, presence plus absence, different closed field sets, incompatible exact orders, and required keys outside a closed shape. Emit a deterministic error with both originating predicates.

## 6.2 Decision procedures

```python
def prove_has(f: Facts, name: str, expected: ScalarType) -> Verdict:
    actual = f.type_of(name)
    if actual is not None:
        return PROVEN if actual == expected else DISPROVEN
    if name in f.absent or (f.closed and name not in f.present):
        return DISPROVEN
    return UNKNOWN


def prove_lacks(f: Facts, name: str) -> Verdict:
    if name in f.present:
        return DISPROVEN
    if name in f.absent or f.closed:
        return PROVEN
    return UNKNOWN


def prove_present(f: Facts, name: str) -> Verdict:
    if name in f.present:
        return PROVEN
    if name in f.absent or f.closed:
        return DISPROVEN
    return UNKNOWN
```

For `Contains`, prove every `Has`. For `Exact`, first check all expected fields, then determine whether any other required name contradicts the claim, then require closure with equal field sets for a positive proof. An open schema with all expected names is Unknown, not Proven. For `ExactOrdered`, additionally prove order equality; known conflicting order is Disproven. An exact unordered shape of two or more distinct fields generally leaves order Unknown.

For conjunction use the three-valued combination: any Disproven yields Disproven, all Proven yields Proven, otherwise Unknown. If every individual conjunct is Unknown but they are mutually inconsistent, a joint consistency check can still prove the conjunction impossible. Normalize the requested conjunction first. The solver may remain incomplete without becoming unsound.

## 6.3 Solver interfaces

```python
class ConstraintSolver:
    def normalize(self, predicate: Predicate) -> Facts | Contradiction: ...
    def facts(self, term: SchemaTerm, env: TypeEnvironment) -> Facts: ...
    def prove(self, term: SchemaTerm, predicate: Predicate,
              env: TypeEnvironment) -> ProofResult: ...
    def require(self, term: SchemaTerm, predicate: Predicate,
                env: TypeEnvironment) -> None: ...
```

`ProofResult` contains the verdict, a reason code, the specific unmet fact, and optional expected/actual types. Store diagnostic provenance separately from canonical term equality. Keep the proof object small; do not build a formal proof assistant. It should be possible to test the solver by comparing it with enumeration over small finite schema universes (see §17).

The constraint language is deliberately limited to facts about individual names and complete shapes. This is what makes most proofs linear in schema width. Introducing arbitrary disjunctions, constraints over all fields, general symbolic key lists, or arithmetic on precision and dimensions changes the computational problem. Each should have a separate design decision.

# 7. Symbolic transformations and backward/forward reasoning

## 7.1 Checking a transformation is separate from evaluating its result

Each type operator defines (1) well-formedness obligations, (2) a concrete evaluator, (3) a conservative symbolic result, and (4) rules for deriving facts about that result. Keep these in one domain rule registry to prevent an operation from having inconsistent implementations in the solver and checker adapters.

| Operator | Preconditions | Transfer of facts |
|---|---|---|
| Project(S,K) | Distinct keys, all types known | Closed exact result in K order |
| Add(S,F) | Unique new fields, every name proven absent | Add required facts; remove corresponding negative facts; append order if known; closure unchanged |
| Drop(S,K) | Unique names, every name proven present | Remove typed/present facts; establish absence; remove from order if known; closure unchanged |
| Replace(S,F) | All replaced names proven present | Replace known types; preserve presence, absence, closure and order |
| Rename(S,M) | Sources present; destinations disjoint from untouched fields; mapping injective | Simultaneously rename facts and order; establish absence of vacated names not reused |
| Nullable(S) | Scalar nullability operation supported | Preserve membership, absence, closure and order; lift known types |
| Concat(S,R) | Names proven disjoint | Combine positive facts; a name is absent if proven absent on both sides; closed iff both closed; concatenate known orders |

For Concat with two open operands, knowing that their *required* names are disjoint is insufficient. Either one is closed and every one of its names is proven absent from the other, or the calculus must have an explicit whole-schema disjointness predicate. The latter is deferred. A join may avoid this difficulty through a fully explicit projection of known qualified columns. Do not certify a generic unconstrained join that can produce ambiguous names.

Rename needs similar care. With an open S, proving `Present[x]` does not prove that `y` is available for rename. For a swap mapping `x -> y`, `y -> x`, both original fields are removed and reintroduced simultaneously, so no absence obligation for either destination is needed. In a mapping `x -> z`, `z` must be proven absent unless it is also a source of the mapping.

## 7.2 Keep symbolic identity even when facts are imprecise

Suppose S satisfies Has(amount,float) and Lacks(tax). The expression `S1 = Add(S,[tax:float])` establishes:

```text
S1.required = {amount:float, tax:float}
S1.closed = false
S1.order = unknown
S1.term = Add(S,[tax:float])
```

The term is indispensable. Two distinct schema transformations can have identical observable facts. A function whose return promise is Add(S,tax) cannot satisfy it merely by producing a new two-column relation with amount and tax. Doing so might discard id, currency or any other unknown input field. A comparison of fact sets is sufficient for constraint satisfaction but insufficient for equality of exact symbolic output schemas.

Treat `Var` as a rigid identity while checking a generic body. A `SchemaVar` is identified by its lexical binder, not its spelling. `S` in `module.a.f` is distinct from `S` in `module.b.f` even if the bounds are identical. Type aliases must preserve the identity of their bound parameters and substitute them capture-free.

## 7.3 Bidirectional checking, restricted to useful cases

Most operation types can be synthesized from their inputs. Expected types are valuable for literal nulls, contextual callbacks and materialization, but should not be used to fabricate a proof. If a function body is expected to return Add(S,tax:float), and a projection produces a known two-column shape, the expected result must not cause the inferred projection to magically retain S.

The initial engine supports two modes:

```
infer(operation, receiver_type, checked_arguments, env) -> RelationType
check(actual_type, expected_type, env) -> ProofResult
```

For `check`, a predicate target is solved by entailment, a concrete exact target by ordered equality plus any required association, and a symbolic schema target by normalization and equality. An expected record association must be explicitly established, not inferred solely from shape equality.

No reverse solving of arbitrary schema expressions is required. We can often solve S directly from an input `Relation[S]`. Solving `Drop(S, x) = [y:int]` is not unique because the removed field's type and original position are unknown. Do not infer a unique inverse or silently choose one. For a signature that accepts only transformed occurrences of S, require an explicit schema witness or reject inference as unsupported. A future version could support well-defined partial inverses.

# 8. Schema polymorphism and function inference

## 8.1 Type schemes

```python
@dataclass(frozen=True)
class SchemaBinder:
    identity: BinderId
    bound: Predicate

@dataclass(frozen=True)
class RelationalSignature:
    binders: tuple[SchemaBinder, ...]
    parameters: tuple[ParameterType, ...]
    result: TypeTerm
```

The signature above is a conceptual representation of the relational part of a callable. We should reuse the host callable representation for ordinary parameter binding, defaults, keyword-only arguments, overloads and ordinary Python type variables. Do not create an independent general callable system unless the dedicated fallback demands a small serializable relational signature for cross-module analysis.

The first generic fragment has one or several schema binders, each occurring directly in at least one input relation. A binder's bound is a conjunction of concrete facts. Outputs are forward transforms of those binders with static literal keys and scalar types. Higher-rank schema polymorphism, recursive type aliases over schema terms, type-level functions as values, and inference of constraints from bodies are deferred. Users declare constraints explicitly.

## 8.2 Definition-site checking

Example, in the proposed extension syntax:

```python
type TaxInput = And[
    Has[Literal['amount'], float],
    Lacks[Literal['tax']],
]
type Tax = Field[Literal['tax'], float]

def add_tax[S: TaxInput](r: Relation[S]) -> Relation[Add[S, Tax]]:
    return r.add_columns(tax=lambda row: row.amount * 0.15)
```

The annotation syntax is valid-looking Python, but interpreting `TaxInput` as a predicate bound is an extension. Ordinary Python would view it as a nominal bound. Supporting it requires proof of the appropriate checker integration path.

Algorithm:

1. Parse the generic signature and identify S as a schema binder. Normalize its declared predicate and reject contradictions.
2. Bind the function parameter to `RelationType(Var(S), no association)` with S's facts in the environment. It must not be bound to a concrete minimum schema.
3. Type the callback's `row` as a symbolic row for S. Lookup proves amount:Float64. Multiply Float64 with Float64 produces Float64 under the certified operator table.
4. Prove absence of tax from S, then construct `Add(S, tax:Float64)` as a symbolic result. Association is cleared.
5. Normalize the declared return term and the inferred term under the same environment. Check equality and association compatibility.
6. Record the verified type scheme for use at calls and imports. No actual data or representative instantiation is required.

Incorrect implementations must fail independently of callers:

```python
def bad[S: TaxInput](r: Relation[S]) -> Relation[Add[S, Tax]]:
    return r.select('amount', tax=lambda row: row.amount * 0.15)
    # ERROR: concrete projection cannot establish preservation of S


def bad_currency[S: TaxInput](r: Relation[S]) -> Relation[Add[S, Tax]]:
    return r.add_columns(tax=lambda row: row.currency * 0.15)
    # ERROR: currency is not guaranteed by the constraint
```

Checking only concrete callers is insufficient. A call with a one-column schema could make the first incorrect implementation appear valid. A future call with extra columns would violate its declared contract.

## 8.3 Call-site checking and substitution

At a call to a verified generic signature:

```text
1. Let the host bind positional/keyword arguments and ordinary Python types.
2. For each formal Relation[S] with a direct schema binder, collect the actual schema term.
3. Merge bindings. If S appears in two inputs, require their schema terms to be equal.
4. Prove every binder bound using the caller's environment.
5. Substitute the actual term for each binder in the result.
6. Normalize the result, checking the already-declared type-operation obligations.
7. Construct the inferred Relation type and preserve any explicitly justified association.
```

No default widening to a common open schema when two inputs bind the same S. Standard generic inference often computes a join or common supertype; for exact schema variables that would violate preservation. Repeated direct occurrences impose equality of ordered schemas, independent of nominal record association unless that association is an explicit separate type variable. Reject unsupported ambiguous inference instead of inventing a binding.

Example:

```text
A = [id:Int64, amount:Float64]
B = [currency:String, amount:Float64, note:String]

add_tax(Relation[A]) -> Relation[[id:Int64, amount:Float64, tax:Float64]]
add_tax(Relation[B]) -> Relation[[currency:String, amount:Float64,
                                 note:String, tax:Float64]]
```

A call from another generic function can pass an abstract Var(T) instead of a concrete A. The caller's constraints must imply TaxInput; the result remains Add(T,tax) until a later concrete instantiation. This is necessary for composition of generic helpers.

## 8.4 Fixed contracts versus generic contracts

```python
def total(r: Relation[Contains[AmountOnly]]) -> Relation[AmountOnly]:
    return r.select('amount').as_type(AmountOnly)
```

This is a valid non-generic function. It deliberately forgets extra fields. It cannot return the original unknown exact schema through a name such as `S` because there is no binder to capture it. A filter on an open view can keep that same open view. Adding fields to it is possible if absence is established, but the result can promise only the resulting facts to callers unless a generic signature preserves identity.

Treat open views as controlled existential forgetting. Do not attempt to recover exact schema information from runtime inspection in the static checker, nor from the fact that some call site happens to pass a specific record type. A runtime value can have more fields than its static view exposes.

## 8.5 Annotation compatibility and variance

Conceptual assignability for immutable relations:

- Concrete schema to same concrete schema: allowed, subject to association requirement.
- Concrete schema to predicate view: allowed iff the predicate is Proven.
- Predicate view to weaker predicate view: allowed iff entailment is Proven.
- Predicate view to concrete schema: allowed only if the facts establish the complete ordered shape, plus any required association.
- Symbolic schema to concrete or predicate target: prove using environment; do not use `Any`.
- Concrete to a rigid variable while checking a generic function: forbidden unless equality is established.
- Unknown schema to nontrivial predicate: forbidden in strict mode.

These rules must be enforced by host subtyping or an explicit DSL-checking pass. Merely writing `Relation` covariantly does not encode them. Covariance is safe for a schema *view* because no API mutates fields in place. New relation-producing methods have receiver-specific results. If mutating operations are later exposed, they must be modeled as commands or new values rather than invalidating aliases of a typed relation.

# 9. Record extraction and materialization inference

## 9.1 Static record extraction port

The static adapter operates on the host's already-analyzed types. Never import a user's module, evaluate default factories, call `get_type_hints` on runtime user objects, or query a database during static checking. Python annotation evaluation is a runtime concern. Mypy already has semantic information for dataclasses, NamedTuples and TypedDicts; use it rather than reparsing class bodies with an independent type resolver.

```python
@dataclass(frozen=True)
class RecordDescription:
    ref: RecordRef
    family: RecordFamily
    fields: tuple[RecordField, ...]
    construction: ConstructorDescription | None

class RecordExtractor(Protocol):
    def describe(self, resolved_type: HostTypeRef) -> RecordDescription: ...
```

`HostTypeRef` is adapter-local or an opaque boundary identifier. The domain receives normalized fields and construction evidence, not actual mypy `Instance` or `TypeInfo` objects. Do not rely on an unstable internal metadata dictionary without pinning and testing the relevant mypy version.

### Dataclasses

Read the host's resolved dataclass field list in effective dataclass declaration order, including inherited fields. Exclude `ClassVar` and `InitVar` from data schema. `InitVar` can still make materialization impossible if the constructor requires it. Handle overridden fields using the host's effective field list. Resolve type arguments in specialized generic records before mapping scalars. An unspecialized `Box[T]` with T unbound is unsupported initially. Keyword-only fields remain schema fields; keyword-only changes construction, not schema order. `init=False` fields may be valid input attributes but cannot simply be passed to a constructor; initially require a codec or reject association for materialization. Defaults do not make columns optional. A custom constructor must be verified or require an explicit codec. Do not assume every dataclass is a valid round-trippable record.

### NamedTuple

Use the ordered named-tuple member list and resolved types. Do not use alphabetical symbol-table order or the order of all attributes. Defaulted tuple elements remain required relation columns. Materialization should use the verified constructor mapping.

### TypedDict

Use required keys and resolved item types. Reject optional keys (`NotRequired`) as concrete relation columns unless a separate, explicitly nullable/missing-field normalization policy is introduced. A missing key and a nullable value are distinct. A read-only key is still a column. An *open* TypedDict describes guaranteed keys, not an exhaustive list of actual keys. When extracting a concrete schema from an ordinary open TypedDict declaration, choose explicitly between (a) projecting exactly the declared keys at source ingestion and defining that projection as part of the contract, or (b) interpreting it as an open view. **Proposed:** (a) for `from_objects` with a known declared record schema, with explicit runtime reification; (b) when using it only as a structural constraint. For a statically closed TypedDict, validate extra keys at the runtime boundary. Inherited key order for TypedDicts must be defined by a documented canonical rule and verified against runtime extraction; if host order is unstable, require explicit `Schema[...]` for exact-ordered use of such declarations. A TypedDict instance is a plain dict and does not retain its declared TypedDict type at runtime.

### Plain classes and duck typing

Statically typed ordinary classes are a useful extension, but determining which attributes are stored fields, properties, constructor arguments or framework-managed descriptors is not a universal operation. Support explicit codecs or record declarations first. Untyped objects enter through the dynamic path; inspect their data at runtime without granting static field guarantees. Empty untyped collections cannot infer a concrete schema.

## 9.2 Source inference and erased types

For a call `from_objects(items)` with host type `Iterable[Purchase]`, a function hook can infer the element type and call the record extractor. Use the host's iterable specialization machinery rather than assuming that the first generic argument is the element type for every custom iterable. Heterogeneous union element types are deferred unless all members normalize to the same schema and the runtime projection policy is explicit. `Any` or an unresolved element type yields UnknownSchema or a strict error.

There is a critical mismatch between static inference and runtime construction:

```python
items: list[Purchase] = []
r = from_objects(items)  # static checker knows Purchase; runtime list does not
```

The implementation cannot recover the type argument of `list[Purchase]` from an empty list. Even a nonempty list of TypedDict values contains only dictionaries. Mypy hooks cannot inject the missing type into runtime execution. No annotation rewriting or automatic source transformation is proposed.

Supported alternatives:

```python
r = from_objects(items, schema=Purchase)
r = from_objects(typed_records(Purchase, items))  # optional explicit witness wrapper
```

For nonempty homogeneous dataclass/NamedTuple instances, runtime class inference can work if the observed class and schema match the static contract. Subclasses introduce a mismatch: a variable annotated `list[Purchase]` might contain instances of a subclass with extra fields. **Proposed strict baseline:** require explicit schema for empty, mapping-based, generic or otherwise ambiguous collections; permit omitted schema for nonempty ordinary records with a documented observed-class policy and validation. Recommend explicit schema in reusable library code. An inferred static type is conditional on satisfying the runtime source contract, not a guarantee the source call will succeed. The more conservative alternative is to require the schema argument for every checked ingestion and infer only its redundant typing; choose after API ergonomics testing.

## 9.3 Materialization contract

```python
class MaterializationPolicy:
    def check(self, source: SchemaTerm, target: RecordDescription,
              env: TypeEnvironment) -> MappingPlan | Diagnostic: ...
```

`MappingPlan` is a constructor/field mapping, not a query plan. It establishes an exact named field set and exact scalar compatibility, ensures the constructor can be called, and specifies declaration order. `.as_type(T)` may reorder the relation via Ibis when the field set matches but order differs. It must not silently discard extra fields, synthesize missing fields from defaults, narrow nullable to nonnullable or perform lossy numeric casts. Use explicit projection/cast/null handling first.

```python
@dataclass(frozen=True)
class AmountOnly:
    amount: float

r.select('amount').as_type(AmountOnly).to_objects()
# list[AmountOnly]

r.as_type(AmountOnly)
# ERROR if r has extra fields, unknown fields, or incompatible type
```

If a constructor has business invariants, its execution can still fail. Static schema compatibility proves that the record mapping is well-typed, not that every possible value passes domain validation. Propagate or wrap codec errors with record/field context at runtime.

# 10. Scalar expressions, row proxies and scope

## 10.1 Do not type symbolic fields as ordinary Python values

A field `amount` is not a float at query-construction time. It is an expression producing a float per logical row. Giving a callback parameter the nominal type `Purchase` would make `lambda r: math.sqrt(r.amount)` appear valid even though the runtime receives Ibis expressions. It would also allow operations like Python truth testing and potentially produce incorrect comparison result types.

```python
class Expr[T]: ...
class Row[S]: ...

# Conceptual inferred types, not Python record values:
row.amount   # Expr[float]
row.amount > 0.0  # Expr[bool]
```

Use a symbolic proxy that wraps Ibis column expressions. Ordinary Python types remain for materialized values and captured scalar literals. A callback's context type is a row proxy parameterized by the receiver's schema; it is never the actual POPO class.

## 10.2 Scalar rules

Use a registry keyed by operator and operand kinds. The core registry is a small specification of supported DSL operations, not an evaluator of values. Every supported runtime operation must match its typing rule. Representative arithmetic table (non-null base types):

| Left | Operator | Right | Result |
|---|---|---|---|
| Int64 | +, -, * | Int64 | Int64 |
| Int64 | +, -, * | Float64 | Float64 |
| Float64 | +, -, * | Int64 / Float64 | Float64 |
| Int64 / Float64 | true division | Int64 / Float64 | Float64, if certified |
| Bool | arithmetic | Any | Unsupported |
| String | numeric arithmetic | Any | Unsupported |
| Equal compatible scalars | ==, != | Compatible | Bool |
| Numeric comparable scalars | <, <=, >, >= | Compatible | Bool |

Comparability is a specific operation rule, not schema matching. Implement mixed numeric comparisons only if their precision semantics are documented. Null propagation lifts the result for supported strict operators if any operand is nullable. `is_null` produces nonnullable Bool; `coalesce` chooses a certified common type and is nonnullable if at least one alternative is guaranteed nonnull. For logical AND/OR, conservative nullable propagation is sufficient initially even though some truth-table combinations can prove nonnull. A filter accepts nullable Boolean and retains rows whose predicate is true. Filtering does not narrow a nullable field in the MVP.

### Python operators and host checker behavior

Python special methods can impose host-specific constraints. For example, some checkers expect comparison methods such as `__eq__` to be compatible with `object.__eq__` returning bool. A symbolic result type may trigger override diagnostics. Test operator syntax rather than assuming overloads can express it. Provide named methods as a reliable fallback:

```python
r.filter(lambda row: row.amount.gt(0.0))
r.filter(lambda row: row.amount.eq(12.0))
```

Do not expose a bool return merely to satisfy the host. That would misrepresent the runtime and defeat the purpose. For the first plugin spike, support `.eq()`, `.gt()`, `.add()` and `.mul()` with explicit symbolic result types, then add natural operators after validation. Runtime `Expr.__bool__` should raise an explanatory error. Static detection of `if expr`, `expr and other`, `not expr` and chained comparisons is a distinct checker concern: `__bool__ -> Never` is not a reliable universal static ban. A restricted DSL AST check or focused host truth-test hook may be required. This is an explicit additional P0 gate.

## 10.3 Expression binding and aliasing

Scalar type is insufficient for sound column scope. `Expr[float]` could originate from an unrelated relation. The conceptual expression type is:

```text
ExpressionType(scalar, binding_dependencies, phase)
```

Bindings are lexical identities introduced by a callback invocation context; phase distinguishes row and aggregate expressions. In `orders.join(orders, on=lambda a,b: a.id.eq(b.id))`, a and b are different bindings despite having identical schema. At a single-relation filter, every dependency must refer to its permitted binding. Literal expressions have no row dependency.

An ordinary Python generic type parameter cannot easily generate a fresh binding identity on each callback. Therefore distinguish two implementation levels:

- **MVP restricted callbacks:** inline callbacks, references through declared proxy parameters, scalar captures, known DSL helpers only. Do not accept an arbitrary prebuilt expression of unknown provenance. A local DSL visitor may enforce the restricted expression shape; Ibis's own relation-binding checks provide a runtime backstop. Named function reuse is possible only after explicit scope contracts are designed.
- **Later expression reuse:** represent expression requirements and dependencies as first-class type terms, or use a checker extension that tracks lexical binding tokens. Scope-safe reusable expressions and correlated subqueries require a richer model.

Do not use a global counter stored on the runtime schema to fake lexical scope identity. Schema equality and binding identity are different domains. If the plugin cannot prove all scope constraints, document the restricted subset and reject unsupported captures rather than advertise complete static scope safety.

# 11. Operation inference and dataflow

## 11.1 Central inference dispatcher

```python
@dataclass(frozen=True)
class OperationCall:
    op: OperationId
    receiver: RelationType
    arguments: CheckedArguments
    # Source locations/provenance live in the adapter or diagnostics envelope.

class InferOperation:
    def infer(self, call: OperationCall, env: TypeEnvironment) -> InferenceResult: ...
```

`CheckedArguments` is a normalized packet of literal names, scalar expression result types, predicate types, other relation types and record descriptions. It does not contain a runnable lambda or Ibis operation tree. The host adapter is responsible for resolving names, contextually checking callbacks and collecting expression metadata. The runtime adapter constructs Ibis expressions directly. There is no reason to preserve a parallel executable query representation.

The typical algorithm for `select` is:

1. Gather positional field names in source order, then named expressions in argument order. Reject duplicate output names and unsupported dynamic `*args` / `**kwargs` unless their exact contents and order can be proven.
2. For each positional name, prove presence and resolve exact scalar type in the input schema. For each expression, verify the scope and infer result scalar type.
3. Construct a new closed ordered schema from the output fields. Reject unsupported zero-column output.
4. Clear record association. Encode the result using the host type carrier.

`add_columns` and `replace_columns` use the same expression typing but impose opposite membership obligations. Every expression in a multi-column operation sees the original input scope. A user cannot refer to a sibling column added in the same call; use a second chained call. This restriction mirrors a clean parallel projection interpretation and avoids order-dependent type inference.

`filter` returns the same schema term and association after checking the predicate. `drop` preserves remaining field order. `rename` preserves positions. All operations return a new typed relation, so a variable holding an earlier relation does not acquire new fields merely because another variable was assigned the result of a transformation.

## 11.2 Worked trace

```python
@dataclass(frozen=True)
class Purchase:
    id: int
    amount: float
    currency: str

q = from_objects(purchases, schema=Purchase)
a = q.select('id', 'amount')
b = a.add_columns(tax=lambda r: r.amount * 0.15)
c = b.drop('amount')
d = c.rename(tax='total')  # proposed public direction: old -> new
```

| Step | Schema term after normalization | Association |
|---|---|---|
| q | `[id:Int64, amount:Float64, currency:String]` | Purchase |
| a | `[id:Int64, amount:Float64]` | None |
| b | `[id:Int64, amount:Float64, tax:Float64]` | None |
| c | `[id:Int64, tax:Float64]` | None |
| d | `[id:Int64, total:Float64]` | None |

The public rename mapping direction must be explicit because Ibis's keyword conventions need not match ours. The adapter translates direction; the core uses simultaneous old-to-new mapping. In an anonymous relation, `reveal_type(d)` should report the ordered schema or an intelligible equivalent, and `.as_type(Total)` should verify materialization independently.

## 11.3 Control-flow joins

Ordinary Python code can assign different relation shapes on branches. A sound initial policy is to reject ambiguous shape at strict use or conservatively forget to a common fact view. Do not silently union field sets. Example:

```python
if flag:
    q = base.add_columns(x=lambda r: 1)
else:
    q = base.add_columns(y=lambda r: 2)
q.select('x')  # not guaranteed
```

A future `Union[Relation[A], Relation[B]]` design can type an operation branchwise and join its result. For now, the common field facts are the intersection of identical positive type facts, plus absence facts proven in both branches. Exact closure is retained only when both branches have the same complete name set; exact order only if equal; association only if equal and verified. Use the host's normal control-flow analysis where possible. If its computed supertype loses the relational carrier, report Unknown rather than trying to recover exact information from arbitrary AST history. Schema refinement based on runtime validation or `if 'x' in q.columns` is deferred, except explicit `validate_as` returning a checked new relation.

## 11.4 Planned operations beyond the initial spike

Join typing uses two distinct callback bindings and explicit collision handling. A left join lifts right fields to nullable; the result order is the documented concatenation or explicit projection. Outer join and group semantics should be added after the concrete and generic schema model is verified. Group scope must reject an ungrouped nonaggregated field. Union-all requires compatible ordered schemas in the initial strict model. Each new DSL operation adds a small rule and tests, not a new query engine.

# 12. Proposal A: a mypy plugin with structural witnesses

## 12.1 The problem with the obvious encoding

An ordered generic marker is simple to create:

```python
Relation[Schema[Field[Literal['id'], int], Field[Literal['amount'], float]]]
```

A method hook can synthesize that type after projection. But if `Contains[...]` is another nominal marker class, mypy's standard subtyping has no reason to consider the resulting relation compatible with `Relation[Contains[AmountOnly]]`. Marking Relation covariant does not help when its type arguments are nominally unrelated. A plugin that adjusts only DSL method return types does not automatically acquire the ability to define custom subtyping for arbitrary Python assignments and callable arguments.

Mypy documents annotation analysis, method/function signature and result hooks, attribute hooks and a range of class hooks. Its plugin interface does not provide arbitrary new type kinds [T1]. Therefore the first experiment should make as much of our assignability relation as possible ordinary host assignability, rather than intercept every caller in a package.

## 12.2 Proposed dual witness carrier

Encode a relational view as three host type arguments:

```text
_Relation[ShapeWitness, OrderWitness, AssociationWitness]
```

Each type parameter is covariant in the host. Internally, field dtype witnesses and association witnesses are invariant. ShapeWitness is a synthetic TypedDict representing named field capabilities. OrderWitness is a fixed-length tuple of literal names when exact order is known, otherwise the host top type `object`. AssociationWitness is an invariant nominal marker for a specific record type, otherwise `object` (absence of an association guarantee).

This is an encoding of the original domain model. Concrete schema equality remains defined by the domain, and redundant witnesses must agree. The encoding should not leak into the runtime API. One possible implementation is a public `Relation[S]` annotation marker translated by `get_type_analyze_hook` to an internal generic class. A public runtime Relation wrapper has the same supported methods; the internal carrier is a checker-facing stub representation, not a second runtime table implementation. An alternative is a private three-argument form of the same generic class accepted by the analyzer. The spike must check both direct annotations and inferred constructor expressions, including aliases and `isinstance` use; do not assume that runtime and stub class identities can diverge without affecting the host.

```python
# Host-level sketch; not the intended user-facing declarations.
from typing import Generic, TypeVar
from typing_extensions import TypedDict, ReadOnly, NotRequired, Never

T = TypeVar('T')                   # invariant
F = TypeVar('F', covariant=True)
O = TypeVar('O', covariant=True)
A = TypeVar('A', covariant=True)

class _DType(Generic[T]): ...       # opaque, invariant witness
class _Associated(Generic[T]): ...  # opaque, invariant witness

class _Relation(Generic[F, O, A]):
    # Actual operation signatures are supplied by stubs/hooks.
    ...
```

Prefer private nominal scalar-kind witnesses (`_Int64`, `_Float64`, `_Bool`, `_String`, optionally `_Nullable[T]`) rather than using raw Python types inside `_DType` if the host's numeric promotions or equality algorithm make exactness unreliable. An invariant witness is necessary to avoid equating `int` and `float` merely because a value of one type can be passed where the other is expected. Test nullability too. The field witness is phantom: no `_DType` value is actually returned by the runtime row proxy.

## 12.3 Shape encoding using TypedDict capabilities

The example below shows the host types that the plugin would synthesize. In an actual implementation, generate ordinary `TypedDictType` objects with the appropriate fallback, required-key set, readonly-key set and extra-item metadata for the pinned mypy version. Start with hand-written equivalent types to test assignability before using internal constructors.

```python
class _PurchaseFields(TypedDict, closed=True):
    id: ReadOnly[_DType[int]]
    amount: ReadOnly[_DType[float]]
    currency: ReadOnly[_DType[str]]

class _RequiresAmount(TypedDict):
    amount: ReadOnly[_DType[float]]

class _RequiresAmountNoTax(TypedDict):
    amount: ReadOnly[_DType[float]]
    tax: NotRequired[ReadOnly[Never]]

class _RequiresExactAmount(TypedDict, closed=True):
    amount: ReadOnly[_DType[float]]
```

The typing specification supports structural TypedDict relationships, read-only fields, and closed mappings [T2–T4]. A nonrequired bottom-typed item expresses that no well-typed value can inhabit that item. For the open negative constraint, a closed source without `tax` should be compatible, while a closed source with `tax` and an open source that does not establish `tax` absence must not be. This is a precise testable hypothesis about the pinned host implementation. Do not rely on a source's omission of a key in its declared open mapping to prove actual absence.

For a concrete schema, generate a closed TypedDict with all fields required. For Contains and Has, generate an open TypedDict with required read-only witnesses. For Lacks, add an optional read-only Never item. For Exact and ExactOrdered, generate a closed TypedDict with the exact field mapping. Conjunctions normalize to one combined witness, rather than requiring Python intersection types. Reject contradictory predicates before encoding.

Presence-only `Present[k]` can use a read-only object-valued required item in the witness, if needed. This deliberately exposes no usable scalar type. For the initial public fragment, `Has` provides more useful information and is the common case.

## 12.4 Order and record association

```python
# Equivalent schematic aliases; actual generated witness names can be anonymous.
type PurchaseCarrier = _Relation[
    _PurchaseFields,
    tuple[Literal['id'], Literal['amount'], Literal['currency']],
    _Associated[Purchase],
]

type AmountCarrier = _Relation[_RequiresAmount, object, object]
type NoTaxCarrier = _Relation[_RequiresAmountNoTax, object, object]
```

The order tuple carries *only names*, since the shape witness already has exact scalar types. Under standard tuple covariance, a fixed sequence of literal names is assignable to `object`, while two incompatible fixed sequences are not assignable to each other. The order witness thus makes exact ordering a separate requirement without preventing unordered width-subtyping.

Do not interpret `object` as an actual schema. It means that the corresponding guarantee is unavailable. The decoder for an exact ordered carrier must check that every tuple member is a single string literal, that names are unique, and that the tuple's set matches the closed shape. An open witness paired with a purported exact order is malformed unless it can be normalized to a closed shape. When a host control-flow join produces an invalid combination, degrade to a conservative open view or emit an unsupported-inference diagnostic; never manufacture a complete schema.

A concrete association marker `_Associated[Purchase]` is assignable to `object`, allowing an associated relation to be consumed as a structural view. It must not be assignable to `_Associated[Other]` simply because both records have identical shapes or one subclasses the other. The internal record witness is invariant. Only `.as_type` or a checked source conversion may establish a new association.

## 12.5 Native host conformance fixture

Before writing a plugin, construct static tests with hand-written carrier aliases. Example:

```python
p: PurchaseCarrier
open_amount: AmountCarrier

def consume(x: AmountCarrier) -> None: ...
def unprocessed(x: NoTaxCarrier) -> None: ...

consume(p)           # OK
unprocessed(p)       # expected OK: closed Purchase has no tax
unprocessed(open_amount)  # expected error: cannot establish absence
```

Additional fixture variants must test an actual `tax` field, wrong scalar type, nullability mismatch, reversed order, extra field under exact versus contains, open-to-closed assignment, association mismatch, and assignment through variables and higher-order callbacks. In particular, test that returning an invalid shape from a user-defined function is rejected by the host without a plugin hook on that function.

If the host implementation diverges from the intended domain semantics, try a simpler encoding or the focused extension. Do not patch individual client function calls to compensate for an unsound carrier. The carrier must work consistently for ordinary host operations, not only for hand-selected DSL calls.

## 12.6 Hook responsibilities and data flow

| Hook | Proposed responsibility | Caveat |
|---|---|---|
| `get_type_analyze_hook` | Normalize marker annotations and record references into carrier types | Runs during semantic analysis; record metadata may not be ready |
| `get_function_hook` | Infer source constructor result from typed input or explicit witness | Receives host-checked argument information; cannot assume all AST expressions are literal |
| `get_method_signature_hook` | Derive receiver-dependent contextual callback types | Must happen before lambda parameter inference |
| `get_method_hook` | Infer result schema and association; report operation obligations | Does not replace normal host subtyping |
| `get_attribute_hook` | Resolve `Row` field lookups to symbolic Expr types | Unknown member hook path needs explicit test |
| `get_function_signature_hook` | Contextualize known DSL helper calls when needed | Does not by itself provide general function-body typing |
| `report_config_data` / dependency mechanisms | Cache invalidation for supported plugin configuration and external metadata | Use pinned interfaces; don't store transient AST objects globally |

The documentation describes attribute hooks being used for existing fields and special behavior when a class provides dynamic attribute access [T1]. A row proxy may provide `__getattr__` to trigger the hook for undeclared names. It is essential that the callback issue an error on a missing field rather than inherit a permissive Any result. Explicit `.col('name')` or indexing is a simpler fallback and may be the first implementation.

Example control flow for `.select` (adapter pseudocode):

```python
def select_hook(ctx: MethodContext) -> Type:
    actual = decode_relation(ctx.type)
    args = read_checked_select_arguments(ctx)
    outcome = infer_operation(SELECT, actual, args, environment(ctx))
    if outcome.is_error:
        emit_diagnostic(ctx.api, outcome.diagnostic, ctx.context)
        return recover_error_type(ctx)
    return encode_relation(outcome.relation, ctx.api)
```

An error-recovery type may be necessary to avoid cascades, but only after a real diagnostic has been emitted. An `Any` recovery cannot be accepted as a successful inference result. For a dynamic but valid source, encode explicit unknown witnesses, not `Any`.

Use the host argument-kind and name metadata rather than treating `ctx.arg_types` as a flat source-ordered list. Mypy often groups actual arguments by formal parameter. Positional argument lists, keyword arguments and unpacking need deliberate normalization. A simple policy initially rejects dynamic unpacking; support statically fixed literal tuples later. Distinguish literal value evidence from mere type compatibility with `str`. A `Final` or `Literal` variable can be accepted when the host proves one exact value, but a union of possible names is not a single static projection key.

## 12.7 Contextual callback typing

A proposed row carrier is `_Row[ShapeWitness]`, or a variant carrying the ordered/symbolic schema term if needed. A method signature hook changes a `Callable[..., Expr[...]]` parameter into a callable whose first argument is `_Row[receiver_shape]`. Attribute lookup on that type invokes the field resolver. A method hook then extracts the callback's result scalar type and applies operation typing.

```text
receiver schema -> signature hook -> contextual Row type
    -> host checks lambda body -> method hook obtains Expr[T]
    -> schema evaluator -> precise relation result
```

For mixed positional columns and named computed columns, use a narrow `select(*names, **expressions)` contract in the first prototype. Do not expose every overloaded projection syntax Ibis supports. For a callback returning a Python literal, normalize the literal to a supported scalar expression at runtime and infer the corresponding scalar type statically. For a callback returning a native function result, verify whether the helper belongs to the certified DSL fragment. Static acceptance of a callable typed as returning Expr does not guarantee that its implementation is pure or scope-safe.

The first stub can make `Expr[T]` invariant, with explicit named operators. Numeric promotion belongs to the operation registry and hooks. An unconstrained `Expr[Any]` in a public callback signature is not a proof of result type; its use as an internal expected signature is acceptable only if the inferred actual type is checked and Any results are rejected.

## 12.8 The generic limitation of the dual witness

The dual carrier makes many fixed constraints ordinary assignability. It does not give the host an operation that transforms an arbitrary type variable into a new TypedDict and ordered tuple after substitution.

Consider `_Relation[F, O, A]` with `F` constrained by `_RequiresAmountNoTax`. A generic method can preserve F and O unchanged. A variadic order tuple might express appending a known literal. But it still cannot automatically construct a structural witness consisting of all fields of F plus the new field. Worse, a signature containing `Add[S, Tax]` must be normalized *after* S is substituted at each user call and must be compared symbolically when checking the definition. Annotation hooks run at annotation analysis, not necessarily every later substitution or subtype check.

A possible experiment is a host marker `Add[S, Tax]` retained in a symbolic carrier, with a plugin function hook normalizing the result for selected call sites. Test whether it also handles aliases, higher-order calls, normal return checks and generic composition. A call-only hook that knows all observed user-defined function fullnames is insufficient if indirect calls or assignments bypass it. Do not register project-wide interception as a substitute for demonstrating coverage.

**Gate:** if a public plugin cannot validate generic body returns and instantiate all supported callable signatures, choose Proposal B. A concrete-schema MVP with no generic transforms is a valid smaller release only if explicitly accepted as a scope reduction, not evidence that the original type system is complete.

# 13. Proposal B: a focused checker extension

## 13.1 Preferred fallback: extend an existing checker, not create a new Python checker

The hard requirement is domain-specific subtyping, generic instantiation and type-level reduction. Existing Python checking already handles imports, lexical scope, Python generics, ASTs, overload resolution, flow analysis, incremental caching and diagnostics. Reuse them. If plugin hooks cannot cover the necessary paths, a narrowly maintained mypy fork or upstream extension is a more coherent solution than a large plugin that tries to replace general assignability piecemeal.

There are two concrete fallback designs. B1 is a small host-internal extension that treats schema operators as reducible marker instances and hooks the relevant checking phases. B2 is a separate relational checking pass over a host-resolved program. Choose based on measured patch size and coverage. Neither is an initial dependency.

## 13.2 B1: host-internal reduction and assignability hooks

Keep the canonical representation `Relation[SchemaTerm]` in the domain. In the host, encode `Concrete`, `Var`, `Add`, `Drop` and other supported terms using existing generic marker `Instance` types and host type variables where feasible. If an exact type kind becomes necessary, introduce it only after an explicit cost analysis of serialization, visitors and all subtype operations. Existing markers may be enough if the checker is extended at the right normalization points.

Conceptual host extension points:

| Host phase | Domain behavior |
|---|---|
| Annotation/type analysis | Identify kinded schema parameters and predicate bounds; preserve symbolic terms |
| Constraint inference | Capture schema variables from direct `Relation[S]` occurrences using exact equality |
| Type variable substitution | Substitute schema terms and reduce supported type operators |
| Subtyping / assignability | For relation-to-relation comparisons, invoke domain entailment and association rules |
| Join/meet / narrowing | Conservative common facts; no implicit union of fields |
| Callable body checking | Install declared schema facts and compare symbolic returns |
| Contextual expression typing | Supply row proxies; enforce restricted expression scope and truth tests |
| Cache / serialization / error reporting | Persist terms through native host types and invalidate dependent aliases/signatures |

These are conceptual locations, not claims of stable hook names. Inspect the pinned mypy source, including its plugin, type representation, subtype and substitution machinery [T5–T7], before patching. Both inference and subtyping matter. A custom `is_subtype` branch alone cannot ensure a generic S is inferred as an exact schema or normalized after substitution. Similarly, changing generic substitution without checking definition-site obligations would accept incorrect implementations.

### Minimal patch protocol

The extension should call an adapter with narrow inputs:

```text
try_relation_subtype(actual_host_type, expected_host_type, context)
    -> NotApplicable | Proven | Disproven | Unknown

try_reduce_schema_operator(host_type, context)
    -> NotApplicable | Reduced(host_type) | Symbolic(host_type) | Error

try_collect_schema_binding(formal_host_type, actual_host_type, env)
    -> NotApplicable | Binding | Conflict | Unsupported
```

Recognize our package's resolved fullnames, not textual suffixes that could collide with other libraries. If a type is unrelated to the DSL, return NotApplicable and leave the host unchanged. Unsupported relational obligations must become errors rather than falling through to nominal acceptance. Recursive subtype calls need reentrancy protection; avoid using host assignability as logical scalar equality. Error reasons can be carried in a checker diagnostic context, but type equality itself should remain deterministic and independent of source location.

Avoid embedding all schema rules directly inside `mypy/subtypes.py` or `mypy/checkexpr.py`. The core domain remains importable without the checker. Use the same evaluator and conformance corpus as Proposal A. Store a small patch series, pin a known commit/release, and run upstream mypy tests plus our DSL tests before rebasing. The initial patch should handle only the restricted generic fragment in §8; it need not add general user-defined type-level computation to Python.

### Critical risks

Host assignability is called in many contexts: overload resolution, speculative inference, assignment, unions, structural protocols and error reporting. Proof queries must be pure, cheap, and contextually consistent. Avoid issuing diagnostics inside speculative subtype checks; instead return a structured failure to the point where the host commits to a diagnostic. A type-term reduction must terminate, and its cache key must include the relevant type environment. Unsupported forms may cause false negatives, which are acceptable in the documented strict subset, but must not create false positives.

## 13.3 B2: dedicated DSL checking pass

A separate tool can reuse mypy's analyzed AST and expression-type map, then perform only relational checks. The mypy/mypyc implementation already demonstrates access to host AST/type information [T8]; the stability and availability of the exact APIs and cache options must be verified for the chosen release. Do not treat private build APIs as stable product contracts.

Proposed flow:

1. Run a pinned host type checker with a permissive-but-explicit DSL carrier stub and exported type information. Preserve normal Python diagnostics. Do not weaken all Python checking to `Any`.
2. Obtain resolved symbol identities, callable signatures, expression types, control flow evidence and source locations from the host adapter.
3. Walk only declarations and expressions involving recognized DSL types. Build a local relational type environment, infer operations and verify constraints at assignments, calls, returns and relevant control-flow joins.
4. Export a relational signature summary for checked modules, including generic binders, constraints and return terms. Resolve imports using host symbol identities. Cache by module content and dependency signatures.
5. Merge diagnostics with host diagnostics. CI fails on either. A future language-server adapter can publish relational diagnostics and schema hover information.

The difficulty is integration, not the schema calculus. A post-pass must recover enough contextual lambda typing and generic call semantics without reparsing and reimplementing Python. The host may have widened or erased the relevant type before the pass sees it. If this happens, restrict the supported DSL syntax (e.g. inline callbacks and explicitly typed relation variables) or prefer B1. A separate pass that checks only obvious chained expressions but misses assignments and higher-order usage is an optional linter, not a complete implementation of the specified checker.

Do not support both a fork and a separate checker indefinitely without a demonstrated need. They share the domain rules, but integration maintenance would be doubled. A separate pass can be useful as a proof of concept if direct host modifications are too invasive, yet B1 is preferred when full ordinary Python type interaction is the goal.

# 14. Alternative strategies and selection criteria

| Strategy | Concrete schemas | Fixed open/exact constraints | Generic return transforms | Main cost |
|---|---|---|---|---|
| Standard markers + overloads | Limited | Limited | No general reduction | Finite enumeration, poor ergonomics |
| Variadic ordered fields | Strong for ordered shapes | Weak for arbitrary membership/absence | Append/prefix/suffix only | No arbitrary name lookup or type-level filtering |
| TypedDict only | Strong named membership | Good via closed/readonly items | No general row transformation | No exact order identity |
| Dual witness plugin | Promising | Promising via native assignability | Open; likely insufficient alone | Host-specific synthesis and caching |
| Focused checker extension | Strong in supported subset | Strong | Explicitly implementable | Maintaining checker integration/fork |
| Dedicated pass | Strong within supported syntax | Strong if all checks covered | Explicitly implementable | Reconstructing enough host evidence, IDE gap |
| Generated stubs | Strong for declared schemas | Limited | Not generally inferred | Build generation and stale artifacts |
| PEP 827 prototype | Promising | Requires evaluation | Potentially strong | Draft language, experimental host |

Variadic generics and TypedDict semantics should be used as building blocks where useful, not rejected simply because they are insufficient alone. PEP 827 proposes general type manipulation and has an experimental mypy implementation [T9]. It is a valuable comparative spike, but not the stable foundation of the MVP. In particular, investigate whether it can preserve exact field order, express negative bounds, and validate generic function bodies, rather than assuming type-level comprehensions solve every constraint problem.

Generated stubs are useful as a fallback for database catalog declarations or precomputed schemas. They are not a complete solution to anonymous intermediate schemas in arbitrary Python programs. Do not require code generation every time a user adds a projection.

Decision rule: use the least invasive route that passes P0-A through P0-I and the new gates in §17. If two routes pass, prefer standard host constructs and fewer maintenance obligations. If neither passes, make a documented product-scope decision before building runtime features. The core domain code and tests should survive a checker-adapter replacement.

# 15. Architecture, module boundaries and diagnostics

## 15.1 DDD refinement of the companion specification

The Relational Typing bounded context owns the meaning of schema, field, predicate, constraint environment, type term and inference judgment. The Runtime Relation bounded context owns construction of runtime relations, source contracts, execution and materialization. Both use compatible logical schema vocabulary via a small shared kernel or explicit mapping, as determined by the companion architecture. Mypy and Ibis are upstream external technologies behind anti-corruption adapters. Their terminology and class hierarchies do not become the domain model by default.

The schema calculus is an immutable value domain. `ConcreteSchema`, `ScalarType`, `FieldType`, `Predicate`, `SchemaTerm`, `Facts`, `RelationType` and `ProofResult` are value objects or algebraic data types. `ConstraintSolver`, `SchemaNormalizer`, `OperationTyper` and `MaterializationPolicy` are pure domain services. A generic binder has lexical identity but does not imply a persistence entity or aggregate root. There are no repositories, aggregate transactions or domain events needed to validate a field sequence.

```mermaid
flowchart TD
  A[Host type checker / plugin] --> B[Static inference application]
  B --> C[Relational typing domain]
  B --> D[Record and host type translation ports]
  D --> E[Mypy adapter]
  F[Public Python DSL] --> G[Runtime relation application]
  G --> C
  G --> H[Runtime expression port]
  H --> I[Ibis adapter]
  G --> J[Record codec port]
  J --> K[Python / Arrow codecs]
```

The static inference application orchestrates translation and checking but does not know about Ibis. The runtime application can use domain schema validation rules but should not run a static checker as part of query execution. The runtime port is minimal and shaped by actual use cases, not a duplicate of all Ibis methods.

## 15.2 Proposed file organization

```text
src/relational/
  typing_domain/
    scalar.py             # logical scalar vocabulary
    schema.py             # concrete ordered shape
    terms.py              # symbolic schema operations and binders
    predicates.py         # predicate grammar and normalization
    solver.py             # facts, consistency and entailment
    normalize.py          # term reduction, substitution
    scalar_rules.py       # expression result rules
    operation_rules.py    # relational operation typing
    materialization.py    # record compatibility policy
    diagnostics.py        # structured domain failures
  typing_application/
    infer.py              # inference use cases
    contracts.py          # record descriptions and translation contracts
  adapters/
    mypy/
      plugin.py           # entry point and hook dispatch
      carrier.py          # host type encode/decode
      records.py          # record extraction from host types
      arguments.py        # checked argument normalization
      callbacks.py        # signature/row typing bridge
      reporting.py        # locations and diagnostic codes
    ibis/                 # runtime adapter, later
  api/                    # public annotation markers and runtime wrappers

tests/
  domain/
  host_conformance/
  typing_fixtures/
  runtime_conformance/    # later
```

These names are suggestions, not a requirement for a file per concept. For the first spike combine tightly related modules when that keeps code smaller. Split packages only as complexity demands. Dependency rule: typing_domain imports no mypy, Ibis, database driver or project runtime. The adapter may depend on domain/application; not the reverse.

## 15.3 Diagnostics

Stable diagnostic categories enable negative fixtures and IDE integration. Do not expose raw host `Instance` dumps in normal errors. Print names, logical types, required predicates, missing information and the source expression.

| Code | Meaning | Example |
|---|---|---|
| RSC101 | Ill-formed schema | duplicate field `id` |
| RSC102 | Invalid schema annotation | `Schema[int]` expected a Field |
| RSC103 | Contradictory constraint | `Has[x,int]` and `Lacks[x]` |
| RSC201 | Missing required field | `select('tax')` on a closed schema with no tax |
| RSC202 | Unproven field presence/type | open input does not guarantee currency |
| RSC203 | Forbidden field exists | `add_columns(tax=...)` when tax exists |
| RSC204 | Unproven absence | open input may already contain tax |
| RSC205 | Field type mismatch | expected Float64, found Int64 |
| RSC206 | Exact order mismatch | expected `[id, amount]`, found `[amount, id]` |
| RSC301 | Invalid scalar expression | Bool used as numeric operand |
| RSC302 | Invalid symbolic truth test/scope | capture of unrelated row expression |
| RSC401 | Unproven generic preservation | return projection does not preserve S |
| RSC402 | Unsupported generic inference | S only occurs inside a noninvertible transform |
| RSC501 | POPO mapping mismatch | nullable value mapped to nonnullable record field |
| RSC502 | Missing runtime schema witness | empty collection without schema |
| RSC901 | Lost/unsupported static evidence | dynamic column name, Any, unknown schema |

Mypy may not support arbitrary custom diagnostic codes through the chosen public API; use a stable prefix in messages or a registered host error code where available. Separate internal domain IDs from host reporting details. Avoid duplicate diagnostics when the host has already rejected the same expression. Unknown and Disproven should have distinct explanations and suggestions: adding a missing constraint can solve Unknown, whereas Disproven requires changing the schema or operation.

# 16. Runtime correspondence and trust boundaries

## 16.1 Reuse Ibis metadata; do not infer by running queries

Ibis exposes schemas and nullable datatypes on expressions [T10–T12]. The runtime adapter should map its actual metadata into logical types at validated boundaries. The logical domain rules define the static result; Ibis constructs the real expression. Compare metadata after supported operations during development and, as required by the contract, at runtime. Metadata may establish type information without reading rows, but it cannot prove that values from an untrusted source conform to every declared invariant.

```text
expected logical result = operation rule(input logical schema, arguments)
actual Ibis expression = Ibis operation(input expression, arguments)
observed logical result = map(Ibis expression schema)
assert compatible(expected logical result, observed logical result)
```

For a nonnullable logical output, a backend reporting only nullable metadata may require an explicit proof/validation policy. Do not silently claim nonnullability based on optimistic type inference. A nullable logical output with nonnullable physical metadata may be sound as a conservative upper bound; distinguish conformance (safe refinement) from exact metadata equality. The precise mapping policy is still open. Treat differences in widths, precision and nullable behavior as certification failures or explicitly documented refinements, not reasons to invent an engine.

The static checker should never import Ibis solely to call its runtime type inference on an application expression. That would couple checker behavior to runtime libraries, execute user-dependent logic and complicate reproducibility. The small scalar/shape typing registry is original code because it specifies the static language. Existing runtime metadata serves as an independent conformance oracle where appropriate.

## 16.2 A stricter proposal for ingestion

Static Python annotations are not runtime witnesses. In particular, inference from `list[Base]` with actual subclass instances can produce a different observed runtime schema; an empty list and a TypedDict instance cannot reify their declared types. Comparing runtime metadata against the *inferred static* schema is not possible unless the runtime receives that schema somehow.

For that reason, the safest strict API is `from_objects(items, schema=T)` or `from_objects(typed_records(T, items))`. The checker still infers the record and validates the witness; the witness does not force users to spell the schema field by field. Omitted-schema construction is an ergonomic convenience but must be either (a) limited to statically and operationally proven exact record construction in a certified subset, (b) treated as a conditional runtime contract with explicit possible failure and no false assertion of exact correspondence, or (c) typed as an open/dynamic relation. **Recommendation:** use an explicit witness in the first strict end-to-end release. Retain inference from `list[T]` in the type-only spike to evaluate host capabilities independently of runtime reification. This tightens the earlier illustrative `from_objects(records)` proposal and requires user acceptance as a public API trade-off.

`from_ibis(expr, schema=T)` validates against Ibis metadata. `from_ibis(expr)` without a declared witness yields UnknownSchema statically, even if the runtime expression happens to have a precise schema. `.validate_as(T)` validates and returns a new relation carrying evidence; `.as_type(T)` is an explicit materialization association on an already schema-compatible relation. Do not conflate validation, casting and association.

## 16.3 Trust limitations

Static guarantees are conditional on supported host checking, correct stubs, declared/validated source contracts and certified backend mappings. User `cast`, Any, ignored diagnostics, untyped decorators and monkeypatching may bypass them. Runtime validation may require scanning values and can fail; document the validation level. No assertion is made about database availability, constraints outside the schema language, transaction isolation, arithmetic totality or user callback purity. These are outside the scope of schema inference.

# 17. Test matrix and proof obligations

## 17.1 Domain tests independent of all checkers

The domain test suite is the specification's executable reference for schema inference, not for relational execution. Use pytest and Hypothesis, or equivalent existing test libraries. The first tests should be ordinary examples; property tests are especially useful for symbolic solver soundness.

| Property | Example assertion |
|---|---|
| Construction | Duplicate names rejected; nullable flag canonicalized |
| Order sensitivity | `[a:int,b:str] != [b:str,a:int]` |
| Unordered exactness | Each of those shapes satisfies Exact of the other |
| Projection | Project(S,K) has exactly K in given order |
| Add/drop inverse | Drop(Add(S,F),names(F)) == S if F is disjoint |
| Replace | Replacing x never moves x or changes other fields |
| Rename | Swapping two names preserves scalar positions |
| Nullable | Nullable(Nullable(S)) == Nullable(S) |
| Normalization | normalize(normalize(term)) == normalize(term) |
| Substitution | Evaluation after symbolic substitution agrees with concrete operation |
| Closure | A concrete closed shape proves absence of all other names |
| Open constraints | Missing positive facts do not prove absence |
| Contradiction | Has[x,T] and Lacks[x] rejected before checking a body |
| Preservation | Distinct symbolic schemas with the same facts do not become equal |

A useful finite oracle for the constraint solver is to enumerate schemas over a small name universe, e.g. `{a,b,c,d}` and two scalar kinds including nullable variants, with all permutations of fields. For each generated consistent constraint and operation:

1. Enumerate all concrete schemas satisfying the constraint.
2. If the solver says Proven, every enumerated schema must satisfy the requested predicate.
3. If it says Disproven, none may satisfy it.
4. For a well-formed symbolic transformation, apply it to every enumerated admissible schema and compare resulting facts with the transfer rules.
5. If symbolic normalization equates two terms, verify equal concrete evaluation for every admissible assignment in that universe.

This is bounded differential testing of the type calculus, not a mathematical proof for all possible schemas. Include fresh names outside the constraint's explicitly mentioned set, or the finite universe may accidentally make an open schema look closed. Unknown is permitted even if the bounded oracle finds every case agrees; record potential completeness improvements separately.

## 17.2 Checker fixtures

Maintain fixture files and expected diagnostic codes/locations and inferred types. Prefer the host's structured type representation for machine comparison where accessible; use golden `reveal_type` strings for user-visible formatting. Native host diagnostics for carrier assignability may differ from domain diagnostic IDs, so define expected rejection and a stable category, not brittle full error text.

| ID | Positive fixture | Negative fixture |
|---|---|---|
| H01 | Extract dataclass, NamedTuple, TypedDict declaration | Unsupported or unresolved scalar field |
| H02 | Literal projection reorders fields | Missing or duplicate projection key |
| H03 | Contains accepts extra fields | Required field absent or wrong type |
| H04 | Exact accepts different order | Extra field violates closed shape |
| H05 | ExactOrdered accepts same order | Reversed fields rejected |
| H06 | Lacks accepts closed source without key | Key present or open source with unproven absence |
| H07 | Conjunction accepts all satisfied facts | Contradictory declaration rejected |
| H08 | Callback parameter exposes Expr[float] | Misspelled attribute, unsupported native scalar function |
| H09 | Numeric multiplication result Float64 | String multiplied by Float64 rejected |
| H10 | Add appends new field | Existing or potentially existing field rejected |
| H11 | Drop/replace preserves untouched order | Missing field rejected |
| H12 | Filter preserves exact shape/association | Non-Boolean expression rejected |
| H13 | as_type compatible record yields list[T] | Extra/missing/nullability mismatch rejected |
| H14 | Generic body uses only facts and returns Add(S,F) | Body returns concrete projection, losing S |
| H15 | Two calls instantiate S independently | Caller fails Has or Lacks bound |
| H16 | Generic function composes another generic function | Caller lacks enough evidence for callee bound |
| H17 | Same schema inferred for repeated S | Different orders/shapes do not silently unify |
| H18 | Module imports retain exact and symbolic schema terms | Invalid return/call across module boundary rejected |
| H19 | Assignment and callback contravariance use correct contracts | Invalid higher-order usage rejected |
| H20 | Dynamic source validated before strict use | Unknown/Any or ambiguous names not treated as proof |
| H21 | Correct expression provenance and named helpers | Truth test or unrelated row capture rejected |
| H22 | Cached and cold results agree after record modification | Stale schema never accepted |
| H23 | Empty list with explicit witness type-checks | Runtime no-witness case fails or remains dynamic by selected policy |
| H24 | Generic normalization across alias and substitution | Wrong kind/invalid symbolic term rejected |

H14–H17 and H19 are the crucial generic feasibility gates; H03–H07 must include normal user functions and assignments without any library method at the point of checking. H18 and H22 guard against an attractive prototype that depends on a fragile process-local map.

### Representative minimal fixture corpus

```python
@dataclass(frozen=True)
class A:
    id: int
    amount: float

@dataclass(frozen=True)
class B:
    amount: float
    id: int

@dataclass(frozen=True)
class C:
    amount: float
    currency: str

@dataclass(frozen=True)
class D:
    amount: float
    tax: float

@dataclass(frozen=True)
class E:
    amount: int

# Stubs: no data or runtime backend needed.
a: Relation[A]
b: Relation[B]
c: Relation[C]
d: Relation[D]
e: Relation[E]

Amount = Has[Literal['amount'], float]  # use an explicit type alias in fixture
# In actual Python fixtures prefer PEP 695 `type Amount = ...`.

def f(x: Relation[Contains[Schema[Field[Literal['amount'], float]]]]) -> None: ...
def exact(x: Relation[Exact[A]]) -> None: ...
def ordered(x: Relation[ExactOrdered[A]]) -> None: ...
def absent(x: Relation[And[Has[Literal['amount'], float], Lacks[Literal['tax']]]]) -> None: ...

f(a)       # OK
f(c)       # OK
f(e)       # ERROR: exact logical scalar mismatch
exact(b)   # OK
ordered(b) # ERROR: order differs
absent(a)  # OK
absent(d)  # ERROR: tax exists

open_amount: Relation[Contains[Schema[Field[Literal['amount'], float]]]]
absent(open_amount) # ERROR: insufficient information about tax

reveal_type(add_tax(a))  # [id:int, amount:float, tax:float]
reveal_type(add_tax(c))  # [amount:float, currency:str, tax:float]
add_tax(d)               # ERROR
```

Separate accepted and rejected fixtures to avoid error recovery in one affecting the other. The code above summarizes contracts; it is not yet an executable passing suite. A test that only asserts zero diagnostics is insufficient if the inferred type silently became Any. Check expected exact shape or inspect the normalized carrier. Include deliberate adversarial cases where a type is accidentally widened, literal order is lost, or a function returns a structurally compatible minimum view rather than its promised complete schema.

## 17.3 Integration conformance

After the typing feasibility gate, add minimal Ibis/DuckDB tests for source mapping, select/add/drop/rename/filter, POPO materialization and nullability. Compare the type-only inferred logical schema, expected contract, runtime metadata and actual materialized record. Test empty inputs, subclass inputs, typed dictionaries with extra keys, numeric boundaries and missing/null values. Do not use data values to justify a static inference result. The same test must pass without loading data during static checking.

## 17.4 Incremental and performance testing

Measure cold and warm checker runs on a small synthetic project with repeated projections, multiple modules and generic functions. Test widths of 10, 100 and 1,000 fields, plus transformation chains of increasing depth. Record baseline host checking time, plugin/extension overhead, memory and type-term size. No hard performance threshold should be claimed before measurements. Avoid exponential expansion of symbolic schemas: memoize normalization by canonical term plus relevant immutable environment, use persistent references or structural sharing where useful, and cap unsupported recursion with an explicit diagnostic. Do not depend on caching for semantic correctness.

# 18. Implementation sequence and decision gates

## 18.1 P0.0: native host encoding experiment

**Dependencies:** Python, a pinned mypy release, typing_extensions, test runner. No Ibis, SQLGlot, Arrow or database.

Write the hand-authored carriers in §12.5 and exercise H03–H07 and H19. Determine whether closed TypedDict, read-only invariance, negative Never witnesses, tuple order and record association work through actual assignability paths. If the host's representation cannot encode the domain contract, stop investing in synthetic type construction and evaluate B1 immediately.

Deliverable: a repository fixture and recorded checker version, exact command, diagnostics, pass/fail table and explicit interpretation. Current documentation observed in this design is mypy 2.4.1 stable docs, not evidence that the binary passes these cases. Select the actual version at spike execution and pin it.

## 18.2 P0.1: small domain calculus

Implement ConcreteSchema, ScalarType, predicates, Facts, proof results and concrete Project/Add/Drop. Use pure domain tests. Implement enough symbolic terms and normalization to express Add(S,F) and verify the generic preservation example. Do not implement all possible relational rules before exercising host integration. No general parser or solver dependency. Keep the term grammar closed and allow only static literal field names.

Deliverable: domain tests and an executable finite-model oracle for the supported constraint fragment.

## 18.3 P0.2: plugin concrete inference

Implement annotation normalization, record extraction, carrier encode/decode and source/method hooks for `from_objects`, `select`, `add_columns`, `drop`, `filter` and `as_type`. Start with explicit column lookups and simple named scalar methods; then try contextual lambda attribute syntax and natural operators. Use stubbed functions with no backend runtime. Test aliases and cross-module propagation before expanding the API.

Deliverable: H01–H13, H18, H20, H22–H23 with exact inferred results. Record any unsupported callback or expression syntax. If attribute hook behavior is inadequate, try explicit column lookup instead of silently weakening checks.

## 18.4 P0.3: generic preservation experiment

Implement generic declaration and symbolic-return fixtures before adding more operations. Attempt to represent the schema variable and forward transformation through host inference and substitution. Check the correct and incorrect generic bodies, generic composition, repeated schema binders, indirect callable use, and cross-module aliases. A success at two direct concrete call sites is necessary but insufficient.

Deliverable: H14–H19 and H24 with a written explanation of how each inference and assignability path is covered. If generic support is incomplete, identify exactly which host phase is missing and compare the size of a B1 extension with a B2 analysis pass. Present a scope decision before accepting a concrete-only release.

## 18.5 P0.4: select the checker architecture

| Observed outcome | Decision |
|---|---|
| Native carriers and public hooks pass all mandatory fixtures | Keep plugin; avoid fork |
| Concrete carriers pass, generic substitution/body checking fails | Retain domain model; implement focused extension spike |
| Constraint subtyping cannot be encoded natively | Use domain-controlled assignability through focused extension |
| Contextual lambdas fail, explicit expressions work | Use explicit expressions in initial API; keep ergonomic syntax as follow-up |
| Scope/truth-test enforcement fails | Restrict callback subset or add focused analysis before claiming static safety |
| Host-internal integration proves too invasive | Evaluate dedicated pass or explicit product scope reduction |

Avoid parallel production implementations. One checker path is sufficient for MVP. Keep native Python typing where it actually suffices; use an extension only for operations whose semantics are otherwise missing.

## 18.6 P1/P2: runtime wiring after static feasibility

Add a thin runtime facade over Ibis and the first record codec; use DuckDB to certify supported semantics. Adopt explicit runtime schema witnesses for strict ingestion unless another solution is demonstrated. Add backend support through existing Ibis integrations; avoid new backend interfaces that mirror capabilities already available from Ibis. Additional schema operations, SQL typing, mutation commands, richer scalar kinds and tensor-oriented representations remain separate extensions. This document does not change their stage priorities in the companion specification.

# 19. Sources, risks and remaining decisions

## 19.1 Technical decisions introduced by this document

| Decision | Status | Consequence |
|---|---|---|
| TD-01: canonical ordered schema and separate evidence facts | Proposed | Distinguish schema equality, constraint implication and nominal association |
| TD-02: restricted kinded term language | Proposed | No general type-level programming language or arbitrary inverse inference |
| TD-03: dual shape/order witnesses for plugin spike | Proposed | Ordinary host assignability may implement many fixed constraints |
| TD-04: direct generic schema capture and forward substitution | Proposed | Simpler inference; restrict ambiguous or inverted signatures |
| TD-05: rigid variables and definition-site checking | Required by product ambition | No call-site-only validation of generic functions |
| TD-06: exact logical scalar types | Proposed | Python numeric assignability is not schema equality |
| TD-07: explicit runtime schema witness for strict ingestion | Proposed tightening | Less magical runtime inference, safer static/runtime correspondence |
| TD-08: named scalar methods as fallback | Proposed | Preserve correct symbolic types if Python operator checks interfere |
| TD-09: focused mypy extension before a general checker | Proposed fallback | More control at cost of maintaining a patch or upstream contribution |
| TD-10: finite-model oracle for solver tests | Proposed | Tests soundness of proof rules without introducing a theorem prover |

## 19.2 Major unresolved risks

- **Host representation:** synthetic closed TypedDict construction, readonly bottom-typed optional keys and tuple ordering must be tested in the actual selected version. The published typing rules do not prove mypy implements every edge case correctly.
- **Generic typing:** public plugins do not offer arbitrary subtype/type-kind extension. Definition-site rigid variables, custom bounds and post-substitution reduction are the primary risk. A fork is a cost, not a solved implementation.
- **Runtime reification:** source type inference and runtime schema extraction are separate. A witness-free API can overpromise exactness unless its contract is deliberately restricted.
- **Scope and Python truth tests:** contextual typing alone may fail to enforce symbolic expression provenance and disallow Python truth evaluation. A restricted callback language is the proposed mitigation.
- **Semantic drift:** logical type promotion and nullability must be certified against Ibis and backend metadata. The first scalar set is intentionally small; physical precision and range remain open beyond that subset.
- **User experience:** hidden carriers may produce verbose host diagnostics and limited IDE completion. Custom formatting and an eventual language-server layer are possible but not a reason to build a full checker immediately.
- **Maintenance:** plugin internals, host source APIs and experimental PEPs evolve. Pin versions; ensure the domain calculus and fixtures are independent of the host. No implementation or benchmark has yet been run for this design.

## 19.3 Sources

Checked on 2026-11-30. These references substantiate external typing and runtime capabilities; the algorithms and host encodings in this document are design proposals, not claims that these projects already implement the described library.

- **[T1] Mypy, Extending and integrating mypy.** Plugin lifecycle, signature/return hooks, attribute hooks, cache cautions and limitations. https://mypy.readthedocs.io/en/stable/extending_mypy.html
- **[T2] Python typing specification, Typed dictionaries.** Structural assignability, read-only items, closed schemas, extra items and bottom-typed fields. https://typing.python.org/en/latest/spec/typeddict.html
- **[T3] PEP 728, TypedDict with Typed Extra Items.** Closed mapping and extra-item semantics. https://peps.python.org/pep-0728/
- **[T4] Python typing specification, Generics.** Generic variance and variadic type parameters. https://typing.python.org/en/latest/spec/generics.html
- **[T5] Mypy source, plugin interfaces.** Context classes and integration surfaces; inspect the pinned version rather than depending on master. https://github.com/python/mypy/blob/master/mypy/plugin.py
- **[T6] Mypy source, type representations.** Instance, tuple, TypedDict and serialized types. https://github.com/python/mypy/blob/master/mypy/types.py
- **[T7] Mypy source, subtyping.** Candidate host-internal extension points, not a stable API. https://github.com/python/mypy/blob/master/mypy/subtypes.py
- **[T8] Mypyc developer introduction.** Analyzed AST and expression type map used by an existing consumer of mypy. https://github.com/python/mypy/blob/master/mypyc/doc/dev-intro.md
- **[T9] PEP 827, Type Manipulation.** Draft type-level introspection/construction proposal and experimental implementation. https://peps.python.org/pep-0827/
- **[T10] Ibis schema API.** Runtime named fields and ordered construction forms. https://ibis-project.org/reference/schemas.html
- **[T11] Ibis datatypes and datashapes.** Scalar type, expression shape and nullability. https://ibis-project.org/concepts/datatypes
- **[T12] Ibis table expressions.** Runtime relational operations and expression schema metadata. https://ibis-project.org/reference/expression-tables.html

## 19.4 Definition of success

The first meaningful technical milestone is a checked generic `add_tax` function that works across two different ordered schemas, rejects missing or forbidden columns, rejects a body that discards unrelated columns, and infers the precise new ordered schema at each call. The same checker must enforce non-generic open/exact constraints at ordinary Python function boundaries. POPO extraction and exact record materialization must work without framework inheritance. No runtime computation is necessary to demonstrate those guarantees.

If that milestone succeeds, connecting Ibis is a comparatively ordinary adapter task. If it fails, expanding the DataFrame API or building additional execution backends would not solve the underlying problem. The project should remain concentrated on its differentiating domain: type-safe relational schema programming in Python.
