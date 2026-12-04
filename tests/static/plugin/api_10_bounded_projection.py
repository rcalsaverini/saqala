"""Bounded projection closes only the fields proven at the definition site."""

from typing import Never, NotRequired, ReadOnly, assert_type

from typing_extensions import TypedDict

from saqala import Relation


class HasSkuNative(TypedDict):
    sku: str


class SkuShapeNative(TypedDict, closed=True):
    sku: str


class WithValor(HasSkuNative):
    valor: float


class WithCount(HasSkuNative):
    count: int


class WithDiscount(HasSkuNative):
    desconto: float | None


class DiscountShape(TypedDict, closed=True):
    desconto: float | None


class SkuAndCopy(TypedDict, closed=True):
    sku: str
    copied: str


class MissingSku(TypedDict):
    valor: float


class IntSku(TypedDict):
    sku: int


class NullableSku(TypedDict):
    sku: str | None


class ReadOnlyAmount(TypedDict):
    valor: ReadOnly[float]


class IntAmount(TypedDict):
    valor: int


class OpaqueSku(TypedDict):
    sku: object


class SkuWithEvidence(HasSkuNative):
    tax: NotRequired[ReadOnly[Never]]
    note: NotRequired[str]


type SkuBound = HasSkuNative
type Rows[T] = Relation[T]


def concrete_control(rows: Relation[HasSkuNative]) -> None:
    projected = rows.select("sku")
    assert_type(projected, Relation[SkuShapeNative])  # E[pyright,ty]


def project_skus[S: HasSkuNative](rows: Relation[S]) -> Relation[SkuShapeNative]:
    projected = rows.select("sku")
    assert_type(projected, Relation[SkuShapeNative])  # E[pyright,ty]
    return projected  # E[pyright,ty]


def invalid_projection[S: HasSkuNative](rows: Relation[S]) -> Relation[SkuShapeNative]:
    return rows.select("valor")  # E[mypy]: RSC202: schema bound does not establish field 'valor'  # E[pyright,ty]


def invalid_without_context[S: HasSkuNative](rows: Relation[S]) -> None:
    rows.select("valor")  # E[mypy]: RSC202: schema bound does not establish field 'valor'


def invalid_return[S: HasSkuNative](rows: Relation[S]) -> Relation[WithValor]:
    return rows.select("sku")  # E


def projection_cannot_preserve_s[S: HasSkuNative](rows: Relation[S]) -> Relation[S]:
    return rows.select("sku")  # E


def preserve[S: SkuBound](rows: Rows[S]) -> Rows[S]:
    return rows.filter(lambda row: row["sku"] != "")


def compose[T: WithCount](rows: Relation[T]) -> Relation[SkuShapeNative]:
    filtered = preserve(rows)
    assert_type(filtered, Relation[T])
    direct = filtered.select("sku")
    assert_type(direct, Relation[SkuShapeNative])  # E[pyright,ty]
    projected = project_skus(filtered)
    assert_type(projected, Relation[SkuShapeNative])
    return projected


def nested[T: WithCount](rows: Relation[T]) -> None:
    def inner[U: SkuBound](source: Rows[U]) -> Relation[SkuShapeNative]:
        return source.select("sku")  # E[pyright,ty]

    projected = inner(rows)
    assert_type(projected, Relation[SkuShapeNative])


def incompatible_wrapper[T: MissingSku](rows: Relation[T]) -> None:
    project_skus(rows)  # E


def instantiate(
    valued: Relation[WithValor], counted: Relation[WithCount], missing: Relation[MissingSku],
    numeric: Relation[IntSku], nullable: Relation[NullableSku],
) -> None:
    valued_skus = project_skus(valued)
    counted_skus = compose(counted)
    assert_type(valued_skus, Relation[SkuShapeNative])
    assert_type(counted_skus, Relation[SkuShapeNative])
    assert_type(preserve(valued), Relation[WithValor])
    assert_type(preserve(counted), Relation[WithCount])
    project_skus(missing)  # E
    project_skus(numeric)  # E
    project_skus(nullable)  # E
    valued_skus.filter(lambda row: row["valor"] > 0)  # E
    counted_skus.select("count")  # E[mypy]: RSC201


def retain_nullable[S: WithDiscount](rows: Relation[S]) -> None:
    selected = rows.select("desconto")
    assert_type(selected, Relation[DiscountShape])  # E[pyright,ty]


def closure_after_projection[S: HasSkuNative](rows: Relation[S]) -> None:
    selected = rows.select("sku")
    extended = selected.add_columns(copied=lambda row: row["sku"])
    assert_type(extended, Relation[SkuAndCopy])  # E[pyright,ty]


def computed_with_evidence[S: SkuWithEvidence](rows: Relation[S]) -> None:
    projected = rows.select("sku", copied=lambda row: row["sku"])
    assert_type(projected, Relation[SkuAndCopy])  # E[pyright,ty]
    rows.select("tax")  # E[mypy]: RSC201: field 'tax' is absent
    rows.select("note")  # E[mypy]: RSC202: schema bound does not establish field 'note'
    rows.select(bad=lambda row: row["tax"])  # E[mypy]: "tax" is not a valid TypedDict key  # E[pyright]
    rows.select(bad=lambda row: row["note"])  # E[mypy]: "note" is not a valid TypedDict key  # E[pyright]


def closed_bound[S: SkuShapeNative](rows: Relation[S]) -> None:
    rows.select("valor")  # E[mypy]: RSC201: field 'valor' is absent


def covariant_scalar[S: ReadOnlyAmount](rows: Relation[S]) -> None:
    rows.select("valor")  # E[mypy]: RSC202: schema bound does not establish an exact type


def readonly_view[S: ReadOnlyAmount](rows: Relation[S]) -> Relation[S]:
    return rows


def native_numeric_widening(rows: Relation[IntAmount]) -> None:
    assert_type(readonly_view(rows), Relation[IntAmount])


def unsupported_scalar[S: OpaqueSku](rows: Relation[S]) -> None:
    rows.select("sku")  # E[mypy]: RSC202: schema bound does not establish a supported scalar type


def unsupported_computed[S: HasSkuNative](rows: Relation[S], value: object) -> None:
    rows.select("sku", extra=lambda _: value)  # E[mypy]: RSC202: cannot establish a supported scalar type
