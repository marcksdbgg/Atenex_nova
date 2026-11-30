"""Chat-path settings of the ``legal-pe`` research configuration (Peruvian legal corpus).

The product default reranker is the generic ``BAAI/bge-reranker-v2-m3``. The fine-tuned legal BGE used by the
validated runs (AJ-09/AJ-10: ``pilot240-neural-rank-ft-bge-seed419-v3``, epoch 8; 1,024-token pairs, batch 4,
over-long pairs cut with ``only_second``) is used only when configured, e.g. with these environment values in
``backend/.env`` (the checkpoint stays where the experiments trained it; it is not copied into this repository)::

    ATENEX_PIPELINE_PRESET=recommended
    ATENEX_EVIDENCE_PROFILE=legal-pe
    ATENEX_PASSAGE_RERANKER_MODEL=<LEGAL_PE_RERANKER_CHECKPOINT>
    ATENEX_PASSAGE_RERANKER_BATCH_SIZE=4

``legal_pe_environment()`` returns exactly those values.
"""

from __future__ import annotations

LEGAL_PE_RERANKER_CHECKPOINT = (
    "/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/"
    "pilot240-neural-rank-ft-bge-seed419-v3/checkpoint-epoch-08"
)


def legal_pe_environment(checkpoint: str = LEGAL_PE_RERANKER_CHECKPOINT) -> dict[str, str]:
    """``ATENEX_*`` values that select the legal profile and the fine-tuned reranker on the chat path."""
    return {
        "ATENEX_PIPELINE_PRESET": "recommended",
        "ATENEX_EVIDENCE_PROFILE": "legal-pe",
        "ATENEX_PASSAGE_RERANKER_MODEL": checkpoint,
        "ATENEX_PASSAGE_RERANKER_MAX_LENGTH": "1024",
        "ATENEX_PASSAGE_RERANKER_BATCH_SIZE": "4",
    }
