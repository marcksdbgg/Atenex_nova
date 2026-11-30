# Reranker general (Laya) frente a especialista (BGE) con la misma supervisión: ranking y respuesta final

**Pregunta.** Con la misma supervisión jurídica y el mismo pool de candidatos, ¿puede el modelo general Laya, sin ajuste o ajustado, sustituir al reranker especialista BGE ajustado, medido en la evidencia que llega al generador y en la respuesta final?
**Estado.** Verified (análisis adjudicado final con auditoría independiente).
**Fecha.** 2026-10-22 (cobertura del contexto empaquetado) – 2026-11-11 (análisis adjudicado final v2); cobertura top-10 consolidada el 2026-11-13.

## Diseño

- **Datos.** Piloto de 240 casos redactados sobre 5 normas (Constitución, Código Penal, Código Procesal Penal, Nuevo Código Procesal Constitucional, Decreto Legislativo de arbitraje), 1 591 pasajes. Partición `pilot240-development-split-v1`: 168 `train` / 36 `tuning_validation` / 36 `teacher_validation`.
- **Evaluación.** Los 36 casos de `tuning_validation` (30 respondibles con conjunto completo de evidencia y 6 con evidencia insuficiente), en 12 lotes de 3 casos. Es validación de ajuste: sirve para decidir, no es prueba reservada.
- **Supervisión del ajuste.** 220 pares pregunta–pasaje del rol `train`, adjudicados (149 relevantes / 71 no relevantes; 2 desconocidos excluidos). Idéntica para BGE y Laya.
- **Semillas y repeticiones.** Brazos ajustados con semillas de entrenamiento 418, 419 y 420; época 8 fijada de antemano, sin selección por resultados (épocas 1, 2 y 4 solo descriptivas). Cada caso se generó 3 veces por configuración (semillas de generación 418/419/420): 9 respuestas por caso en los brazos ajustados (324 por brazo) y 3 en `LAYA-ZS` (108). Total 756 salidas.
- **Pool común.** Fusión RRF `H0` top-100 por pregunta; cada reranker reordena esos 100. Empaquetado común: presupuesto de 3 000 tokens (tokenizador `Qwen/Qwen3-Reranker-0.6B`), ventanas completas en el orden del ranking, se saltan las que no caben.

## Sistemas y configuraciones comparadas

| Id | Modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `H0` | Fusión RRF de BM25 y recuperador denso | top-100, sin reranker | — |
| `LAYA-ZS` | `convaiinnovations/laya-multilingual` (rev. `1720e3e3…`) sin ajuste; pregunta de relevancia tipo «noul» | máx. 2 048 tokens | RTX 4060 8 GB |
| `LAYA-FT-s{418,419,420}-e8` | El mismo, ajuste completo con los 220 pares (321 908 995 parámetros entrenables) | entropía cruzada blanda sobre las opciones false/true; 8 épocas, micro-lote 1, acumulación 16 (112 actualizaciones), LR codificador 1e-5 / cabeza 1e-4, coseno, decaimiento 0,01 | RTX 4060 8 GB |
| `BGE-FT-s{418,419,420}-e8` (`SPECIALIST-FT`) | `BAAI/bge-reranker-v2-m3` (rev. `953dc6f6…`), ajuste completo con los mismos 220 pares (567 755 777 parámetros) | BCE sobre el logit nativo; mismo protocolo; inferencia fp16, máx. 1 024 tokens, lote 4 | RTX 4060 8 GB |
| Generador | `qwen3:8b` (Ollama, digest `500a1f067a9f…`) | `num_ctx` 8192, `num_predict` 768, temperatura 0,2, `think` falso, salida JSON (respuesta, afirmaciones con citas literales, campo de insuficiencia) | RTX 4060 8 GB |

Filas de contexto en la tabla de top-10 (`BGE-ZS`, `QWEN`, `JINA`, `JEV`): ver `15-matrices-finales-R-C-A-D.md` y `13-destilacion-etapa-D-y-jev.md`.

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Primaria (respuesta):** correcta y respaldada.
- **Secundarias (respuesta):** conclusión correcta, error material, todas las afirmaciones materiales respaldadas, cobertura completa de afirmaciones requeridas; primer criterio que falla.
- **Evidencia:** CEI y CC del contexto empaquetado (cobertura completa del intervalo); recall@10, CC@10 y nDCG@10 de la evidencia de referencia en el top-10 (solapamiento de intervalo).
- **Regla de sustitución:** no inferioridad de Laya frente al especialista con margen de −2 pp (límite inferior del IC).

## Revisión y calificación

- Revisión ciega doble por fila: cada revisor ve la rúbrica, la fila y los pasajes, nunca la configuración ni el otro revisor. Lote R01: revisores `gpt-6.1-sol` (vía Codex). Lotes R02–R12: `claude-sonnet-5-5` (a) y `claude-haiku-5-5` (b), arnés v9; R06 y R08 quedaron con Sonnet en ambos espacios por la regla de reemplazo registrada.
- El estado de anclaje de cada cita se calcula mecánicamente y el revisor no puede cambiarlo.
- Adjudicación de cada discrepancia por un coordinador ciego a la configuración; pasada de consistencia entre respuestas idénticas; 5 controles sintéticos por lote (60/60 correctos en R).
- Proceso conjunto R y A (22 lotes Claude): acuerdo en la primaria antes de adjudicar 1 268/1 298 (97,7 %); 573 filas con alguna discrepancia; 10 filas cambiaron la primaria contra ambos revisores.
- Auditoría independiente: mecánica 24/24 raíces; semántica ciega con `claude-opus-5-5` sobre 40 filas concordantes y 40 decididas de R: 40/40 y 40/40 (κ 1,00).

## Resultados

### Evidencia que llega al generador (`tuning_validation`, 30 respondibles)

Contexto empaquetado (presupuesto de 3 000 tokens):

| Configuración | Cadenas completas (CC) | CEI |
|---|---|---|
| `BGE-FT-s418-e8` | 16/30 | 0,755 |
| `BGE-FT-s419-e8` | 17/30 | 0,779 |
| `BGE-FT-s420-e8` | 17/30 | 0,772 |
| `LAYA-FT-s418-e8` | 2/30 | 0,094 |
| `LAYA-FT-s419-e8` | 6/30 | 0,232 |
| `LAYA-FT-s420-e8` | 4/30 | 0,161 |
| `LAYA-ZS` | 0/30 | 0,010 |

Media de semillas por pregunta: `BGE-FT` CC 0,556 y CEI 0,769; `LAYA-FT` CC 0,133 y CEI 0,162; `LAYA-ZS` CC 0 y CEI 0,010. Referencia: `E0-HYBRID-BGE` (BGE sin ajuste) 17/30. Descriptivo, sin intervalo.

Evidencia de referencia en el top-10 (sin empaquetar, n = 30):

| Sistema | recall@10 | CC@10 | nDCG@10 |
|---|---|---|---|
| `H0` | 0,763 | 0,567 | 0,903 |
| `LAYA-ZS` | 0,154 | 0,067 | 0,128 |
| `LAYA-FT` s418 / s419 / s420 | 0,375 / 0,482 / 0,284 | 0,300 / 0,333 / 0,200 | 0,237 / 0,388 / 0,239 |
| `BGE-FT` s418 / s419 / s420 | 0,867 / 0,868 / 0,857 | 0,633 / 0,633 / 0,633 | 0,965 / 0,944 / 0,950 |
| `BGE-ZS` | 0,832 | 0,633 | 0,950 |

### Respuesta final por brazo (`tuning_validation`, 36 casos)

| Brazo | n | Correcta y respaldada | Conclusión correcta | Error material | Afirm. respaldadas | Cobertura completa |
|---|---|---|---|---|---|---|
| `BGE-FT` | 324 | 14,2 % | 76,2 % | 27,2 % | 21,0 % | 28,4 % |
| `LAYA-FT` | 324 | 6,2 % | 54,9 % | 44,4 % | 8,6 % | 11,7 % |
| `LAYA-ZS` | 108 | 0,0 % | 63,0 % | 48,1 % | 0,9 % | 2,8 % |

Primaria desconocida: 1 salida en `BGE-FT`, 2 en `LAYA-FT`.

Por configuración (n = 108 cada una):

| Configuración | Correcta y respaldada | Conclusión | Error material | Afirm. respaldadas | Cobertura |
|---|---|---|---|---|---|
| `BGE-FT-s418-e8` | 14,8 % | 78,7 % | 23,1 % | 24,1 % | 25,9 % |
| `BGE-FT-s419-e8` | 16,7 % | 75,9 % | 27,8 % | 23,1 % | 28,7 % |
| `BGE-FT-s420-e8` | 11,1 % | 74,1 % | 30,6 % | 15,7 % | 30,6 % |
| `LAYA-FT-s418-e8` | 2,8 % | 50,0 % | 53,7 % | 2,8 % | 12,0 % |
| `LAYA-FT-s419-e8` | 11,1 % | 63,0 % | 36,1 % | 13,0 % | 13,9 % |
| `LAYA-FT-s420-e8` | 4,6 % | 51,9 % | 43,5 % | 10,2 % | 9,3 % |
| `LAYA-ZS` | 0,0 % | 63,0 % | 48,1 % | 0,9 % | 2,8 % |

Contrastes pareados por caso (pp, n = 36 casos, IC 95 %):

| Contraste | Correcta y respaldada | Conclusión | Error material | Afirm. respaldadas | Cobertura |
|---|---|---|---|---|---|
| `BGE-FT` − `LAYA-FT` | +8,0 [+2,5; +14,5] | +21,3 [+10,5; +33,3] | −17,3 [−29,6; −4,9] | +12,3 [+5,9; +19,4] | +16,7 [+7,1; +27,8] |
| `LAYA-FT` − `LAYA-ZS` | +6,2 [+0,9; +13,3] | −8,0 [−16,4; −0,3] | −3,7 [−16,4; +9,6] | +7,7 [+1,2; +15,7] | +9,0 [+1,9; +17,6] |
| `BGE-FT` − `LAYA-ZS` | +14,2 [+5,2; +25,0] | +13,3 [−0,6; +26,9] | −21,0 [−38,0; −4,0] | +20,1 [+9,6; +31,5] | +25,6 [+12,7; +40,1] |

### Primer criterio que falla en cada respuesta

| Brazo | n | Correcta y respaldada | Conclusión incorrecta | Error material | Cobertura incompleta | Sin respaldo válido |
|---|---|---|---|---|---|---|
| `BGE-FT` | 324 | 46 (14 %) | 77 (24 %) | 23 (7 %) | 145 (45 %) | 33 (10 %) |
| `LAYA-FT` | 324 | 20 (6 %) | 146 (45 %) | 32 (10 %) | 108 (33 %) | 18 (6 %) |
| `LAYA-ZS` | 108 | 0 (0 %) | 40 (37 %) | 14 (13 %) | 51 (47 %) | 3 (3 %) |

### Cómputo de entrenamiento (época 8, misma RTX 4060)

| Semilla | `BGE-FT` s de cómputo | `LAYA-FT` s de cómputo |
|---|---|---|
| 418 | 1 086,3 | 699,9 |
| 419 | 834,3 | 569,4 |
| 420 | 852,7 | 547,7 |

La comparación con cómputo igualado y las curvas por época están en `15-matrices-finales-R-C-A-D.md`.

## Lectura

- El especialista ajustado supera a Laya ajustado en la respuesta final: +8,0 pp en la primaria (IC [+2,5; +14,5]); el límite inferior excluye el margen de −2 pp, así que la sustitución por Laya no se sostiene.
- La diferencia mayor está en la conclusión (+21,3 pp) y el error material (−17,3 pp): con el orden de `LAYA-FT` llegan menos cadenas completas de evidencia al contexto (2–6 de 30 frente a 16–17).
- El ajuste ayuda a Laya frente a su versión sin ajuste (+6,2 pp, IC [+0,9; +13,3]), pero no lo acerca al especialista.
- El orden se mantiene en las tres semillas: el peor `BGE-FT` (11,1 %) iguala al mejor `LAYA-FT` (11,1 %) en la primaria.
- Incluso en el mejor brazo, el fallo dominante es la cobertura incompleta (45 % de las respuestas): conclusión correcta y sin error, pero falta una condición, excepción o plazo exigido.

## Límites

- 36 casos de validación de ajuste sobre 5 normas; sin prueba reservada; resultados no extensibles al resto del corpus.
- Las semillas de entrenamiento y las repeticiones no son preguntas independientes; el bootstrap remuestrea casos.
- Revisores de 11 de 12 lotes, adjudicadores y auditor son modelos Claude; las filas concordantes se adoptaron sin relectura (la auditoría muestreó 40 en R sin discrepancias).
- La evidencia de referencia no es un juicio exhaustivo de relevancia.
- Costo y latencia de generación: no medidos en este experimento.

## Procedencia

- Análisis adjudicado: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-r-a-final-analysis-v2/` (`report.md`, `aggregate-R.txt`, `contrasts.txt`, `generated-tables/`, `code/aggregate.py`, `code/contrasts.py`, `code/make_tables.py`). Raíces de adjudicación: `review/pilot240-rank-codex-adjudication-v1/blind-review-batch-01` y `review/pilot240-rank-claude-adjudication-v1/blind-review-batch-02…12`.
- Auditoría: `review/pilot240-r-a-adjudication-audit-v1/` (`report.md`, `mechanical-audit.json`, `semantic-audit-scores.json`).
- Cobertura empaquetada: `experiments/pilot240-neural-rank-{bge,laya}-seed{418,419,420}-epoch8-inference-v1-coverage/results.json`, `experiments/pilot240-neural-rank-laya-zs-inference-v1-coverage/results.json`; comparación agregada `review/pilot240-primary-rank-coverage-comparison-v1/summary.json` (`freeze.json` sha256 `ef04eb673cadedf372f0d246b8d0d6526a3a547f6746376706e561e16572a3b0`).
- Top-10: `experiments/aj09-closure-v1/evaluation/evaluation-rd.json`.
- Entrenamiento: `experiments/pilot240-neural-rank-ft-protocol-v6/manifest.json`; `experiments/pilot240-neural-rank-ft-{bge-seed418-v2,bge-seed419-v3,bge-seed420-v3,laya-seed418-v2,laya-seed419-v2,laya-seed420-v2}/results.json`.
- Generación: `experiments/pilot240-neural-rank-response-preparation-v1/manifest.json`.
- Datos tabulados: `data/10-reranker-etapa-R.json`.
- Id del plan: AJ-09 (rama R; piloto R/A).

## Discrepancias

- El paper (tabla de auditoría) da κ 0,87 para el estrato A decidido y `report.md` de la auditoría da 0,88; el archivo de puntajes da 0,875 (afecta a `11-aplicabilidad-etapa-A.md`, no a R).
- Las tasas de CEI empaquetado de `LAYA-FT` (0,09–0,23) son mucho más bajas que su recall@10 (0,28–0,48): no es contradicción, son métricas distintas (cobertura completa del intervalo dentro del presupuesto de 3 000 tokens frente a solapamiento en el top-10).
