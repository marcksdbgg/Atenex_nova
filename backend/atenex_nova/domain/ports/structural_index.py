"""Domain port: structural index ``(collection, norm, article) -> official article text``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from atenex_nova.domain.value_objects.structural_index import IndexedArticle, NormSummary


class StructuralIndexReader(Protocol):
    def norm_keys(self, collection_id: str) -> tuple[str, ...]:
        """Norms indexed for the collection (empty when it has no structural index)."""
        ...

    def summary(self, collection_id: str, norm_key: str) -> NormSummary | None: ...

    def article(self, collection_id: str, norm_key: str, article: str) -> IndexedArticle | None: ...


class StructuralIndexPort(StructuralIndexReader, Protocol):
    def replace_norm(self, collection_id: str, summary: NormSummary, articles: Sequence[IndexedArticle]) -> None:
        """Store one norm of a collection, replacing whatever was indexed for it before (atomically)."""
        ...
