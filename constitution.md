# Design principles: domain-driven design and hexagonal architecture

These are decision rules, not a checklist of patterns. A rule earns its place by changing a decision. Work inside a stable model needs no new modeling ritual.

## Design order

Agree on the language and bounded context first; identify the model and its invariants; define the use cases and the ports they require; implement adapters last. Do not derive the domain from tables, folders, frameworks, or database schemas.

## Strategic design: language and boundaries

- **Ubiquitous language.** People, documentation, tests, and code use the same vocabulary *within a bounded context*. Give a concept a name before giving it a type. Resolve conflicting meanings rather than encoding the ambiguity.
- **Glossary.** Record business terms and their meanings by context. The same word may mean different things in different contexts; translations belong at their boundaries. Domain experts validate new meanings. An agent may propose terminology but must not silently establish it.
- **Subdomains.** Identify the core domain that differentiates the product, supporting subdomains, and generic subdomains. Spend modeling effort where business complexity and differentiation justify it. Infrastructure concerns such as logging and networking are not domain concepts.
- **Bounded contexts.** Each context owns a coherent model and language. Do not force one shared model on contexts with different meanings or rules.
- **Context map.** Record how contexts relate, including upstream/downstream dependencies and their integration agreements. A downstream context may conform to an upstream model or translate it through an anti-corruption layer; choose deliberately. Do not let foreign terminology leak into the local model by accident.
- **Discovery.** Discover events, decisions, rules, and boundaries with domain experts, not from storage structures. Use event storming or a similarly lightweight exercise when understanding is missing; do not perform it ceremonially for routine changes.

## Tactical design: behavior and consistency

- **Entity and value object.** An entity has identity across changes; a value object is identified by its contents. Prefer a value object when independent identity is unnecessary.
- **Aggregate.** An aggregate is a transactional consistency boundary controlled by one root. Apply all four rules:
  1. Protect true business invariants inside its boundary. They must hold after every committed transaction.
  2. Keep aggregates small. Include entities and values because an invariant requires them, not to make an object graph convenient to navigate.
  3. Reference other aggregates by identity only. Holding another aggregate's identifier does not make it part of the current aggregate.
  4. Change one aggregate per transaction. Coordinate changes to other aggregates using eventual consistency, commonly through domain events and policies. One business operation may therefore span several transactions.

  If a requirement appears to demand atomic changes across aggregates, revisit the invariants and boundaries before introducing a cross-aggregate transaction.
- **Behavior and invariants.** Place a rule with the entity or aggregate whose state it protects. Use a domain service for behavior that belongs to no single entity or aggregate. Avoid use cases that merely manipulate domain state around an anemic model.
- **Domain events and policies.** A domain event states a meaningful fact that has happened, in the past tense and in the domain's language. A policy describes what should happen in response. The event is a domain concept, not a message-bus API; delivery and retries are infrastructure concerns.
- **Factories and repositories.** Use a factory when creation needs to enforce nontrivial invariants. A repository provides the application with a way to retrieve and persist aggregate roots; it is a port, not an invitation to expose arbitrary database queries in the domain.

## Application architecture: boundaries and dependencies

1. **Dependencies point inward.** The domain depends on no application framework, database, transport, or adapter. Use cases depend on the domain and on ports they own. Adapters implement those ports. The composition root wires everything together.
2. **The caller owns the port.** Define a port in the vocabulary and types of the code that needs an external capability. The adapter translates external representations into that contract. Add ports for meaningful boundaries, not as interfaces around every class.
3. **Adapters implement mechanisms, not policy.** Input adapters parse and render; output adapters perform I/O and translate protocols. Business permission, validation, and transitions belong inside the application/domain boundary, not inside adapters.
4. **Use cases coordinate operations.** Represent each application operation as a use case. It obtains needed data through ports, asks the model to decide or change state, persists the result, and returns an explicit outcome. Keep entry points thin. A use case may coordinate multiple transactions without merging their aggregates.
5. **Avoid infrastructure by default.** No dependency-injection framework, event bus, or abstraction solely because a pattern suggests one. Introduce them when a concrete requirement makes their cost worthwhile.

## Execution and testing: project conventions

- **Functional core.** Domain rules take values rather than capabilities and do no I/O. Supply time, external observations, and randomness as explicit inputs. When a rule needs several observations, model it as deterministic steps driven by a use case. This is a project convention, not a definition of DDD.
- **Test the boundary.** Give ports usable fakes where they support fast tests. Run the same behavioral contract cases against fakes and real adapters so that a fake cannot silently invent different semantics. Test aggregate invariants and state transitions independently of infrastructure.
- **Make invalid states difficult to express.** Prefer meaningful types, closed alternatives, and explicit transitions over unrelated strings and flags. Introduce a type when it protects an actual rule, not for decoration.

## Model evolution: changing what the system means

- **Investigate conflict before patching.** When a requirement does not fit the model, determine whether the model is incomplete, an invariant has changed, or the requirement belongs to another bounded context. Do not hide the mismatch in an adapter, a use-case exception, or a flag.
- **Change boundaries deliberately.** Reconsider aggregate boundaries when new invariants demand different atomicity; reconsider bounded contexts when language or ownership diverges. Update the glossary and context map together with the model.
- **Preserve explicit contracts.** When domain changes affect persisted state, external consumers, or emitted events, plan the migration or compatibility strategy. Do not silently reinterpret existing data or published messages.
- **Keep authority explicit.** Agents may identify contradictions and propose terms, rules, and boundaries. Domain experts approve changes in business meaning. Record consequential decisions and unresolved questions; do not present guesses as settled facts.

## Working and enforcement rules

- **Triggers, not project size, decide modeling work.** Revisit language, invariants, aggregates, and context maps when a new concept appears, a word changes meaning, an invariant is challenged, or a boundary is crossed. Routine work within the existing model needs none of these rituals.
- **Block on evidence, not taste.** A demonstrated violation of a business invariant, an enforced dependency rule, an approved domain decision, or a published contract can block a change. Unresolved changes in business meaning require domain-expert validation before merge. Smells such as an anemic model or a questionable name are review advice unless tied to such evidence.
- **Automate what can be checked.** Test forbidden imports and dependency directions; test aggregate invariants and transitions; run adapter contract tests. Vocabulary, boundary quality, and ownership require human review supported by concrete examples, not pretend-static analysis.
- **Apply the smallest model that works.** Add entities, values, policies, ports, and processes only when they express or protect a real requirement. If a rule creates ceremony without improving correctness, comprehension, or changeability, reconsider its application.
