# M3 type-level annotations

[Issue #7](https://github.com/rcalsaverini/saqala/issues/7) starts from `b799e34c9a169a04a16ef9180425b96484840f97`, the M2 merge. The [technical design](../../typed-relational-schema-inference-design.md#126-hook-responsibilities-and-data-flow) proposes an annotation hook for this part of the language. The [M0 matrix update](type-system-baseline.md#m3-capability-update) records the result by capability.

## Experiment 1: annotation analysis and ordinary subtyping

The independent [stub probe](../../tests/aspirational/m3/lowering.py) uses the public `get_type_analyze_hook` with no Saqala or Ibis imports. The hook sees an `UnboundType` for a marker with its explicit arguments. Analyzing those arguments through `AnalyzeTypeContext.api.analyze_type` yields the literal name and scalar. The hook returns an anonymous `TypedDictType` with the same `typing._TypedDict` fallback as the existing M1 and M2 carriers.

```sh
uv run mypy --config-file tests/aspirational/m3/mypy.ini --no-incremental --show-error-codes tests/aspirational/m3/lowering.py
```

Exit 1 is expected with three diagnostics. The integer SKU fails the generic bound, the open wider row fails to prove tax absence, and a row with tax also fails. Direct annotations, imported and nested PEP 695 aliases, a generic bound, and a closed row proving absence all pass. The helper can preserve the original wider S through native inference.

A first production pass diagnosed a forward conjunction too early. In mypy 2.4.1, `TypeAnalyser.visit_unbound_type_nonoptional` uses `record_incomplete_ref()` and `AnyType(special_form)` for an incomplete name before its placeholder becomes a type info. The next pass sees the fully lowered alias. The hook now propagates an incomplete result until that pass, including a pending item inside a nullable scalar union. It rejects explicit `Any` as scalar evidence. An experimental recursive visitor could not subclass mypyc's compiled `BoolTypeQuery` from the interpreted plugin. Checking the relevant union and sentinel cases directly preserves the compiled checker path. [Forward predicate and scalar fixtures](../../tests/static/annotations)

## Experiments 2–4: production lowering and M2 integration

| Operator | Lowered type and evidence |
|---|---|
| `Has[K, T]` | Open TypedDict with a required writable field. Native invariance checks logical scalar and nullability in supported TypedDict calls, assignments and returns. |
| `Lacks[K]` | Open TypedDict with an optional read-only `Never` entry. A closed row without the field or an explicit absence witness satisfies it. A present field and an open row with unknown presence both fail. |
| `And[P, Q, ...]` | Decodes the operands into domain `Facts` and merges them. Contradictory types, nullability, presence or closure give `RSC103`. Redundant conjuncts normalize to the same facts. |
| `Field[K, T]` | A static-only nominal token holding the literal and analyzed scalar. A tuple with the same contents cannot impersonate a field in `Schema`. |
| `Schema[F1, F2, ...]` | Closed anonymous TypedDict with required writable columns. Domain `Schema` validates duplicate names before encoding. The host carrier keeps insertion order for construction but structural equality ignores it. |
| `Contains[Shape]` | An open view of a closed shape's required fields. Wider rows pass. |
| `Exact[Shape]` | Closed required fields from the shape. A wider or open source fails, and a closed source with identical fields in a different order passes. |

The [projection fixture](../../tests/static/annotations/api_11_projection.py) exercises the original `Has`, `Field`, `Schema` and `Relation[S]` spelling through the production hook. An unannotated local infers the closed SKU relation before it is returned. An uncalled body selecting `valor` emits `RSC202`. The fixture also checks two structural source types, assignment, return checking, callable compatibility, and composition through a filter that preserves S. The [predicate fixture](../../tests/static/annotations/api_12_predicates.py) checks the nested `BrazilianTaxInput` spelling, both accepted absence encodings, incompatible calls, contradictions, and filter/project callbacks. The [shape fixture](../../tests/static/annotations/api_13_shapes.py) checks structural exactness, subset matching, invalid names, arity, scalar types and duplicate fields.

The M1 readable callback view now also covers generic filter and project bodies when the TypedDict bound has optional entries. The method-signature hook removes those entries from the callback argument and leaves the receiver and return S intact. The same rule applies to other existing row-callback signature hooks, while the select signature still applies M2's stricter requirements for inferring exact projection fields. No method infers a symbolic append result.

Cold and warm mypy runs both accepted the imported [cache probe](../../tests/aspirational/m3/cached_consumer.py). Changing the dependency's `HasSku` scalar from `str` to `int` while retaining the cache caused exactly two errors in the consumer. Its generic body projected `sku: int` and could no longer return the declared string schema, and the caller's string SKU failed the revised bound. To reproduce, copy `cached_consumer.py` and [schema_aliases.py](../../tests/static/annotations/schema_aliases.py) into a scratch directory. Run `uv run mypy --config-file tests/static/annotations/mypy.ini /path/to/scratch/cached_consumer.py` twice using the same cache. Edit only the scratch alias and run again.

## Experiment 5: runtime coexistence and remaining boundaries

Existing names still construct the runtime predicate and schema values. Annotation hooks handle subscriptions during static analysis and leave bare annotations nominal. The [runtime probe](../../tests/aspirational/m3/runtime_coexistence.py) verifies `Schema.of`, `Has(...).check` and `Contains(...).check`. A PEP 695 alias and postponed function annotations can be created normally. Forcing a subscribed marker at runtime, either via the alias's `__value__` or `get_type_hints` on the direct spelling, raises `TypeError`. M3 leaves the runtime classes' subscription behavior intact.

```sh
uv run python tests/aspirational/m3/runtime_coexistence.py
uv run mypy --config-file tests/static/plugin/mypy.ini --no-incremental --show-error-codes tests/aspirational/m3/production_boundaries.py
```

The [boundary probe](../../tests/aspirational/m3/production_boundaries.py) has one expected attribute error. It also confirms that reversing the declaration order still gives equal host types and reveals `Never` for raw indexing of an absence witness. In mypy 2.4.1, `checkmember._analyze_member_access` follows a type variable's upper bound and `analyze_typeddict_access` routes ordinary attributes to the TypedDict fallback. Keys are not member symbols on that fallback. Bracket access works in relation callbacks with the readable view. The [M1 report](type-system-m1.md#m4-decision-for-direct-indexing) covers the distinct `checkexpr.visit_typeddict_index_expr` path for separately typed and materialized values, where a relation signature hook cannot hide the witness.

A lowered shape or predicate participates in ordinary host subtyping. Dataclass and NamedTuple instances are not TypedDicts, and the method/type-analysis hooks do not replace mypy's assignment and generic-bound subtype checks. The carrier also erases the distinction between a concrete shape, its equivalent closed predicate, and a native closed TypedDict shape. `Contains` and `Exact` use their shared closed structural evidence. No order guarantee is derived from dictionary iteration order. M4 should test a distinct schema and order witness, callback member access on a separate readable representation, and conversion at POPO boundaries before changing assignability or the runtime API.

## Unchanged aspirational fixture vs. M0

The explicit command exits 1. The [M3 transcript](type-system-m3.mypy.txt) contains **19** diagnostics, down from [39 at M0](type-system-baseline.mypy.txt). The authoritative fixture is unchanged.

```sh
uv run mypy --config-file tests/static/plugin/mypy.ini --no-incremental --show-error-codes tests/aspirational/target_type_system.py
```

| Target lines | Result |
|---|---|
| 73–90, 116, 161 | All 18 declaration-level `type-arg` diagnostics disappear. The native fixtures independently verify the lowered aliases' positive and negative behavior. |
| 107–114 | The original bounded `project_skus` and predicate-only projection followed by `as_type(Sku)` now type-check. The regression asserts a context-free closed result and an independent uncalled-body rejection. |
| 138 | The incompatible nominal bounds diagnostic is gone. A separate structural fixture proves the stronger bound can call the weaker generic filter while retaining S. The aspirational composition still depends on `Add` and the failing attribute callback bodies. |
| 123–124, 174–177 and 152–155 | Concrete POPO rows still fail TypedDict-backed contracts or bounds. `ExactOrdered` also still rejects its type arguments at 166. The order negative at 177 is inconclusive because the valid ordered call also fails. |
| 128, 132, 195–197 | Attribute callback syntax is still unavailable on these carriers. At 195 the computed scalar check also reports the unusable result of the failing lambda. That extra diagnostic does not prove rejection of a projection that discards S. |
| 186–189 | Calls at 186 and 189 are now compared against the lowered structural contract. The isolated tests independently verify missing required fields and unknown absence. The dataclass cases at 187 and 188 still fail on representation compatibility, so the isolated TypedDict tests establish the intended wrong-scalar and present-field rejections. |
| 9, 152–157, 192–197 | No `Add` constructor or symbolic reduction was introduced. The result assertions and lossy return body remain M5 work. |

## Proposed ADR changes and validation

- **ADR-027.** Document the public annotation hook and the exact writable TypedDict carrier for the M3 subset. Keep marker interpretation separate from existing predicate values and runtime introspection.
- **ADR-029.** Document how the lowered bounds feed M2 projection and how generic callbacks omit optional evidence. Keep attribute typing and the raw indexing follow-up as separate M4 work.
- **ADR-034.** Record that the tested annotation operators work for TypedDicts. Exact order, cross-family shape identity and POPO association remain M4. Symbolic `Add` remains M5.

Verified with Python 3.14.10, uv 0.13.9, mypy 2.4.1 (compiled), Pyright 1.1.414, ty 0.0.115 and pytest 9.2.0. The default mypy, Pyright and ty checks passed. All 490 pytest tests passed. The native checker fixtures still run on all three checkers, with a mypy-only suite for the annotation language.
