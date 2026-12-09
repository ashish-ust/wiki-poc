"""Fractional indexing for sibling order.

Positions are strings that sort lexicographically. Inserting between two siblings only
writes the moved page, never its siblings. Alphabet is base-62 in ASCII order.
"""

from __future__ import annotations

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_BASE = len(DIGITS)
_MID = DIGITS[_BASE // 2]


def _index(ch: str) -> int:
    idx = DIGITS.find(ch)
    if idx < 0:
        raise ValueError(f"invalid position character {ch!r}")
    return idx


def between(before: str | None, after: str | None) -> str:
    """Return a key strictly between ``before`` and ``after`` (either may be None)."""
    if before is not None and after is not None and before >= after:
        raise ValueError(f"before ({before!r}) must sort before after ({after!r})")
    lo = before or ""
    hi = after
    result: list[str] = []
    i = 0
    while True:
        lo_digit = _index(lo[i]) if i < len(lo) else 0
        hi_digit = _index(hi[i]) if hi is not None and i < len(hi) else _BASE
        if hi_digit - lo_digit > 1:
            mid = (lo_digit + hi_digit) // 2
            result.append(DIGITS[mid])
            return "".join(result)
        # Not enough room at this digit: keep the low digit and go one level deeper.
        result.append(DIGITS[lo_digit])
        if hi_digit - lo_digit == 1:
            # From here on the upper bound no longer constrains us.
            hi = None
        i += 1


def first() -> str:
    return _MID


def after(last: str | None) -> str:
    return between(last, None)
