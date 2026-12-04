"""H09: a symbolic `Expr[T]` supports natural operators and bans truth tests statically.

Needed by the specification's expression model whatever supplies `Expr[float]`.
Probes operator overloads, a symbolic `__eq__`, and whether `__bool__ -> Never`
makes `if expr`, `and`, `or`, `not` and chained comparisons static errors.

Verdict: operators hold everywhere. A symbolic `__eq__` is an override error in
all three checkers and needs a suppression. The truth-test ban fails: mypy and
ty accept every form; pyright rejects only `if` and `not`.
"""

from typing import Generic, Never, TypeVar, assert_type

T = TypeVar("T")


class Expr(Generic[T]):
    def __mul__(self, other: T | Expr[T]) -> Expr[T]:
        raise NotImplementedError

    def __gt__(self, other: T | Expr[T]) -> Expr[bool]:
        raise NotImplementedError

    def __lt__(self, other: T | Expr[T]) -> Expr[bool]:
        raise NotImplementedError

    def __eq__(self, other: object) -> Expr[bool]:  # E: __eq__
        raise NotImplementedError

    def __and__(self: Expr[bool], other: Expr[bool]) -> Expr[bool]:
        raise NotImplementedError

    def __bool__(self) -> Never:
        raise TypeError


def operators(count: Expr[int], amount: Expr[float], name: Expr[str]) -> None:
    assert_type(count * 2, Expr[int])
    assert_type(amount * 0.15, Expr[float])
    assert_type(amount > 0.0, Expr[bool])
    assert_type(amount == 0.0, Expr[bool])
    assert_type((amount > 0.0) & (count > 1), Expr[bool])
    _text = name * 2  # E: Expr[str]
    _mixed = amount > "zero"  # E: Expr[float]
    _numeric = amount & amount  # E: Expr[float]


def truth_tests(amount: Expr[float], flag: Expr[bool]) -> None:
    if flag:  # E[pyright]: Expr[bool]
        pass
    _both = flag and flag
    _either = flag or flag
    _negated = not flag  # E[pyright]: Expr[bool]
    _chained = 0.0 < amount < 10.0
