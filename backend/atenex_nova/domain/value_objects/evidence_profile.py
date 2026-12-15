"""Corpus profile of the evidence pipeline: instruction texts, rewrite template and secondary source roles."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from atenex_nova.domain.services.sentence_citation import AnswerContract
from atenex_nova.domain.value_objects.norm_catalog import NormCatalog


@dataclass(frozen=True)
class EvidenceProfile:
    """Corpus-specific texts and metadata the generic pipeline needs."""

    name: str
    instructions: Mapping[AnswerContract, str]
    rewrite_template: str
    demoted_roles: Collection[str] = frozenset()
    # Structural article evidence (contract v3): a closed-book draft proposes (norm, article) citations and the
    # structural index supplies their official text. Both are needed; a profile without them never uses the flow.
    draft_template: str | None = None
    norm_catalog: NormCatalog | None = None

    def __post_init__(self) -> None:
        if set(self.instructions) != set(AnswerContract):
            raise ValueError("a profile needs one instruction per answer contract")
        if "{question}" not in self.rewrite_template:
            raise ValueError("the rewrite template needs a {question} placeholder")
        if self.draft_template is not None and "{question}" not in self.draft_template:
            raise ValueError("the draft template needs a {question} placeholder")

    @property
    def supports_article_evidence(self) -> bool:
        return self.draft_template is not None and self.norm_catalog is not None
