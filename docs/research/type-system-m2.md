# M2 bounded generic projection

[Issue #6](https://github.com/rcalsaverini/saqala/issues/6) implements the native TypedDict-bound projection gate in the [capability matrix](type-system-baseline.md#m2-capability-update). The starting revision was `11bfd031080181d179e7ac94f7f9d17a1d5dd989`, the merge of M1.

## Hook experiment

The [tracing plugin](../../tests/aspirational/m2/hooks.py) wraps the production `select` hook and logs the receiver, its row argument, and the upper bound before delegating. The [static-only probe](../../tests/aspirational/m2/receiver_types.py) uses the real covariant `Relation` with no data or Ibis execution. Run it from the checkout root:

```sh
uv sync --locked
uv run mypy --config-file tests/aspirational/m2/mypy.ini --no-incremental --show-error-codes tests/aspirational/m2/receiver_types.py
```

To repeat the baseline on `11bfd03`, copy the three files in `tests/aspirational/m2` to that revision and run the same command. The tracer makes no changes to types. Results were obtained with CPython 3.14.10 and locked mypy 2.4.1.

| Receiver | Hook-time row argument | Before M2 | After M2 |
|---|---|---|---|
| Concrete `Relation[HasSku]` | `TypeAliasType` resolving to `TypedDictType` | Closed `{sku: str}` | Closed `{sku: str}` |
| PEP 695 `Relation[T]` | `TypeVarType`, upper bound `TypeAliasType` resolving to `TypedDictType` | `Relation[DynamicRow]` | Closed `{sku: str}` |
| Aliased bound and receiver, legacy `TypeVar`, nested generic | Same type-variable and upper-bound representation | `Relation[DynamicRow]` | Closed `{sku: str}` |
| Uncalled body selecting `valor` from `T: HasSku` | Same type-variable and upper-bound representation | Accepted via the default dynamic result | `RSC202: schema bound does not establish field 'valor'` |

In each case the outer receiver is an `Instance`. The probe exits 0 on M1 and 1 after M2, with exactly one error for the deliberately invalid select. The five positive reveals after M2 all show `Relation[TypedDict({'sku': str}, closed=True)]`. The concrete TypedDict control distinguishes the failure to extract the bound from the existing concrete row decoder. No alternate checker representation or fork was needed for this result.

## Production behavior

The select method hook reads `TypeVarType.upper_bound` as definition-site field evidence. The existing projection algebra builds a closed output from the selected columns, in argument order, plus any checked computed columns. The output does not depend on a return annotation or a concrete caller. The receiver type argument remains S. A filter retains that argument, and a projection cannot satisfy a function that promises to return the same S.

- A required writable field with a supported logical scalar annotation supplies its type, including nullability. Direct selection rejects a required read-only field as insufficient evidence of an exact type. The regression fixture shows why this matters: native assignability admits an `int` field under `ReadOnly[float]`. Read-only type widening is separate from the presence of a field.
- Selecting a field proven absent by a negative witness or a closed bound reports `RSC201`. Selecting an undeclared field on an open bound or an ordinary optional field reports `RSC202`.
- The select signature hook hides fields the bound cannot expose as exact readable columns. In particular, neither optional read-only `Never` witnesses nor ordinary optional items become callback index targets. When the readable view omits a potentially present field it remains open. M1's concrete callback and method rules still apply, including after a bounded projection closes its result.
- Computed projections over the supported bounds require a scalar result from the checker. The hook rejects unsupported types instead of using them as an exact output. This does not extend the v0 callback semantics or certify all Python expressions as translatable.

## Regression coverage and checks

The [production regression fixture](../../tests/static/plugin/api_10_bounded_projection.py) asserts inferred locals without contextual return types, compares two wider schemas, checks nullable projection, and rejects missing, integer, and nullable SKU at calls requiring a writable string SKU. The fixture includes generic composition through filter, a stronger bound, aliased bounds and receivers, a nested generic, an incompatible generic wrapper, post-projection access, and uncalled invalid bodies. The mandatory invalid select is checked both with a return annotation and as a standalone expression.

```sh
uv run pytest -ra
uv run mypy
uv run pyright
uv run ty check
```

All 487 pytest tests passed, including 78 static fixture cases. Default mypy, Pyright and ty passed. The versions were uv 0.13.9, Pyright 1.1.414, ty 0.0.115 and pytest 9.2.0. The unchanged aspirational target still yields the same 39 diagnostics as the M0 transcript under the explicit production-plugin command.

## Scope and ADR follow-ups

- **ADR-029.** Record that a native writable TypedDict bound supplies positive and negative facts to literal `select` inside a generic body. The signature hook supplies a readable projection callback view. Nonliteral names and bounds outside the supported TypedDict fragment continue on the existing dynamic path. A nominal or Protocol bound is outside this proof path.
- **ADR-027 and ADR-034.** The native result demonstrates the projection mechanism for M3 to reuse once it can lower the original `Has` and `Schema` syntax. Canonical cross-family schema identity and order witnesses remain M4 work. This change does not affect the direct-indexing limitation documented during M1.
- **ADR-034.** Other string-keyed operations do not use this extraction to transform an unknown S. Schema-preserving filter stays generic. Appending while retaining the unknown remainder still requires symbolic identity and proof at the M5 definition and call boundaries.
