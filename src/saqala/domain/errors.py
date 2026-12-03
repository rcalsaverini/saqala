"""Structured failures raised while a query is built, validated or materialized.

Every error carries a stable ``code``. The numbering follows the diagnostic
table of the design document; the 600 and 700 ranges are additions of this
implementation.

- ``RSC101`` ill-formed schema            - ``RSC206`` field order mismatch
- ``RSC103`` contradictory constraint     - ``RSC301`` invalid scalar expression
- ``RSC201`` missing required field       - ``RSC302`` truth test or foreign scope
- ``RSC202`` unproven presence or type    - ``RSC501`` record mapping mismatch
- ``RSC203`` forbidden field exists       - ``RSC502`` missing runtime schema witness
- ``RSC204`` unproven absence             - ``RSC601`` runtime conformance failure
- ``RSC205`` field type mismatch          - ``RSC701`` query execution failure
"""


class SaqalaError(Exception):
    """Base class of every error raised by saqala."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class SchemaError(SaqalaError):
    """A schema is ill-formed or does not meet an obligation of an operation."""


class UnknownFieldError(SchemaError, AttributeError):
    """A row has no field with the requested name."""


class ExpressionError(SaqalaError):
    """A symbolic expression is ill-typed or used outside the supported subset."""


class RecordError(SaqalaError):
    """A record type, record value or materialization target does not fit a schema."""


class ConformanceError(SaqalaError):
    """The query runtime disagrees with the schema inferred for a relation, or with its values."""


class ExecutionError(SaqalaError):
    """The query runtime failed while executing a query. The original failure is the cause."""
