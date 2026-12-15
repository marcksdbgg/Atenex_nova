"""Use case «draft -> articles»: official article texts as labelled evidence for a contract-v3 answer.

Measured in experiment E3 (``docs/research/derecho/analisis-rag-2026-11-30/experimentos/e3``): the model first
answers the question closed-book; the (norm, article) citations of the question and of that draft are extracted and
resolved against the structural index of the collection; the official text of the resolved articles is handed to
the answer prompt as ``[aN]`` blocks, apart from the ranked passages. It is «generate, then retrieve»: the draft
proposes the legal basis and the index brings its literal text.

The draft is used only for its citations. ``ArticleEvidence`` carries the article texts and a trace, never the
draft, so the answering prompt cannot see what the draft answered (the trace keeps the draft text only when prompts
are stored for audit).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from atenex_nova.domain.ports.structural_index import StructuralIndexReader
from atenex_nova.domain.services.article_segmentation import (
    TITULO_PRELIMINAR_PREFIX,
    clean_article_text,
)
from atenex_nova.domain.services.norm_citation_extraction import NormCitationExtractor
from atenex_nova.domain.services.norm_citation_resolution import resolve_citation
from atenex_nova.domain.services.sentence_citation import OfficialText
from atenex_nova.domain.value_objects.norm_catalog import NormCatalog
from atenex_nova.domain.value_objects.structural_index import (
    IndexedArticle,
    NormSummary,
    ResolutionStatus,
)
from atenex_nova.infrastructure.llm.llm_gateway import (
    LLMGateway,
    supports_effort,
    supports_max_output_tokens,
)
from atenex_nova.shared.logging.logger import get_logger

logger = get_logger(__name__)

DRAFT_VISIBLE_TOKENS = 2048  # visible-answer budget of the draft for gateways without an absolute output cap
UNRESOLVED_TRACE_LIMIT = 20


@dataclass(frozen=True)
class ArticleEvidence:
    """Official texts for the answer prompt, the trace of how they were found and the tokens the draft cost."""

    texts: tuple[OfficialText, ...] = ()
    trace: dict[str, object] = field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0


class ArticleEvidenceProvider(Protocol):
    async def collect(self, question: str, collection_id: str) -> ArticleEvidence: ...


def article_title(norm_name: str, article: str) -> str:
    """Header of an ``[aN]`` block: «Código Civil (D. Leg. 295), artículo 1969»."""
    if article.startswith(TITULO_PRELIMINAR_PREFIX):
        return f"{norm_name}, artículo {article[len(TITULO_PRELIMINAR_PREFIX):]} del Título Preliminar"
    return f"{norm_name}, artículo {article}"


class _CollectionIndex:
    """The structural index of one collection, as the resolver reads it."""

    def __init__(self, index: StructuralIndexReader, collection_id: str) -> None:
        self._index, self._collection_id = index, collection_id

    def summary(self, norm_key: str) -> NormSummary | None:
        return self._index.summary(self._collection_id, norm_key)

    def article(self, norm_key: str, article: str) -> IndexedArticle | None:
        return self._index.article(self._collection_id, norm_key, article)


class DraftArticleEvidence:
    """``ArticleEvidenceProvider`` that drafts closed-book and resolves the cited articles."""

    def __init__(self, generator: LLMGateway, index: StructuralIndexReader, catalog: NormCatalog,
                 draft_template: str, *, draft_effort: str = "high", max_output_tokens: int = 32000,
                 limit: int = 12, max_chars: int = 5000, keep_draft: bool = False) -> None:
        if "{question}" not in draft_template:
            raise ValueError("the draft template needs a {question} placeholder")
        self._generator, self._index, self._catalog = generator, index, catalog
        self._extractor = NormCitationExtractor(catalog)
        self._template, self._effort, self._max_output_tokens = draft_template, draft_effort, max_output_tokens
        self._limit, self._max_chars, self._keep_draft = limit, max_chars, keep_draft

    async def collect(self, question: str, collection_id: str) -> ArticleEvidence:
        if not await asyncio.to_thread(self._index.norm_keys, collection_id):
            # nothing could resolve: do not pay for a draft
            return ArticleEvidence(trace={"status": "no_structural_index"})
        draft_text, draft_trace, prompt_tokens, completion_tokens = await self._draft(question)
        texts, trace = await asyncio.to_thread(self._resolve, question, draft_text, collection_id)
        trace["status"] = "ok" if draft_text is not None else "draft_failed"
        trace["draft"] = draft_trace
        if self._keep_draft and draft_text is not None:
            trace["draft_text"] = draft_text
        return ArticleEvidence(tuple(texts), trace, prompt_tokens, completion_tokens)

    async def _draft(self, question: str) -> tuple[str | None, dict[str, object], int, int]:
        """Closed-book draft of the same question. A failed draft is not fatal: the question's own citations remain."""
        extra: dict[str, Any] = {}
        if supports_effort(self._generator):
            extra["effort"] = self._effort
        if supports_max_output_tokens(self._generator):
            extra["max_output_tokens"] = self._max_output_tokens
        trace: dict[str, object] = {"effort": extra.get("effort")}
        try:
            result: Any = await self._generator.generate(self._template.replace("{question}", question),
                                                         max_tokens=DRAFT_VISIBLE_TOKENS, temperature=0.0, **extra)
        except Exception as exc:  # the answer must not fail because the optional draft failed
            logger.warning("Closed-book draft unavailable: %s", type(exc).__name__)
            trace["error"] = type(exc).__name__
            return None, trace, 0, 0
        if isinstance(result, str):
            return (result or None), trace, 0, 0
        prompt_tokens, completion_tokens = int(result.prompt_tokens or 0), int(result.completion_tokens or 0)
        trace.update(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                     thinking_tokens=getattr(result, "thinking_tokens", None))
        return (result.text or None), trace, prompt_tokens, completion_tokens

    def _resolve(self, question: str, draft_text: str | None,
                 collection_id: str) -> tuple[list[OfficialText], dict[str, object]]:
        """Citations of the question, then of the draft, in order of first appearance (the E3 order)."""
        lookup = _CollectionIndex(self._index, collection_id)
        sources: Sequence[tuple[str, str | None]] = (("question", question), ("draft", draft_text))
        seen: set[tuple[str, str]] = set()
        texts: list[OfficialText] = []
        articles: list[dict[str, object]] = []
        unresolved: list[dict[str, object]] = []
        counts: dict[str, int] = {}
        for source, text in sources:
            citations = self._extractor.extract(text) if text else []
            counts[source] = len(citations)
            for citation in citations:
                key = (citation.norm, citation.article)
                if key in seen or len(texts) >= self._limit:
                    continue
                resolution, article = resolve_citation(citation, self._catalog, lookup)
                if resolution.status is not ResolutionStatus.RESOLVED or article is None:
                    if len(unresolved) < UNRESOLVED_TRACE_LIMIT:
                        unresolved.append({"norm": citation.norm, "article": citation.article, "source": source,
                                           "status": resolution.status.value, "reason": resolution.reason})
                    continue
                seen.add(key)
                cleaned = clean_article_text(article.text)
                summary = lookup.summary(citation.norm)
                title = article_title(self._catalog.name(citation.norm), citation.article)
                texts.append(OfficialText(title, cleaned[:self._max_chars]))
                articles.append({"alias": f"a{len(texts)}", "norm": citation.norm, "article": citation.article,
                                 "title": title, "source": source, "attribution": citation.attribution.value,
                                 "chars": min(len(cleaned), self._max_chars),
                                 "truncated": len(cleaned) > self._max_chars,
                                 "repealed_in_block": article.repealed_in_block,
                                 "document_id": summary.document_id if summary else None})
        return texts, {"citations": counts, "articles": articles, "unresolved": unresolved}
