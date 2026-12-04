# M1 field evidence in the mypy plugin

[Issue #5](https://github.com/rcalsaverini/saqala/issues/5) builds on the [M0 baseline and capability matrix](type-system-baseline.md#m1-capability-update). The implementation starts from main at `5ce6d8b`, the merge of PR #10.

## Implementation

The method hooks keep three kinds of evidence for supported row types. Required fields retain their mypy types. An optional read-only `Never` entry proves absence. An unmentioned name in an open row remains unknown. A closed shape proves absence of all names outside its required fields.

For `add_columns` and `rename`, the concrete schema operations still validate known sources, duplicate destinations and collisions with known fields. After those checks, the adapter uses the domain's `Facts.prove` for destinations outside the known fields. This proof is restricted to the destinations in question and carries only closure and explicit absence. The placeholder scalar used by the existing name algebra never enters predicate evidence.

| Situation | Result |
|---|---|
| Add a known name | Existing `RSC203` collision |
| Rename onto a known field that stays in place | Existing `RSC101` duplicate |
| Add or rename to a destination whose absence is unknown | `RSC204` with the unproven names |
| Add or rename to a proven absent destination | Typed result, with that destination now present |
| Rename using the same name, an empty mapping or a swap | Accepted using simultaneous rename semantics |
| Drop a known field or rename a field away | The old name is proven absent unless that name is also a rename destination |
| Drop every known field of an open row | Inferred open remainder carries the absence evidence. Nonemptiness still depends on actual columns. |
| Drop every field of a closed row | `RSC101` because a relation needs at least one field |

The plugin encodes absence on synthesized open results with the same optional read-only `Never` items. This allows later hooks to recover the evidence. A projection closes the result, so its absence facts follow from membership.

## Regressions and validation

[The M1 fixture](../../tests/static/plugin/api_08_schema_evidence.py) tests all three absence outcomes, chained operations, simultaneous renames and an open remainder. It checks inferred local types before any expected-type annotation is applied. It also exercises source inference, bounded filter preservation, typed projection and materialization, and closed literal projection. The existing walkthrough now proves the rename destination is absent by projecting first. Two existing open-row additions test the unknown-absence diagnostic explicitly. The empty-output regression now uses closed input to establish that the output would actually be empty. [Existing plugin fixture](../../tests/static/plugin/api_07_mypy_plugin.py)

Validated on Linux x86-64 with CPython 3.14.10, uv 0.13.9, mypy 2.4.1, Pyright 1.1.414, ty 0.0.115 and pytest 9.2.0. Run from the checkout root with Node available for Pyright.

```sh
uv sync --locked
uv run mypy
uv run pyright
uv run ty check
uv run pytest -ra
```

The static harness runs the mypy plugin fixtures with the production plugin and checks the marked outcomes on Pyright and ty without it. Plain mypy and the native fixtures exercise the no-plugin paths. The M0 target remains unchanged and outside routine discovery.

All 481 pytest tests passed, including 72 checker fixture cases. The three default checker commands passed.

## Remaining gaps and proposed ADR changes

- **ADR-029.** Document the distinction between known presence, proven absence and unknown presence. The plugin can reject an operation that would succeed for some concrete inputs when the static contract leaves a destination unknown. Dynamic names and unsupported row types still follow the existing dynamic path. In particular, ordinary optional TypedDict keys are outside the extracted relation shapes, and source record extraction does not support materializing optional-key TypedDicts. Support for such shapes would need explicit semantics for optional column membership.
- **ADR-027 and ADR-034.** Record that the static adapter now uses the domain solver for absence of named destinations. This is an implementation of the existing native intermediate encoding, with the original predicate annotation syntax still assigned to M3. M2 owns projection through a bounded schema variable. M4 owns canonical exact record shapes, scalar identity and order. Until then, an ordinary dataclass or NamedTuple only establishes its known fields in the plugin.
- **ADR-034.** Keep symbolic schema transformations and universal body checking assigned to M5. An open result here retains specific facts the plugin can prove. It carries no symbolic reference to the caller's unknown fields. In particular, the plugin cannot yet express that an append result preserves those fields or universally reject the target's lossy body.

## PR #11 review follow-up

With the production plugin and mypy 2.4.1, the review's two reads after `drop` and the same two reads after `rename` all failed on main (`5ce6d8b`) with missing-key diagnostics. The original PR head (`e511334`) accepted all four and inferred a required `Never` field for both computed projections. A callback returning `Never` independently of field access produced a required `Never` field on both revisions. The [callback regression fixture](../../tests/static/plugin/api_09_callback_fields.py) reproduced the original difference on archived copies of both commits. It extends the cases to `project`, `add_columns`, `replace_columns`, and a literal-typed key.

The fix uses the public mypy method signature hook to omit negative witnesses from the TypedDict given to a callback. The receiver still carries its original witnesses, so filter preserves them and a later add can use them. Native mypy checks index expressions on the readable shape and emits its usual missing-key diagnostic. The computed-column hook now rejects a `Never` return with `RSC301` instead of synthesizing a required field. A named callback can accept the readable shape, as the regression fixture checks. A callback signature that requires the witness itself is outside that view.

To compare revisions, copy the callback fixture into an archive or checkout of each revision, set `PYTHONPATH` and `MYPYPATH` to that revision's `src`, and use the same locked Python interpreter. Run this from each revision's root with the copied fixture named `review_fixture.py`:

```sh
python -m mypy --config-file tests/static/plugin/mypy.ini --no-incremental --show-error-codes review_fixture.py
```

The expanded fixture reports seven missing-key diagnostics on main plus one inference assertion for the witness main did not retain. It reports no diagnostics on the original PR head. The fixed version reports the seven missing-key diagnostics and three computed-`Never` diagnostics, and all positive inference assertions pass. The static harness checks the exact expectations.

### M4 decision for direct indexing

The callback signature hook covers relation-managed callbacks. Independently checked Python code can still index a raw TypedDict carrying `NotRequired[ReadOnly[Never]]`, including a row obtained from `to_objects()`. In mypy 2.4.1, `ExpressionChecker.visit_index_with_type` dispatches TypedDict subscripts directly to `visit_typeddict_index_expr`. That path reads `TypedDictType.items` and skips the method lookup that would dispatch a public `__getitem__` signature or result hook. The relation hook cannot affect that path.

The opt-in [raw indexing probe](../../tests/aspirational/m1_raw_typeddict_index.py) reveals `Never` for both an explicit witness and a materialized row. A readable TypedDict with the same required fields reports a missing key. Run it with the production plugin using:

```sh
uv run mypy --config-file tests/static/plugin/mypy.ini --no-incremental --show-error-codes tests/aspirational/m1_raw_typeddict_index.py
```

This boundary needs an owner decision in M4 about separating negative schema witnesses from ordinary Python values, including materialized rows and independently typed helpers. The M1 callback fix preserves the existing relation encoding and typed materialization.
