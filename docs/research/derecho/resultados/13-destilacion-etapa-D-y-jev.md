# Destilación de un reranker compacto (estudiantes frente a maestros) y Jev como reranker, maestro y selector

**Pregunta.** ¿Puede un cross-encoder pequeño, entrenado con etiquetas blandas de un maestro (`BGE-FT`, `LAYA-FT` o Jev), igualar al especialista `BGE-FT` en cobertura de evidencia y en calidad de respuesta, con menor latencia? ¿Cómo rinde Jev sin ajuste como reranker y como maestro?
**Estado.** Verified (ranking y respuesta; la auditoría independiente de la adjudicación a nivel de respuesta queda Planned).
**Fecha.** 2026-11-11 (etapa D, ranking y respuesta) y 2026-11-12 (pista Jev).

## Diseño

- **Datos.** Piloto de 240 casos sobre 5 normas, partición `pilot240-development-split-v1`: 168 `train` / 36 `teacher_validation` / 36 `tuning_validation`. Todo es dato de desarrollo; no hay prueba reservada.
- **Entrenamiento de estudiantes.** Solo preguntas `train` (111 casos con supervisión). Etiquetas duras: los 220 pares adjudicados del piloto (149 relevantes / 71 no relevantes). Conjunto blando, idéntico para todos los maestros: esos 220 pares más los 8 primeros candidatos `H0` no etiquetados de cada pregunta de entrenamiento = 893 pares (673 solo blandos). La auditoría reconstruyó las listas y confirmó 0 casos de validación o ajuste en el entrenamiento.
- **Semillas.** 418, 419 y 420; época 8 fija, sin selección por resultados. En ranking se reporta la media de las 3 semillas; a nivel de respuesta se fijó de antemano la semilla 419.
- **Validación del maestro.** En `teacher_validation` (29 de 36 preguntas con conjunto completo de evidencia). Pasa si su recall@10 no queda más de 2 pp por debajo de `S-hard` (regla a) o si en ≥ 20 % de las preguntas cubre en el top-10 una unidad que `S-hard` no cubre (regla b).
- **Decisión sobre estudiantes.** En `tuning_validation` (30 de 36 elegibles): recall@10 ≥ +2 pp sobre `S-hard`, IC que excluya 0 y CC@10 no menor de −2 pp.
- **Cambio de métrica (enmienda 1, antes de cualquier resultado de estudiantes).** La calibración prevista de revisores de relevancia falló (acuerdo 0,845 / κ 0,691 y 0,877 / κ 0,735, umbral 0,90 / 0,75). La métrica pasó de nDCG@10 con etiquetas adjudicadas a cobertura de la evidencia de referencia (recall@10 primaria, CC@10 y nDCG@10).
- **Nivel de respuesta (enmienda 2, antes de generar).** Brazos nuevos `S-hard-s419` y `S-reranker-s419`; 36 casos de `tuning_validation` × 3 repeticiones = 108 salidas por brazo. Brazos de referencia ya adjudicados del piloto R: `BGE-FT-s419-e8` y `LAYA-FT-s419-e8` (mismos casos, otros paquetes de revisión). Pool `H0` top-100, empaquetado y generador idénticos al piloto R.
- **Pista Jev.** Preregistrada antes de la primera llamada al servicio. Tres papeles: (b) etiquetas blandas para `S-Jev` sobre los mismos 893 pares; (a) reranker de los pools `H0` top-100 de las 72 preguntas de validación y ajuste (7 200 pares); (c) puntajes de selector `A-JEV` (720 pares; ver `11-aplicabilidad-etapa-A.md`).

## Sistemas y configuraciones comparadas

| Id | Modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `H0` | Fusión RRF de BM25 y recuperador denso (`E0-HYBRID`), sin reranker | top-100 | — |
| `BGE-FT` (maestro) | `BAAI/bge-reranker-v2-m3` ajustado con los 220 pares; `pilot240-neural-rank-ft-bge-seed419-v3`, época 8 | semilla 419 fija como maestro | RTX 4060 8 GB |
| `LAYA-FT` (maestro) | `convaiinnovations/laya-multilingual` ajustado con los 220 pares; `pilot240-neural-rank-ft-laya-seed419-v2`, época 8 | semilla 419 | RTX 4060 8 GB |
| `BGE-ZS` | `BAAI/bge-reranker-v2-m3` sin ajuste (fila descriptiva) | — | RTX 4060 8 GB |
| `JEV` | Servicio remoto `jev-1.14.0` (endpoint `api.typesafe.ai/v1/systemone`), sin ajuste; una llamada por par; puntaje = probabilidad «sí» devuelta | instrucción fija sha256 `a8e88af1…`; empates por orden del pool | API externa |
| `S-hard` | Estudiante `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (rev. `1427fd652930…`, ~118 M parámetros), solo etiquetas duras (220) | 8 épocas, acumulación 16, AdamW 2e-5 coseno, máx. 512 tokens; 112 actualizaciones | RTX 4060 8 GB |
| `S-reranker` / `S-Laya` / `S-Jev` | Mismo estudiante; BCE con etiqueta dura + 0,5 × BCE con la probabilidad del maestro (`BGE-FT` / `LAYA-FT` / `JEV`) sobre 893 pares | 448 actualizaciones | RTX 4060 8 GB |
| Generador | `qwen3:8b` en Ollama 0.40.15, digest `500a1f067a9f…` | `num_ctx` 8192, `num_predict` 768, temperatura 0,2, `think` falso, formato JSON | RTX 4060 8 GB |

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Ranking:** recall@10 de la evidencia de referencia (primaria), CC@10 y nDCG@10 con ganancia binaria; complementariedad frente a `S-hard`.
- **Respuesta:** correcta y respaldada (primaria); conclusión correcta, error material, todas las afirmaciones materiales respaldadas, cobertura de todas las afirmaciones requeridas (secundarias, exploratorias).
- **Costo:** segundos por pregunta para ordenar 100 candidatos (sin carga del modelo); USD de API.

## Revisión y calificación

- **Ranking:** sin jueces. Métricas mecánicas contra la evidencia de referencia adjudicada del piloto. La auditoría independiente recalculó todas las cifras con código propio (diferencia máxima 1,2e-16).
- **Respuesta:** revisión ciega doble con el arnés v9 (revisor a `claude-sonnet-5-5`, revisor b `claude-haiku-5-5`), paquetes que mezclan los dos brazos nuevos en orden aleatorio con 5 controles reutilizados por lote. Adjudicación por coordinador de las discrepancias con el kit del piloto R, pasada de consistencia incluida. Controles 20/20 correctos; acuerdo entre revisores en la primaria 0,9873; 114 de 216 filas decididas por el coordinador; 2 filas cambiaron la primaria en contra de ambos revisores. Revisores, adjudicadores y coordinador son modelos Claude.

## Resultados

Intervalos: bootstrap pareado por pregunta o caso, 10 000 remuestreos, percentil 95 %. Estudiantes en ranking: media de 3 semillas. Sin corrección por multiplicidad.

### Ranking en `tuning_validation` (n = 30)

| Sistema | recall@10 | CC@10 | nDCG@10 |
|---|---|---|---|
| `H0` | 0,763 | 0,567 | 0,903 |
| `BGE-FT` (s419) | 0,868 | 0,633 | 0,944 |
| `LAYA-FT` (s419) | 0,482 | 0,333 | 0,388 |
| `BGE-ZS` | 0,832 | 0,633 | 0,950 |
| `JEV` | 0,868 | 0,633 | 0,959 |
| `S-hard` | 0,786 | 0,589 | 0,899 |
| `S-reranker` | 0,823 | 0,600 | 0,941 |
| `S-Laya` | 0,774 | 0,578 | 0,820 |
| `S-Jev` | 0,845 | 0,633 | 0,932 |

Rango entre semillas (recall@10): `S-hard` 0,782–0,790; `S-reranker` 0,822–0,825; `S-Laya` 0,764–0,783; `S-Jev` 0,841–0,850.

### Contrastes de ranking en `tuning_validation` (pp)

| Contraste | recall@10 | CC@10 | nDCG@10 |
|---|---|---|---|
| `S-reranker` − `S-hard` | +3,7 [+0,3; +8,4] | +1,1 [−6,7; +10,0] | +4,2 [−1,3; +9,8] (auditoría) |
| `S-Laya` − `S-hard` | −1,2 [−4,2; +2,1] | −1,1 [−6,7; +3,3] | no medido |
| `S-Jev` − `S-hard` | +6,0 [+1,2; +11,6] | +4,4 [−2,2; +13,3] | +3,3 [−0,4; +7,4] |
| `S-Jev` − `S-reranker` | +2,2 [+0,2; +4,7] | — | — |
| `S-Jev` − `S-Laya` | +7,2 [+2,7; +12,7] | — | — |
| `S-Jev` − `JEV` | −2,3 [−6,8; +1,0] | — | — |
| `S-Jev` − `BGE-FT` | −2,3 [−5,3; 0,0] | — | — |
| `S-reranker` − `BGE-FT` (auditoría) | −4,5 [−8,7; −1,0] | — | — |
| `JEV` − `H0` | +10,5 [+3,3; +19,2] | +6,7 [0,0; +16,7] | +5,6 [−0,9; +14,1] |
| `JEV` − `BGE-FT` | +0,1 [−2,5; +2,6] | 0,0 [0,0; 0,0] | +1,5 [−1,7; +5,2] |
| `JEV` − `BGE-ZS` | +3,7 [0,0; +8,0] | 0,0 [0,0; 0,0] | +0,9 [−2,6; +5,0] |
| `JEV` − `LAYA-FT` | +38,7 [+25,0; +52,8] | +30,0 [+13,3; +46,7] | +57,1 [+45,7; +68,4] |
| `JEV` − `S-hard` | +8,3 [+1,8; +15,7] | +4,4 [−4,4; +16,7] | +6,0 [+0,9; +12,0] |

Fragilidad de `S-reranker` − `S-hard` (auditoría): 7 preguntas suben, 2 bajan, 21 empatan; IC BCa [+0,9; +10,5]; permutación por cambio de signo p = 0,066; 21,5 % de las medias bootstrap quedan por debajo de +2 pp; quitar una de 4 preguntas lleva el límite inferior a ≤ 0; con Bonferroni para dos contrastes el intervalo al 97,5 % llega a 0. Para `S-Jev` − `S-hard` (análisis post hoc): 7 suben, 1 baja, 22 empatan; ningún «dejar una fuera» lleva el límite inferior a ≤ 0 (mínimo +0,5 pp); por semilla +6,8 / +5,4 / +5,7 pp.

### Validación de maestros (`teacher_validation`, n = 29)

| Maestro | recall@10 | Δ frente a `S-hard` (pp) | Complementariedad | Decisión |
|---|---|---|---|---|
| `BGE-FT` | 0,989 | +2,8 [0,0; +6,2] | 6,9 % | pasa por la regla a |
| `LAYA-FT` | 0,483 | −47,8 [−64,3; −31,0] | 6,9 % | no pasa |
| `JEV` | 1,000 | +3,9 [+0,8; +7,9] | 10,3 % | pasa por la regla a |

`H0` también tiene 0,989 en esta partición y `BGE-FT` cubre exactamente las mismas unidades que `H0` en las 29 preguntas: esta validación muestra no inferioridad en el techo, no que el maestro añada evidencia.

### Decisiones registradas sobre estudiantes

| Estudiante | Decisión | Detalle |
|---|---|---|
| `S-reranker` | ganancia de ranking solo en recall@10; inconclusa a nivel de respuesta | no inferioridad en CC@10 no demostrada; con nDCG@10 no se sostiene |
| `S-Laya` | no promovido | su maestro no pasa la validación y el estudiante no mejora a `S-hard` |
| `S-Jev` | ganancia de ranking solo en recall@10 | no inferioridad en CC@10 no demostrada (límite −2,2 pp); con nDCG@10 no se sostiene; brazo de respuesta no medido |

### Latencia (36 preguntas de `teacher_validation` × 100 candidatos, misma RTX 4060)

| Sistema | s por pregunta | Nota |
|---|---|---|
| `BGE-FT` | 2,013 (1,844 solo cómputo) | lote 4; carga del modelo 7,07 s excluida |
| `LAYA-FT` | 1,192 (1,006 solo cómputo) | carga 8,81 s excluida |
| `S-reranker` (media de 3 semillas) | 0,181 (rango 0,177–0,188) | lote 16; carga excluida, no medida |

Aceleración frente a `BGE-FT`: 11,1 veces (reducción de 91,0 %). Medición única, sin p95 y con distinto tamaño de lote; las cifras de latencia en línea con `S-Jev` y el reranker de dos etapas están en `15-matrices-finales-R-C-A-D.md`.

### Nivel de respuesta (`tuning_validation`, 36 casos × 3 repeticiones = 108 salidas por brazo)

| Brazo | Correcta y respaldada | Conclusión correcta | Error material | Afirmaciones respaldadas | Cobertura completa |
|---|---|---|---|---|---|
| `BGE-FT-s419-e8` (referencia) | 16,7 % | 75,9 % | 27,8 % | 23,1 % | 28,7 % |
| `LAYA-FT-s419-e8` (referencia) | 11,1 % | 63,0 % | 36,1 % | 13,0 % | 13,9 % |
| `S-hard-s419` | 16,7 % | 67,6 % | 30,6 % | 28,7 % | 21,3 % |
| `S-reranker-s419` | 13,0 % | 87,0 % | 11,1 % | 29,6 % | 22,2 % |

`LAYA-FT-s419-e8` tiene 1 salida con primaria desconocida; `S-reranker-s419` tiene 1 fallo técnico (sin respuesta) contado como no correcta.

| Contraste (pp, n = 36 casos) | Correcta y respaldada | Conclusión | Error material | Afirm. respaldadas | Cobertura |
|---|---|---|---|---|---|
| `S-reranker` − `S-hard` (preregistrado) | −3,7 [−13,9; +5,6] | +19,4 [+7,4; +32,4] | −19,4 [−33,3; −6,5] | +0,9 [−13,0; +15,7] | +0,9 [−3,7; +7,4] |
| `S-reranker` − `BGE-FT` (descriptivo) | −3,7 [−14,8; +8,3] | +11,1 [+1,9; +23,1] | −16,7 [−30,6; −3,7] | +6,5 [−8,3; +22,2] | −6,5 [−13,9; −0,9] |
| `S-hard` − `BGE-FT` | 0,0 [−10,2; +10,2] | −8,3 [−17,6; −0,9] | +2,8 [−7,4; +12,0] | +5,6 [−7,4; +19,4] | −7,4 [−15,7; −0,9] |
| `S-reranker` − `LAYA-FT` | +1,9 [−10,2; +13,9] | +24,1 [+9,3; +39,8] | −25,0 [−40,7; −9,3] | +16,7 [+0,9; +32,4] | +8,3 [0,0; +18,5] |

Sensibilidad de la primaria `S-reranker` − `S-hard`:

| Variante | Correctas (`S-reranker` / `S-hard`) | Estimación (pp) | IC 95 % |
|---|---|---|---|
| registrada | 14 / 18 | −3,7 | [−13,9; +5,6] |
| solo revisores (sin las 2 filas cambiadas contra ambos) | 14 / 16 | −1,9 | [−11,1; +7,4] |
| casi duplicados todos verdaderos | 15 / 18 | −2,8 | [−13,9; +5,6] |
| casi duplicados todos falsos | 12 / 18 | −5,6 | [−16,7; +5,6] |

Decisión preregistrada: inconclusa (el IC incluye 0). Sustitución del maestro no demostrada (límite inferior por debajo de −2 pp).

### Costo de Jev

8 814 respuestas, todas de `jev-1.14.0`; 6 272 009 tokens de entrada; USD 0,2634 frente a un tope de USD 4,50 (precio USD 0,042 por millón de tokens de entrada). Por paso: etiquetas blandas USD 0,0265 (893), brazo `JEV` USD 0,2124 (7 200), `A-JEV` USD 0,0245 (720). 0 errores HTTP.

## Lectura

- Ningún estudiante sustituye al maestro: `S-reranker` cubre 4,5 pp menos que `BGE-FT` (IC [−8,7; −1,0]) y a nivel de respuesta el contraste preregistrado es inconcluso (−3,7 pp, IC [−13,9; +5,6]) en todas las variantes de sensibilidad.
- El estudiante es 11,1 veces más rápido que `BGE-FT` (0,181 s frente a 2,013 s por pregunta, sin carga del modelo).
- `LAYA-FT` no sirve como maestro (−47,8 pp frente a `S-hard`) y `S-Laya` no mejora a `S-hard`.
- Jev sin ajuste iguala a `BGE-FT` en recall@10 (+0,1 pp, IC [−2,5; +2,6]) y su estudiante `S-Jev` es el mejor estudiante: +6,0 pp sobre `S-hard`, +2,2 pp sobre `S-reranker`; en CC@10 y nDCG@10 los intervalos incluyen 0.
- Con `S-reranker` el generador acierta más la conclusión y comete menos errores materiales que con `S-hard` y que con `BGE-FT`, pero cubre menos afirmaciones requeridas que con `BGE-FT`. Son contrastes secundarios sin corrección por multiplicidad: hipótesis.

## Límites

- Solo datos de desarrollo; 29 o 30 preguntas en ranking y 36 casos en respuesta; los contrastes de ranking descansan en 3 a 9 preguntas no empatadas.
- La evidencia de referencia no es un juicio exhaustivo de relevancia. La métrica se cambió tras fallar la calibración, cuando la dirección maestro frente a `H0` ya se conocía por el piloto R (no ciega para los maestros, ciega para los estudiantes).
- `S-hard` tuvo 112 actualizaciones y las condiciones blandas 448: confusión no controlada en esta medición (el control con igual número de pasos está en `15-matrices-finales-R-C-A-D.md`).
- El bootstrap promedia semillas; la varianza entre semillas no entra en el intervalo.
- A nivel de respuesta: una semilla por brazo; brazos de referencia revisados en otros paquetes; filas concordantes adoptadas sin relectura; revisores, adjudicadores y coordinador de la misma familia de modelos; sin auditoría independiente de esta adjudicación.
- Jev es un servicio externo sin hash de pesos; no es determinista en el segundo decimal (0,94 frente a 0,95 al repetir el mismo par); devuelve 2 decimales, con empates en el corte del top-10 en 13 de 59 preguntas elegibles (invertir el desempate no cambia recall@10 ni CC@10).
- Latencia: una sola medición, lotes distintos, sin p95 ni costo de extremo a extremo. El tiempo de entrenamiento de `S-Jev` semilla 418 se solapó con otro trabajo de GPU.
- Brazos no medidos aquí: `S-Jev` a nivel de respuesta y `S-LLM` (este último se midió después en ranking; ver `15-matrices-finales-R-C-A-D.md`).

## Procedencia

- Etapa D: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/d-distillation-v1`
  - Preregistro `preregistration-v1.md` (sha256 `822bbbe0d2ba4f0267e23a8383646b2bb0ee0fe9398d93cdfe5611bed21ae4f6`), enmienda 1 (`3c088e6ba49ecbf44ea844342e52a6632c29e51102d47b18f45e8705734cb5e6`), enmienda 2 (`a461e6e3fdfb99ba7c5da3355ac65e9a62c18ba0abfc2223f9553ad5ba126d59`).
  - Ranking: `evaluation-v1/evaluation.json` (sha256 `fd83683ddcf97520ff2302ec823c8608c9f252d4a113dc1a8dfebcb7f3eb3785`); puerta `gate-decision-d-pilot.json` y `gate-decision-d-pilot-addendum-1.json`; auditoría `independent-audit-v1.json` (veredicto `pass_with_limitations`); latencia `latency-addendum-v1.json` (corregida por el addendum 1).
  - Respuesta: `answer-level-v1/run-manifest.json`; `answer-level-analysis-v1/analysis.json` (freeze sha256 `b6da04063e57402e5f4ea2b20f711487aa849cf4a999a88f3d8e9e23bac1515c`); `answer-level-sensitivity-v1/sensitivity.json` (freeze sha256 `7f4c291538cd88a9a2b0012f1e17f2848a2ae034a2249085f30517c5b1fb0cd1`); decisión `gate-decision-d-answer-level.json` (sha256 `68bc90e2cbf7a0a54bf091ca8f378c5372d5586281931d008110686727f2df80`).
  - Código de entrenamiento: `code/train_student.py`.
- Pista Jev: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/jev-track-v1` (`freeze.json` sha256 `537fce5c5170d9038a459d97cf5542591d10dea9fdac9ebbe1f29d3450e12a01`); preregistro `preregistration-v1.md` (sha256 `b0188a8dc1431d3a0f15a92c4b6bd88e68fc085ea9492f6ea98cff63d149c8a9`); `evaluation-v1/evaluation.json` (sha256 `e9d83310…`), `evaluation-v1/posthoc-sensitivity.json` (post hoc), `status.json` (gasto y decisiones).
- Datos tabulados: `data/13-destilacion-etapa-D-y-jev.json`.
- Id del plan: AJ-09 (ramas D y Jev).

## Discrepancias

- El preregistro v1 de la etapa D describe el término blando como divergencia KL a temperatura 1; el código (`train_student.py`) usa BCE con la probabilidad del maestro como objetivo, que es lo que describe el preregistro de Jev.
- `latency-addendum-v1.json` decía que 0,18 s incluía la carga del modelo y daba 11,2×; la auditoría y el addendum 1 corrigen: la excluye, 11,1× sin redondear.
- `gate-decision-d-pilot.json` rotuló a `S-reranker` «promoted … no CC degradation»; el addendum 1 lo reemplaza por «ganancia de ranking solo en recall@10; no inferioridad en CC@10 no demostrada».
- El paper (cap. 6) dice que Jev «pasa la puerta de maestro en validación (recall 1.000)»; el archivo precisa que pasa por la regla a (+3,9 pp, IC [+0,8; +7,9]); la complementariedad (10,3 %) no alcanza el 20 %.
