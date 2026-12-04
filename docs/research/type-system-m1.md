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
