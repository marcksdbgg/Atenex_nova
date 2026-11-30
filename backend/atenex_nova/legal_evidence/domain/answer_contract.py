"""Legal profile of the sentence-id answer contract (Peruvian legal corpus).

The mechanism (sentence splitting, prompt rendering, quote reconstruction) is corpus-independent and lives in
``atenex_nova.domain.services.sentence_citation``; this module only supplies the two validated legal instruction texts
and keeps the original call signatures used by the experiments (``build_prompt(contract, question, passages)``).
Behaviour is byte-identical to the frozen experiment code (``sentence_splitter.py``, ``answer_v2.py``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from atenex_nova.application.policies.corpus_profiles.legal_pe import (  # corpus data, same objects
    INSTRUCTION_V1,
    INSTRUCTION_V2,
    INSTRUCTIONS,
)
from atenex_nova.domain.services.sentence_citation import (
    MISSING_SENTENCE,
    NO_SENTENCE_IDS,
    SENTENCE_MIN_CHARS,
    AnswerContract,
    EvidencePassage,
    IndexedPassage,
    build_citations,
    build_response,
    index_passages,
    render_v1,
    render_v2,
    sentence_spans,
)
from atenex_nova.domain.services.sentence_citation import build_prompt as _build_prompt
from atenex_nova.legal_evidence.domain.models import LegalPassage

__all__ = [
    "INSTRUCTIONS", "INSTRUCTION_V1", "INSTRUCTION_V2", "MISSING_SENTENCE", "NO_SENTENCE_IDS", "SENTENCE_MIN_CHARS",
    "AnswerContract", "ContractPassage", "IndexedPassage", "build_citations", "build_prompt", "build_response",
    "index_passages", "render_v1", "render_v2", "sentence_spans",
]


@dataclass(frozen=True)
class ContractPassage(EvidencePassage):
    """A packed legal passage as the answer prompt shows it."""

    @classmethod
    def from_legal_passage(cls, passage: LegalPassage) -> ContractPassage:
        return cls(passage.id, passage.text, passage.version.source_sha256, passage.page_start, passage.page_end)


def build_prompt(contract: AnswerContract, question: str,
                 passages: Sequence[EvidencePassage]) -> tuple[str, list[IndexedPassage]]:
    """Legal prompt for ``contract`` and the passage index needed to rebuild citations (empty for v1)."""
    return _build_prompt(contract, question, passages, instruction=INSTRUCTIONS[contract])
