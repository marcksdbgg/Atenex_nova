"""Deterministic resolution of a (norm, article) citation against the structural index.

Port of experiment E4 (``docs/research/derecho/analisis-rag-2026-11-30/experimentos/e4/04_resolve.py``).

- ``resolved``: the index holds that article of that norm (articles repealed in block included, with their note).
- ``nonexistent``: the norm is written next to the article, is complete in the index, its numbering was reviewed by
  hand (``NormCatalog.verified_keys``) and the article does not exist: a number above the last article, a suffix
  («-F») that no heading of the document carries, or a Título Preliminar numeral above the last one.
- ``unresolvable``: norm outside the index or not identified, incomplete norm, index gap, long range, numbering that
  cannot be compared (``NormCatalog.not_comparable`` / ``requires_marker``), or a norm deduced from context that
  lacks the article (a deduced norm is wrong too often to declare an article nonexistent).

Pure domain code: the index is read through a two-method lookup.
"""

from __future__ import annotations

import re
from typing import Protocol

from atenex_nova.domain.services.article_segmentation import TITULO_PRELIMINAR_PREFIX, roman_value
from atenex_nova.domain.value_objects.norm_catalog import NormCatalog
from atenex_nova.domain.value_objects.structural_index import (
    IndexedArticle,
    NormCitation,
    NormSummary,
    Resolution,
    ResolutionStatus,
)


class NormLookup(Protocol):
    """The structural index of one collection."""

    def summary(self, norm_key: str) -> NormSummary | None: ...

    def article(self, norm_key: str, article: str) -> IndexedArticle | None: ...


def _unresolvable(reason: str) -> Resolution:
    return Resolution(ResolutionStatus.UNRESOLVABLE, reason)


def resolve_citation(citation: NormCitation, catalog: NormCatalog,
                     index: NormLookup) -> tuple[Resolution, IndexedArticle | None]:
    """Status of ``citation`` and, when resolved, the indexed article."""
    norm, article = citation.norm, citation.article
    if citation.long_range:
        return _unresolvable("long_range"), None
    if norm in catalog.not_comparable:
        return _unresolvable("numbering_not_comparable"), None
    marker = catalog.requires_marker.get(norm)
    if marker and not re.search(marker, citation.norm_raw + " " + citation.claim):
        return _unresolvable("numbering_not_comparable"), None
    summary = index.summary(norm)
    if summary is None:
        unidentified = norm == catalog.unknown_key or norm in catalog.generic_keys
        return _unresolvable("norm_not_identified" if unidentified else "norm_not_indexed"), None
    found = index.article(norm, article)
    if found is not None:
        return Resolution(ResolutionStatus.RESOLVED, "repealed_in_block" if found.repealed_in_block else ""), found
    if not citation.attribution.explicit:
        return _unresolvable("attribution_not_explicit"), None
    if not summary.complete:
        return _unresolvable("norm_incomplete"), None
    if norm not in catalog.verified_keys:
        return _unresolvable("norm_not_verified"), None
    if article.startswith(TITULO_PRELIMINAR_PREFIX):
        numerals = [roman_value(key[len(TITULO_PRELIMINAR_PREFIX):]) for key in summary.tp_articles]
        cited = roman_value(article[len(TITULO_PRELIMINAR_PREFIX):])
        if numerals and cited > max(numerals) and sorted(numerals) == list(range(1, max(numerals) + 1)):
            return Resolution(ResolutionStatus.NONEXISTENT, f"preliminary title has {len(numerals)} articles"), None
        return _unresolvable("index_gap"), None
    base_text, _, suffix = article.partition("-")
    base = int(base_text)
    if base > summary.max_article:
        return Resolution(ResolutionStatus.NONEXISTENT,
                          f"number above the last article ({summary.max_article})"), None
    if suffix and index.article(norm, str(base)) is not None:
        if article not in summary.suffix_mentions:
            return Resolution(ResolutionStatus.NONEXISTENT, f"suffix -{suffix} has no heading in the document"), None
        return _unresolvable("heading_not_detected"), None
    return _unresolvable("index_gap"), None
