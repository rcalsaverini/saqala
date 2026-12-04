# saqala documentation

Two kinds of document live here.

- **Specs** describe the library as it is now. They change whenever the code changes.
- **ADRs** record why it is that way. An ADR is not edited after it is accepted; a later ADR supersedes it.

The product requirements and the original design are in the repository root:
`typed-relational-dsl-specification.md` (the specification) and
`typed-relational-schema-inference-design.md` (the design document). The
specification already lists ADR-001 to ADR-025 in its section 19. The ADRs here
continue that numbering.

Design work follows `constitution.md`. One of its rules shapes these documents:
an agent may propose terms and decisions but does not establish them. Every ADR
below was written during the v0 implementation and has the status
**Proposed**. The code implements them, and each one is waiting for the
owner's review. `specs/open-questions.md` lists what most needs that review.

## Specs (current state)

| Document | Content |
|---|---|
| [glossary](specs/glossary.md) | The vocabulary of each context, and which terms are new |
| [context map](specs/context-map.md) | Subdomains, bounded contexts and how they relate |
| [architecture](specs/architecture.md) | Layers, the runtime port, dependency rules, test strategy |
| [domain model](specs/domain-model.md) | Schemas, scalar typing rules, predicates, invariants |
| [public API](specs/public-api.md) | Every public name, its behavior, error codes, limitations |
| [static typing](specs/static-typing.md) | What mypy, pyright and ty verify, with and without the plugin |
| [open questions](specs/open-questions.md) | Decisions waiting for the owner, and known gaps |

## ADRs (decisions)

| ADR | Decision | Relates to |
|---|---|---|
| [026](adr/ADR-026-record-typed-rows.md) | A row lambda is typed as receiving the record itself | ADR-007, ADR-022 |
| [027](adr/ADR-027-native-structural-contracts.md) | Schema contracts are ordinary structural types; predicates are runtime values | ADR-005, ADR-012, ADR-022 |
| [028](adr/ADR-028-project-into-a-declared-record.md) | `project` builds a declared record; `select` stays string-keyed | ADR-022 |
| [029](adr/ADR-029-string-keyed-operations-and-mypy-plugin.md) | String-keyed operations are dynamic natively and precise with an optional mypy plugin | ADR-007, ADR-011 |
| [030](adr/ADR-030-refuse-untranslatable-python.md) | Python that cannot be translated is refused when the query is built | ADR-019 |
| [031](adr/ADR-031-schema-witness.md) | A schema witness, when given, decides the schema of a source | ADR-024 |
| [032](adr/ADR-032-hexagonal-layout-and-runtime-port.md) | Three layers and one runtime port with opaque handles | ADR-003, ADR-008, ADR-017, ADR-020 |
| [033](adr/ADR-033-scalar-vocabulary-nullability-conformance.md) | Four scalar kinds, nullability owned by the typing rules, conformance checked twice | ADR-013, ADR-019, ADR-023 |
| [034](adr/ADR-034-v0-scope.md) | What v0 contains and what it defers | ADR-021 |
