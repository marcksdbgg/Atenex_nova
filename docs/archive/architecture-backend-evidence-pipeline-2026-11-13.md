# Backend architecture — evidence pipeline for any corpus (Historical, archived 2026-11-14)

Estado: **Historical**. Sección de [architecture-backend.md](../architecture-backend.md) sustituida el 2026-11-14 por
"Evidence pipeline in the chat path (2026-11-14)", cuando el reranker enchufable, la evidencia de pasajes completos
según la ventana, el contrato v2 completo, las citas literales en la API/UI y el rol de fuente en la ingesta entraron
en la ruta de chat. Las rutas relativas del texto original apuntan a `docs/`.

Texto original:

### Evidence pipeline for any corpus (2026-11-13)

Status: **Implemented**. Module map:
[architecture/atenex-modulos.svg](../architecture/atenex-modulos.svg); the source is
`architecture/atenex-modulos.tex`.

The improvements validated on the Peruvian legal corpus are corpus-independent modules. They
are composed by every entry point; there is no legal endpoint.

| Stage | Module | What it adds | Switch (default off) |
|---|---|---|---|
| Query variants | `retrieval_orchestrator._generative_rewrite_variant` + `domain/services/evidence_ranking.rewrite_request` | One vocabulary rewrite from the profile template, RRF-fused with the typed query. The reranker still scores the typed query. | `ATENEX_RETRIEVAL_GENERATIVE_REWRITE` |
| Post-rerank | `retrieval_orchestrator._post_process_hits` + `deduplicate`, `apply_role_prior` | Near-duplicate removal (5-shingle Jaccard), then secondary source roles moved 5 ranks down | `ATENEX_RETRIEVAL_NEAR_DUPLICATE_JACCARD`, `ATENEX_RETRIEVAL_DEMOTED_SOURCE_ROLES` |
| Packing | `domain/services/evidence_packing.GreedyTokenPacker` | Greedy whole-window packing, counted on the rendered evidence block | used by `application/evidence_answer` |
| Evidence budget | `domain/services/context_budget`, `evidence_packing.WindowSizedPacker`, `application/evidence_answer.window_sized_packer`, `infrastructure/llm/model_limits` | Budget = (context window − reserved answer − prompt without evidence) × 0.85, optional cost cap. The window comes from configuration, the provider (Anthropic Models API) or a dated model table; for Ollama it is `num_ctx`, which is now also sent by `OllamaAdapter`. Documentary path: route caps on item count are lifted | `ATENEX_EVIDENCE_BUDGET=window` (evidence path), `ATENEX_EVIDENCE_BUDGET_MODE=window` + `ATENEX_LLM_CONTEXT_TOKENS`, `ATENEX_EVIDENCE_MAX_TOKENS` (documentary path) |
| Answer contract | `domain/services/sentence_citation` + `answer_orchestrator._generate_with_sentence_ids` | Numbered sentences in. Atenex copies literal quotes; unknown ids give no marker | `ATENEX_ANSWER_CITATION_CONTRACT=sentence_ids` |
| Reranker plugin | `application/passage_rerankers` (`TwoStagePassageReranker`, `PoolOrderReranker`), `infrastructure/rerankers/cross_encoder` | Any Hugging Face cross-encoder behind the `PassageReranker` port; `two_stage` re-sorts the top 30 of a fast student with a second model (AJ-09: recall .875 vs .868, latency −48 %; evidence level only). Over-length inputs are rejected, not truncated | `ATENEX_PASSAGE_RERANKER` (`none`, `cross_encoder`, `two_stage`), `ATENEX_PASSAGE_RERANKER_*` |
| Verification | `domain/services/answer_verification`, `domain/services/claim_quote_guard`, `application/claim_support_judge`, `evidence_answer.verify()` + sentence-id path of `answer_orchestrator` | Citation anchoring (no digit regrouping), strong-numeric guard, discrepancy candidates, sufficiency signal → `answer` / `qualified` / `abstain`. Measured (AJ-06): false abstention 0/36 and 0/30; it does not detect insufficiency by itself (21/40). The LLM claim-support judge stays off (precision .40) | `ATENEX_ANSWER_VERIFICATION` (`off`, `report`, `enforce`), `ATENEX_ANSWER_VERIFICATION_MIN_ANCHORED_RATIO` |
| Corpus profile | `domain/value_objects/evidence_profile`, `application/policies/evidence_profiles` | Instructions, rewrite template, demoted roles | `ATENEX_EVIDENCE_PROFILE` (`generic-es`, `legal-pe`) |
| Generation | `infrastructure/llm/anthropic_adapter`, `gateway_factory` | Anthropic Messages next to Ollama, llama.cpp and OpenAI-compatible | `ATENEX_LLM_BACKEND=anthropic`, `ATENEX_LLM_EFFORT` |

Only `legal-pe` is validated (answer-v2, retrieval-lay-v1, rewrite variance). `generic-es`
must be measured on its own corpus before it is relied on.

`metadata.source_role` is read by the role prior. Populating it from document metadata at
ingestion is **Planned**; without it the prior leaves the order unchanged.

The sentence-id path skips the marker-repair retry. The rendered marker prose still goes
through binding, claim audit, LLM verification and strict mode.

Why the budget follows the window: in `experiments/chat-vs-atenex-v1` the fixed 3,000-token pack held the complete
gold evidence for 7/12 questions; Atenex with Opus was right 7/7 with it and 0/5 without it. Sized to the window, the
same lists give 8/12 complete packs at qwen3:8b `num_ctx` 8,192 and 10/12 with claude-opus-5-5 (whole 100-candidate
pool, ≈36k tokens); the remaining two are retrieval misses (`chat-vs-atenex-v2/analysis/coverage-by-window.json`).
The answer-level effect is measured in `chat-vs-atenex-v2`. On an 8 GB GPU qwen3:8b holds `num_ctx` 16,384; at
32,768 Ollama offloads 46 % to the CPU (2 tokens/s).

Tests: `tests/unit/test_evidence_pipeline_generic.py` (9), `tests/unit/test_context_budget.py` (10) and the legal
profile tests. The
experiments' equivalence after generalization is **Verified**
(`experiments/integration-v2/equivalence-after-generalization.json`).

