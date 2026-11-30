# Gate gap analysis AJ-00 – AJ-11 (2026-11-11)

Read-only inventory made after the R/A pilot was adjudicated, audited (`review/pilot240-r-a-adjudication-audit-v1`)
and analysed (`review/pilot240-r-a-final-analysis-v2`). Every gate in the ledger is `Planned`, `gate_complete:false`.
Legend: **L** local now · **P** paid API (agent reviewers) · **K** external key/account · **H** human jurists.
Paths: LEDGER = `execution-progress-v2.json`; ROOT = `/mnt/ssd/Investigación en Derecho/Atenex-juridico/`.

| Gate | Exit criterion | Done (evidence) | Missing (resource) | Documented impediment |
|---|---|---|---|---|
| AJ-00 | IDs/hashes consistent, scope explicit, protocol versioned | Snapshot `legal-cbe13bdb…` 95 originals; `inventory/coverage-manifest.json` integrity Verified 95/95; execution manifest; `benchmark-protocol.md` | redistribution_license / applicability_period / territorial_scope_verified null 95/95 (L, licences maybe H); per-question dependency chains for pilot 240 (L); ley30076 errata into a new corpus version (L); versioned pre-registration manifest incl. reviewer amendment (L) | licence limits stated as claim limits |
| AJ-01 | sources of each experiment anchored and traceably reviewed | machine page ledger 6,138 pages (353 OCR) Verified; confirmed 60-page selection; comparison components Implemented; pilot-3 references v6 | audit native worker V2 + comparison coordinator (L); pilot-3 comparison (L); references for 57 pages (P/H); 60-page comparison (L); review 353 OCR pages (P multimodal/H); page-review ledger for experiment sources (L derive, P/H review) | full legal reading of 95 docs |
| AJ-02 | two authorised reviewers, provenance/limits, human replica separate, negative controls | pilot 240 adjudicated (192/46/2); split 168/36/36 frozen and audited; controls 120/120 in R/A | 600–1,000 milestone (P+L; size ambiguous); reserved held-out test (none exists); concordant-row audit (done in sample: audit v1); human replica (H) | human replica separate track |
| AJ-03 | runner rejects fake citation, inverted negation, changed deadline, incomplete evidence | `scripts/evaluate_legal_evidence.py` CEI/CC; dev28 252/252; assessor 384/384 scenarios; fabricated-quote control | consolidated §11.3 acceptance suite (L); public-dataset adapters end to end (L); per-question cost/latency traces (L) | — |
| AJ-04 | crash/resume, real cited evidence, baseline results | R6 resume + completion audit; H0/BGE/QWEN dev28; four E0 baselines; 960 packed bundles | joint SQL+Qdrant publication + resume test (L); API activation (L); viewer visual QA (L) | — |
| AJ-05 | E0 arms compared, edges supported, losses measured | 5 E0 arms on 24 dev questions, 360/360 adjudicated, audited; oracle controls 144 | real temporal filter (L); 6 unresolved relation targets (L+P); E0 beyond 24 dev (P review); temporal cases (needs AJ-02) | — |
| AJ-06 | withdrawal/conflict controls without hidden false rejections | assessor 9 tests + 384 scenarios; typed citation locator audited | live integration (L); requirement discovery (L); withdrawal/conflict runs, abstention on 46 insufficient (L runs, P review) | — |
| AJ-07 | identical bundles across generators, correctness/citations, UX | G-REPLAY dev28 G1 vs Gemma4 504 adjudicated; navigation contract audited | live API/UI + visual QA (L); UX comparison (L/H); live second adapter (K if remote); G-REPLAY on finalists (P) | — |
| AJ-08 | declared coverage + domain validation | nothing | acquire arbitration/business/tax/municipal sources (L); repeat AJ-01/02 per package (P+L); jurist validation (H) | domain quality claims limited until validated |
| AJ-09 | R/C/A/D matrices, robustness/calibration, decision per branch | R, C, A run on pilot tuning (paper `paper/atenex-juridico-r-a-pilot`) | D entirely; compute-matched R (L); supervision curves 6 jobs (L); robustness/calibration battery §7.10 (L+P); cost p50/p95 (L); online C cascade (L); held-out confirmation (AJ-02) | JEV, C-JEV, A-JEV, S-Jev (`experiments/model-preflight-2026-10-18/access.json`) unless a key is provided; S-LLM and JEFF-OPEN need an explicit decision; Jina CC BY-NC |
| AJ-10 | blind review, all branches, annotation limits | public suites retrieval-only BM25 (LegalBench-RAG full/mini, Legal RAG Bench), ContractNLI priors, ALCE smoke | end-to-end public suites (L, maybe P); FiscalQA check (L); reserved Peruvian test once (P, needs AJ-02); final report (L) | COLIEE needs a named signatory (K/H) |
| AJ-11 | clean reproduction, rollback, regressions | nothing | release, runbook, corpus-update procedure, clean reproduction (L) | — |

## Stage summaries

- **E0 (24 dev):** packed CC/18 CURRENT 1, MULTI 4, LINKS 6, TIME 3, FULL 2; primary 0/360; oracle 0/54 supported-correct
  although 38/54 correct conclusions — coverage of required claims is the bottleneck.
- **C (30 answerable tuning):** ALWAYS 17/30 = RULES 17/30 > LOGIT/EXT 16, TREES 15, Laya controllers 15 (always KEEP);
  answers ALWAYS/RULES 19/90 supported-correct; a learned controller is not justified.
- **R/A:** see `review/pilot240-r-a-final-analysis-v2/report.md`.
- **D:** all S-* `Planned`. Exists: teacher candidates BGE-FT, LAYA-FT; 220 hard labels (111 train questions);
  240×100 candidate pools scored by BGE/Qwen; teacher-validation split (36 questions, frozen); fine-tuning code.
  Missing: student choice, soft-label/KL objective, candidate-level labels on teacher validation, teacher gate, pilot.

## Recommended order

(a) local: ledger fixes → AJ-00 → AJ-01 tooling audit + pilot-3 → AJ-04 publication → AJ-03 acceptance suite →
AJ-09 (curves420, compute-matched R, C cost, D student + soft labels on 220 pairs) → AJ-05 temporal → AJ-06 → AJ-07 →
AJ-10 adapters → AJ-11 → AJ-08 acquisition.
(b) paid API: teacher-validation labels → extraction references/OCR review → E0 scale → robustness review → G-REPLAY
finalists → 600–1,000 dataset and reserved test → AJ-08 gold.
(c) keys: Jev/TypeSafe; remote second adapter / S-LLM; COLIEE signatory.
(d) jurists: replica, domain validation, legal fidelity of OCR pages — declared as limits, not blockers.
