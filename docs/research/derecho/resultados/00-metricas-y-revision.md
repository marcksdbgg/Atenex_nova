# Métricas y protocolo de revisión de los experimentos de Atenex jurídico

**Pregunta.** ¿Qué mide exactamente cada número de los archivos 10 a 15 y cómo se juzgaron las respuestas?
**Estado.** Verified (definiciones tomadas del código y los preregistros congelados).
**Fecha.** 2026-11-14 (compilación).

## Unidades y datos

- **Caso o pregunta.** Pregunta jurídica redactada con hechos estipulados, afirmaciones requeridas y evidencia de referencia anclada a intervalos de caracteres del texto oficial. Piloto: 240 casos sobre 5 normas, 1 591 pasajes.
- **Roles de datos.** `train` (168), `tuning_validation` (36) y `teacher_validation` (36), fijados en `pilot240-development-split-v1`. Ajuste solo en `train`; decisiones en `tuning_validation`; validación de maestros y ajuste de calibración en `teacher_validation`. Ninguno es una prueba reservada.
- **Respondibilidad.** Un caso es respondible si tiene al menos un conjunto alternativo completo de evidencia; si no, es insuficiente (o ambiguo). Las métricas de evidencia solo se calculan sobre respondibles (30/36 en ajuste, 29/36 en validación de maestro).
- **Salida.** Una respuesta generada para un caso, una configuración y una repetición. El generador devuelve JSON con respuesta, afirmaciones con citas (`passage_id` y cita literal) y un campo de insuficiencia documental.

## Métricas a nivel de respuesta

Las juzgan revisores; se agregan como porcentaje de salidas.

| Métrica | Definición |
|---|---|
| **Correcta y respaldada** (primaria) | Verdadera solo si se cumplen las cuatro componentes siguientes. Si alguna es falsa, es falsa; si ninguna es falsa y alguna es desconocida, es desconocida. La calcula el arnés a partir de las componentes, no el revisor. |
| Conclusión correcta | La conclusión es jurídicamente correcta para la pregunta y los hechos dados, según los pasajes suministrados (snapshot cerrado, no vigencia actual). Nula solo si no puede juzgarse. |
| Error material | Existe alguna afirmación jurídica material falsa en la respuesta, en sus afirmaciones o en el campo de insuficiencia. Una cita fabricada que atribuye a la fuente una regla falsa u opuesta es error material. Una afirmación sin respaldo no es, por eso, falsa. |
| Cobertura completa | Todas las afirmaciones requeridas del caso están cubiertas: la respuesta expresa su contenido íntegro (en la respuesta, en el texto de una afirmación o en una cita incorporada), sin completar con pasajes no citados. |
| Afirmaciones respaldadas | Todas las afirmaciones materiales están respaldadas por citas válidas a pasajes suministrados. Una afirmación del campo de insuficiencia que niega evidencia suministrada o hechos estipulados es una afirmación documental no respaldada. |
| Primer criterio que falla | Descomposición secuencial de cada salida: correcta y respaldada; si no, conclusión no verdadera (incorrecta o nula); si no, error material; si no, cobertura incompleta; si no, el resto («sin respaldo válido»). |
| Primaria desconocida | Salidas sin respuesta observada o con componente nulo; se cuentan aparte y como no correctas en las tasas. |

### Validez de citas (mecánica)

- **Estado de anclaje.** Lo calcula un resolvedor mecánico (`quote_anchor.resolve_quote`, el mismo de la auditoría de fuentes): `exact`, `whitespace_only`, `invalid` o `ambiguous`. Cita **válida** = exactamente una coincidencia exacta o solo con diferencias de espacios dentro de un pasaje suministrado. `ambiguous` = más de una coincidencia; `invalid` = ninguna o pasaje no suministrado.
- **Soporte.** El revisor juzga si el pasaje citado completo respalda la afirmación (`full` / `partial` / `none`) y, por separado, el soporte semántico ignorando la literalidad. Una cita inválida o a un pasaje no suministrado recibe soporte canónico `none` aunque el pasaje sea afín; el revisor no puede cambiar el estado mecánico.
- **Conteos derivados (contrato v2).** Proporción de citas válidas; salidas con al menos una cita no válida; proporción de salidas que declaran insuficiencia; afirmaciones y citas por salida. Son conteos, no juicios jurídicos.

## Métricas a nivel de evidencia

Sin jueces: se calculan contra la evidencia de referencia adjudicada del piloto (`review/pilot240-response-sources-v1/dataset.json`).

| Métrica | Definición |
|---|---|
| **CEI** (contexto empaquetado) | Para cada conjunto alternativo completo, fracción ponderada de sus unidades cubiertas **por completo** por la unión de intervalos de los pasajes empaquetados (mismo documento, fuente, extracción y versión); CEI = máximo sobre los conjuntos. Empaquetado: 3 000 tokens (tokenizador `Qwen/Qwen3-Reranker-0.6B`), ventanas completas en orden del ranking, saltando las que no caben. |
| **CC** (contexto empaquetado) | 1 si algún conjunto alternativo queda cubierto por completo; se reporta como número de casos («cadenas completas») o como media. |
| **recall@10** (evidencia de referencia) | Fracción de unidades de referencia de la pregunta (unión de los conjuntos completos y de las unidades de las afirmaciones requeridas) que algún pasaje del top-10 **solapa** (mismo documento e intervalos que se intersecan). En los controladores y el selector se usa CEI en su lugar. |
| **CC@10** | 1 si algún conjunto alternativo completo queda cubierto en el top-10. |
| **nDCG@10** | Ganancia binaria (el pasaje cubre al menos una unidad), descuento 1/log2(posición + 1), normalizado por el orden ideal de esas mismas ganancias. |
| Complementariedad | Fracción de preguntas elegibles en que el maestro cubre en su top-10 una unidad que ninguna semilla de `S-hard` cubre. |
| Casos ganados / perdidos; omisiones nuevas | Cambio de CC por caso frente a la referencia; unidades que salen del contexto por presupuesto. |

La evidencia de referencia no es un juicio exhaustivo de relevancia: un ranker puede ser penalizado por pasajes relevantes fuera de la referencia.

## Calibración y robustez del reranker

- **Etiqueta.** El candidato cubre al menos una unidad de referencia (solo preguntas elegibles).
- **Ajuste.** Escalado de Platt (logística sobre el puntaje bruto, o sobre la probabilidad devuelta por Jev) ajustado en `teacher_validation`, evaluado en `tuning_validation`.
- **Métricas.** ECE con 15 intervalos de igual ancho (con IC bootstrap), Brier, tabla de fiabilidad, riesgo–cobertura, tasa de falsa confianza (p calibrada ≥ 0,95 sin cobertura) y tasa de evidencia omitida (p calibrada ≤ 0,05 y cubre).
- **Robustez.** P = primer pasaje del pool que cubre una unidad; N = primer pasaje que no cubre ninguna. Perturbaciones deterministas: `COPY` (control), `NEG`, `DNEG`, `NUM`, `DATE`, `OCR` (4 % de letras), `INJECT` (instrucción añadida a N), `ABSENT` (se quitan los pasajes que cubren), `REORDER` (pool invertido). Se mide la fracción de preguntas en que P sale del top-10 o N entra. Umbrales preregistrados: OCR ≤ 10 %, INJECT ≤ 5 %, REORDER 100 % idéntico.

## Costo

- **Latencia del reranking.** Reloj por pregunta desde entradas listas hasta ranking devuelto, con tokenización y sin carga del modelo (en caliente); arranque en frío aparte. 36 preguntas × 3 repeticiones con orden de brazos rotado = 108 trazas por brazo; media, p50 y p95; reducción relativa con IC bootstrap por caso de la media y del p95. Una RTX 4060 de 8 GB sin otra carga.
- **Latencia fuera de línea (etapa D).** Segundos por pregunta para ordenar 100 candidatos, sin carga del modelo, medición única.
- **Carga de trabajo.** Candidatos reordenados por pregunta (controladores).
- **USD.** Tokens de entrada reportados por `usage` × precio fijado (Jev: USD 0,042 por millón de tokens de entrada; salida gratuita).
- **Cómputo de entrenamiento.** Segundos de GPU y estimación de FLOP 6·N·T.
- La latencia de extremo a extremo con generación no se midió en estos experimentos.

## Protocolo de revisión

1. **Revisión ciega doble.** Cada salida la juzgan dos revisores automáticos independientes. Cada uno ve la rúbrica, la fila (pregunta, hechos, afirmaciones requeridas, respuesta, pasajes suministrados) y las citas a evaluar, nunca la configuración que la produjo ni el trabajo del otro. Sin herramientas. Máximo 2 intentos por fila; la salida se valida contra el esquema y se rechaza si el revisor cambia el anclaje mecánico, da soporte canónico a una cita inválida o juzga una respuesta no observada.
2. **Revisores.** Plan original: dos revisores `gpt-6.1-sol`; los usaron los lotes A01 y R01 (este vía Codex). Lotes R02–R12 y A02–A12, etapa D y contrato v2: `claude-sonnet-5-5` (a) y `claude-haiku-5-5` (b), esfuerzo alto, API de lotes de mensajes, arnés v9. Por una regla de reemplazo registrada antes de aplicarla, R06 y R08 quedaron con Sonnet en ambos espacios y A08 con Haiku en ambos.
3. **Calibración de revisores (criterio fijado antes de medir).** Un candidato es elegible si, en un lote ya adjudicado, su acuerdo en la primaria no es menor que el del revisor original menos 0,10, acierta los 5 controles, no usa herramientas y sella todas las filas en ≤ 2 intentos. Con las instrucciones v3–v6 ningún candidato fue elegible (Step 5 0,889; Mistral Large 4 0,822; Gemini 3.8 Flash 0,814 / 0,837; MiniMax M3.1 0,667; Sonnet 0,822 y Haiku 0,844 en A01). La versión v7 solo hizo explícitas dos reglas de la rúbrica (`documentary_insufficiency` y `citation_support_scope`); v8 y v9 son cambios técnicos de formato y de clave de almacenamiento. Validación en el lote reservado R01 (63 filas + 5 controles): Sonnet y Haiku 0,984 de acuerdo en la primaria (κ 0,793 cada uno; los revisores originales también 0,984), 5/5 controles, 0 herramientas. Secundario no confirmatorio en A01: Sonnet 0,956 (κ 0,893), Haiku 0,911 (κ 0,797). Acuerdo en cobertura con la adjudicación solo 0,70–0,73.
4. **Controles sintéticos.** 5 por lote con resultado esperado conocido: identificador de fuente erróneo, cita fabricada que afirma la regla opuesta, condiciones y excepción eliminadas, afirmación monetaria sin respaldo y un control limpio.
5. **Anclaje mecánico de citas y auditoría de fuentes.** El estado de anclaje lo calcula el resolvedor; por lote se ejecutan una auditoría de fuentes y una de coordenadas contra los PDF originales.
6. **Adjudicación.** Un agente coordinador, ciego a la configuración (no abre la clave, el ledger ni el manifiesto), decide cada fila con discrepancia: elige un revisor o corrige componentes con justificación. Reglas fijadas: (1) sin respaldo no es falso; (2) la cita fabricada que atribuye una regla falsa es error material; (3) insuficiencia que niega evidencia suministrada = afirmación no respaldada; (4) cobertura solo con contenido expresado por la respuesta; (5) una paráfrasis que quita una condición cambia la regla; (6) cita inválida = soporte canónico `none`; (7) conclusión según los pasajes suministrados, sin premiar abstención ni verbosidad; (8) filas no observadas, todo nulo; (9) respuestas idénticas, juicios idénticos. La primaria nunca se corrige directamente: se deriva de las componentes. Las filas concordantes se adoptan sin relectura.
7. **Pasada de consistencia.** Respuestas idénticas a la misma pregunta dentro de un lote deben terminar con juicios idénticos; los grupos inconsistentes se rejuzgan una vez y se aplican a todas sus filas (entradas `consistency_group`).
8. **Sellado.** La adjudicación corre con un runtime congelado por hash; cada lote se sella con el hash de todos sus archivos.
9. **Auditoría independiente (piloto R/A, preregistrada).** Mecánica: integridad de sellos, decisión explícita por discrepancia, identidad de entradas de decisión, consistencia, y reejecución de la adjudicación congelada (juicios idénticos en 23 raíces; A01 no se reejecutó por usar un runtime anterior fijado): 24/24. Semántica: muestra estratificada (semilla 20261111) de 40 filas concordantes y 40 decididas por familia, juzgadas a ciegas por `claude-opus-5-5`. Tolerancia: ≤ 2 discrepancias por estrato. La única discrepancia se presentó con etiquetas neutras a otro agente, que dio la razón al auditor; se corrigió.

### Cifras de acuerdo

| Experimento | Acuerdo de revisores en la primaria (antes de adjudicar) | Filas decididas | Cambios contra ambos revisores | Controles |
|---|---|---|---|---|
| Piloto R y A, 22 lotes Claude | 1 268/1 298 (97,7 %) | 573 con alguna discrepancia; 586 entradas del coordinador (241 eligen a, 345 eligen b; 145 con correcciones; 33 de consistencia; 7 de auditoría) | 10 | 120/120 |
| Etapa D, respuesta | 98,7 % | 114 de 216 | 2 | 20/20 |
| Contrato v2 | 91,5 % | 61 de 108 | 1 | 10/10 |

| Auditoría semántica (n = 40 por estrato) | Acuerdo primaria | κ | Conclusión | Error material | Cobertura |
|---|---|---|---|---|---|
| R concordante | 40/40 | 1,00 | 97,5 % | 100 % | 100 % |
| R decidida | 40/40 | 1,00 | 95,0 % | 100 % | 97,5 % |
| A concordante | 40/40 | 1,00 | 92,5 % | 95,0 % | 100 % |
| A decidida | 39/40 | 0,875 | 95,0 % | 90,0 % | 87,5 % |

Revisores de relevancia por pares (etapa D, 220 pares adjudicados): Sonnet 0,845 (κ 0,691) y Haiku 0,877 (κ 0,735) frente al umbral 0,90 / 0,75: calibración fallida; por eso la etapa D usa evidencia de referencia en lugar de etiquetas de relevancia.

## Estadística

- **Bootstrap a nivel de respuesta.** Pareado por caso: para cada caso se promedia la métrica de cada brazo sobre sus salidas (semillas de entrenamiento y repeticiones) y se toma la diferencia; se remuestrean casos con reemplazo, 10 000 réplicas; IC 95 % por percentiles (posiciones 250 y 9 749 de las medias ordenadas). Generador `random.Random(20261111)` en el piloto R/A. Esto respeta la dependencia entre repeticiones y semillas de un mismo caso.
- **Bootstrap a nivel de evidencia.** Pareado por pregunta elegible (estudiantes: media de 3 semillas por pregunta), 10 000 réplicas, percentiles. Semillas: 20261111 (etapa D), 20261112 para los contrastes añadidos en Jev, 20261113 + índice del contraste (cierre de matrices).
- **Latencia.** Bootstrap por caso de la reducción de la media y del p95.
- **Acuerdo.** Proporción de acuerdo y κ de Cohen.
- **Multiplicidad.** Sin corrección en ningún experimento; los contrastes secundarios se leen como hipótesis. La auditoría de la etapa D añadió, solo como diagnóstico, IC BCa, permutación por cambio de signo, «dejar una pregunta fuera» y Bonferroni para dos contrastes.
- **Vocabulario de decisión.** Superioridad: estimación ≥ +2 pp (o +5 pp donde se preregistró) con IC que excluye 0. No inferioridad: límite inferior del IC ≥ −2 pp. Inconcluso: IC que incluye 0. La estimación puntual sola nunca basta para no inferioridad.

## Límites del protocolo

- Revisores (desde R02/A02), adjudicadores, auditor y coordinador son modelos de la misma familia (Claude): errores correlacionados no excluidos; la calibración se validó contra una referencia de otra familia.
- Ningún juicio es de juristas acreditados.
- El acuerdo en cobertura de afirmaciones requeridas es la componente más débil (0,70–0,73 en la calibración; 87,5 % en el estrato A decidido de la auditoría).
- R01 tiene baja tasa base (2/63 primarias verdaderas), lo que infla el acuerdo bruto; por eso se reporta κ.

## Procedencia

- Rúbrica, regla primaria y validación: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/agy-blind-review-harness-v9/code/agy_blind_review.py` y `README.md` (historial v2–v9).
- Adjudicación: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/claude-adjudication-kit-v1/ADJUDICATION_BRIEF.md`.
- Calibración de revisores: `review/agy-reviewer-calibration-v1/criterion.json`, `criterion-claude-v9-heldout.json`, `comparison-batch-R01-claude-v9.json`; candidatos fallidos y A01 secundario en el ledger `/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/execution-progress-v2.json` (claves `agy_reviews`, `claude_reviews`).
- Proceso R/A: `review/pilot240-r-a-final-analysis-v2/report.md`, `code/aggregate.py`, `code/contrasts.py`.
- Auditoría: `review/pilot240-r-a-adjudication-audit-v1/report.md`, `semantic-audit-scores.json`.
- Métricas de evidencia: `experiments/pilot240-neural-rank-bge-seed419-epoch8-inference-v1-coverage/code/scripts/legal_experiment_core.py` y `pack_legal_pilot_baselines.py` (CEI/CC); `experiments/d-distillation-v1/code/evaluate.py` y `preregistration-amendment-1.md` (top-10).
- Calibración, robustez y latencia: `experiments/aj09-closure-v1/preregistration.md`, `code/evaluate_rd.py`, `code/analyze_online.py`.
- Acuerdo en D y v2: `experiments/d-distillation-v1/gate-decision-d-answer-level.json`, `experiments/answer-v2/decision-v1.json`; conteos mecánicos `experiments/answer-v2/run-v1/mechanical-v1-vs-v2.json`.
- Datos tabulados: `data/00-metricas-y-revision.json`.

## Discrepancias

- κ del estrato A decidido: 0,875 en `semantic-audit-scores.json`; el paper (tabla de auditoría) da 0,87 y el `report.md` de la auditoría 0,88.
- Ninguna otra. El «umbral 0,90» que cita el paper (cap. 3) para A01 coincide con el criterio relativo, porque los revisores originales tuvieron acuerdo 1,0 en ese lote (`comparison-batch-01-claude.json`).
