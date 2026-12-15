"""Use case: build the structural index (norm, article) of a collection from the text of its normative documents.

The segmenter and the catalogue are pure domain; this service only binds them to the index port. The text is supplied
by the caller (``backend/scripts/build_structural_index.py`` reads text files): the ingestion pipeline does not build
this index yet, because the Docling path moves article headings out of the node text (audit finding 6).
"""

from __future__ import annotations

from dataclasses import dataclass

from atenex_nova.domain.ports.structural_index import StructuralIndexPort
from atenex_nova.domain.services.article_segmentation import NormSegmentation, segment_articles
from atenex_nova.domain.services.norm_citation_extraction import NormCitationExtractor
from atenex_nova.domain.value_objects.norm_catalog import NormCatalog
from atenex_nova.domain.value_objects.structural_index import IndexedArticle, NormSummary


@dataclass(frozen=True)
class IndexedNorm:
    summary: NormSummary
    segmentation: NormSegmentation


class StructuralIndexBuilder:
    def __init__(self, index: StructuralIndexPort, catalog: NormCatalog) -> None:
        self._index, self._catalog = index, catalog
        self._extractor = NormCitationExtractor(catalog)

    def identify_norm(self, title: str) -> str | None:
        """The first catalogued norm a document title names («Código Civil (D. Leg. 295)» -> ``CC``), if any."""
        mentions = [m.key for m in self._extractor.norm_mentions(title)
                    if m.key in self._catalog.names and not m.modifier]
        return mentions[0] if mentions else None

    def index_norm(self, collection_id: str, norm_key: str, text: str, *, document_id: str | None = None,
                   segment_index: int | None = None, keep_better: bool = False) -> IndexedNorm | None:
        """Segment ``text`` as norm ``norm_key`` and store it (``None`` when the text has no article heading).

        ``keep_better``: when the collection already indexes this norm from another document, replace it only if the
        new segmentation is better (complete beats incomplete, then more articles), as E4 chose among candidates.
        """
        if norm_key not in self._catalog.names:
            raise ValueError(f"norm {norm_key!r} is not in the catalogue")
        segmentation = segment_articles(text, is_regulation=norm_key in self._catalog.regulation_keys,
                                        segment_index=segment_index)
        if segmentation is None:
            return None
        summary = NormSummary(
            norm_key=norm_key, name=self._catalog.name(norm_key), document_id=document_id,
            n_articles=len(segmentation.articles), max_article=segmentation.max_article,
            complete=segmentation.complete, coverage=segmentation.coverage, tp_articles=segmentation.tp_articles,
            suffix_mentions=segmentation.suffix_mentions)
        if keep_better:
            current = self._index.summary(collection_id, norm_key)
            if current is not None and (current.complete, current.n_articles) >= (summary.complete,
                                                                                  summary.n_articles):
                return None
        articles = [IndexedArticle(norm_key, span.article, text[span.start:span.end], span.start, span.end,
                                   span.versions, span.repealed_in_block) for span in segmentation.articles]
        self._index.replace_norm(collection_id, summary, articles)
        return IndexedNorm(summary, segmentation)
