# Recuperación con preguntas en lenguaje llano sobre el corpus completo de 95 normas: caída frente a preguntas expertas y efecto de la reformulación generativa con prioridad por rol de fuente (Q5)

**Pregunta.** ¿Cuánta cobertura de evidencia en el top-10 se pierde cuando la pregunta se escribe sin número de artículo y sin vocabulario legal, y compiten los 95 documentos del corpus? ¿Cuánto recupera una reformulación generativa de la consulta combinada con eliminación de casi duplicados y prioridad de la norma sobre manuales, y qué tan estable es esa ganancia?
**Estado.** Implemented (resultados congelados; sin auditoría independiente; preguntas de desarrollo, no prueba reservada).
**Fecha.** 2026-11-12 (nivel 1) y 2026-11-13 (nivel 2, Q0–Q5, réplica de la reformulación).

## Diseño

- **Preguntas.** Las 72 preguntas de desarrollo de `pilot240-development-split-v1` (36 `tuning_validation` + 36 `teacher_validation`). Las métricas de evidencia se calculan sobre las 59 con conjunto de evidencia de referencia completo (30 `tuning_validation`, 29 `teacher_validation`). Ninguna es prueba reservada.
- **Tres versiones de cada pregunta.**
  - *original*: redacción experta, con número de artículo o norma.
  - *nivel 1* (`tier 1`): se quita solo el identificador (47 de 72 cambian; 40 de las 59 evaluables).
  - *nivel 2* (`tier 2`, lenguaje llano): español cotidiano del Perú, sin identificadores y con 314 términos técnicos sustituidos por descripciones; las 72 se reescriben. Auditoría mecánica en 4 rondas (43 variantes con violación en la ronda 1, 0 al final): ninguna palabra de contenido de las afirmaciones requeridas o de la respuesta aceptable puede aparecer si no estaba en la original. Un solo redactor (Claude Opus 5.5), que conocía los resultados del nivel 1.
- **Corpus.** Corpus piloto: 5 documentos, 1.591 pasajes. Corpus completo: 95 documentos, 19.575 pasajes (ventanas de 1.200 caracteres, paso 1.000; 96 páginas en blanco vaciadas, 257 páginas con OCR sustituido). El procedimiento reproduce exactamente los 1.591 pasajes del piloto. La evidencia de referencia solo está anotada en 4 documentos (EP-40001, EP-70003, EP-2, EP-7).
- **Selección y confirmación (Q0–Q5).** Las 29 preguntas `teacher_validation` eligen la configuración (mejor recall@10 en nivel 2 con BGE-FT); solo la elegida se contrasta de forma confirmatoria en las 30 `tuning_validation`.
- **Réplica de la reformulación.** Cinco tiradas completas de las 216 reescrituras (72 × 3 versiones): 1 = registrada; 2–3 = repetición en el mismo orden; 4 = orden barajado; 5 = modelo descargado antes de cada llamada.
- **Preregistros (sha256 del archivo).**
  - `natural-questions-v2/preregistration-v1.md`: `b169da966614763a284a87247ac1915da33ed2add28bd746923dc4ff1764fc03` (variantes congeladas antes de recuperar: `580a8054e52a699ec785987d1f16f0c5596040a12fa9f888183f53c87bf4c5db`).
  - `retrieval-lay-v1/preregistration-v1.md`: `f4c11628cc2e3bb212a436ae037e304746c68eb1953512fe5dcee71de9644203`; adenda 1: `56148b199aa619b8257a106165f0d9496beb5d4c29276fe9ef70f2ca468dc26b`.
  - `retrieval-lay-v1-rewrite-variance/preregistration-v1.md`: `e0eddca817f05dc270c0a9d8988a4bfc530607b92a4556d1e4b3dd37cfecd49a`; adenda 1 (tiradas 4 y 5, escrita antes de calcular métrica alguna): `40badd63c63c354a563c04caf7f754c1314320c8eb164b865eb7221ab14920fb`.
  - `natural-questions-v1/preregistration-v1.md`: `350285b8dc84c952585c02a056167a78f6b58e0f12de2b9ac2defb09415b0b20`.

## Sistemas y configuraciones comparadas

Ordenadores del top-100 (todos sobre el mismo pool de primera etapa):

| id | modelo y versión | parámetros clave |
|---|---|---|
| `H0` | Híbrido BM25 + denso, sin reranker | Embeddings `llamacpp:2c98a358f2580d4e3fe9d55efa53fb10ac709f74aab356d699fd7bf4f1b1680e` vía Ollama 0.40.15, prefijo de consulta `task: search result \| query: `; RRF k = 60, pesos iguales; top 100 |
| `BGE-FT` | Reranker BGE ajustado, `pilot240-neural-rank-ft-bge-seed419-v3/checkpoint-epoch-08` | semilla 419, época 8; tope 1.024 tokens; puntúa la pregunta tal como se escribió |
| `S-Jev-seed419` | Estudiante destilado, `jev-track-v1/students/S-Jev-seed419/checkpoint-epoch-08` | semilla 419; tope 512 tokens |
| `S-reranker-seed419` | Estudiante destilado (`d-distillation-v1`) | semilla 419; tope 512 tokens |
| `S-hard-seed419` | Estudiante con etiquetas duras (`d-distillation-v1`) | semilla 419; descriptivo |

Configuraciones de recuperación (cada una con los órdenes ninguno / `BGE-FT` / `S-Jev`):

| id | qué cambia respecto de Q0 |
|---|---|
| `Q0` | `H0` tal como en `natural-questions-v2` (se exigió reproducir sus números: 72/72 listas idénticas en las 3 versiones) |
| `Q1-DENSE2` | RRF ponderado: peso 2 al denso, 1 a BM25 |
| `Q2-REFORM` | `qwen3:8b` (digest `500a1f067a9f…`, temperatura 0, semilla 418, `think` desactivado, `num_predict` 512) reescribe la pregunta con vocabulario de la norma, sin inventar números de artículo; primera etapa = RRF de 4 listas (BM25 y denso de la pregunta escrita y de la reescritura). Prompt `rewrite-prompt-v1.txt`, sha256 `b0d32c5e7a1f8326e64e17abf273d9daf3498b2483f5f2241b891150eea97674`, desarrollado con 10 preguntas de entrenamiento |
| `Q3-DEDUP` | Elimina de la lista ordenada el candidato cuyo texto normalizado es casi duplicado (Jaccard de 5-gramas de palabras ≥ 0,9) de otro mejor situado |
| `Q4-ROLE` | Prioridad por rol de fuente tras el reranker: los pasajes de documentos con rol {guía o manual oficial, flujograma oficial, documento de consulta, documento oficial} bajan 5 puestos (27 de 95 documentos, 6.889 de 19.575 pasajes) |
| `Q5-ALL` | Primera etapa de Q2 + Q3 + Q4 |

## Métricas

- **Primaria: recall@10 de evidencia.** Fracción de las unidades de evidencia de referencia cubiertas por algún pasaje del top-10 (mismo documento y solapamiento de caracteres; cobertura estricta).
- **CC@10.** Proporción de preguntas con *toda* la evidencia de referencia en el top-10.
- **nDCG@10.** Calidad del orden con ganancia binaria.
- **pool recall@100.** recall de evidencia en el top-100 de la primera etapa (techo del reranker).
- **Confusión entre documentos.** Proporción de preguntas en que un pasaje de un documento sin evidencia de referencia queda por encima de la primera evidencia dentro del top-10.
- **Cobertura laxa (sensibilidad).** Igual que la estricta, pero un pasaje con el mismo texto en otro documento (≥ 50 % de 5-gramas de una cita de referencia) también cubre.

## Revisión y calificación

No hay revisión humana ni por modelo: las métricas son mecánicas contra la evidencia de referencia anotada. No se generaron respuestas. Controles: (i) `H0` sobre el índice nuevo restringido a los 5 documentos piloto reproduce las métricas registradas del piloto (diferencia 0,000; nDCG |dif| ≤ 0,001); (ii) Q0 reproduce `natural-questions-v2` pregunta por pregunta; (iii) el código integrado en producto reproduce los pools y listas registrados (216/216) antes de usarse en la réplica. Bootstrap pareado por caso, 10.000 remuestras, percentil 95 % (semilla 20261111 en `natural-questions-v2`; 20261113 en `retrieval-lay-v1` y su réplica).

## Resultados

### 1. Caída de cobertura: pregunta original frente a pregunta llana (corpus completo, n = 59)

| Ordenador | recall@10 original | recall@10 nivel 1 | recall@10 nivel 2 | nivel 2 − original [IC 95 %] | peor/mejor |
|---|---|---|---|---|---|
| `H0` | 0,820 | 0,752 | 0,540 | −0,281 [−0,390; −0,179] | 23/1 |
| `BGE-FT` | 0,899 | 0,895 | 0,646 | −0,254 [−0,356; −0,158] | 23/2 |
| `S-reranker-seed419` | 0,859 | 0,839 | 0,582 | −0,277 [−0,392; −0,168] | 27/2 |
| `S-Jev-seed419` | 0,882 | 0,843 | 0,605 | −0,277 [−0,377; −0,184] | 27/0 |
| `S-hard-seed419` | 0,844 | 0,801 | 0,539 | −0,305 [−0,418; −0,202] | 28/2 |

| Ordenador | CC@10 original | CC@10 nivel 2 | dif. [IC 95 %] | nDCG@10 original | nDCG@10 nivel 2 | dif. [IC 95 %] |
|---|---|---|---|---|---|---|
| `H0` | 0,695 | 0,441 | −0,254 [−0,373; −0,153] | 0,750 | 0,426 | −0,324 [−0,413; −0,232] |
| `BGE-FT` | 0,763 | 0,542 | −0,220 [−0,322; −0,119] | 0,798 | 0,533 | −0,265 [−0,351; −0,181] |
| `S-reranker-seed419` | 0,712 | 0,475 | −0,237 [−0,356; −0,119] | 0,765 | 0,443 | −0,322 [−0,406; −0,241] |
| `S-Jev-seed419` | 0,729 | 0,492 | −0,237 [−0,356; −0,136] | 0,805 | 0,485 | −0,320 [−0,406; −0,237] |
| `S-hard-seed419` | 0,712 | 0,424 | −0,288 [−0,407; −0,169] | 0,767 | 0,407 | −0,360 [−0,449; −0,276] |

Primera etapa (`H0`, n = 59): pool recall@100 0,957 (original) → 0,943 (nivel 1) → 0,856 (nivel 2); nivel 2 − original −0,101 [−0,181; −0,034]. Exploratorio, por componente y en nivel 2: BM25 solo 0,556 de pool recall@100 (recall@10 0,283); denso solo 0,907 (recall@10 0,568).

Fuente: `natural-questions-v2/tables.md` (T3) y `natural-questions-v2/evaluation.json` (`T3_full_original_vs_tier2`, `component_retrievers_full`).

### 2. Corpus piloto (5 documentos) frente a corpus completo (95 documentos), recall@10, n = 59

| Ordenador | piloto original | piloto nivel 2 | completo original | completo nivel 2 | completo − piloto, nivel 2 [IC 95 %] |
|---|---|---|---|---|---|
| `H0` | 0,874 | 0,702 | 0,820 | 0,540 | −0,162 [−0,255; −0,079] |
| `BGE-FT` | 0,927 | 0,809 | 0,899 | 0,646 | −0,163 [−0,253; −0,082] |
| `S-reranker-seed419` | 0,904 | 0,728 | 0,859 | 0,582 | −0,146 [−0,234; −0,067] |
| `S-Jev-seed419` | 0,915 | 0,793 | 0,882 | 0,605 | −0,188 [−0,280; −0,099] |
| `S-hard-seed419` | 0,878 | 0,748 | 0,844 | 0,539 | −0,208 [−0,310; −0,116] |

En el corpus piloto, nivel 2 − original (recall@10): `H0` −0,172 [−0,262; −0,090]; `BGE-FT` −0,119 [−0,192; −0,056]; `S-reranker` −0,176 [−0,263; −0,099]; `S-Jev` −0,122 [−0,194; −0,060]; `S-hard` −0,130 [−0,208; −0,060].

Quitar solo el identificador (nivel 1), corpus piloto, preguntas que cambian (n = 40), recall@10: `H0` 0,920 → 0,920; `BGE-FT` 0,963 → 0,948 (−0,015 [−0,035; 0]); `S-hard` 0,945 → 0,922 (−0,023 [−0,050; 0]); `S-reranker` 0,957 → 0,938 (−0,019 [−0,042; 0]). Fuente: `natural-questions-v1-report.md`.

Fuente: `natural-questions-v2/tables.md` (T1, T2).

### 3. Confusión entre documentos y casi duplicados (corpus completo, n = 59)

| Ordenador | versión | tasa de confusión [IC 95 %] | pasajes que adelantan | proporción con el mismo texto (otra edición) |
|---|---|---|---|---|
| `H0` | original | 0,441 [0,322; 0,576] | 70 | 0,24 |
| `H0` | nivel 2 | 0,627 [0,492; 0,746] | 230 | 0,06 |
| `BGE-FT` | original | 0,373 [0,254; 0,492] | 31 | 0,74 |
| `BGE-FT` | nivel 2 | 0,644 [0,525; 0,763] | 183 | 0,10 |
| `S-reranker-seed419` | original | 0,441 [0,322; 0,559] | 55 | 0,44 |
| `S-reranker-seed419` | nivel 2 | 0,729 [0,610; 0,847] | 236 | 0,07 |
| `S-Jev-seed419` | original | 0,373 [0,254; 0,492] | 42 | 0,50 |
| `S-Jev-seed419` | nivel 2 | 0,678 [0,559; 0,797] | 205 | 0,13 |
| `S-hard-seed419` | original | 0,458 [0,322; 0,576] | 50 | 0,50 |
| `S-hard-seed419` | nivel 2 | 0,746 [0,627; 0,847] | 253 | 0,09 |

Con preguntas originales, el documento que más adelanta es otra edición del mismo código (`MINJUS-CPP-2024`); con preguntas llanas son manuales y compilaciones de jurisprudencia (`PJ-CASACIONES-CPP`, `MINJUS-LITIGACION`, `MINJUS-AUDIENCIAS`).

Contar como cobertura el mismo texto en otra edición (cobertura laxa − estricta, recall@10, nivel 2): `H0` +0,048 (0,540 → 0,588); `BGE-FT` +0,039 (0,646 → 0,684); `S-reranker` +0,059 (0,582 → 0,641); `S-Jev` +0,065 (0,605 → 0,670); `S-hard` +0,036 (0,539 → 0,576).

Fuente: `natural-questions-v2/tables.md` (confusión; laxa − estricta).

### 4. Selección de configuración (`teacher_validation`, n = 29; recall@10 en nivel 2, orden `BGE-FT`)

| Configuración | recall@10 |
|---|---|
| `Q0` | 0,6810 |
| `Q1-DENSE2` | 0,6552 |
| `Q2-REFORM` | 0,6810 |
| `Q3-DEDUP` | 0,6897 |
| `Q4-ROLE` | 0,7241 |
| `Q5-ALL` | 0,7356 (elegida) |

Fuente: `retrieval-lay-v1/decision.json`.

### 5. Confirmación de Q5 (`tuning_validation`, n = 30; orden `BGE-FT`; Q5 − Q0)

| Versión | Q0 | Q5 | diferencia [IC 95 %] | peor/mejor |
|---|---|---|---|---|
| nivel 2 (primaria) | 0,6116 | 0,6675 | +0,056 [+0,005; +0,136] | 0/4 |
| original (salvaguarda) | 0,8354 | 0,8485 | +0,013 [−0,020; +0,055] | 1/2 |

Regla preregistrada (ganancia ≥ +0,05, IC excluye 0, original no cae más de 0,02): etiqueta **Supported**. Las demás configuraciones en el mismo subconjunto y métrica (descriptivo): `Q1` +0,036 [−0,016; +0,121]; `Q2` +0,001 [−0,017; +0,020]; `Q3` 0,000 [0,000; 0,000]; `Q4` +0,016 [0,000; +0,043].

Fuente: `retrieval-lay-v1/decision.json`, `retrieval-lay-v1/evaluation.json` (`secondary_vs_Q0`).

### 6. Todas las configuraciones, nivel 2, todas las evaluables (n = 59; diferencia frente a Q0 con el mismo orden)

| Brazo | recall@10 | CC@10 | nDCG@10 | pool recall@100 | confusión |
|---|---|---|---|---|---|
| `Q0` sin reranker | 0,540 | 0,441 | 0,426 | 0,856 | 0,627 |
| `Q0` + `BGE-FT` | 0,646 | 0,542 | 0,533 | 0,856 | 0,644 |
| `Q0` + `S-Jev` | 0,605 | 0,492 | 0,485 | 0,856 | 0,678 |
| `Q1` + `BGE-FT` | 0,652 (+0,006 [−0,045; +0,056]) | 0,559 | 0,553 | 0,914 (+0,058 [+0,017; +0,112]) | 0,610 |
| `Q2` + `BGE-FT` | 0,646 (+0,001 [−0,050; +0,051]) | 0,542 | 0,540 | 0,918 (+0,062 [+0,019; +0,118]) | 0,644 |
| `Q3` + `BGE-FT` | 0,650 (+0,004 [0,000; +0,013]) | 0,559 | 0,532 | 0,856 | 0,644 |
| `Q4` + `BGE-FT` | 0,675 (+0,029 [+0,002; +0,072]) | 0,576 | 0,597 (+0,064 [+0,031; +0,103]) | 0,856 | 0,508 (−0,136 [−0,237; −0,051]) |
| `Q5` + `BGE-FT` | 0,701 (+0,055 [+0,013; +0,110]) | 0,593 (+0,051 [0,000; +0,119]) | 0,616 (+0,083 [+0,042; +0,132]) | 0,918 (+0,062 [+0,019; +0,118]) | 0,508 (−0,136 [−0,220; −0,051]) |
| `Q5` + `S-Jev` | 0,704 (+0,099 [+0,039; +0,173]) | 0,576 (+0,085 [+0,017; +0,169]) | 0,589 (+0,104 [+0,050; +0,168]) | 0,918 | 0,508 (−0,169 [−0,271; −0,085]) |
| `Q5` sin reranker | 0,610 (+0,071 [+0,003; +0,142]) | 0,475 | 0,570 (+0,145 [+0,071; +0,223]) | 0,918 | 0,475 (−0,153 [−0,271; −0,051]) |

Con preguntas originales (n = 59, orden `BGE-FT`): `Q5` 0,906 frente a `Q0` 0,899 (+0,007 [−0,008; +0,028]). Si el reranker puntúa la reescritura en lugar de la pregunta escrita, el recall@10 con preguntas originales baja: `Q2` + `BGE-FT` 0,821 (−0,078 [−0,143; −0,023]); `Q5` + `BGE-FT` 0,838 (−0,061 [−0,116; −0,014]).

Fuente: `retrieval-lay-v1/tables.md` (Secondary — all, original y tier2).

### 7. Eliminación de casi duplicados (Q3): actividad medida

| Brazo | versión | candidatos eliminados en las 72 listas | de ellos, en el top-10 |
|---|---|---|---|
| `Q3` + `BGE-FT` | original | 4 | 2 |
| `Q3` + `BGE-FT` | nivel 1 | 6 | 2 |
| `Q3` + `BGE-FT` | nivel 2 | 4 | 1 |
| `Q5` + `BGE-FT` | original | 7 | 2 |
| `Q5` + `BGE-FT` | nivel 2 | 5 | 1 |

En cambio, la prioridad por rol (Q4) desplaza 299 pasajes que estaban en algún top-10 de las 72 listas de nivel 2 (192 con preguntas originales). Fuente: `retrieval-lay-v1/evaluation.json` (`post_processing_stats`).

### 8. Fragilidad de la ganancia de la reformulación (`tuning_validation`, n = 30; nivel 2; `BGE-FT`; Q5 − Q0)

| Tirada | tipo | Q0 | Q5 | Q5 − Q0 [IC 95 %] | peor/mejor | regla aplicada (descriptivo) | configuración que habría elegido la selección |
|---|---|---|---|---|---|---|---|
| 1 | registrada | 0,6116 | 0,6675 | +0,0559 [+0,0048; +0,1356] | 0/4 | Supported | Q5 |
| 2 | repetición en el mismo orden | 0,6116 | 0,6675 | +0,0559 [+0,0048; +0,1356] | 0/4 | Supported | Q5 |
| 3 | repetición en el mismo orden | 0,6116 | 0,6675 | +0,0559 [+0,0048; +0,1356] | 0/4 | Supported | Q5 |
| 4 | orden barajado | 0,6116 | 0,6342 | +0,0225 [0,0000; +0,0514] | 0/3 | Inconclusive | Q4 |
| 5 | modelo en frío en cada llamada | 0,6116 | 0,6675 | +0,0559 [+0,0048; +0,1356] | 0/4 | Supported | Q5 |

| Promedio | estimación [IC 95 %] |
|---|---|
| tiradas 1–3 (registrado) | +0,0559 [+0,0048; +0,1356] |
| tiradas 1, 4 y 5 | +0,0448 [+0,0048; +0,1003] |
| las 5 tiradas | +0,0492 [+0,0048; +0,1140] |

- Reescrituras idénticas entre tiradas (de 216): 1–2 y 1–3: 216; 1–4: 104; 1–5: 104; 4–5: 102; las cinco: 74. En nivel 2 (de 72): 1–4: 34; 1–5: 35; las cinco: 24.
- Top-10 de `Q5` + `BGE-FT` idéntico en las cinco tiradas: 58/72 (original), 49/72 (nivel 1), 46/72 (nivel 2).
- La ganancia primaria descansa en 4 preguntas; una de ellas (`PE-P02-B-020`) pasa de recall 1,000 a 0,000 en la tirada 4. Las otras tres (`PE-P03-B-004`, `PE-P03-B-006`, `PE-P03-B-009`) mantienen su mejora en las cinco tiradas.
- El pool recall@100 de la primera etapa en nivel 2 no cambia entre tiradas: 0,9183 frente a 0,8563 de Q0 (+0,0620 [+0,0189; +0,1179], n = 59).
- Salvaguarda con preguntas originales: +0,0131 en las cinco tiradas.
- Con orden `S-Jev` (nivel 2, Q5 − Q0): +0,0754 [+0,0143; +0,1587] en tiradas 1–3; +0,0373 [0,0000; +0,0833] en la 4; +0,0595 [0,0000; +0,1429] en la 5.

Fuente: `retrieval-lay-v1-rewrite-variance/tables.md`, `retrieval-lay-v1-rewrite-variance/status.json`.

## Lectura

- Con redacción llana y los 95 documentos compitiendo, el recall@10 cae entre 25 y 31 puntos para todos los ordenadores (IC que excluyen 0); el mejor (`BGE-FT`) pasa de 0,899 a 0,646 y la evidencia completa entra en el top-10 en 42–54 % de las preguntas.
- Quitar solo el número de artículo cuesta poco (entre −0,005 y −0,069 en el corpus completo); la pérdida viene del vocabulario y de la competencia de otros documentos.
- La pérdida de primera etapa viene de BM25 (pool recall@100 0,556 en nivel 2); el recuperador denso se mantiene (0,907).
- Q5 recupera 5,6 puntos de recall@10 en la confirmación (IC [+0,5; +13,6]) sin dañar las preguntas originales. La reformulación sola (Q2) no mejora el top-10 con `BGE-FT` (+0,001), aunque sí el pool (+0,062); la parte estable de la ganancia es la prioridad por rol (Q4), que además baja la confusión en 13,6 puntos.
- La eliminación de casi duplicados (Q3) es casi inerte: 4–7 eliminaciones en 72 listas. La ganancia de Q5 depende de la tirada de la reformulación: con otro orden de llamadas baja a +2,3 puntos y el IC toca 0.

## Límites

- Preguntas de desarrollo conocidas; no hay prueba reservada en este bloque. Unas 30 preguntas evaluables por rol.
- Las variantes llanas las escribió un solo modelo (Claude Opus 5.5), de la misma familia que el generador de preguntas, y no a ciegas respecto del nivel 1; no provienen de usuarios reales. El nivel 2 es una variante dura, más cercana a una cota superior de la brecha que a un usuario promedio.
- La cobertura estricta cuenta como fallo un pasaje correcto de otra edición o de una casación que cita el artículo; la evidencia de referencia solo se anotó en los documentos del piloto.
- Rerankers entrenados solo con pools del corpus piloto; una semilla por reranker.
- Solo recuperación; aquí no se generaron respuestas.
- Réplica de la reformulación: 5 tiradas que no son muestras de una distribución caracterizada; la causa del no determinismo no se identificó (hipótesis no probada: estado de la caché de prompt de Ollama).
- La ganancia confirmatoria (+0,056, límite inferior +0,005) queda apenas por encima de los umbrales preregistrados.

## Discrepancias

Ninguna entre el paper (`Cap_6.tex`, líneas 103–156) y los archivos de resultados en las cifras comprobadas (tabla de recall@10 por corpus y versión; +5,6 pp [+0,5; +13,6]; +1,3 pp; confusión 63–73 %). Nota: el rango «63–73 %» del paper y del informe cubre `H0`, `BGE-FT`, `S-reranker` y `S-Jev`; con `S-hard` el máximo es 0,746.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/natural-questions-v1/` — `freeze.json` sha256 `df46daf565aab668d19ec96032c6f8b771ce0ef9c0ccf26e0706724b5a797f53` (818 archivos); informe `experiments/natural-questions-v1-report.md`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/natural-questions-v2/` — `freeze.json` sha256 `9493fd1014a838e6b6f0c8370e07d6b75a31cfa794e674c4dff15f693a3971a2` (2.411 archivos); `tables.md`, `evaluation.json`, `status.json`; informe `experiments/natural-questions-v2-report.md`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/retrieval-lay-v1/` — `freeze.json` sha256 `df5cea5856e7f4c51ddcc18e65c02a6b24bb453ef028d53bfe3f5804c8bec9ab` (2.654 archivos); `decision.json`, `tables.md`, `evaluation.json`, `status.json`, `run-manifest.json`, `q0-reproduction.json`, `rewrite-prompt-v1.txt`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/retrieval-lay-v1-rewrite-variance/` — `freeze.json` sha256 `003e53251238332ae7c2f1c506a414c324c1fed7b47a5bbf15b9fa59d27fc48e` (2.663 archivos); `tables.md`, `status.json`, `summary.json`, `checks/`.
- Costo: USD 0 en API de pago en `natural-questions-v2`, `retrieval-lay-v1` y `retrieval-lay-v1-rewrite-variance` (`paid_api_spend_usd: 0` en su `status.json`); `natural-questions-v1/status.json` no declara costo (no medido); todo se ejecutó en local.
- Datos legibles por máquina: `data/20-recuperacion-preguntas-llanas.json`.
- Id AJ: ninguno propio; estos experimentos son trabajo de desarrollo previo a la prueba reservada.
