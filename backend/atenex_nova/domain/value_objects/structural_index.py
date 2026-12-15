"""Records of the structural (norm, article) index and of the citations resolved against it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class IndexedArticle:
    """Official text of one article. ``article`` is ``"927"``, ``"108-B"`` or ``"TP-IV"`` (Título Preliminar)."""

    norm_key: str
    article: str
    text: str
    char_start: int
    char_end: int
    versions: int = 1  # more than 1: the span holds the current text and an earlier one under the same heading
    repealed_in_block: bool = False


@dataclass(frozen=True)
class NormSummary:
    """What the index knows about one norm of one collection."""

    norm_key: str
    name: str
    document_id: str | None
    n_articles: int
    max_article: int
    complete: bool
    coverage: float
    tp_articles: tuple[str, ...] = ()
    # ``"108-B"`` for every ``Artículo 108-B`` written anywhere in the document (heading or not)
    suffix_mentions: frozenset[str] = frozenset()


class Attribution(StrEnum):
    """How the extractor attached a norm to an article."""

    FOLLOWING = "following"  # «artículo 927 del Código Civil»
    ABBREVIATION = "abbreviation"  # «CC 927»
    SAME = "same"  # «del mismo código»
    PREVIOUS = "previous"  # last norm named earlier in the sentence
    INFERRED = "inferred"  # nearest norm named earlier in the text
    NONE = "none"

    @property
    def explicit(self) -> bool:
        return self in {Attribution.FOLLOWING, Attribution.ABBREVIATION}


@dataclass(frozen=True)
class NormCitation:
    norm: str
    article: str
    attribution: Attribution
    sub: str = ""  # «.24.f» of «art. 2.24.f»
    inciso: str = ""
    long_range: bool = False  # «artículos 1 al 40»: only the first article is kept
    norm_raw: str = ""
    raw: str = ""
    offset: int = 0
    claim: str = ""  # the line (or sentence) that carries the citation


class ResolutionStatus(StrEnum):
    RESOLVED = "resolved"
    NONEXISTENT = "nonexistent"
    UNRESOLVABLE = "unresolvable"


@dataclass(frozen=True)
class Resolution:
    status: ResolutionStatus
    reason: str = ""
