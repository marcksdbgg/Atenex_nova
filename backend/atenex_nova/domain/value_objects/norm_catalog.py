"""Catalogue of the norms a corpus profile can cite by (norm, article): names, aliases and numbering quirks.

Corpus data, not mechanism: the citation extractor, the article segmenter and the resolver
(``domain/services/norm_citation_extraction.py``, ``article_segmentation.py``, ``norm_citation_resolution.py``) are
generic over a ``NormCatalog``; a corpus profile supplies one (``application/policies/corpus_profiles/legal_pe.py``).
Patterns are regular-expression source strings so the catalogue stays plain, comparable data.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class NumberedNormPattern:
    """A norm cited by kind and number (``Ley 26887``, ``D. Leg. 295``); the pattern's group 1 is the number."""

    kind: str
    pattern: str
    strip_separators: bool = True  # ``26.887`` and ``26 887`` are the number ``26887``


@dataclass(frozen=True)
class AliasOverride:
    """An alias that names another norm when ``lookahead`` follows it within ``window`` characters."""

    key: str
    lookahead: str
    replacement: str
    window: int = 40


@dataclass(frozen=True)
class NormCatalog:
    # norm key -> display name shown with the official text of an article
    names: Mapping[str, str]
    # (norm key, name pattern), most specific first
    name_aliases: tuple[tuple[str, str], ...]
    # case-sensitive abbreviation -> norm key
    abbreviations: Mapping[str, str]
    # (kind, number) -> norm key, for the mentions found by ``number_patterns``
    numbered: Mapping[tuple[str, str], str]
    number_patterns: tuple[NumberedNormPattern, ...] = ()
    # Mentions of norms outside the catalogue: one alternation, and ordered (key, test on the matched text) rules
    # that classify each match (``other_key`` when none applies).
    other_pattern: str | None = None
    other_classes: tuple[tuple[str, str], ...] = ()
    other_key: str = "OTRA"
    unknown_key: str = "DESCONOCIDA"
    # Keys that are never resolvable norms (generic mentions).
    generic_keys: frozenset[str] = frozenset()
    # Mentions that are not norms at all (e.g. plenary agreements): an article never inherits them.
    non_norm_keys: frozenset[str] = frozenset()
    alias_overrides: tuple[AliasOverride, ...] = ()
    # Abbreviations accepted in the reverse form ``CC 927``, in matching order.
    reverse_abbreviations: tuple[str, ...] = ()
    # Reverse form: year-like numbers (1900-2030) are skipped unless the abbreviation is listed here, in which case
    # only the listed numbers are skipped (``CC 1984`` is the code of 1984, ``CC 1969`` is an article).
    reverse_year_like: Mapping[str, frozenset[int]] = field(default_factory=dict)
    # Proper nouns after ``del``/``de la`` that are not a norm (``del Título III``, ``de la Corte Suprema``).
    non_norm_nouns: str | None = None
    # Norms that are themselves regulations (the segmenter otherwise skips a regulation transcribed in a document).
    regulation_keys: frozenset[str] = frozenset()
    # Norms whose indexed numbering cannot be compared with how they are usually cited (key -> reason).
    not_comparable: Mapping[str, str] = field(default_factory=dict)
    # Norms compared only when the citation context matches this pattern (key -> pattern).
    requires_marker: Mapping[str, str] = field(default_factory=dict)
    # Norms whose segment and numbering were reviewed by hand: only these can yield "nonexistent article".
    verified_keys: frozenset[str] = frozenset()

    def name(self, key: str) -> str:
        return self.names.get(key, key)

    def is_generic(self, key: str) -> bool:
        """A mention that cannot be resolved: a generic key or an uncatalogued numbered norm (``LEY-30000``)."""
        return key in self.generic_keys or any(key.startswith(f"{p.kind}-") for p in self.number_patterns)
