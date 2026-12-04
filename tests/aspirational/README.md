# Aspirational type-system acceptance specification

`target_type_system.py` is the owner's complete target language example, preserved unchanged. It is a **static-only fixture**, not executable Python for runtime testing. It contains currently unsupported annotations and deliberately invalid uses. It is excluded from normal mypy, Pyright and ty discovery, and is outside the pytest static-fixture directories.

Run a baseline from the repository root:

```sh
uv sync --locked
uv run mypy --config-file tests/static/plugin/mypy.ini --no-incremental --show-error-codes tests/aspirational/target_type_system.py
```

An unsuccessful checker exit is expected today, and will still be expected when all intended negative cases work. Success means every unmarked line type-checks and every `EXPECT ERROR` line produces the intended diagnostic, not merely a nonzero exit or the absence of errors. The baseline milestone should record exact checker versions, diagnostics, and capability status; the full fixture can later be integrated into the existing diagnostic assertion harness with an explicit opt-in. Never execute the fixture as a runtime test.

## Investigation policy

- Expressive static schemas, constraints, polymorphism, inference and POPO interoperability are the product. Compatibility with unmodified checkers is secondary; a mypy-specific extension is acceptable.
- Implement mechanisms already demonstrated by the existing probes rather than repeating the research. For uncertain mechanisms, write minimal executable probes and trace failures to their precise cause.
- Preserve the fixture as the authoritative target; add separate supporting tests rather than weakening its syntax or semantics.
- Do not mistake runtime validation, Any, unchecked casts, contextual output-type assumptions, or absence of diagnostics for static proof.
- Unknown field presence is not evidence of absence. Distinguish concrete schemas, predicates, symbolic variables and record materialization types.
- Retain the domain algebra, Ibis delegation and hexagonal boundaries; do not expand runtime operations, build a query engine, optimizer or planner for this research.
- End each milestone with reproducible evidence, positive and negative tests, implementation of demonstrated mechanisms, remaining blockers, an updated capability matrix, and proposed ADR revisions where appropriate. A demonstrated blocker is a valid research deliverable.
- Prefer public mypy hooks first; investigate focused checker changes if experiments show they are insufficient.

See the repository issues for the sequential milestones.
