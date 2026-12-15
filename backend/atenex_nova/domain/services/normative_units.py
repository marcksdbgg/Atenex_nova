"""Article headings of normative texts, for chunking by article and for the passage header of the prompt.

A normative corpus is cited by article. Two things break that in a generic chunker: an article split between two
chunks (neither chunk states the whole rule) and a parser that classifies «Artículo N.-» as a section title and
moves it out of the text into the heading path (the chunk no longer says which article it is). The helpers here
recognise an article heading at the start of a text or of a heading-path entry and build the short locator shown
next to the document title in the prompt ("Artículo 5", "Artículos 5 a 7").

Only headings written as such at the start of a line count («Artículo 5.-», «ARTÍCULO 5°», «Art. 5.-», «Artículo
IV.-», «Artículo 5-A.-», «Artículo único»); a mention inside a sentence ("según el artículo 5…") does not. Pure
domain code: no I/O. The whole-document article index used for evidence resolution lives in
``article_segmentation``; this module only serves the ingestion chunker and the passage header.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

_ARTICLE_HEADING_RE = re.compile(
    r"^[ \t“\"'«(\*]*(?:ART[ÍI]CULO|Art[íi]culo|Art\.)[ \t]*"
    r"(?P<number>\d{1,4}|[IVXLC]{1,7}\b|[ÚUúu]nico\b|[ÚU]NICO\b)[ \t]*[°º]?[ \t]*"
    r"(?:[-\u2013][ \t]*(?P<letter>[A-Z])\b)?"
)
_ARTICLE_LINE_RE = re.compile(_ARTICLE_HEADING_RE.pattern, re.MULTILINE)


def article_label(text: str) -> str | None:
    """``"Artículo 5"`` / ``"Artículo 5-A"`` / ``"Artículo IV"`` when ``text`` starts with an article heading."""
    match = _ARTICLE_HEADING_RE.match(text)
    return _label(match) if match is not None else None


def article_labels(text: str) -> list[str]:
    """Labels of the article headings that start a line of ``text``, in order, without repetitions."""
    return list(dict.fromkeys(_label(match) for match in _ARTICLE_LINE_RE.finditer(text)))


def heading_path_article(heading_path: Sequence[object]) -> tuple[str, str] | None:
    """(label, heading text) of the innermost heading-path entry that is an article heading."""
    for entry in reversed(list(heading_path)):
        heading = " ".join(str(entry).split())
        label = article_label(heading)
        if label is not None:
            return label, heading
    return None


def format_article_locator(labels: Iterable[str]) -> str:
    """``"Artículo 5"``, ``"Artículos 5 y 6"`` or ``"Artículos 5 a 9"`` for the passage header."""
    numbers = [label.split(" ", 1)[1] for label in dict.fromkeys(labels)]
    if not numbers:
        return ""
    if len(numbers) == 1:
        return f"Artículo {numbers[0]}"
    if len(numbers) == 2:
        return f"Artículos {numbers[0]} y {numbers[1]}"
    return f"Artículos {numbers[0]} a {numbers[-1]}"


def _label(match: re.Match[str]) -> str:
    number = match.group("number")
    if number.lower() in {"único", "unico"}:
        number = "único"
    letter = match.group("letter")
    return f"Artículo {number}-{letter}" if letter else f"Artículo {number}"
