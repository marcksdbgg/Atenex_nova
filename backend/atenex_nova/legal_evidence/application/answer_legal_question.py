"""Peruvian legal profile of the generic evidence-answer use case.

The pipeline itself (``atenex_nova.application.evidence_answer``) is corpus-independent; this module
binds it to the validated legal profile: the two legal instruction texts (answer-v2), the legal rewrite template and
the demoted legal document roles (retrieval-lay-v1). No legal endpoint exists or is needed: any Atenex entry point
composes ``AnswerWithEvidence`` with a profile.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from atenex_nova.application.evidence_answer import (
    AnswerSettings,
    AnswerWithEvidence,
    CorpusScorer,
    EvidenceAnswer,
    EvidenceCorpus,
    EvidencePacker,
    EvidenceProfile,
    PassageReranker,
    TextGenerator,
)
from atenex_nova.application.policies.corpus_profiles.legal_pe import LEGAL_PE_PROFILE

__all__ = [
    "LEGAL_PE_PROFILE", "AnswerLegalQuestion", "AnswerSettings", "CorpusScorer", "EvidencePacker", "LegalAnswer",
    "LegalCorpus", "PassageReranker", "TextGenerator",
]

# LEGAL_PE_PROFILE is the registered corpus profile (application/policies/corpus_profiles/legal_pe.py).

LegalCorpus = EvidenceCorpus
LegalAnswer = EvidenceAnswer


@dataclass
class AnswerLegalQuestion(AnswerWithEvidence):
    """``AnswerWithEvidence`` with the legal profile as default (positional order of the earlier signature)."""

    profile: EvidenceProfile = field(default=LEGAL_PE_PROFILE, kw_only=True)
