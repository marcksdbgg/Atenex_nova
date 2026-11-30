"""Corpus profile of the evidence pipeline: instruction texts, rewrite template and secondary source roles."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from atenex_nova.domain.services.sentence_citation import AnswerContract


@dataclass(frozen=True)
class EvidenceProfile:
    """Corpus-specific texts and metadata the generic pipeline needs."""

    name: str
    instructions: Mapping[AnswerContract, str]
    rewrite_template: str
    demoted_roles: Collection[str] = frozenset()

    def __post_init__(self) -> None:
        if set(self.instructions) != set(AnswerContract):
            raise ValueError("a profile needs one instruction per answer contract")
        if "{question}" not in self.rewrite_template:
            raise ValueError("the rewrite template needs a {question} placeholder")
