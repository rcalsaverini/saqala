"""Schema predicates and three-valued entailment.

A predicate denotes a set of admissible schemas. It normalizes to `Facts`: the
field types that are required, the names that are forbidden, whether the field
set is closed, and the field order when it is known. A proof is `PROVEN` only if
every schema allowed by the evidence satisfies the goal, `DISPROVEN` only if
none does, and `UNKNOWN` otherwise. `UNKNOWN` is never a success.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .errors import SchemaError
from .scalars import ScalarType, scalar_of
from .schema import Schema


class Verdict(Enum):
    PROVEN = "proven"
    DISPROVEN = "disproven"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Proof:
    verdict: Verdict
    code: str = ""
    reason: str = ""

    @property
    def proven(self) -> bool:
        return self.verdict is Verdict.PROVEN


@dataclass(frozen=True)
class Facts:
    """What is established about a schema.

    Invariants: no required name is absent; `order` implies `closed` and lists
    exactly the required names; a closed fact set stores no `absent` names,
    because every other name is absent by closure. Build instances with
    `Facts.build` or `Facts.of`, which enforce them.
    """

    required: tuple[tuple[str, ScalarType], ...]
    absent: frozenset[str] = frozenset()
    closed: bool = False
    order: tuple[str, ...] | None = None

    @classmethod
    def build(
        cls,
        required: Mapping[str, ScalarType],
        absent: frozenset[str] = frozenset(),
        *,
        closed: bool = False,
        order: tuple[str, ...] | None = None,
    ) -> Facts:
        conflict = cls._inconsistency(required, absent, closed, order)
        if conflict is not None:
            raise SchemaError("RSC103", conflict[1])
        if closed and order is None and len(required) <= 1:
            order = tuple(required)  # fewer than two fields have only one order
        return cls(tuple(sorted(required.items())), frozenset() if closed else absent, closed, order)

    @staticmethod
    def _inconsistency(
        required: Mapping[str, ScalarType],
        absent: frozenset[str],
        closed: bool,
        order: tuple[str, ...] | None,
    ) -> tuple[str, str] | None:
        both = sorted(absent & required.keys())
        if both:
            return "RSC203", f"fields required to be absent are present: {', '.join(both)}"
        if order is not None and (not closed or sorted(order) != sorted(required)):
            return "RSC206", f"field order {list(order)} does not match fields {sorted(required)}"
        return None

    @classmethod
    def of(cls, schema: Schema) -> Facts:
        """Everything is known about a concrete schema."""
        return cls.build({field.name: field.type for field in schema}, closed=True, order=schema.names)

    @property
    def types(self) -> dict[str, ScalarType]:
        return dict(self.required)

    def lacks(self, name: str) -> bool:
        """Whether the absence of ``name`` is established."""
        return name not in self.types and (self.closed or name in self.absent)

    def _conflict(self, other: Facts) -> tuple[str, str] | None:
        """Why no schema can satisfy both fact sets, or None if one can."""
        mine, theirs = self.types, other.types
        for name in sorted(mine.keys() & theirs.keys()):
            if mine[name] != theirs[name]:
                return "RSC205", f"field {name!r} is {mine[name]} and {theirs[name]}"
        for holder, names in ((self, theirs), (other, mine)):
            missing = sorted(name for name in names if holder.lacks(name))
            if missing:
                code = "RSC201" if holder is self else "RSC203"
                word = "missing" if holder is self else "unexpected"
                return code, f"{word} fields: {', '.join(missing)}"
        if self.order is not None and other.order is not None and self.order != other.order:
            return "RSC206", f"field order is {list(self.order)}, not {list(other.order)}"
        return None

    def merge(self, other: Facts) -> Facts:
        """Conjunction of two fact sets; contradictory facts are a declaration error."""
        conflict = self._conflict(other)
        if conflict is not None:
            raise SchemaError("RSC103", f"contradictory constraints: {conflict[1]}")
        return Facts.build(
            self.types | other.types,
            self.absent | other.absent,
            closed=self.closed or other.closed,
            order=other.order if self.order is None else self.order,
        )

    def prove(self, goal: Facts) -> Proof:
        """Decide whether every schema satisfying these facts satisfies ``goal``."""
        conflict = self._conflict(goal)
        if conflict is not None:
            return Proof(Verdict.DISPROVEN, *conflict)
        known = self.types
        unproven = sorted(name for name in goal.types if name not in known)
        if unproven:
            return Proof(Verdict.UNKNOWN, "RSC202", f"cannot establish fields: {', '.join(unproven)}")
        possible = sorted(name for name in goal.absent if not self.lacks(name))
        if possible:
            return Proof(Verdict.UNKNOWN, "RSC204", f"cannot establish absence of: {', '.join(possible)}")
        if goal.closed and not self.closed:
            return Proof(Verdict.UNKNOWN, "RSC204", "an open schema may have other fields")
        if goal.order is not None and self.order is None:
            return Proof(Verdict.UNKNOWN, "RSC206", "field order is not established")
        return Proof(Verdict.PROVEN)

    def holds_for(self, schema: Schema) -> bool:
        """Direct evaluation against one concrete schema."""
        actual = {field.name: field.type for field in schema}
        return (
            all(actual.get(name) == expected for name, expected in self.required)
            and not (self.absent & actual.keys())
            and (not self.closed or actual.keys() == self.types.keys())
            and (self.order is None or schema.names == self.order)
        )


class Predicate:
    """A proposition about a schema. It never changes the schema it describes."""

    def facts(self) -> Facts:
        raise NotImplementedError

    def prove(self, evidence: Schema | Facts | Predicate) -> Proof:
        """Three-valued proof of this predicate from a schema, facts or another predicate."""
        if isinstance(evidence, Schema):
            evidence = Facts.of(evidence)
        elif isinstance(evidence, Predicate):
            evidence = evidence.facts()
        return evidence.prove(self.facts())

    def check(self, schema: Schema) -> bool:
        """Whether a concrete schema satisfies this predicate."""
        return self.facts().holds_for(schema)


@dataclass(frozen=True)
class Has(Predicate):
    """The field exists with exactly this type, nullability included."""

    name: str
    type: object

    def facts(self) -> Facts:
        return Facts.build({self.name: scalar_of(self.type)})

    def __repr__(self) -> str:
        return f"Has({self.name!r}, {scalar_of(self.type)})"


@dataclass(frozen=True)
class Lacks(Predicate):
    """No field has this name."""

    name: str

    def facts(self) -> Facts:
        return Facts.build({}, frozenset({self.name}))


@dataclass(frozen=True)
class Contains(Predicate):
    """Every field of the shape exists with its exact type; other fields are allowed."""

    shape: Schema

    def facts(self) -> Facts:
        return Facts.build({field.name: field.type for field in self.shape})


@dataclass(frozen=True)
class Exact(Predicate):
    """The fields are exactly those of the shape, in any order."""

    shape: Schema

    def facts(self) -> Facts:
        return Facts.build({field.name: field.type for field in self.shape}, closed=True)


@dataclass(frozen=True)
class ExactOrdered(Predicate):
    """The fields are exactly those of the shape, in the same order."""

    shape: Schema

    def facts(self) -> Facts:
        return Facts.of(self.shape)


class And(Predicate):
    """All parts hold. Contradictory parts are rejected when the facts are computed."""

    def __init__(self, *parts: Predicate) -> None:
        self.parts = parts

    def facts(self) -> Facts:
        combined = Facts.build({})
        for part in self.parts:
            combined = combined.merge(part.facts())
        return combined

    def __repr__(self) -> str:
        return f"And({', '.join(repr(part) for part in self.parts)})"
