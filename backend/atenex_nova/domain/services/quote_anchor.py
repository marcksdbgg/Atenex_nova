"""Resolve literal quotations to original offsets without judging claim support.

Whitespace-only rendering changes may be mapped back to the original text. Words,
case, accents, punctuation, numbers and negations are never normalized or repaired.
All matches are returned: choosing the first occurrence would hide ambiguity.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class QuoteAnchor:
    start: int
    end: int
    original_quote: str
    match_kind: Literal["exact", "whitespace_only"]


def _space_map(text: str) -> tuple[str, list[tuple[int, int]]]:
    chars: list[str] = []
    positions: list[tuple[int, int]] = []
    for index, char in enumerate(text):
        if char.isspace():
            if chars and chars[-1] == " ":
                positions[-1] = (positions[-1][0], index + 1)
            else:
                chars.append(" ")
                positions.append((index, index + 1))
        else:
            chars.append(char)
            positions.append((index, index + 1))
    return "".join(chars), positions


def resolve_quote(text: str, quote: str, *, allow_whitespace: bool = False) -> tuple[QuoteAnchor, ...]:
    """Return every match in code-point offsets relative to the supplied source text.

    Callers must bind the source text to its file/version/extraction identity and
    decide whether multiple matches are acceptable for their citation contract.
    This function does not establish semantic support or legal applicability.
    """
    if not quote.strip():
        return ()
    result: dict[tuple[int, int], QuoteAnchor] = {}
    exact_cores: set[tuple[int, int]] = set()
    cursor = 0
    while (index := text.find(quote, cursor)) >= 0:
        end = index + len(quote)
        result[(index, end)] = QuoteAnchor(index, end, text[index:end], "exact")
        exact_cores.add((index + len(quote) - len(quote.lstrip()),
                         end - (len(quote) - len(quote.rstrip()))))
        cursor = index + 1
    if allow_whitespace:
        normalized, positions = _space_map(text)
        needle = _space_map(quote)[0].strip()
        cursor = 0
        while (index := normalized.find(needle, cursor)) >= 0:
            start = positions[index][0]
            end = positions[index + len(needle) - 1][1]
            key = (start, end)
            # Stripping the quotation's boundary whitespace must not turn one
            # exact occurrence into two anchors. Other occurrences stay visible.
            if key not in exact_cores:
                result.setdefault(key, QuoteAnchor(start, end, text[start:end], "whitespace_only"))
            cursor = index + 1
    return tuple(result[key] for key in sorted(result))
