"""Static-only probe for the native TypedDict indexing boundary.

Run with the production mypy plugin. Direct indexing reveals Never for the
witness and for the materialized row. The readable control reports a missing
key. A relation's callback signature hook does not run on direct indexing.
"""

from typing import Never, NotRequired, ReadOnly

from typing_extensions import TypedDict

from saqala import Relation


class Counted(TypedDict):
    count: int
    removed: int


class Witness(TypedDict):
    count: int
    removed: NotRequired[ReadOnly[Never]]


class Readable(TypedDict):
    count: int


def index_witness(row: Witness) -> None:
    reveal_type(row["removed"])


def index_readable(row: Readable) -> None:
    reveal_type(row["removed"])


def index_materialized(rows: Relation[Counted]) -> None:
    for row in rows.drop("removed").to_objects():
        reveal_type(row["removed"])
