# Suites públicas en inglés: recuperación y empaquetado de Atenex frente a BM25, 27 respuestas generadas de Legal RAG Bench y ramas no ejecutadas

**Pregunta.** Fuera del corpus peruano, en suites jurídicas públicas en inglés, ¿recupera y empaqueta la evidencia de referencia la composición genérica de Atenex mejor que un BM25 sobre las mismas consultas, y qué calidad de respuesta da con un generador local? ¿Qué suites no se ejecutaron y por qué?
**Estado.** Implemented (ejecución parcial y congelada; las ramas de recuperación y empaquetado están Verified; generación incompleta; varias ramas Planned con impedimento documentado).
**Fecha.** 2026-10-18 (BM25, ContractNLI, AutoAIS) y 2026-11-13 (composición de Atenex, `aj10-closure-v2`).

## Diseño

- **Composición de Atenex evaluada** (`aj10-closure-v2`): solo módulos genéricos de producto (`atenex_nova.application.evidence_answer.AnswerWithEvidence`), sin endpoint legal; puertos implementados en `code/run_public_e2e.py`. Perfil `generic-en-experimental`: traducción al inglés del perfil `generic-es` del repositorio, definida en el código del experimento, **no validada** y sin roles degradados. Política de verificación desactivada.
- **Muestras** (semilla 20261113, sorteadas antes de cualquier ejecución; ids en `runs/<suite>/sample.json`):
  - Legal RAG Bench (`isaacus/legal-rag-bench`, revisión `db0b31dc6d195ce9916897e1ac5e4e6209736c8a`, split test, 4.876 pasajes, 100 preguntas): 50 preguntas, condiciones F y B.
  - LegalBench-RAG mini (espejo `awinml/legalbench-rag`, revisión `2b9c248bc8179ef0908fd6ba01d50b156facd48b`, 72 documentos, 8.518 fragmentos de 1.024 caracteres, selección de los autores de 194 por subconjunto): 10 preguntas por subconjunto (privacy_qa, contractnli, maud, cuad) = 40, solo condición F. Adenda 1: un documento de privacy_qa no se puede abrir en el sistema de archivos (`TickTick: To Do List with Reminder, Day Planner.txt`, el «:» se interpreta como flujo alternativo en NTFS); se excluyó con sus 20 preguntas antes del sorteo.
- **Líneas base BM25** (experimentos previos, mismas consultas o suite completa): `legal-rag-bench-bm25-v1`, `legalbenchrag-mini-bm25-v1`, `legalbenchrag-full-bm25-v1`.
- **Controles triviales de ContractNLI** (`contract-nli-prior-v1`) y **arranque de AutoAIS** (`autoais-smoke-v1`, `autoais-smoke-v2`).
- **Preregistro.** `aj10-closure-v2/preregistration.md` (escrito 2026-11-13 antes de cualquier ejecución de extremo a extremo) y adendas 1–5 (todas antes de revisar o puntuar respuestas). No hay sha256 sellado del preregistro aparte del `freeze.json`.
- Ninguna de estas suites es la prueba reservada peruana (ver `23-prueba-reservada-vs-chats.md`).

## Sistemas y configuraciones comparadas

| id | recuperación | contrato y presupuesto | generador | notas |
|---|---|---|---|---|
| `F` (finalista) | Q5: reformulación por el generador + eliminación de casi duplicados + prioridad por rol (sin roles degradados en este perfil); léxico = BM25 del piloto; denso = `embeddinggemma:bf16-stock` (digest `2c98a358…`, prefijos `task: search result \| query: ` / `title: <doc> \| text: `); reranker `BGE-FT` (`pilot240-neural-rank-ft-bge-seed419-v3`, época 8) | contrato v2 (ids de oración); presupuesto WINDOW (`window_sized_packer`) | `qwen3:8b` (`OllamaGenerator`, `num_ctx` 16.384, `num_predict` 2.048, semilla 418, `think` desactivado) | contador de tokens: tokenizador Qwen3-8B fijado (revisión `b968826d…`, adendas 2–3) |
| `B` (piloto por defecto) | H0 (híbrido BM25 + denso, sin reformulación) | contrato v1; `GreedyTokenPacker` fijo de 3.000 tokens | `qwen3:8b` por defecto (`num_ctx` 8.192, `num_predict` 768) | — |
| `BM25` LRB | BM25 k1 1,5, b 0,75; regex de palabras Unicode en minúsculas, sin stemming ni stopwords | — | — | `legal-rag-bench-bm25-v1`; 100 preguntas |
| `BM25` LBR | BM25 k1 1,5, b 0,75; fragmentos de 1.024 caracteres sin solapamiento; top-5 | — | — | scorer de los autores sin cambios (sha256 `e4262263…`); mini 776 consultas / 72 documentos; completa 6.889 consultas / 714 documentos |
| `prior-global`, `prior-por-hipótesis` (ContractNLI) | — | — | clase más frecuente en train (global, «Entailment») o por hipótesis | no leen el contrato |
| `google/t5_xxl_true_nli_mixture` (AutoAIS) | — | — | revisión `aa6cfe1dd4257853bfdd772992045f41bfc14988`, bf16, 6 GiB GPU / 16 GiB CPU | solo controles de arranque |

## Métricas

- **hit@k (LRB).** El pasaje de referencia está en las k primeras posiciones de la lista ordenada.
- **Referencia en el paquete (LRB).** El pasaje de referencia está en la evidencia empaquetada para el generador.
- **Referencia citada (LRB).** El pasaje de referencia está entre los citados por la respuesta.
- **Precisión y recall top-5 (LBR).** Scorer de los autores sobre caracteres de los fragmentos recuperados frente a los fragmentos de referencia.
- **Recall de caracteres empaquetados (LBR).** Fracción de caracteres de referencia contenidos en la evidencia empaquetada.
- **Corrección de la respuesta (LRB).** Etiqueta de revisión ciega frente a la respuesta de referencia: correcta / parcialmente correcta / incorrecta / abstención.
- **ContractNLI.** Exactitud y F1 macro de las tres clases (Entailment, Contradiction, NotMentioned) en test.
- **AutoAIS.** Coincidencia de la etiqueta binaria con la esperada en 4 controles escritos a mano.

## Revisión y calificación

- **Legal RAG Bench, 27 respuestas F.** Dos revisores ciegos independientes (subagentes de Claude Code: A = Opus 5.5, B = Sonnet), ids opacos barajados, sistema y condición ocultos, solo frente a la respuesta de referencia publicada. Acuerdo bruto 25/27 (0,926); 2 desacuerdos adjudicados por el agente del experimento con la regla preregistrada (la etiqueta que sostiene el texto de la respuesta de referencia; empate → la menos favorable).
- El resto de métricas es mecánico frente a la referencia publicada; sin revisión humana.
- **Control de reproducción.** `code/retrieval_pack_metrics.py` (solo CPU) reproduce el orden de los 100 primeros y el paquete de las 27 respuestas F generadas (27/27 y 27/27).

## Resultados

### 1. Legal RAG Bench: recuperación y empaquetado (n = 50, mismas preguntas)

| Sistema | hit@1 | hit@5 | hit@10 | referencia en el paquete | pasajes empaquetados (media) |
|---|---|---|---|---|---|
| `F` (Q5 + v2 + WINDOW 16k) | 0,24 | 0,54 | 0,60 | 0,72 | 24,08 |
| `B` (H0 + v1 + 3.000 tokens) | 0,24 | 0,52 | 0,58 | 0,54 | 6,94 |
| `BM25` (mismas 50) | 0,22 | 0,24 | 0,28 | — | — |

Diferencias pareadas por pregunta (bootstrap de casos, 10.000 remuestras, semilla 20261114, percentil; **calculado en este catálogo** a partir de las filas por pregunta de `runs/lrb/retrieval-pack-{F,B}.json`, `legal-rag-bench-bm25-v1/results.json` y `public-datasets/legal-rag-bench/qa.jsonl`; el cálculo reproduce exactamente las medias registradas de BM25):

| Contraste | estimación | IC 95 % | A>B / A<B |
|---|---|---|---|
| `F` − `B`, hit@10 | +0,02 | [0,00; +0,06] | 1/0 |
| `F` − `B`, referencia en el paquete | +0,18 | [+0,08; +0,28] | 9/0 |
| `F` − `BM25`, hit@5 | +0,30 | [+0,16; +0,44] | 16/1 |
| `F` − `BM25`, hit@10 | +0,32 | [+0,16; +0,48] | 18/2 |
| `B` − `BM25`, hit@10 | +0,30 | [+0,16; +0,44] | 17/2 |
| `F` − `BM25`, hit@1 | +0,02 | [−0,06; +0,12] | 3/2 |

BM25 en las 100 preguntas de test (`legal-rag-bench-bm25-v1/metrics.json`): hit@1 0,20; @5 0,32; @10 0,36; @20 0,43; @100 0,68; MRR 0,266.

Fuente: `aj10-closure-v2/runs/lrb/retrieval-pack-F.json`, `retrieval-pack-B.json`, `bm25-same-sample.json`, `report-skeleton.json`.

### 2. Legal RAG Bench: 27 respuestas generadas (condición F, `qwen3:8b`)

| Medida | valor (n = 27) | IC 95 % |
|---|---|---|
| correctas | 13/27 (0,481) | [0,296; 0,667] (bootstrap de casos, en la fuente) |
| parcialmente correctas | 7/27 | — |
| incorrectas | 7/27 | — |
| abstenciones | 0 | — |
| correctas o parciales | 0,741 | — |
| salida JSON válida | 26/27 (0,963) | — |
| referencia en el paquete | 20/27 (0,741) | — |
| referencia citada | 15/27 (0,556) | — |
| hit@1 / @5 / @10 en estas 27 | 0,185 / 0,481 / 0,593 | — |
| pasajes empaquetados (mediana) | 23 | — |
| tokens de prompt (mediana) | 12.178 | — |
| segundos por respuesta p50 / p95 | 58,0 / 277,0 | contaminados por contención externa de GPU (adenda 4) |

Fuente: `aj10-closure-v2/runs/lrb/metrics-F.json`, `runs/lrb/metrics-review-F.json`.

### 3. LegalBench-RAG mini: recuperación y empaquetado (condición F, n = 40, 10 por subconjunto)

| Subconjunto | precisión top-5 | recall top-5 | recall de caracteres empaquetados |
|---|---|---|---|
| privacy_qa | 0,045 | 0,415 | 0,979 |
| contractnli | 0,029 | 0,236 | 0,855 |
| maud | 0,040 | 0,135 | 0,546 |
| cuad | 0,039 | 0,437 | 0,939 |
| **media** | **0,038** | **0,306** | **0,830** (38,95 pasajes empaquetados) |
| `BM25` mismas 40 consultas | 0,027 | 0,240 | — |

Sin IC: la fuente no da filas por pregunta de BM25 emparejadas en esta muestra y no se recalcularon (no medido).

BM25 en toda la suite (scorer de los autores, top-5, macro de los 4 subconjuntos): mini (776 consultas) precisión 0,021 / recall 0,188; completa (6.889 consultas, 714 documentos, 78.189 fragmentos) precisión 0,014 / recall 0,114. Por subconjunto en la completa, recall: privacy_qa 0,190; contractnli 0,143; maud 0,007; cuad 0,117.

Fuente: `aj10-closure-v2/runs/lbr/retrieval-pack-F.json`, `runs/lbr/bm25-same-sample.json`; `legalbenchrag-mini-bm25-v1/metrics.json`; `legalbenchrag-full-bm25-v1/metrics.json`, `completion-audit.json`.

### 4. ContractNLI: controles triviales de prior de clase (test: 123 documentos, 2.091 decisiones)

| Control | exactitud | F1 macro |
|---|---|---|
| prior global («Entailment» siempre) | 0,463 | 0,211 |
| prior por hipótesis (ajustado en train) | 0,659 | 0,617 |

Son cotas inferiores triviales: no leen el contrato ni identifican evidencia. Fuente: `contract-nli-prior-v1/metrics.json`.

### 5. AutoAIS (verificador de atribución de ALCE): solo arranque

- `autoais-smoke-v1`: falló al cargar (`RuntimeError` de dispositivos al atar pesos dentro del contexto de pesos vacíos); se conserva el fallo.
- `autoais-smoke-v2`: con el atado de pesos fuera de ese contexto, 4 controles en inglés (positivo, número cambiado, negación cambiada, no respaldado) devolvieron las etiquetas esperadas 1, 0, 0, 0 (4/4). Carga 29,1 s. Sin puntuación de benchmark ni calibración jurídica.

Fuente: `autoais-smoke-v1/queue.json`, `failure.log`; `autoais-smoke-v2/completion.json`, `rows.json`, `load.json`.

### 6. Lo que no se ejecutó y por qué

| Rama | estado | motivo |
|---|---|---|
| Legal RAG Bench, generación condición B (0/50) y contraste F − B de corrección | Planned / no evaluado | el servicio Ollama del host se detuvo a las 23:19:24Z y no se pudo reiniciar sin sudo (adenda 5) |
| Legal RAG Bench, 23 respuestas F restantes | Planned | mismo corte; reanudable con `code/run_generate.sh`. Después, por decisión del usuario (2026-11-14), no se completó con un generador local (según `aj10-closure-v4/report.md`, los modelos locales de 8B no son una referencia útil); es decisión de alcance, no fallo |
| LegalBench-RAG mini, generación y métricas de tramos citados (0/40) | Planned | mismo corte y misma decisión |
| ContractNLI de extremo a extremo | Planned | el camino genérico no tiene adaptador de NLI a nivel de documento; solo existen los controles de prior |
| FiscalQA Pro | Verified (comprobación de artefactos) / no ejecutado | datos CC BY 4.0, código MIT, 221 preguntas (commit `6ca3807d`); exige un perfil francés validado y un filtro de versión por fecha que el camino genérico no tiene |
| COLIEE 2026 | Planned | el formulario de acceso exige persona, afiliación, dirección y firma con nombre; no se envió registro ni se inventó identidad |
| ALCE (benchmark) | Planned | solo el arranque de AutoAIS (arriba); sin puntuación |
| LegalBench-RAG: equivalencia byte a byte con el archivo de los autores | no verificable | el enlace oficial de Dropbox devolvió HTML (`public-datasets/legalbenchrag-download.json`); se usó el espejo con hashes y anclas internas verificados (718 archivos, 0 errores de ancla) |

Fuente: `aj10-closure-v2/report-skeleton.json`, `status.json`, `preregistration-addendum-5.md`, `fiscalqa-check/fiscalqa-check.json`; `aj10-closure-v4/report.md` (§«AJ-10 other branches»); registro `execution-progress-v2.json` (`public_suites`).

## Lectura

- En Legal RAG Bench, la composición de Atenex (F o B) pone el pasaje de referencia en el top-10 en 0,58–0,60 de las preguntas frente a 0,28 de BM25 sobre las mismas 50 (+0,32 [+0,16; +0,48] para F); en hit@1 no hay diferencia con BM25.
- F y B ordenan casi igual (hit@10 +0,02 [0; +0,06]); la diferencia está en el empaquetado: con el presupuesto WINDOW de 16k la referencia entra en el paquete en 0,72 frente a 0,54 con 3.000 tokens (+0,18 [+0,08; +0,28]).
- Con `qwen3:8b`, 13 de 27 respuestas F son correctas (0,48 [0,30; 0,67]) y 7 parciales; solo 15/27 citan el pasaje de referencia. Es una muestra incompleta: las 27 son las que se generaron antes del corte, en orden de pregunta.
- En LegalBench-RAG mini, F supera a BM25 en recall top-5 sobre las mismas 40 consultas (0,306 frente a 0,240, sin IC); el empaquetado contiene el 83 % de los caracteres de referencia, pero solo el 55 % en maud.
- ContractNLI y AutoAIS aportan solo controles: no hay resultado de Atenex en esas suites.

## Límites

- Muestras pequeñas (50 y 40 consultas) y generación incompleta (27/50 F, 0/50 B, 0/40 LBR): no hay contraste de corrección F − B.
- Perfil en inglés traducido y no validado; los rerankers y el método se desarrollaron sobre derecho peruano en español.
- Las suites públicas pueden estar en los datos de entrenamiento de los modelos.
- Revisión de las 27 respuestas por dos subagentes Claude frente a la respuesta de referencia, sin revisión humana ni lectura de la fuente.
- Tiempos de respuesta contaminados por un proceso externo en la GPU compartida (adenda 4).
- privacy_qa de LBR mini excluye 20 de 194 preguntas por un archivo ilegible en NTFS (adenda 1).
- Los IC de §1 los calculó este catálogo; no figuran en los archivos del experimento.

## Discrepancias

- `aj10-closure-v2/status.json` resume el resultado como «inconclusive (partial public end-to-end)» y el `report-skeleton.json` etiqueta la rama de recuperación de LRB como «supported (vs BM25 diagnostic on same queries)» sin IC; los IC calculados aquí sostienen esa etiqueta para hit@5 y hit@10, no para hit@1.
- El paper (`Cap_7_cierre.tex`, `Cap_6.tex`) solo menciona que las suites públicas siguen con los resultados de recuperación de `aj10-closure-v2` y que FiscalQA y COLIEE no se ejecutaron; no da cifras, así que no hay discrepancia numérica.
- La adenda 4 dice que la generación F se detuvo por tiempo de espera «after 32 answers»; la adenda 5, `metrics-F.json` y la carpeta `runs/lrb/answers-F/` registran 27 respuestas F. Este catálogo usa 27 (los archivos existentes).
- El archivo `experiments/legalbenchrag-full-preflight.txt` no contiene datos de la suite (es un volcado de procesos del sistema); no se usó.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/aj10-closure-v2/` — `freeze.json` sha256 `0509825ab65f85c93e44d15f571d0c94dd1aee2f337d124728361ed5b6601660` (118 miembros, 2026-11-14T00:07:36Z); `preregistration.md` + adendas 1–5; `status.json`; `report-skeleton.json`; `gate-decision-AJ-10.json` (propuesta `not_closed` del 2026-11-13, superada por la de `aj10-closure-v4`); `runs/lrb/`, `runs/lbr/`; `fiscalqa-check/fiscalqa-check.json`. Costo de API de pago: USD 0 (`status.json`).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/legal-rag-bench-bm25-v1/` (`manifest.json`, `metrics.json`, `results.json`).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/legalbenchrag-mini-bm25-v1/` y `legalbenchrag-full-bm25-v1/` (`manifest.json`, `metrics.json`, `results.json`, `completion-audit.json`; la cola de la completa terminó con código 143, pero todos los artefactos se verificaron y las 6.889 puntuaciones se recalcularon con el scorer fijado).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/contract-nli-prior-v1/` (`manifest.json`, `metrics.json`, `predictions.json`).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/autoais-smoke-v1/`, `autoais-smoke-v2/` (`freeze-v1.json`).
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/public-datasets/` — `legal-rag-bench/`, `legalbenchrag-mirror*` (validación del espejo), `contract-nli*` (validación: test 123 documentos, 17 hipótesis), `ALCE*` (revisión `334fa2e7dd32040c3fef931a123c4be1a81e91a0`), `legalbenchrag-download.json` (descarga oficial fallida).
- Datos legibles por máquina: `data/24-suites-publicas.json`.
- Id AJ: AJ-10 (rama de suites públicas).
