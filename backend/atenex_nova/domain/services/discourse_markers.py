"""Whole-word discourse markers for the sentence graph and the contradiction heuristics (Spanish first, English kept).

The markers used to be searched as substrings and were English only: ``but`` inside ``tributario`` or ``atributo``
marked two consecutive sentences as contradictory. Here every marker is a word or a phrase delimited by non-word
characters, so it only matches when it is written as such. The relation they suggest is still a lexical heuristic,
not an entailment judgement.

Pure domain code: no I/O.
"""

from __future__ import annotations

import re

CONTRAST_MARKERS: tuple[str, ...] = (
    "sin embargo",
    "no obstante",
    "por el contrario",
    "en cambio",
    "pero",
    "however",
    "but",
)
# Explicit statements of contradiction, matched by word stem ("contradice", "contradicción", "contradicts"…).
_CONTRADICTION_STEM = r"contradi[cgj]\w*|contradict\w*"
DEFINITION_MARKERS: tuple[str, ...] = (
    "se define",
    "se definen",
    "se entiende por",
    "se denomina",
    "se denominan",
    "significa",
    "means",
    "defines",
)
SUPPORT_MARKERS: tuple[str, ...] = (
    "porque",
    "debido a",
    "ya que",
    "puesto que",
    "provoca",
    "provocan",
    "because",
    "causes",
)


def _compile(markers: tuple[str, ...], extra: str = "") -> re.Pattern[str]:
    alternatives = [r"\s+".join(re.escape(word) for word in marker.split()) for marker in markers]
    if extra:
        alternatives.append(extra)
    return re.compile(rf"(?<!\w)(?:{'|'.join(alternatives)})(?!\w)", re.IGNORECASE)


_CONTRAST_RE = _compile(CONTRAST_MARKERS)
_CONTRADICTION_RE = _compile(CONTRAST_MARKERS, _CONTRADICTION_STEM)
_DEFINITION_RE = _compile(DEFINITION_MARKERS)
_SUPPORT_RE = _compile(SUPPORT_MARKERS)


def has_contrast_marker(text: str) -> bool:
    """A contrast connective written as a word or phrase ("sin embargo", "pero", "but"…)."""
    return _CONTRAST_RE.search(text) is not None


def has_contradiction_marker(text: str) -> bool:
    """A contrast connective or an explicit mention of contradiction."""
    return _CONTRADICTION_RE.search(text) is not None


def sentence_pair_relation(left: str, right: str) -> str:
    """Relation suggested by the markers of two consecutive sentences: ``contradicts``, ``defines``, ``supports``
    or the default ``elaborates`` (same precedence as the graph builder always used)."""
    text = f"{left} {right}"
    if _CONTRAST_RE.search(text) is not None:
        return "contradicts"
    if _DEFINITION_RE.search(text) is not None:
        return "defines"
    if _SUPPORT_RE.search(text) is not None:
        return "supports"
    return "elaborates"
