"""Static aliases shared across modules in the M3 fixtures."""

from typing import Literal

from saqala import And, Field, Has, Lacks, Schema

type HasSku = Has[Literal["sku"], str]
type SkuField = Field[Literal["sku"], str]
type SkuShape = Schema[SkuField]
type HasValor = Has[Literal["valor"], float]
type HasMoeda = Has[Literal["moeda"], str]
type TaxInput = And[HasValor, Lacks[Literal["tax"]]]
type BrazilianTaxInput = And[TaxInput, HasMoeda]
