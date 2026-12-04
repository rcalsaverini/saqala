from typing import Literal
from markers import Has, Lacks

type Sku = Has[Literal["sku"], str]
type NoTax = Lacks[Literal["tax"]]
type Nested = Sku
