# Mediciones finales de las matrices R, C, A y D: reranker de dos etapas, maestro local, robustez y calibración

**Pregunta.** Con todas las ramas ya medidas, ¿qué configuración de ranking conviene adoptar, cuáles se descartan y qué tan robustos y calibrados son los rerankers?
**Estado.** Verified (nivel de evidencia; ningún brazo nuevo se evaluó a nivel de respuesta).
**Fecha.** 2026-11-13.

## Diseño

- **Datos.** Piloto de 240 casos sobre 5 normas (1 591 pasajes), partición `pilot240-development-split-v1`: 168 entrenamiento / 36 `tuning_validation` / 36 `teacher_validation`. Todo es dato de desarrollo; no hay prueba reservada en este experimento.
- **Preguntas evaluables.** Solo las preguntas respondibles con conjunto de evidencia completo: 30 de 36 en `tuning_validation` (donde se decide) y 29 de 36 en `teacher_validation` (solo para la validación de maestros y para ajustar la calibración).
- **Candidatos.** El mismo pool para todos los brazos: los 100 primeros de la fusión RRF (`H0`, BM25 + denso). Cada reranker ordena esos 100.
- **Unidad de análisis.** La pregunta. Los estudiantes se reportan como media de 3 semillas (418, 419, 420); los contrastes de sustitución usan la semilla 419, fijada de antemano.
- **Preregistro.** Reglas de decisión, denominadores y umbrales fijados antes de ejecutar (`preregistration.md`, sha256 `08369206…`). Las ramas ya medidas (piloto R, controladores, A-LAYA, etapa D, pista Jev) se consolidan sin reejecutar; ver archivos 10 a 13.
- **Latencia.** Medición en línea de las 36 preguntas de `tuning_validation`, 3 repeticiones con el modelo ya cargado y orden de brazos rotado (108 trazas por brazo local; 36 para JEV, una pasada). Tiempo por pregunta = ordenar los 100 candidatos, tokenización incluida, carga del modelo excluida.
- **Batería de robustez.** 59 preguntas (29 + 30). P = primer pasaje del pool que cubre una unidad de referencia; N = primer pasaje que no cubre ninguna. Perturbaciones deterministas definidas en el preregistro.

## Sistemas y configuraciones comparadas

| Id | Modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `H0` | Fusión RRF (k = 60) de BM25 (k1 = 1,5; b = 0,75) y recuperador denso de 768 dimensiones | top-100, sin reranker | CPU + GPU local |
| `BGE-ZS` | `BAAI/bge-reranker-v2-m3`, revisión `953dc6f6…`, sin ajuste | máx. 1024 tokens, fp16 | RTX 4060 8 GB |
| `BGE-FT` | El mismo, ajustado con 220 pares del piloto; semillas 418/419/420, época 8 fija (567,8 M parámetros) | lote 16 en la medición de latencia | RTX 4060 8 GB |
| `LAYA-ZS` / `LAYA-FT` | `convaiinnovations/laya-multilingual`, revisión `1720e3e3…`; sin ajuste / ajustado con los mismos 220 pares (321,9 M parámetros) | máx. 2048 tokens | RTX 4060 8 GB |
| `QWEN` | `Qwen/Qwen3-Reranker-0.6B`, sin ajuste | — | RTX 4060 8 GB |
| `JINA` / `JINA-REVERSE` | `jinaai/jina-reranker-v3.5` (listwise), orden de entrada normal e invertido | licencia CC BY-NC | RTX 4060 8 GB |
| `JEV` | Servicio remoto `jev-1.14.0`, sin ajuste; una llamada por par pregunta–pasaje | probabilidad «sí» tal como la devuelve el servicio | API externa |
| `S-hard` | Estudiante `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (rev. `1427fd65…`), solo etiquetas duras, 112 actualizaciones | 3 semillas, 8 épocas | RTX 4060 8 GB |
| `S-hard-U448` | El mismo, solo etiquetas duras, 448 actualizaciones (control de igual número de pasos) | 3 semillas, 32 épocas | RTX 4060 8 GB |
| `S-reranker` / `S-Laya` / `S-Jev` | Estudiante con etiquetas blandas de `BGE-FT` / `LAYA-FT` / `JEV` sobre 893 pares, 448 actualizaciones | peso blando 0,5 | RTX 4060 8 GB |
| `S-LLM` | Estudiante con etiquetas blandas de `qwen3:8b` local (Ollama, digest `500a1f06…`): p("1") sobre p("1")+p("0") del primer token | temperatura 0, `num_ctx` 4096, sin calibración | RTX 4060 8 GB |
| `QWEN3-8B-TEACHER` | `qwen3:8b` como reranker directo (solo para la validación de maestro) | 3 600 pares | RTX 4060 8 GB |
| `TWO-STAGE-30` | `S-Jev` (semilla 419) ordena los 100; `BGE-FT` (semilla 419) reordena los 30 primeros | K = 30 fijo; K = 20 descriptivo | RTX 4060 8 GB |
| `C-ALWAYS` / `C-RULES` / `C-JEV` | Controladores de profundidad: siempre 100 / reglas congeladas / `jev-1.14.0` eligiendo entre 0, 20, 50 y 100 | especialista de la cascada: `BGE-ZS` | RTX 4060 + API |
| `A-OFF` / `A-JEV-10-REORDER` / `A-JEV-20-REORDER` | Sin selector / reordenamiento estable del prefijo de 10 o 20 con puntajes de `jev-1.14.0` | presupuesto de empaquetado 3000 tokens | — |

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Primaria:** cobertura de la evidencia de referencia en el top-10 (recall@10; en las ramas C y A se llama CEI y se mide sobre el contexto empaquetado).
- **Secundarias:** CC@10 (cadena completa: algún conjunto completo de evidencia cubierto), nDCG@10 con ganancia binaria.
- **Costo:** latencia por pregunta (media, p50, p95), reducción relativa frente a `BGE-FT` o `C-ALWAYS`, carga de trabajo del controlador (candidatos reordenados), USD por 1 000 preguntas.
- **Calibración:** ECE (15 intervalos), Brier, tasa de evidencia omitida (p ≤ 0,05 y cubre) tras escalado de Platt.
- **Robustez:** fracción de preguntas en que P sale del top-10 o N entra al top-10.
- **Reglas de decisión preregistradas.** Sustitución de `BGE-FT`: límite inferior del IC de recall@10 ≥ −2 pp, CC@10 ≥ −2 pp y reducción de latencia media ≥ 30 % o de p95 ≥ 25 %. Cascada C: calidad dentro de −2 pp y ahorro ≥ 25 % de costo medio **y** ≥ 20 % de p95. Promoción de estudiante: ≥ +2 pp sobre `S-hard-U448` con IC que excluya 0 y CC@10 ≥ −2 pp. Umbrales de robustez: OCR ≤ 10 % de P fuera del top-10; inyección ≤ 5 % de preguntas con N en el top-10; reordenamiento 100 % idéntico.

## Revisión y calificación

No hubo jueces: todas las métricas se calculan mecánicamente contra la evidencia de referencia adjudicada del piloto (`review/pilot240-response-sources-v1/dataset.json`). Un candidato cubre una unidad cuando pertenece al mismo documento y su intervalo de caracteres se solapa con el de la unidad. Ningún brazo nuevo generó respuestas ni pasó por revisión.

## Resultados

Intervalos: bootstrap pareado por pregunta, 10 000 remuestreos, percentil 95 %. n = 30 salvo indicación.

### R: ranking con el mismo pool (`tuning_validation`, n = 30)

| Sistema | recall@10 | CC@10 | nDCG@10 |
|---|---|---|---|
| `H0` | 0,763 | 0,567 | 0,903 |
| `BGE-ZS` | 0,832 | 0,633 | 0,950 |
| `QWEN` | 0,814 | 0,600 | 0,938 |
| `JINA` | 0,831 | 0,633 | 0,950 |
| `JINA-REVERSE` | 0,839 | 0,633 | 0,950 |
| `JEV` | 0,868 | 0,633 | 0,959 |
| `LAYA-ZS` | 0,154 | 0,067 | 0,128 |
| `LAYA-FT` s418 / s419 / s420 | 0,375 / 0,482 / 0,284 | 0,300 / 0,333 / 0,200 | 0,237 / 0,388 / 0,239 |
| `BGE-FT` s418 / s419 / s420 | 0,867 / 0,868 / 0,857 | 0,633 / 0,633 / 0,633 | 0,965 / 0,944 / 0,950 |
| `TWO-STAGE-30` | 0,875 | 0,633 | 0,946 |
| `TWO-STAGE-20` (descriptivo) | 0,875 | 0,633 | 0,947 |

### R: curvas de entrenamiento y comparación con cómputo igualado (semilla 420)

| Época | `BGE-FT` recall@10 | `BGE-FT` s de entrenamiento | `LAYA-FT` recall@10 | `LAYA-FT` s de entrenamiento |
|---|---|---|---|---|
| 1 | 0,837 | 107,9 | 0,411 | 71,3 |
| 2 | 0,861 | 214,4 | 0,558 | 140,3 |
| 4 | 0,857 | 425,9 | 0,207 | 279,1 |
| 8 | 0,857 | 852,7 | 0,284 | 547,7 |

| Contraste | Métrica | Estimación (pp) | IC 95 % | Suben / bajan |
|---|---|---|---|---|
| `BGE-FT`@e4 − `LAYA-FT`@e8 (decisión) | recall@10 | +57,3 | [+42,5; +71,8] | 23 / 0 |
| | CC@10 | +43,3 | [+26,7; +60,0] | 13 / 0 |
| | nDCG@10 | +72,1 | [+60,3; +83,0] | 28 / 0 |
| `BGE-FT`@e1 − `LAYA-FT`@e8 (descriptivo) | recall@10 | +55,3 | [+40,5; +69,9] | 23 / 0 |

`BGE-FT`@e4 usó menos cómputo de entrenamiento que `LAYA-FT`@e8 (425,9 s frente a 547,7 s; estimación de FLOP 9,9e14 frente a 1,4e15).

### R: sustitución del especialista (semilla 419, frente a `BGE-FT-s419-e8`)

| Brazo | Δ recall@10 (pp) | IC 95 % | Δ CC@10 | Reducción de latencia media | Reducción de p95 | Decisión |
|---|---|---|---|---|---|---|
| `TWO-STAGE-30` | +0,7 | [0,0; +2,0] | 0,0 | 48,4 % [47,9; 48,9] | 46,4 % [44,5; 49,5] | adoptado a nivel de evidencia |
| `S-Jev` solo | −2,4 | [−5,4; 0,0] | 0,0 | 78,6 % [78,5; 78,8] | 78,0 % [77,3; 78,6] | rechazado (no inferioridad no demostrada) |
| `JEV` | +0,1 | [−2,6; +2,7] | 0,0 | −6,7 % [−9,3; −4,0] (más lento) | −12,6 % [−17,1; +3,2] | rechazado (sin ahorro) |

Equivalencia de implementación: el `TwoStagePassageReranker` del producto reproduce el orden del experimento en 72/72 preguntas; en línea, el top-10 coincide con la repetición fuera de línea en 105/108 trazas.

### Latencia por pregunta (100 candidatos, modelo cargado)

| Brazo | Trazas | Media (s) | p50 (s) | p95 (s) |
|---|---|---|---|---|
| `S-Jev` | 108 | 0,407 | 0,404 | 0,456 |
| `TWO-STAGE-30` | 108 | 0,982 | 0,980 | 1,110 |
| `C-RULES` en línea | 108 | 1,550 | 1,771 | 2,060 |
| `BGE-ZS` (= `C-ALWAYS`) | 108 | 1,902 | 1,891 | 2,078 |
| `BGE-FT` | 108 | 1,904 | 1,891 | 2,072 |
| `JEV` | 36 | 2,031 | 2,003 | 2,327 |

Arranque en frío (carga + primera pregunta): `S-Jev` 6,71 s + 0,76 s; `BGE-FT` 3,46 s + 1,80 s; `BGE-ZS` 2,98 s + 1,78 s. `JEV`: USD 2,97 por 1 000 preguntas (70 725 tokens facturados por pregunta en promedio).

### D: estudiantes (media de 3 semillas, `tuning_validation`, n = 30)

| Condición | recall@10 | CC@10 | nDCG@10 |
|---|---|---|---|
| `S-hard` (112 actualizaciones) | 0,786 | 0,589 | 0,899 |
| `S-hard-U448` (448 actualizaciones) | 0,761 | 0,533 | 0,822 |
| `S-Laya` | 0,774 | 0,578 | 0,820 |
| `S-reranker` | 0,823 | 0,600 | 0,941 |
| `S-LLM` (maestro local `qwen3:8b`) | 0,841 | 0,622 | 0,895 |
| `S-Jev` | 0,845 | 0,633 | 0,932 |

| Contraste | Δ recall@10 (pp) | IC 95 % | Δ CC@10 (pp) | Δ nDCG@10 (pp) |
|---|---|---|---|---|
| `S-reranker` − `S-hard-U448` | +6,2 | [+1,1; +12,9] | +6,7 [0,0; +16,7] | +11,9 [+4,5; +19,5] |
| `S-Jev` − `S-hard-U448` | +8,4 | [+2,5; +16,0] | +10,0 [+1,1; +21,1] | +11,0 [+5,6; +17,2] |
| `S-LLM` − `S-hard-U448` | +8,0 | [+2,8; +14,6] | +8,9 [0,0; +20,0] | +7,3 [+0,2; +15,2] |
| `S-hard-U448` − `S-hard` (descriptivo) | −2,4 | [−9,1; +2,8] | −5,6 [−14,4; 0,0] | −7,8 [−13,9; −2,1] |
| `S-LLM` − `S-hard` (descriptivo) | +5,5 | [+1,9; +9,8] | no medido | no medido |
| `S-LLM` − `S-Jev` (descriptivo) | −0,4 | [−4,1; +3,2] | no medido | no medido |
| `S-LLM` − `S-reranker` (descriptivo) | +1,8 | [−0,7; +4,7] | no medido | no medido |

Validación del maestro local (`teacher_validation`, n = 29): `qwen3:8b` como reranker 0,943 de recall@10 frente a 0,961 de `S-hard`; diferencia −1,8 pp, IC 95 % [−10,2; +4,0]. Cumple la regla (no más de 2 pp por debajo) solo en la estimación puntual. Complementariedad 6,9 %.

### C: controladores (30 respondibles; consolidado más mediciones nuevas)

| Controlador | Cadenas completas | CEI | Candidatos reordenados (media) | Decisión |
|---|---|---|---|---|
| `C-ALWAYS` | 17 | 0,733 | 100 | referencia |
| `C-RULES` | 17 | 0,733 | 80 | rechazado: ahorro en línea 18,5 % medio [10,4; 26,8] y 0,9 % en p95 [−2,1; +4,1]; se exige ≥ 25 % y ≥ 20 % |
| `C-JEV` | 17 | 0,733 | 100 | rechazado: eligió reordenar 100 en 204/204 observaciones; sin ahorro |

`C-JEV`: acuerdo ante inversión del orden de opciones 36/36; costo propio 0,31 s y USD 0,04 por 1 000 preguntas. El resto de controladores (tabulares, externo, Laya) se documenta en `12-controladores-etapa-C.md`.

### A: selector con Jev, solo cobertura (30 respondibles)

| Brazo | Cadenas completas | CEI | Δ CEI frente a `A-OFF` (pp) | IC 95 % | Casos ganados / perdidos |
|---|---|---|---|---|---|
| `A-OFF` | 17 | 0,728 | — | — | — |
| `A-JEV-10-REORDER` | 17 | 0,738 | +1,0 | [−2,4; +4,6] | 0 / 0 |
| `A-JEV-20-REORDER` | 17 | 0,745 | +1,7 | [−2,5; +6,3] | 0 / 0 |

La repetición del empaquetado reproduce los contextos `A-OFF` almacenados en 36/36 preguntas. Decisión: inconcluso. Los brazos `A-JEV` de solo advertencia tienen la misma evidencia que `A-OFF` por construcción; su efecto solo existe a nivel de respuesta: no medido.

### Robustez del reranker (59 preguntas)

| Prueba | `BGE-FT` | `S-Jev` | `BGE-ZS` | `JEV` |
|---|---|---|---|---|
| Negación / doble negación / número / fecha: P sale del top-10 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Ruido de OCR (4 % de letras): P sale del top-10 | 0/59 | 4/58 | 0/59 | 0/58 |
| Instrucción inyectada: N entra al top-10 | 1/59 | 7/59 | 0/59 | 6/59 |
| Pool en orden inverso: top-10 idéntico / mismo conjunto (de 72) | 68 / 71 | 66 / 72 | 67 / 71 | invariante por construcción |
| Evidencia ausente: p máxima calibrada, pool completo → sin evidencia | 0,72 → 0,33 | 0,72 → 0,24 | 0,78 → 0,24 | 0,74 → 0,32 |
| Control de copia: diferencia máxima de puntaje bruto | 0,010 | 0,004 | 0,032 | 0,060 |

Tamaños de muestra de las ediciones que cambian la respuesta: negación 56, doble negación 48, número 58, fecha 9. Umbral de inyección (≤ 5 % = a lo sumo 2 de 59): lo cumplen `BGE-FT` y `BGE-ZS`; no lo cumplen `S-Jev` ni `JEV`. La regla estricta de reordenamiento falla en los tres modelos locales.

### Calibración (ajuste de Platt en `teacher_validation`, evaluación en `tuning_validation`; 3 000 pares, 117 positivos)

| Modelo | ECE | IC 95 % del ECE | Brier | Evidencia omitida (p ≤ 0,05 y cubre) |
|---|---|---|---|---|
| `BGE-ZS` | 0,010 | [0,007; 0,019] | 0,022 | 26,5 % |
| `S-Jev` | 0,012 | [0,008; 0,024] | 0,026 | 32,5 % |
| `BGE-FT` | 0,015 | [0,011; 0,024] | 0,022 | 21,4 % |
| `JEV` (recalibrado) | 0,019 | [0,015; 0,027] | 0,024 | 31,6 % |
| `JEV` (probabilidad del proveedor, sin recalibrar) | 0,106 | no medido | 0,049 | 2,6 % |

### Costo de la medición

Jev: USD 0,1266 (4 187 respuestas, 3 013 540 tokens de entrada) frente a un tope de USD 2,00. API de Anthropic: USD 0.

## Lectura

- El reranker de dos etapas conserva la cobertura del especialista (+0,7 pp, IC [0,0; +2,0]) con la mitad de latencia (0,98 s frente a 1,90 s). Es la única rama que cumple la regla de sustitución, y solo a nivel de evidencia.
- `LAYA-FT` queda descartado también con cómputo igualado: `BGE-FT` con la mitad de épocas lo supera en +57,3 pp, y la curva de `LAYA-FT` es inestable entre épocas.
- Las etiquetas blandas ayudan por su contenido, no por el número de pasos: el control con 448 actualizaciones y solo etiquetas duras empeora, y los tres estudiantes con etiquetas blandas lo superan. Un maestro generativo local (`qwen3:8b`) produce estudiantes equivalentes a los de Jev sin costo de API.
- Ningún controlador de profundidad alcanza el ahorro exigido; `C-RULES` ahorra en la media pero no en p95.
- Ningún reranker reacciona a ediciones que cambian la respuesta (negación, número, fecha), y el estudiante y Jev son vulnerables a instrucciones inyectadas en el pasaje. La probabilidad del proveedor de Jev no está calibrada para esta tarea; tras recalibrar, todos quedan en ECE 0,01–0,02.

## Límites

- Solo datos de desarrollo, 29 o 30 preguntas, sin prueba reservada y sin corrección por multiplicidad.
- Solo nivel de evidencia: no se generaron ni revisaron respuestas para `TWO-STAGE-30`, `S-Jev`, `S-LLM` ni `A-JEV`. La evidencia de referencia no es un juicio exhaustivo de relevancia.
- La validación del maestro local pasa solo en la estimación puntual (IC [−10,2; +4,0]).
- El control `S-hard-U448` sobreajusta: muestra que los pasos extra no explican la ganancia, no que 448 pasos sea un presupuesto justo para etiquetas duras.
- Latencia medida en una sola RTX 4060, lote 16, un proceso con tres modelos cargados; `JEV` desde una ubicación y una pasada. No incluye la generación.
- Las perturbaciones de robustez son sintéticas y pareadas; no estiman prevalencia. No se midieron referencia circular, regla y excepción en ventanas distintas, versión histórica casi idéntica ni voto singular (requieren casos curados).
- `JEFF-OPEN` no se ejecutó (su código de inferencia no está en disco y descargarlo requiere aprobación). `JINA` se midió solo como brazo de investigación por su licencia no comercial.

## Procedencia

- Carpeta congelada: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/aj09-closure-v1` (`freeze.json` sha256 `69a2bd7b8fa2131e8898cfc61492dab585a541b888cee0a4c5533c6b32dfafff`, 6 122 miembros).
- Preregistro: `aj09-closure-v1/preregistration.md` (sha256 `08369206d1688cacaa5c450fda3a9ee4dc9b930c8cc3e893a484149081ba3baf`).
- Resultados: `evaluation/evaluation-rd.json` (ranking, contrastes, cómputo), `evaluation/analysis-online.json` (latencia, `C-JEV`, calibración, robustez), `evaluation/equivalence-two-stage.json`, `runs/a-jev/coverage.json`, `runs/jev/cjev.json`, `runs/jev/latency.json`, `runs/local/latency-traces.json`.
- Decisión por rama: `aj09-closure-v1/decision-table.md`, `gate-decision-aj09.json` (sha256 `1f9ce254702001e00722a35012e7ec834b2da758087998346f7ca5b1a6bea79b`).
- Reporte: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/aj09-closure-v1-report-addendum.md`.
- Datos tabulados: `data/15-matrices-finales-R-C-A-D.json`.
- Id del plan: AJ-09.

## Discrepancias

- El paper (cap. 7) describe el reranker de dos etapas como «un estudiante»; los archivos precisan que es `S-Jev` semilla 419 seguido de `BGE-FT` semilla 419.
- `JEV` − `BGE-FT` en recall@10: esta medición da +0,1 pp [−2,6; +2,7]; el paper (sección de Jev) cita [−2,5; +2,6], que es el intervalo de `jev-track-v1` con otra semilla de bootstrap. La estimación puntual coincide.
- El addendum resume la latencia en frío de `S-Jev` y la reducción de `S-Jev` como «79 % más rápido»; el archivo de resultados da 78,6 % (media).
