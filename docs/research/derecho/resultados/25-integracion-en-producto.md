# Equivalencia entre el pipeline experimental y los módulos genéricos de producto de Atenex

**Pregunta.** ¿Reproducen los módulos integrados en el producto (contrato de respuesta v2, política de recuperación Q5/H0, generador Ollama y, después, los módulos genéricos de evidencia) exactamente los prompts, respuestas, pools y listas finales registrados en los experimentos congelados, de modo que los números del paper valgan para el camino de producto?
**Estado.** Verified (comprobaciones de equivalencia); la integración en sí está Implemented.
**Fecha.** 2026-11-13.

## Diseño

- **Tipo de prueba.** Comprobación determinista, sin modelo salvo en la prueba en vivo: los módulos de producto se ejecutan sobre las entradas registradas de los experimentos (solo lectura) y su salida se compara carácter a carácter o por hash con la salida registrada.
- **Entradas de referencia.**
  - `answer-v2/run-v1`: 108 trabajos de respuesta con contrato v2 (36 casos × 3 repeticiones, configuración `ANSWER-V2-bge-s419`; datos de desarrollo).
  - `retrieval-lay-v1`: 72 preguntas × 3 versiones (original, nivel 1, nivel 2) = 216 listas por brazo; pools de primera etapa Q0 y Q2; puntuaciones registradas de los reranker `BGE-FT` y `S-Jev` (ver `20-recuperacion-preguntas-llanas.md`).
  - `natural-questions-v2/full-corpus/passages.json` (95 documentos, 19.575 pasajes) y los roles de fuente declarados en `inventory/coverage-manifest-v3.json`.
- **Tres momentos.**
  1. *Integración* (`integration-v1`): módulos `legal_evidence` (contrato, política de recuperación, caso de uso, generador Ollama).
  2. *Generalización* (`integration-v2`): las mejoras pasan a módulos genéricos (`sentence_citation`, `evidence_ranking`, `evidence_packing`, `evidence_profile`, `evidence_answer`, adaptadores de Anthropic y Ollama) para cualquier corpus y proveedor; se repite la misma comprobación. Se conserva una copia exacta de los 4 módulos previos en `integration-v2/pre-generalization-snapshot/` (hashes iguales a los declarados en `integration-v1`).
  3. *Usos posteriores con control de reproducción*: `retrieval-lay-v1-rewrite-variance/checks/` (la réplica de la reformulación se ejecutó con el código de producto) y `aj10-closure-v2` (suites públicas con la composición genérica `AnswerWithEvidence`).
- **Sin preregistro** (comprobación de ingeniería, no experimento con hipótesis). No hay prueba reservada en este bloque.

## Sistemas y configuraciones comparadas

| id | qué se compara | módulos de producto (sha256 del archivo) | referencia registrada |
|---|---|---|---|
| `EQ-CONTRACT` | prompt v2, respuesta construida y trazas de cita; hash del prompt v1 | `legal_evidence/domain/answer_contract.py` `641999355a8f…` (v1) → `5c882be8e1e6…` (tras generalizar) | `answer-v2/run-v1/preparation/jobs.json`, `responses/` |
| `EQ-POST` | post-procesado (orden por puntuaciones, casi duplicados, prioridad por rol) sobre pools y puntuaciones registradas | `legal_evidence/domain/retrieval_policy.py` `88948796f698…` → `e406c3c5508b…` | `retrieval-lay-v1/rankings/final-lists.json` (Q5 y Q0 × `BGE-FT` y `S-Jev`) |
| `EQ-FIRST` | primera etapa: RRF de BM25 + denso de la pregunta y de la reescritura | igual que `EQ-POST` | pools registrados Q2 y Q0 de `retrieval-lay-v1` |
| `LIVE` | regeneración en vivo con el adaptador de producto (`OllamaGenerator`, `qwen3:8b` con el digest registrado) | `legal_evidence/infrastructure/ollama_generator.py` `36a60cb6e431…` | 3 reescrituras de nivel 2 de `retrieval-lay-v1`; 2 respuestas de `answer-v2` (repetición 0, semilla 418) |
| `RV-CHECK` | pipeline de la réplica de reformulación con el código de producto | `retrieval_policy.py` declarado `88948796…` y copia byte a byte | listas y pools de `retrieval-lay-v1` (tirada 1) |
| `AJ10-V2-REPRO` | orden de los 100 primeros y paquete recalculados solo con CPU por `code/retrieval_pack_metrics.py` | composición genérica `AnswerWithEvidence` (perfil `generic-en-experimental`) | las 27 respuestas F generadas de Legal RAG Bench |

Módulos genéricos tras la generalización (sha256 registrado en `execution-progress-v2.json`, `product_integration_2026_11_13.generalization.modules_sha256`): `domain/services/sentence_citation.py` `0abd538d…`, `domain/services/evidence_ranking.py` `a1aa3d2a…`, `domain/services/evidence_packing.py` `eb97fc37…`, `domain/value_objects/evidence_profile.py` `53b71dcf…`, `application/evidence_answer.py` `3f387cb9…`, `application/policies/evidence_profiles.py` `43912c45…`, `infrastructure/llm/anthropic_adapter.py` `071daefe…`, `infrastructure/llm/gateway_factory.py` `2080be61…`, `infrastructure/llm/ollama_text_generator.py` `185530fe…`.

## Métricas

- **Idéntico.** Número de elementos cuya salida de producto coincide exactamente con la registrada (texto de prompt igual y mismo digest canónico; respuesta y trazas iguales como objetos JSON; listas y pools iguales en contenido y orden).
- **Discrepancias de métrica.** Número de preguntas en que la métrica recalculada difiere de la registrada.

## Revisión y calificación

No hay revisión humana ni por modelo: comparación mecánica. Script `integration-v1/code/verify_equivalence.py` (y `live_smoke.py` para la prueba en vivo). El primer resultado (`equivalence-v1.json`) comparaba el sha256 del texto crudo del prompt, mientras que los experimentos registran el digest del JSON canónico; por eso marcaba 0/108 en prompts aunque los textos ya eran idénticos. La nota `equivalence-v1-NOTE.json` lo explica y `equivalence-v2.json` lo sustituye.

## Resultados

### 1. Equivalencia tras la integración y tras la generalización

| Comprobación | n | integración (`equivalence-v2.json`) | tras generalizar (`equivalence-after-generalization.json`) |
|---|---|---|---|
| prompt v2 idéntico (texto y digest) | 108 | 108/108 | 108/108 |
| digest del prompt v1 idéntico | 108 | 108/108 | 108/108 |
| respuesta v2 construida idéntica | 108 | 108/108 | 108/108 |
| trazas de cita v2 idénticas | 108 | 108/108 | 108/108 |
| listas finales `Q5|BGE-FT` | 216 | 216/216 | 216/216 |
| listas finales `Q5|S-Jev` | 216 | 216/216 | 216/216 |
| listas finales `Q0|BGE-FT` | 216 | 216/216 | 216/216 |
| listas finales `Q0|S-Jev` | 216 | 216/216 | 216/216 |
| pools de primera etapa Q2 (original / nivel 1 / nivel 2) | 72 + 72 + 72 | 72/72 en cada versión | 72/72 en cada versión |
| pools de primera etapa Q0 (original / nivel 1 / nivel 2) | 72 + 72 + 72 | 72/72 en cada versión | 72/72 en cada versión |

Totales: 108/108 en el contrato, 864/864 listas finales, 432/432 pools, antes y después de generalizar; solo cambian los hashes de los archivos de producto. Sin IC: recuentos exactos.

Primer intento (`equivalence-v1.json`, sustituido): prompt v2 0/108 y digest v1 0/108 por el error de hash descrito arriba; respuestas y trazas 108/108; listas y pools como en la tabla.

### 2. Regeneración en vivo con el adaptador de producto (`live-smoke-v1.json`)

| Elemento | n | idéntico al registrado |
|---|---|---|
| reescrituras de nivel 2 (`/api/chat`, temperatura 0 + semilla) | 3 | 0/3 (texto crudo y consulta limpia distintos) |
| respuestas (`/api/generate`, semilla 418) | 2 | 2/2 (texto crudo idéntico) |

Hallazgo registrado: las reescrituras por `/api/chat` de Ollama no son deterministas a temperatura 0 con semilla fija (dos llamadas seguidas difieren); las respuestas por `/api/generate` sí se reproducen. Esta falta de determinismo es la que mide la réplica de la reformulación (`20-recuperacion-preguntas-llanas.md`, §8).

### 3. Réplica de la reformulación ejecutada con código de producto (`retrieval-lay-v1-rewrite-variance/checks/`)

| Comprobación | resultado |
|---|---|
| primera etapa de producto + `clean_rewrite` sobre las reescrituras registradas (tirada 1) frente a los pools Q2 registrados | 72/72 en cada versión; `clean_rewrite` 216/216 |
| listas finales reconstruidas con `order_by_scores` + `post_process` de producto (8 brazos: Q5, Q0, Q2 × `BGE-FT`/`S-Jev`, y Q2/Q0 sin reranker) | 216/216 en cada brazo; 0 discrepancias de métrica; decisión primaria y salvaguarda iguales a las registradas |
| recálculo de pools y listas Q2/Q5 de las 5 tiradas con la versión declarada `88948796…` (el módulo se refactorizó durante la réplica a `e406c3c5…`) | 216/216 en cada tirada y brazo; listas Q0 432/432 |

### 4. Suites públicas (`aj10-closure-v2`)

`code/retrieval_pack_metrics.py` reproduce el orden de los 100 primeros y el paquete de las 27 respuestas F generadas de Legal RAG Bench: 27/27 y 27/27 (`runs/lrb/retrieval-pack-F.json`, `reproduces_generated_files`).

### 5. Pruebas de software registradas (no reejecutadas para este catálogo)

Según `execution-progress-v2.json` (`product_integration_2026_11_13`): integración, 29 pruebas nuevas y 291 pruebas unitarias del dominio legal superadas, `ruff` y `mypy` limpios (23 archivos); generalización, 492 unitarias + 33 de integración; presupuesto por ventana, `tests/unit/test_context_budget.py` (10) y suite unitaria 532 + 33 de integración.

## Lectura

- El camino de producto reproduce exactamente lo que midieron los experimentos de desarrollo: 108/108 prompts, respuestas y trazas del contrato v2; 864/864 listas finales y 432/432 pools de la política de recuperación; la generalización a módulos genéricos no cambia ningún recuento.
- Lo único que no se reproduce es la reformulación generativa por `/api/chat` de Ollama (0/3 en vivo), por no determinismo del servicio, no del código; las respuestas por `/api/generate` sí (2/2).
- La réplica de la reformulación y las suites públicas se ejecutaron con el código de producto y reconstruyen las listas registradas (216/216 por brazo; 27/27).

## Límites

- La equivalencia cubre el contrato v2 sobre `answer-v2` (un generador, `qwen3:8b`) y la recuperación sobre `retrieval-lay-v1`; no se midió una equivalencia equivalente para el adaptador de Anthropic ni para `WindowSizedPacker` frente a un empaquetado experimental previo (no medido): `chat-vs-atenex-v2` y `aj10-closure-v4` usaron directamente los módulos de producto, sin una versión experimental con la que comparar.
- La prueba en vivo es mínima (3 reescrituras y 2 respuestas).
- `integration-v1` e `integration-v2` no tienen `freeze.json`; sus archivos se identifican por el sha256 calculado aquí y, para `equivalence-v2.json`, por el registrado en el ledger (coinciden).
- Los recuentos de pruebas de software vienen del registro y no se reejecutaron.
- La equivalencia de la evaluación de dos etapas de las matrices finales (`aj09-closure-v1/evaluation/equivalence-two-stage.json`) la documenta `15-matrices-finales-R-C-A-D.md`, no este archivo.

## Discrepancias

- `equivalence-v1.json` (0/108 en prompts) contradice `equivalence-v2.json` (108/108); la causa es el método de hash, documentada en `equivalence-v1-NOTE.json`. Vale `equivalence-v2.json`.
- `retrieval-lay-v1-rewrite-variance/status.json` registra que `retrieval_policy.py` se refactorizó durante la réplica (de `88948796…` a `e406c3c5…`) y que `evaluate_draws.py` importó la versión refactorizada; el recálculo con la copia byte a byte de la versión declarada da listas idénticas, así que las cifras publicadas corresponden a la versión declarada.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/integration-v1/` — `equivalence-v2.json` sha256 `47c6e9bd57d94dea73dd8eac9ba60f4982a5bf2f5db182fea6beb17a4aa7753e` (igual al del registro); `equivalence-v1.json` `c755aebaeb4b9c7eff16d428aa631bcf615eb97f913d76d418b1b5bb77ef2d66`; `equivalence-v1-NOTE.json` `47537f21f0c6f1b99139b4ef82dd408c466f9006d88a364799776d7b8b556742`; `live-smoke-v1.json` `5faa0f7879d7429bd4293cb41164f1c4711e2d7c64f1edf5f38cbf15a80e330a`; `code/verify_equivalence.py`, `code/live_smoke.py`. Sin `freeze.json`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/integration-v2/` — `equivalence-after-generalization.json` sha256 `ce1b728c706fc1271aa5f30af5c96ac5f709388790edfe9f819ab8a235744d8b`; `pre-generalization-snapshot/` (4 módulos con los hashes de `integration-v1`). Sin `freeze.json`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/retrieval-lay-v1-rewrite-variance/checks/` — `first-stage-draw1.json` `b5171568…`, `pipeline-draw1.json` `89a668d5…`, `product-version-crosscheck.json` `d0014926…` (dentro del freeze `003e53251238332ae7c2f1c506a414c324c1fed7b47a5bbf15b9fa59d27fc48e`).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/aj10-closure-v2/runs/lrb/retrieval-pack-F.json` (freeze `0509825ab65f85c93e44d15f571d0c94dd1aee2f337d124728361ed5b6601660`).
- Registro: `execution-progress-v2.json`, clave `product_integration_2026_11_13` (Implemented; equivalencia Verified; autorizaciones del usuario del 2026-11-13).
- Costo: USD 0 (todo local; la prueba en vivo usa Ollama local).
- Datos legibles por máquina: `data/25-integracion-en-producto.json`.
- Id AJ: ninguno.
