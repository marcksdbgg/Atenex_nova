# Plan de la versión final de Atenex (2026-11-14)

Estado: **Planned**. Generado por un análisis de solo lectura del checkout; el código actual es la autoridad.

## Atenex clean-up and alignment plan (read-only; nothing was modified)

The production chat path already contains four of the five winning pieces, all behind flags that are off by default. The fifth, the pluggable reranker, can only be reached from experiments. But the production versions of retrieval, packing and the answer contract are not the configuration that scored 29/30. They are narrower, so switching the flags on would not reproduce that result. Fixing this needs focused changes in about six files plus a settings preset, not a rewrite.

Baseline: `backend/tests/unit` passes, 532 tests, run with `-p no:cacheprovider`. 107 uncommitted paths exist, and `git stash list` shows `stash@{0}` ("codex: respaldo previo a alineacion origin 2026-09-09").

**The local app cannot start right now.** The runbook starts uvicorn from `backend/`, where `backend/.env` is read. Loading `Settings()` from that directory fails with a `ValidationError`:
- `ATENEX_LLM_BACKEND=gemini` is not an allowed value (`settings.py:81`).
- 8 keys are rejected as `extra_forbidden`: `ATENEX_GEMINI_THINKING_*`, `ATENEX_RERANKER_ISOLATED_CUDA`, `ATENEX_RERANKER_SUBPROCESS_TIMEOUT`, `ATENEX_RERANKER_RELEASE_FOR_GENERATION`, `ATENEX_RERANKER_UNLOAD_OLLAMA_BEFORE_CUDA`, `ATENEX_RERANKER_MANAGED_OLLAMA_URLS`, `ATENEX_EMBEDDING_QUERY_KEEP_ALIVE`.

Those features only exist in `stash@{0}`. Tests are unaffected because they run from the repo root.

One correction to the brief: `evaluate_legal_evidence.py` is in the untracked root `scripts/` folder, not in `backend/scripts/`.

---

## 1. End-to-end map of the real request flow

### Ingestion (upload → worker → SQLite/Qdrant)
- **Upload API**
  - `presentation/api/routers/collections.py:305-391` `upload_document` takes the form fields `collection_path`, `display_title` and `import_session_id`; there is no metadata or role field.
  - Local import is at `:394-436`, folder import at `:439-491`, and import sessions in `application/services/import_session_service.py:123-200`.
- **Registration**
  - `application/services/document_service.py:21-57` creates the `Document` and a `PARSE_DOCUMENT` job.
  - Neither `domain/entities/document.py:13-34` nor `DocumentModel` (`infrastructure/db/models/tables.py:21-35`) has a metadata or `source_role` field.
- **Worker**
  - Handlers are registered in `workers/main.py:53-112`; jobs are polled in `workers/runner.py:38-93`.
  - Parse: `workers/jobs/ingestion_job.py:145-309` (Docling at `:281-282`).
  - Normalize: `ingestion_job.py:316-375`, including language detection.
- **Chunking**
  - `workers/jobs/mem_builder_job.py:168-229` calls `build_document_chunks` (`:32-165`): structural chunks of 400–800 tokens with overlap 80 (`settings.py:134-136`).
- **Embeddings and publication** (`mem_builder_job.py:235-411`)
  - Embeddings come from EmbeddingGemma, with a "Sección:" heading prefix (`:280-293`).
  - `IngestionOrchestrator.index_nodes` writes PurePy/TurboVec candidates (`:296-307`).
  - `chunk.metadata` is updated in SQL (`:348-357`).
  - The Qdrant payload is written at `:361-379` with these keys: `document_id`, `chunk_id`, `title`, `text`, `summary`, `page_numbers`, `heading_path`, `bboxes`, `embedding_contract`, sparse fields.
  - Propositions and summaries are enriched in `workers/jobs/memory_enrichment_job.py`, with payloads at `:587`, `:860` and `:1173`.
- **Where `source_role` could be set**
  - Best place: on the document row. Retrieval re-reads published chunks from SQL in `_validate_published_hits` (`retrieval_orchestrator.py:666`), merges `chunk.metadata_json` (`~:813-818`), and already loads the documents.
  - Setting the role per document at validation time covers chunks, propositions and summaries, needs no Qdrant backfill or re-embedding, and does not change `embedding_contract_fingerprint` (`settings.py:236-253`).

### Retrieval
- **Entry**
  - `presentation/api/routers/queries.py:135-220` → `AnswerService.answer` (`application/services/answer_service.py:94-177`, loads the last 5 chat messages) → `QueryService.search_only` (`application/services/query_service.py:27-43`, conversation contextualization) → `RetrievalOrchestrator.search` (`application/orchestrators/retrieval_orchestrator.py:143-664`).
- **Steps inside `search`**
  - Routing and intent: `:160-205`.
  - Query variants from `MultiQueryRetrievalPolicy`: `:206-211`.
  - Generative rewrite variant, if enabled: `:212-215` and `:1848-1865`.
  - If Qdrant is down, only one variant runs, so the rewrite is silently dropped: `:217-219`.
  - Per layer, for each variant: dense search with limit 40 plus sparse search with limit 40 (chunks `:306/329`, `_score_chunks :1090-1265`, Qdrant calls `:1162`, `:1185`), then propositions `:377/400`, summaries `:437/460`, visual `:485`, graph expansion `:498-582`.
- **Publication validation**
  - `:584-590`. Chunk snippets are replaced by a query-centred excerpt of at most 520 characters (`_best_chunk_excerpt :2017-2051`); Qdrant hits start as `text[:320]` (`:1920`).
  - The full chunk text is kept only in `metadata["source_text"]`.

### Reranking (production)
- `_rank_hits :1806-1821` → `_rerank_hits :1785-1804`. This uses `RerankerAdapter` (`infrastructure/embeddings/reranker_adapter.py:15-164`): a sentence-transformers `CrossEncoder` with `max_length=512` (it truncates), fp16, scoring `title + excerpt` against `query.retrieval_query`.
- The reranker score is blended with heuristics (`_apply_heuristic_scores :1759-1783`): `+0.1×fused`, `+0.2×overlap`, phrase/contradiction/heading bonuses, times route source weights.
- The list is cut to `_result_limit(route)`, which is 8–20 hits (`:2155-2164`).
- Optional post-processing (`_post_process_hits :1826-1846`): near-duplicate removal on `title + snippet`, and a role prior that reads `metadata["source_role"]` and only `settings.retrieval_demoted_source_roles`. The demoted roles of the selected profile are ignored here.

### Packing
- `retrieval_orchestrator.py:640-662` → `ContextPackingPolicy.build` (`application/policies/context_packing_policy.py:36-119`).
- With `evidence_budget_mode=window`, the budget comes from `infrastructure/llm/model_limits.py:97-103` (`settings_context_limits :78-94`, `domain/services/context_budget.py`).
- Even in window mode the pack is capped at the 8–20 ranked hits. The per-source-type cap (`:219-225`) still applies, and tokens are estimated by word count of the excerpt (`:161-166`).

### Generation
- `AnswerOrchestrator.compose` (`application/orchestrators/answer_orchestrator.py:165-357`).
- The prompt is trimmed for chat history with a hard-coded 8000-token limit (`:178-181`).
- With `answer_citation_contract=sentence_ids` and no staged-synthesis plan, it calls `_generate_with_sentence_ids :419-462`:
  - Passages are `EvidencePassage(index, item.snippet, document_id, page, page)`, i.e. the 320–520 character excerpts.
  - The prompt comes from `domain/services/sentence_citation.build_prompt` and the generator (`_generate_with_limits :721-744`) runs with `max_tokens=1536`.
  - There is no JSON-schema structured output: `AnthropicAdapter.generate` (`infrastructure/llm/anthropic_adapter.py:120-131`) never passes `RESPONSE_SCHEMAS`.
  - Chat history is dropped.
  - The response is rebuilt into prose with `[n]` markers (`_render_sentence_draft :489-506`).
- Otherwise the legacy marker prompts from `prompts/*.md` are used (`_generate_for_plan :508`).
- The generator is built at `:1250-1266`, which duplicates `infrastructure/llm/gateway_factory.py:11-22`.

### Verification
- Generic verification (`domain/services/answer_verification.py`) runs inside `_generate_with_sentence_ids :437-452` when `answer_verification` is `report` or `enforce`. Its result is stored only in `evidence_trace.sentence_citations.verification`.
- The semantic judge (`application/claim_support_judge.py`) is not wired anywhere in production.
- The legacy lexical `_verify :1134-1248` (plus the optional LLM check at `:1268`) still decides `verdict`, `grounding_score` and `issues`, and those are what the UI shows.

### API response
- `queries.py:167-220`, with an identical mapping in `routers/answers.py:24-78` (`presentation/api/mappers/` is empty).
- `CitationResponse` (`presentation/api/dto/schemas.py:254-266`) is built by `_bind_citations :907-936`. Its `snippet` is `item.snippet[:240]` (`:929`), the excerpt and not the literal quote; there is no quote, claim or anchor field.
- Literal quotes exist only inside the raw `evidence_trace.sentence_citations` (`:333`).

### Frontend
- `frontend/src/services/api.ts:282-288` `answerQuery` → `pages/Pages.tsx:2875-2884` → `mapAnswerResultToTurn :303-325`.
- `CitationSidebar` (`components/CitationSidebar.tsx:79`) renders `citation.snippet` under the heading "Citas exactas devueltas por el generador".
- Also rendered: `EvidenceCard` (`Pages.tsx:3133`), `PageViewer :3147`, `AnswerPanel :3242` (verdict through `components/answerTrust.ts`), and the raw `evidence_trace` as JSON in "Detalles técnicos" (`Pages.tsx:3270-3272`).
- The types (`frontend/src/types/api.ts:211-223`, `252-275`) have no quote, claims or verification fields.

### Which winning pieces the frontend chat flow can reach today
| Piece | Reachable from chat? | Gap compared with the validated configuration |
|---|---|---|
| 1. Hybrid + generative rewrite, near-duplicates, role prior | Yes, via settings (off by default) | The role prior never fires because nothing populates `source_role`. Profile roles are ignored. Near-duplicate check runs on excerpts. The rewrite is dropped when Qdrant is down. |
| 2. Pluggable reranker (`PassageReranker`, `two_stage`) | **No.** Only experiments and tests call it; nothing calls `passage_reranker_from_settings`. A fine-tuned BGE can be loaded through `ATENEX_RERANKER_PATH`, but only via the truncating, heuristic-blended `RerankerAdapter`. | `ATENEX_PASSAGE_RERANKER*` are not `Settings` fields, so putting them in `.env` makes `Settings()` fail. |
| 3. Window-sized evidence budget | Yes, via settings | Capped at 8–20 excerpts, so the window can never fill. The validated run used 100 full passages. |
| 4. Answer contract v2 (sentence ids) | Yes, via settings | Uses excerpts instead of full passages, no structured output, ignores chat history, and quotes never reach the API or UI. |
| 5. Generic verification | Yes (report/enforce) | Not reflected in `verdict` or the UI; the semantic judge is not wired. |

The evidence path (`application/evidence_answer.py`, `AnswerWithEvidence` over an in-memory `EvidenceCorpus`) has no HTTP entry point. `/legal-sources` only reads passages and locates citations. That path is what the 29/30 run used: `experiments/aj10-closure-v4/code/run_atenex_v4.py` and `run_reserved_pe.py` imported the live repo with Q5 rewrite (Opus, effort low), BGE-FT reranker, pool 100, v2 contract, window budget, and Opus at effort medium with a JSON schema.

---

## 2. Legal-specific and experiment residue in the product tree

| Item | Evidence | Who depends on it | Classification |
|---|---|---|---|
| `tmp-audit-debug/` (44K, ignored by git) | One stray upload plus `source.txt`; referenced nowhere | Nobody | **Delete** |
| Root `storage/` (empty folders) | `STORAGE_ROOT` points to `backend/storage` (`settings.py:15`) | Nobody | **Delete** |
| `backend/test_docling.py`, `test_reranker.py`, `test_splade.py`, `test_out.json`, `test_sample.md`, `update_mem_enrichment.py`, `update_orchestrator.py` (tracked, commit ef00d05) | One-off scripts with `g:/` Windows paths; outside pytest `testpaths` | Nobody | **Delete** (git rm) |
| `backend/scratch/` (ignored) | Ad-hoc database fix/inspect scripts | Nobody | **Delete** or move to research |
| `backend/backups/*.db` (2.6G), `backend/storage/backups/*.db` (2.6G) | Old SQLite snapshots | Nobody in code | **Delete, owner's call** (irreversible) |
| Qdrant: 631 `collection_<uuid>` while SQLite has 1 collection | About 630 orphans from earlier runs; `backend/scripts/diagnose_qdrant_orphans.py` exists | Nobody | **Delete orphans** with owner confirmation |
| Qdrant: 6 `atenex_legal_aj04_*` | Joint legal publications | aj04, aj11 live probes; `legal_evidence/live_app.py` | **Keep** |
| Qdrant: 479 `atenex_repo_*` generations | Repo Context sidecar | Repo Context | Out of scope; garbage-collect only with its own tooling |
| SQLite history: 67 queries, 43 answers, 239 citations, 24,535 jobs, 3 evaluation runs | Earlier runs (immutable read) | UI history | **Optional purge, owner's call**. Keep the 2,010-document collection. |
| Root `scripts/` (157 `*legal*` scripts plus `scripts/tests` with about 117 files, all untracked) | Legal research tooling; 34 import `atenex_nova.legal_evidence.*` and `quote_anchor` | About 60 experiment folders put `REPO/'scripts'` on `sys.path` (aj04, aj05, aj06-aj07, aj11, answer-v2, dev28-*, e0-*, pilot240-*) | **Archive or move** to the research repo with a `scripts → …` symlink. Owner decision. |
| `atenex_nova/legal_evidence/` (about 2,900 lines: models, json_inventory, file_generation_store, joint_publication, temporal_resolution, …) | Legal corpus identities and publication | 15 `tests/unit/test_legal_*.py`, `tests/integration/test_legal_sources_full_app.py`, root scripts, and experiments importing the live repo (aj03-aj07-v2, aj03, aj04, aj06-aj07, aj11, chat-vs-atenex-v1/v2, e0-cpp268-bge-candidates-v1, evidence-assessment-pilot02-v1, integration-v1, pilot240-hybrid-retrieval-v1, pilot240-retrieval-preparation-v1, retrieval-lay-v1-rewrite-variance, pilot240-frozen-entry-runtime-v1..v4). About 100 other experiments use frozen `code/backend` copies and are unaffected. | **Keep in place as a research extension.** Product code must no longer import it; enforce with a boundary test. |
| `legal_evidence/domain/answer_contract.py`, `domain/retrieval_policy.py`, `application/answer_legal_question.py`, `infrastructure/ollama_generator.py` | Already thin shims over generic modules, keeping the original signatures | chat-vs-atenex-v1/v2, integration-v1, retrieval-lay-v1-rewrite-variance, `test_legal_answer_*`, `test_legal_retrieval_policy` | **Keep as shims.** Move the legal-pe texts out (next row). |
| `get_profile("legal-pe")` imports `legal_evidence` (`application/policies/evidence_profiles.py:60-62`) | Product → legal dependency | aj09, aj10-v2/v3/v4 call `get_profile` | **Turn into a corpus profile.** Move the texts to a neutral profile registry (e.g. `application/policies/corpus_profiles/legal_pe.py` or data files). `legal_evidence` re-exports them byte-identical. |
| `settings.evidence_profile: Literal["generic-es","legal-pe"]` (`settings.py:93`) | Legal name in the core settings type | Tests | **Config:** a string validated against the profile registry |
| `presentation/api/routers/legal_sources.py` included in `main.create_app` (`main.py:10,20,38,69`) | Legal endpoint in the generic app; returns 503 when not configured | `test_legal_sources_api.py`, `test_legal_sources_locator_api.py`, `test_legal_joint_publication.py`, integration test, `test_openapi_documentation_contract.py` (routes must match `docs/api-endpoints.md:77-87`), aj06-aj07 (imports `create_router`), aj04 `run_api_probe.py:282-291` (expects 503 from default `main:app`) | **Move** the router to `legal_evidence/presentation/` and compose it only in `legal_evidence/live_app.py`. Keep a re-export shim at the old module path. Remove the doc rows in the same step. aj04 cost is described in Step 7. |
| `application/evidence_answer.py`, `passage_rerankers.py`, `infrastructure/rerankers/` | Generic in-memory evaluation use case, but configured from `os.environ` (`evidence_answer.py:331-351`, `passage_rerankers.py:43-77`), including `ATENEX_LEGAL_*` fallback names | aj09, aj10-v2/v3/v4, aj11, aj03-aj07-v2, chat-vs-atenex-v2; `test_passage_rerankers`, `test_evidence_pipeline_generic`, `test_context_budget`, `test_answer_verification` | **Keep (generic).** Name it the offline evaluation use case. Add `from_settings`, keep `from_environment`. |
| Domain services: `sentence_citation`, `quote_anchor`, `evidence_ranking`, `evidence_packing`, `context_budget`, `answer_verification`, `claim_quote_guard`; LLM adapters; `model_limits` | Generic. The abbreviation list in `sentence_citation.py:41-43` is Spanish/legal language data. | Heavily imported by experiments (`quote_anchor` alone in about 286 statements) | **Keep, with frozen signatures.** Never change byte output of existing calls. |
| `AnswerOrchestrator._build_generator` (`:1250-1266`) | Duplicates `gateway_factory` | `test_openai_compatible_adapter` | **Replace** with `build_llm_gateway` |
| Docs: `docs/api-endpoints.md:77-110`, `architecture-backend.md:29-110, 113-144, 442-470`, `plan-atenex-juridico.md`, `docs/research/` (1.6M), `docs/archive/legal-progress-before-*` (32 untracked folders), `docs/archive/architecture-2026-11-13/` | Legal plans and evidence mixed into product docs | Owner's documentation history | **Archive or move** to the research repo. Keep only the "validated on legal corpus" claims in `baseline.md` and `architecture-backend.md`. |
| `backend/.env` (ignored, contains secrets) | Points at a backend that does not exist in this checkout | Local runtime | **Owner decision** (question 1). Add a secret-free `backend/.env.example`. |

---

## 3. Step-by-step implementation plan (tests stay green after each step)

Command for every step:

```
LD_LIBRARY_PATH=/mnt/ssd/Atenex/Atenex_nova/backend/.venv-context-runtime/usr/lib PYTHONPATH=backend /mnt/ssd/Atenex/Atenex_nova/backend/.venv-context/bin/python -m pytest backend/tests/unit -q
```

The listed tests are the focused ones; frontend checks are `npm run build && npm run lint && npm test`.

**Step 0 – Checkpoint and baseline (no code change).**
- With the owner's approval, commit the 107 changes as they are on a branch so each later step is a reviewable diff. Do not drop or apply `stash@{0}`.
- Record baselines: 532 unit tests, `backend/tests/integration`, `scripts/tests`, and the frontend build/lint/test.
- Resolve the `backend/.env` blocker (question 1) so the UI can be checked.
- Risk: none. Manual UI check: the app starts and `/health/dependencies` is green.

**Step 1 – Residue clean-up (behaviour unchanged).**
- Delete `tmp-audit-debug/` and root `storage/`. Run `git rm` on the 7 stray `backend/*` files. Delete `backend/scratch` and caches.
- After approval: delete the DB backups, run `diagnose_qdrant_orphans.py` (dry-run first, then delete orphans), and purge history if wanted.
- Risk: low; the deletions are irreversible, hence approval.
- Tests: full unit suite, plus `tests/integration/test_database_bootstrap_migrations.py`.
- UI: the collection and its 2,010 documents still list, and a question still answers.

**Step 2 – One settings source and a "recommended" preset (defaults unchanged).**
- Files: `shared/config/settings.py`; `application/passage_rerankers.py` (add `RerankerSettings.from_settings`, keep `from_environment`); `application/orchestrators/answer_orchestrator.py` (`_build_generator` → `gateway_factory.build_llm_gateway`).
- Add `passage_reranker`, `passage_reranker_model`, `_second_model`, `_depth`, `_max_length` (default 1024), `_second_max_length`, `_batch_size` and `_device`, using the same `ATENEX_PASSAGE_RERANKER*` names so `.env` accepts them.
- Add `retrieval_pool_size=100`.
- Add `pipeline_preset: Literal["legacy","recommended"]="legacy"`. A validator fills only the fields not set explicitly (`model_fields_set`) with the recommended values listed in Step 8. Explicit environment values always win.
- Make window mode fail at startup (lifespan check), not inside the first `/queries/answer`, when a self-hosted model lacks `llm_context_tokens` (today `model_limits.py:90-93` raises during search).
- Risk: low.
- Tests: `test_passage_rerankers.py`, `test_context_budget.py`, `test_evidence_pipeline_generic.py`, `test_openai_compatible_adapter.py`, `test_answer_orchestrator_llm.py`, `test_ollama_gateway.py`, and a new `test_pipeline_preset.py`.
- UI: nothing changes under the legacy preset.

**Step 3 – Pluggable reranker in the production path (piece 2, behind `passage_reranker != none`).**
- Files: `application/orchestrators/retrieval_orchestrator.py` (`__init__ :98-136`, `_rank_hits :1806`, `_rerank_hits :1785`); `infrastructure/rerankers/cross_encoder.py`; `presentation/api/routers/health.py:105-120`.
- When active:
  - Build the pool: validated candidates deduplicated by `_hit_key`, taking the top `retrieval_pool_size` by fused score.
  - Score `metadata["source_text"]`, the full chunk text, through `passage_reranker_from_settings(..., texts)` against `query.retrieval_query`, which equals the typed question on a first turn.
  - Order with `order_by_scores` and no heuristic blend, then apply `_post_process_hits`.
  - The legacy `RerankerAdapter` path stays untouched when the setting is `none`.
- Add a process-wide scorer cache keyed by (model, max_length, device). Orchestrators are built per request (`query_service.py:22-25`), and `CrossEncoderScorer` loads lazily per instance.
- Decide overflow handling: the validated scorer raises on pairs over `max_length`, and a 500 error in chat is unacceptable. Add `passage_reranker_overflow: error|truncate` (product default `truncate`) and count truncations in the audit metrics.
- Add a constructor injection point `passage_reranker=` for tests.
- Risk: medium (GPU memory, latency).
- Tests: `test_passage_rerankers.py`, `test_retrieval_chunk_evidence.py`, `test_reranker_readiness.py`, `test_multi_query_retrieval_policy.py`, a new orchestrator test with a fake scorer, and integration `test_retrieval_purepy.py` and `test_multi_query_retrieval.py`.
- UI: answer latency is acceptable, the evidence order changes, and `/health/dependencies` reports the passage reranker.

**Step 4 – Full passages plus a window that can actually fill (piece 3, under `evidence_budget_mode=window`).**
- Files: `retrieval_orchestrator.py:591-596` (limit = pool size instead of `_result_limit`) and `:640-662`; `application/policies/context_packing_policy.py` (a window-mode packer that follows `GreedyTokenPacker` rank-order skip-not-fit semantics over the rendered v2 block, without the per-type or per-document caps); `domain/entities/evidence_item.py` (carry the full `text` for the generator and keep `snippet` for display); `answer_orchestrator.py:178-181` (charge chat history against the window instead of the fixed 8000).
- Count tokens with a configurable counter: a chars/3 estimate by default, or a real tokenizer.
- Cost is bounded by the pool: 100 chunks × at most 800 tokens is about 80k tokens. `evidence_max_tokens` remains an optional ceiling.
- Risk: medium (prompt size and cost).
- Tests: `test_context_budget.py`, `test_context_packing_policy.py`, `test_retrieval_chunk_evidence.py`, `test_grounding_floor.py`, `test_citation_binding.py`, `test_api_evidence_metadata.py`, integration `test_retrieval_purepy.py`.
- UI: "Fragmentos recuperados" can show more items, and the audit shows the budget utilisation.

**Step 5 – Complete the v2 contract in production (piece 4).**
- Files:
  - `answer_orchestrator.py:419-462`: `EvidencePassage` uses the full text; the header uses the document title.
  - `infrastructure/llm/llm_gateway.py` (optional `json_schema` keyword on the `generate` protocol), `anthropic_adapter.py:120-131` (pass `RESPONSE_SCHEMAS[V2]`), `openai_compatible_adapter.py` (`response_format`), Ollama (`format=` schema). Each is an adapter capability, ignored where unsupported.
  - `domain/services/sentence_citation.build_prompt`: add an optional `history=None` keyword whose output is byte-identical when `None`, so `test_legal_answer_contract.py` keeps passing.
- In window mode, use the single-call v2 for every plan type and stop falling back to staged synthesis.
- Set `prompt_version` to a precise label such as `answer-v2-sentence-ids`.
- Risk: medium.
- Tests: `test_evidence_pipeline_generic.py` (including `test_sentence_id_contract_renders_markers_and_keeps_literal_quotes`), `test_legal_answer_contract.py`, `test_answer_verification.py`, `test_openai_compatible_adapter.py`, `test_ollama_gateway.py`, `test_context_budget.py`.
- UI: a follow-up question in the same chat uses the earlier context; responses parse with no fallback text.

**Step 6 – Literal quotes and verification through the API to the UI (requirement c).**
- Backend:
  - Add `quote`, `claim_index`, `sentence_ids`, `anchor` and `source_id` to `domain/entities/citation.py` and `CitationModel` (`tables.py:128-140`), with `ALTER` statements for SQLite and Postgres (`infrastructure/db/session.py:68-90` and `:102-…`), and update `sql_citation_repo.py`.
  - In the v2 path, build citations from the resolved traces instead of `[n]` markers. `char_start`/`char_end` become direct offsets into the chunk once passages are full text (trace `start`/`end`). Set `snippet = quote` so the current UI shows literal quotes immediately.
  - Add optional `claims` and `verification` (decision, anchored ratio, reasons, discrepancies) to `AnswerResponse` (`schemas.py:268-292`).
  - Map `assessment.decision` to `verdict`/`issues` when the contract is v2 and verification is on: answer → verified or partially_verified; qualified → partially_verified; abstain → unverified with `insufficient_evidence`, plus `unanchored_claims`, `strong_numeric_mismatch` and `source_discrepancy`. Keep the legacy `_verify` for the marker contract, and skip `_verify_with_llm` under v2.
  - Write one mapper in `presentation/api/mappers/` used by both `queries.py:167-220` and `answers.py:24-78`; Markdown/PDF export then picks up the quotes.
- Frontend:
  - `types/api.ts`: add the new optional fields.
  - `components/CitationSidebar.tsx`: render `quote` as a blockquote, show an anchor badge, group by claim, fall back to `snippet`.
  - `components/ChatMessage.tsx` and `chatMessageText.ts`: make markers clickable.
  - `components/answerTrust.ts`: new issue texts and labels for the decision ("Con salvedades", "Abstención"). Extend `tests/answerTrust.test.ts`.
  - The `Pages.tsx:2344` hydration path needs no changes because it maps the same `AnswerResponse`.
- Risk: medium (DB migration, API contract).
- Tests: `test_citation_binding.py`, `test_api_evidence_metadata.py`, `test_openapi_documentation_contract.py`, `test_answer_verification.py`, `test_evidence_pipeline_generic.py`, integration `test_database_bootstrap_migrations.py`, e2e `test_chat_endpoints_e2e.py` and `test_api_surface_chat_history_e2e.py`, plus the frontend build/lint/test.
- UI:
  - "Citas exactas" shows the literal sentences, and they match the document inspector at the page and character range.
  - The trust badge reflects the decision.
  - An off-corpus question under `enforce` shows the abstention text with no citations.
  - Reopening an answer from history keeps the quotes.

**Step 7 – Populate `source_role` at ingestion (requirement d) and remove legal from product composition (requirement b).**

7a, roles:
- Add `source_role: str = ""` to `Document` and `DocumentModel` (one `ALTER`), and to `sql_document_repo.py`.
- Accept it from the upload form field (`collections.py:306-318`), `ImportLocalDocumentRequest`, and folder/import-session requests via optional `source_roles: [{glob, role}]` and/or a sidecar manifest (`atenex-sources.json` or `.csv`: path → role). The mechanism is generic; the role values are corpus data.
- Add `PATCH /documents/{id}` (documented in `docs/api-endpoints.md`) for backfill.
- In `_validate_published_hits` (`retrieval_orchestrator.py:666-950`), set `metadata["source_role"]` from the documents already loaded, for every hit with a `document_id`. No Qdrant backfill and no re-embedding are needed. Optionally also add it to new Qdrant payloads (`mem_builder_job.py:361-379`) for future filtering.
- Demoted roles = settings value if set, otherwise the profile's own list (fixes `_post_process_hits :1842`).
- UI: a role field in the upload/import dialog and a role chip on `EvidenceCard` and `DocumentTree`.
- For the legal corpus, generate the manifest from the inventory's `authority_role` (`legal_evidence/domain/models.py:42`) with research tooling.
- Tests: `test_document_local_registration.py`, `test_import_sessions.py`, `test_ingestion_bulk_guards.py`, `test_evidence_pipeline_generic.py::test_retrieval_post_processing_removes_near_duplicates_and_demotes_roles`, a new validation test, integration `test_ingest_single_copy.py` and `test_database_bootstrap_migrations.py`, e2e `test_document_ingestion_e2e.py`.
- UI: upload with a role, check that `metadata.source_role` appears on the evidence, then demote that role and check the order.

7b, de-legalise the composition:
- `main.py`: remove the `legal_sources` and `GenerationStore` imports and the router. Keep `create_app()` generic; keep `legal_evidence_store=` for one release only as a deprecated alias, if needed.
- `legal_evidence/live_app.py` composes `create_app()` plus the legal router.
- Move the router into `legal_evidence/presentation/`, leaving a shim at `presentation/api/routers/legal_sources.py` for aj06-aj07.
- Remove the `/legal-sources` rows from `docs/api-endpoints.md:82-87` in the same commit (OpenAPI contract test).
- Move the legal-pe texts to the neutral profile registry and let `legal_evidence.domain.answer_contract`/`retrieval_policy` re-export them (byte parity).
- Turn `evidence_profile` into a registry-validated string.
- Add a test that no module outside `legal_evidence/` imports it, except the shim and parity tests.
- Point `tests/integration/test_legal_sources_full_app.py` at `live_app`.
- Cost to state explicitly: re-running `aj04-closure-v1/code/run_api_probe.py` against HEAD will fail its `unconfigured_default_*_503` checks (404 instead of 503). The frozen aj04 result is unaffected.
- Risk: low-medium.
- Tests: the full unit suite (all `test_legal_*` must pass through the shims), `test_openapi_documentation_contract.py`, the integration legal test, and an import smoke of every live-importing experiment module list above, e.g. `python -c "import …"` for the aj10-v4 and aj09 imports.

**Step 8 – Make "recommended" the default (requirement a).**
- Flip `pipeline_preset` to `recommended`. Pin `pipeline_preset=legacy` in the tests that assert marker-contract behaviour; there is no conftest today, so add `backend/tests/unit/conftest.py` with an explicit fixture, not autouse, or set it per test.
- Recommended defaults, all overridable:

| Setting | Recommended value | Note |
|---|---|---|
| `answer_citation_contract` | `sentence_ids` | |
| `retrieval_generative_rewrite` | `true` | One extra LLM call per question |
| `retrieval_near_duplicate_jaccard` | `0.9` | |
| `retrieval_demoted_source_roles` | from profile | Empty for `generic-es` |
| `retrieval_pool_size` | `100` | |
| `passage_reranker` | `cross_encoder` | Model is `BAAI/bge-reranker-v2-m3` (base) unless the owner chooses the fine-tuned checkpoint (question 2) |
| `passage_reranker_max_length` | `1024` | |
| `evidence_budget_mode` | `window` | Anthropic window from the model table; self-hosted models must set `llm_context_tokens` |
| `evidence_max_tokens` | unset | The pool bounds the size |
| `answer_verification` | `report` | |
| `evidence_profile` | `generic-es` | Not validated; documented as such |

- Add `backend/.env.example` with no secrets.
- Risk: medium (defaults change).
- Tests: the full unit, integration and e2e suites; the frontend suite.
- UI: on the live 2,010-document collection, run 5–10 questions and compare answers, latency and citations with the legacy preset.

**Step 9 – Documentation and evidence.**
- Update `README.md`, `docs/baseline.md`, `architecture-backend.md`, `architecture-frontend.md`, `api-endpoints.md` and `runbook-local.md` using only the allowed states (Implemented, Verified, Planned, Historical); archive the superseded sections.
- Optional equivalence check: ingest the legal snapshot with roles and compare recall@10 on a development split, not the sealed held-out set. Product chunks are 400–800-token structural chunks, not the article windows the experiments used, so equality is not expected.

---

## 4. Decisions only the owner can make

1. **`backend/.env` and `stash@{0}`.** Restore the Gemini adapter and reranker-isolation work from the stash (it conflicts with about 2,000 lines of the current answer orchestrator), or switch `.env` to a supported backend? Also: should `Settings` accept unknown `.env` keys (`extra="ignore"`) or keep rejecting them?
2. **Reranker for the generic default.** Use base `bge-reranker-v2-m3`, with the fine-tuned BGE (trained on legal data) only for collections using the legal-pe profile? Where should that checkpoint live?
3. **Irreversible clean-up.** Approve deleting the two 2.6 GB DB backups, the roughly 630 orphan Qdrant collections, and optionally the SQLite query/answer/job history? The `atenex_legal_aj04_*` collections are kept.
4. **Root `scripts/` and the legal docs archive.** Move them to the research repo with a `scripts` symlink (keeps about 60 live experiment `sys.path` entries working), or keep them in this repo under a research folder? Is breaking aj04's 503 probe on re-run against HEAD acceptable?
5. **Acceptance gate before flipping defaults (Step 8).** Is a non-legal smoke check on the live collection plus the legal development-split equivalence enough? Is `report` (rather than `enforce`) the right default for verification?

### Critical Files for Implementation
- /mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/application/orchestrators/retrieval_orchestrator.py
- /mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/application/orchestrators/answer_orchestrator.py
- /mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/shared/config/settings.py
- /mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/presentation/api/routers/queries.py (with `answers.py`, `dto/schemas.py`, `infrastructure/db/session.py`, `domain/entities/citation.py`)
- /mnt/ssd/Atenex/Atenex_nova/frontend/src/components/CitationSidebar.tsx (with `frontend/src/types/api.ts`, `components/answerTrust.ts`)

Also central: `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/main.py`, `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/application/policies/evidence_profiles.py`, `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/application/policies/context_packing_policy.py`, `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/infrastructure/rerankers/cross_encoder.py`, `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/workers/jobs/mem_builder_job.py`, `/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/presentation/api/routers/collections.py`.