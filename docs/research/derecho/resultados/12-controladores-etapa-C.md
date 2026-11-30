# Controladores de profundidad de reranking: siempre reordenar frente a reglas, clasificadores tabulares, Laya, método externo y Jev

**Pregunta.** ¿Puede un controlador decidir por pregunta cuántos candidatos reordenar con el especialista (0, 20, 50 o 100) y ahorrar costo sin perder evidencia, frente a reordenar siempre los 100?
**Estado.** Verified (nivel de evidencia y latencia del reranking; la respuesta final no se midió).
**Fecha.** 2026-10-19 a 2026-10-22 (repeticiones fuera de línea de los controladores) y 2026-11-13 (medición en línea y `C-JEV`).

## Diseño

- **Datos.** Piloto de 240 casos sobre 5 normas, partición `pilot240-development-split-v1`. Los controladores aprendidos se ajustan en `train` (133 respondibles con el resultado de las 4 acciones conocido) y se eligen en `tuning_validation` (30 respondibles de 36). `teacher_validation` queda fuera de ajuste, selección y evaluación. Todo es dato de desarrollo; no hay prueba reservada.
- **Acciones.** `KEEP_0` (orden RRF `H0` sin reranker), `RERANK_20`, `RERANK_50`, `RERANK_100`: ordenar por el especialista el prefijo de esa longitud, conservando el resto. Siempre se conservan los 100 candidatos y el mismo empaquetado de 3 000 tokens.
- **Especialista.** Elegido en `tuning_validation` a profundidad 100 por cadenas completas y CEI: BGE sin ajuste (17/30, CEI 0,733) frente a `Qwen/Qwen3-Reranker-0.6B` (16/30, 0,726).
- **Objetivo de entrenamiento.** Por caso de `train`, la menor profundidad que maximiza CC y luego CEI. Distribución: 104 casos con 0, 23 con 20, 5 con 50 y 1 con 100.
- **Características.** 25 numéricas por pregunta (puntajes y márgenes de BM25, denso e híbrido, solapamiento Jaccard léxico–denso en 20/50/100, longitud de la pregunta, número de fuentes, tokens consumidos…); 6 metadatos jurídicos no observables se marcan como no disponibles. Nunca entran la evidencia de referencia, el puntaje del reranker, el id del caso ni el tiempo medido.
- **Semillas.** 418, 419 y 420 para los controladores aprendidos.
- **Medición en línea (cierre).** 36 preguntas de `tuning_validation`, 3 repeticiones con el modelo cargado y orden de brazos rotado: 108 trazas por brazo, en una RTX 4060 sin otra carga.
- **Criterio de ahorro (preregistrado).** Una cascada se adopta solo si su CEI queda dentro de −2 pp de `C-ALWAYS` (límite inferior del IC), su CC estimado no baja más de 2 pp y la reducción medida es ≥ 25 % del costo medio **y** ≥ 20 % del p95. Los controladores aprendidos se rechazan si su CEI o su CC quedan más de 2 pp por debajo de `C-ALWAYS`, cualquiera sea su costo. `C-JEV` se adopta solo si cumple el margen de calidad, su carga es ≤ 75 % de `C-ALWAYS` y no lo domina `C-RULES`.

## Sistemas y configuraciones comparadas

| Id | Modelo / método | Parámetros clave | Hardware |
|---|---|---|---|
| `C-ALWAYS` | Siempre `RERANK_100` con BGE sin ajuste (`BAAI/bge-reranker-v2-m3`) | — | RTX 4060 8 GB |
| `C-RULES` | Regla congelada de acuerdo entre recuperadores: `KEEP_0` si Jaccard@20 y @50 ≥ 0,75 y margen híbrido ≥ 0,005; `RERANK_20` si ≥ 0,5 y ≥ 0,001; `RERANK_50` si Jaccard@100 ≥ 0,25; si no, 100 (también 100 si falta una característica) | sin ajuste | CPU + RTX 4060 |
| `C-LOGIT` | `LogisticRegression` (lbfgs), rejilla C ∈ {0,1; 1; 10}; imputación por mediana y escalado ajustados en `train` | 3 semillas | CPU |
| `C-TREES` | `HistGradientBoostingClassifier` (100 iteraciones), rejilla de tasa de aprendizaje y hojas | 3 semillas | CPU |
| `C-EXT` | Adaptación del método externo de recuperación adaptativa (s-nlp/External_Adaptive_Retrieval, commit `97d33bf1…`): 6 familias de scikit-learn y voto blando de los dos mejores | 3 semillas; mismas 25 características | CPU |
| `C-LAYA-ZS` / `C-LAYA-CAL` | Laya sin ajuste como agente de elección entre las 4 acciones; sin calibrar / calibrado por pliegues | estado = 25 características serializadas | RTX 4060 8 GB |
| `C-LAYA-FT` (`-RAW` y calibrado) | Laya ajustado con los 133 objetivos de `train` | 8 épocas, micro-lote 2, acumulación 8, LR 1e-5 / 1e-4; 3 semillas | RTX 4060 8 GB |
| `C-JEV` | `jev-1.14.0` sin ajuste, una pregunta de elección con los mismos criterios que `C-LAYA`; decisión = argmax (empates → menos candidatos) | una llamada por pregunta | API externa |

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Calidad:** cadenas completas (CC, en número de casos) y CEI del contexto empaquetado.
- **Costo:** carga de trabajo (candidatos reordenados por pregunta, media); latencia en línea por pregunta (media, p50, p95) y su reducción frente a `C-ALWAYS`; costo propio del controlador (latencia y USD).

## Revisión y calificación

Sin jueces: todas las métricas son mecánicas contra la evidencia de referencia adjudicada del piloto. Los resultados de los controladores tabulares y externos tienen reproducción independiente registrada en el ledger; no se generaron ni revisaron respuestas.

## Resultados

### Techo por profundidad fija (`tuning_validation`, n = 30)

| Profundidad | BGE: CC / CEI | QWEN: CC / CEI |
|---|---|---|
| 0 (`H0`) | 15 / 0,674 | 15 / 0,674 |
| 20 | 17 / 0,728 | 17 / 0,737 |
| 50 | 17 / 0,733 | 16 / 0,726 |
| 100 | 17 / 0,733 | 16 / 0,726 |

### Controladores (`tuning_validation`, n = 30 respondibles)

| Controlador | CC | CEI | Carga media (candidatos) | Decisión |
|---|---|---|---|---|
| `C-ALWAYS` | 17 | 0,733 | 100 | referencia |
| `C-RULES` | 17 | 0,733 | 80 | rechazado por ahorro insuficiente en línea |
| `C-LOGIT` (s418 / s419 / s420) | 16 / 16 / 16 | 0,680 | 3,0 | rechazado (calidad: CEI −5,3 pp, 1 cadena menos) |
| `C-TREES` (3 semillas) | 15 | 0,680 | 1,3 | rechazado (calidad) |
| `C-EXT` (3 semillas) | 16 | 0,700 | 4,3 | rechazado (calidad) |
| `C-LAYA-ZS` / `C-LAYA-CAL` | 15 | 0,674 | 0 | rechazado: eligió `KEEP_0` en 204/204 preguntas |
| `C-LAYA-FT` y `C-LAYA-FT-RAW` (3 semillas) | 15 | 0,674 | 0 | rechazado: colapsó a `KEEP_0` en 204/204 |
| `C-JEV` | 17 | 0,733 | 100 | rechazado: eligió `RERANK_100` en 204/204 (168 `train` + 36 ajuste); sin ahorro y dominado por `C-RULES` |

`C-JEV`: acuerdo ante inversión del orden de opciones 36/36; costo propio 0,31 s por pregunta y USD 0,04 por 1 000 preguntas. Tiempo de entrenamiento de `C-LAYA-FT`: 76,5 / 79,8 / 80,2 s por semilla.

### Latencia en línea de la cascada por reglas (108 trazas por brazo)

| Brazo | Media (s) | p50 (s) | p95 (s) |
|---|---|---|---|
| `C-ALWAYS` (BGE sin ajuste sobre 100) | 1,902 | 1,892 | 2,078 |
| `C-RULES` en línea | 1,550 | 1,771 | 2,060 |

| Reducción frente a `C-ALWAYS` | Estimación | IC 95 % (bootstrap por caso) | Umbral |
|---|---|---|---|
| Media | 18,5 % | [10,4; 26,8] | ≥ 25 % |
| p95 | 0,9 % | [−2,1; +4,1] | ≥ 20 % |

## Lectura

- Ningún controlador cumple el criterio de ahorro. `C-RULES` conserva la calidad de reordenar siempre (17 cadenas, CEI 0,733) y ahorra 18,5 % en la media, pero solo 0,9 % en el p95: la cola de latencia no cambia.
- Los controladores aprendidos (tabulares, externo, Laya) eligen profundidades muy bajas y pierden entre 1 y 2 cadenas completas y 3–6 pp de CEI: quedan fuera del margen de calidad.
- Laya, con o sin ajuste, colapsa a no reordenar nunca; Jev sin ajuste elige reordenar siempre. Ninguno aprende la decisión intermedia.
- Reordenar 20 candidatos ya alcanza las 17 cadenas completas con BGE, pero ningún controlador identifica de antemano qué preguntas lo necesitan con suficiente precisión.

## Límites

- 30 preguntas respondibles de desarrollo; sin prueba reservada; coberturas de los controladores sin intervalo de confianza.
- El objetivo de entrenamiento está muy desbalanceado (104 de 133 casos con profundidad 0).
- La calidad se mide solo a nivel de evidencia: la respuesta final con controladores no se generó (432 trabajos preparados, generación no ejecutada).
- Latencia medida en una sola RTX 4060 y solo para `C-ALWAYS` y `C-RULES`; para los controladores aprendidos solo hay carga de trabajo. No incluye la generación.
- 6 de las 25 características (metadatos jurídicos) no son observables y quedan como no disponibles.

## Procedencia

- Política de acciones: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-routing-policy-v1/policy.json`.
- Techo por profundidad: `experiments/pilot240-bge-action-coverage-v1/results.json`, `experiments/pilot240-qwen-action-coverage-v1/results.json`.
- Tabulares (`C-ALWAYS`, `C-RULES`, `C-LOGIT`, `C-TREES`): diseño `experiments/pilot240-tabular-controller-preparation-v3/design.json`; resultados `experiments/pilot240-tabular-controllers-v1/results.json`.
- Externo: `experiments/pilot240-external-controller-design-v1/design.json`; `experiments/pilot240-external-controllers-v1/results.json`.
- Laya: `experiments/pilot240-laya-controllers-v1/results.json`; `experiments/pilot240-laya-ft-controllers-v1/results.json`.
- En línea y `C-JEV`: `experiments/aj09-closure-v1/evaluation/analysis-online.json` y `runs/jev/cjev.json`; reglas de decisión en `aj09-closure-v1/preregistration.md` (sha256 `08369206d1688cacaa5c450fda3a9ee4dc9b930c8cc3e893a484149081ba3baf`); decisiones en `aj09-closure-v1/decision-table.md`; `freeze.json` de la carpeta sha256 `69a2bd7b8fa2131e8898cfc61492dab585a541b888cee0a4c5533c6b32dfafff`.
- Respuesta no ejecutada: ledger `/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/execution-progress-v2.json`, `phases.AJ-09.controller_preparation`.
- Datos tabulados: `data/12-controladores-etapa-C.json`.
- Id del plan: AJ-09 (rama C).

## Discrepancias

- `decision-table.md` redondea el CEI de `C-LOGIT`/`C-TREES` a 0,680 y el de `C-EXT` a 0,700; los archivos dan 0,6799 y 0,6998. Sin efecto en la decisión.
- El paper (cap. 7) agrupa los controladores como «reglas, Jev y aprendidos» rechazados por ahorro insuficiente; según los archivos, solo `C-RULES` y `C-JEV` se rechazan por ahorro: los aprendidos se rechazan por el margen de calidad.
