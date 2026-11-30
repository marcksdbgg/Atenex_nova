# Líneas base tempranas: rerankers y generadores en dev28, recuperación y tratamientos documentales en E0

**Pregunta.** Con un generador local fijo (`qwen3:8b`), ¿cuánto cambian la cobertura de evidencia y la calidad
adjudicada de las respuestas al variar el reranker (dev28: H0, BGE, Qwen, Jina, Laya, Jeff), el generador (dev28:
`gemma4:12b-it-qat`), el recuperador (E0: BM25, denso, híbrido RRF, RRF+BGE) o el tratamiento documental (E0:
CURRENT, MULTI, LINKS, TIME, FULL), y cómo se comparan con controles oracle y sin fuentes?
**Estado.** Historical (líneas base de desarrollo previas al piloto 240; cada agregado está Verified por reproducción
o auditoría independiente). Solo datos de desarrollo conocidos; sin prueba reservada.
**Fecha.** 2026-10-18 y 2026-10-19.

Tablas en formato máquina: [`data/32-baselines-e0-y-dev28.json`](data/32-baselines-e0-y-dev28.json).

## Diseño / datos

### dev28

- **Preguntas.** 28 preguntas de desarrollo conocidas (26 respondibles, 2 insuficientes), con referencias de dos
  agentes GPT-6.1-sol y adjudicación documental automatizada. 8 grupos normativos (uno reúne 14 de las 26
  respondibles).
- **Corpus diagnóstico.** 104 pasajes: ventanas de 360 tokens BGE con solape 80 sobre las 34 páginas leídas por un
  revisor en 11 PDF, más un TXT de aviso. La selección parte de anclas conocidas y favorece la recuperación; no es
  búsqueda en los 95 documentos.
- **Pool común.** BM25 (`k1=1.5`, `b=0.75`) + coseno denso, RRF `k=60`, hasta 100 candidatos; todos los rerankers
  reciben el mismo pool.
- **Empaquetado.** 4 096 tokens del tokenizador Qwen fijado, voraz sin truncar.
- **Generación.** `qwen3:8b` (G1) y `gemma4:12b-it-qat` (G2), tres semillas 418–420, orden cíclico intercalado.
  252 salidas por generador con H0/BGE/Qwen; 252 más con Jina/Laya/Jeff y G1.

### E0

- **Preguntas.** 24 preguntas de desarrollo conocidas en torno al artículo 268 del CPP (carpetas `e0-cpp268-*`) (18
  respondibles, 6 insuficientes). El preparador solo recibe `id` y `question`.
- **Generación documental.** 976 pasajes: 943 ventanas de 4 PDF completos y 33 anclas revisadas; 15 relaciones (6 sin
  destino).
- **Tratamientos documentales (cinco brazos).** CURRENT (solo la edición editorial vigente del CPP y la Constitución,
  808 ventanas), MULTI (las 943 ventanas), LINKS (MULTI + anclas revisadas por solape y relaciones revisadas hasta
  profundidad 3), TIME (anotación temporal documental y soporte de prueba), FULL (LINKS + TIME). Candidatos BM25
  top-100 reordenados con BGE.
- **Recuperadores (cuatro brazos).** BM25, denso (`embeddinggemma`), híbrido RRF y RRF+BGE, sobre las mismas 943
  ventanas MULTI, sin anclas, expansión ni filtro temporal.
- **Controles.** Oracle (una alternativa documental completa de referencia; máximo 1 261 tokens de evidencia) y sin
  fuentes.
- **Presupuesto común.** 3 000 tokens (tokenizador `Qwen/Qwen3-Reranker-0.6B@e61197ed…`); 3 repeticiones por
  pregunta y brazo.

## Sistemas, herramientas y configuraciones

| id | Herramienta o modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| H0 | RRF sin reranker | orden del pool híbrido | CPU |
| BGE | `BAAI/bge-reranker-v2-m3` rev. `953dc6f6…` | mismo pool de 100; máx. 404 tokens por par (dev28) | RTX 4060 8 GB |
| QWEN | `Qwen/Qwen3-Reranker-0.6B` rev. `e61197ed…` | máx. 684 tokens por par/plantilla | RTX 4060 |
| JINA | `jinaai/jina-reranker-v3.5` | orden normal y candidatos invertidos | RTX 4060 |
| LAYA-ZS | `convaiinnovations/laya-multilingual`, código `d74e8be4…`, checkpoint `1720e3e3…` | zero-shot, `max_len 2048`, batch 4, eager/CUDA | RTX 4060 |
| JEFF-OPEN | `mstrasser/jeff-base` + `mstrasser/jeff-adapter-ground` | relevancia binaria; orden normal y opciones intercambiadas | RTX 4060 |
| Embedding | `embeddinggemma:bf16-stock` (digest `2c98a358…` en E0) | 768 dim., `truncate=false` | Ollama local |
| G1 | `qwen3:8b` (digest `500a1f06…`) | `think=false`, JSON, `num_ctx 8192`, `num_predict 768`, `temperature 0.2`, semillas 418–420 | RTX 4060 |
| G2 | `gemma4:12b-it-qat` (Q4_0, digest `38044be4…`) | igual que G1 salvo `num_ctx 16384` | RTX 4060 |
| BM25 E0 | BM25 por corpus permitido | `k1 1.5`, `b 0.75`, top-100 | CPU |

Estación: AMD Ryzen 5 5500, NVIDIA GeForce RTX 4060 8 188 MiB (`dev28-v1/hardware.json`).

## Métricas

- **CEI.** Para cada pregunta respondible, máximo sobre las alternativas de evidencia completa de la fracción de
  unidades requeridas cubiertas por completo (todos sus spans, misma fuente y versión); media sobre respondibles.
- **CC.** Cadena completa: 1 si alguna alternativa queda cubierta entera.
- **Criterio completo (primaria).** Conclusión correcta, todas las condiciones obligatorias afirmadas, sin error
  material y todas las afirmaciones materiales respaldadas por citas válidas (dev28 agrega formato y terminación
  válidos para «despliegue»; coinciden en estos datos).
- **Sensibilidad estricta.** Criterio completo con un resolvedor de citas que solo colapsa espacios existentes.
- **Componentes.** Conclusión correcta, error material, soporte completo de afirmaciones materiales; los juicios no
  resueltos se informan como desconocidos y no se imputan.
- **Diferencias pareadas.** Media por pregunta de las tres repeticiones; bootstrap por grupos normativos (8 grupos,
  2 000 remuestreos, semilla 418) en dev28, exploratorio. En E0 solo diferencias descriptivas, sin IC.

## Verificación

- Doble revisión ciega automatizada por lotes, con 5 controles reutilizados por lote (todos aprobados y excluidos)
  y adjudicación del coordinador; dev28: 20 controles (H0/BGE/Qwen), 15 apariciones (G2), 35 (rerankers
  adicionales); E0: 30 (cinco brazos), 40 (BM25/denso/híbrido), 15 (RRF+BGE), 15 (controles oracle/sin fuentes).
- Citas comprobadas mecánicamente contra los originales PDF; agregados reproducidos por auditorías independientes
  (dev28 G2: 7 270 comprobaciones; rerankers adicionales: reauditoría de 352 asociaciones; E0: reproducción byte a
  byte de las 360 filas y del agregado de cuatro baselines).
- Revisores de la misma familia de modelos; sin revisión humana ni prueba reservada.

## Resultados

### dev28: cobertura de evidencia empaquetada por reranker (26 respondibles)

| Configuración | CEI | CC |
|---|---:|---:|
| H0 | 0,9615 | 24/26 |
| BGE | 0,9808 | 25/26 |
| QWEN | 0,9808 | 25/26 |
| JINA | 0,9615 | 24/26 |
| JINA, candidatos invertidos | 0,9423 | 23/26 |
| JEFF-OPEN | 0,3462 | 8/26 |
| JEFF-OPEN, opciones intercambiadas | 0,4423 | 10/26 |
| LAYA-ZS | 0,1154 | 2/26 |

Diferencias pareadas (bootstrap por 8 grupos): BGE − H0 en CC +0,038 [−0,182; 0,154]; QWEN − H0 +0,038 [0; 0,188];
LAYA-ZS − H0 −0,846 [−1,0; −0,769]. Fuente: `dev28-v1/metrics*.json`.

### dev28: respuestas de `qwen3:8b` (G1) por reranker, 78 salidas respondibles (26 preguntas × 3)

| Configuración | Criterio completo | Sensibilidad estricta | Conclusión correcta | Error material | Soporte completo |
|---|---:|---:|---:|---:|---:|
| H0 | 18/78 | 9/78 | 78/78 | 10/78 | 43/78 |
| BGE | 24/78 | 12/78 | 78/78 | 9/78 | 42/78 |
| QWEN | 24/78 | 16/78 | 78/78 | 4/78 | 41/78 |
| JINA | 23/78 | 11/78 | 78/78 | 8/78 | 56/78 |
| JEFF-OPEN | 9/78 | 6/78 | 68/78 (+3 desconocidas) | 15/78 (+3 desconocidos) | 22/78 |
| LAYA-ZS | 4/78 | 1/78 | 63/78 | 20/78 | 15/78 |

Insuficientes (6 salidas por configuración): criterio completo H0 2/6, BGE 0/6, QWEN 0/6, JINA 0/6, LAYA-ZS 0/6,
JEFF-OPEN 0/6.

| Diferencia pareada (criterio completo) | Diferencia | IC 95 % exploratorio |
|---|---:|---|
| BGE − H0 | +0,077 | [0; 0,12] |
| QWEN − H0 | +0,077 | [0; 0,12] |
| QWEN − BGE | 0 | [0; 0] |
| JINA − H0 | +0,064 | [0; 0,10] |
| JINA − BGE | −0,013 | [−0,02; 0] |
| LAYA-ZS − BGE | −0,256 | [−0,357; −0,10] |
| JEFF-OPEN − BGE | −0,192 | [−0,357; −0,091] |

Fuente: `dev28-v1/response-review-summary-v1.json`, `dev28-additional-rankers-qwen-v4/response-review-summary-v1.json`,
`paired-rankers-v1.json`.

### dev28: generador `gemma4:12b-it-qat` (G2) frente a `qwen3:8b` (G1), 78 salidas respondibles

| Generador / reranker | Criterio completo | Sensibilidad estricta | Conclusión correcta | Error material | Soporte completo | Esquema y terminación válidos |
|---|---:|---:|---:|---:|---:|---:|
| G1 / H0 | 18/78 | 9/78 | 78/78 | 10/78 | 43/78 | 78/78 |
| G1 / BGE | 24/78 | 12/78 | 78/78 | 9/78 | 42/78 | 78/78 |
| G1 / QWEN | 24/78 | 16/78 | 78/78 | 4/78 | 41/78 | 78/78 |
| G2 / H0 | 24/78 | 15/78 | 75/78 | 5/78 | 47/78 | 75/78 |
| G2 / BGE | 27/78 | 20/78 | 78/78 | 5/78 | 51/78 | 74/78 |
| G2 / QWEN | 24/78 | 15/78 | 75/78 | 10/78 | 44/78 | 78/78 |

G2 − G1 (criterio completo): H0 +0,077 [0; 0,12]; BGE +0,038 [−0,111; 0,103]; QWEN 0 [−0,02; 0,059]. Fuente:
`dev28-gemma4-v1/response-review-summary-v1.json`, `paired-generators-v2.json`.

### E0: cobertura de evidencia (18 respondibles)

| Brazo | CC candidatos | CEI candidatos | CC paquete | CEI paquete |
|---|---:|---:|---:|---:|
| CURRENT | 1/18 | 0,208 | 1/18 | 0,102 |
| MULTI | 10/18 | 0,801 | 4/18 | 0,449 |
| LINKS | 10/18 | 0,801 | 6/18 | 0,634 |
| TIME | 10/18 | 0,801 | 3/18 | 0,380 |
| FULL | 10/18 | 0,801 | 2/18 | 0,384 |
| BM25 | 10/18 | 0,801 | 3/18 | 0,431 |
| Denso | 12/18 | 0,884 | 2/18 | 0,324 |
| Híbrido RRF | 13/18 | 0,898 | 3/18 | 0,477 |
| RRF+BGE | 13/18 | 0,898 | 4/18 | 0,449 |

Fuente: `e0-cpp268-structural-bundles-v3/coverage-v1.json`, `e0-cpp268-temporal-bundles-v1/coverage-v1.json`,
`e0-baseline-bundles-v1/evidence-evaluation-v2.json`, `e0-hybrid-bge-bundles-v2/evidence-evaluation-v1.json`.

### E0: respuestas de `qwen3:8b`, 54 salidas respondibles (18 × 3) y 18 insuficientes (6 × 3) por brazo

| Brazo | Criterio completo (resp.) | Conclusión correcta | Error material (desconocidos) | Soporte completo | Técnicamente completas | Criterio completo (insuf.) |
|---|---:|---:|---:|---:|---:|---:|
| CURRENT | 0/54 | 37/54 | 24/54 (6) | 4/54 | 54/54 | 0/18 |
| MULTI | 0/54 | 34/54 | 29/54 (1) | 0/54 | 54/54 | 0/18 |
| LINKS | 0/54 | 37/54 | 28/54 (2) | 1/54 | 54/54 | 0/18 |
| TIME | 0/54 | 22/54 | 26/54 (0) | 8/54 | 54/54 | 0/18 |
| FULL | 0/54 | 28/54 | 24/54 (0) | 6/54 | 54/54 | 0/18 |
| BM25 | 3/54 | 36/54 | 19/54 (6) | 6/54 | 51/54 | 0/18 |
| Denso | 0/54 | 28/54 | 23/54 (9) | 6/54 | 52/54 | 0/18 |
| Híbrido RRF | 0/54 | 36/54 (1 desc.) | 20/54 (7) | 4/54 | 52/54 | 0/18 |
| RRF+BGE | 0/54 | 33/54 (3 desc.) | 25/54 (13) | 0/54 | 54/54 | 0/18 |
| Oracle (control) | 0/54 | 38/54 | 21/54 (7) | 8/54 | 53/54 | 3/18 |
| Sin fuentes (control) | 0/54 | 29/54 | 9/54 (1) | 3/54 | 53/54 | 0/18 |

Sensibilidad estricta: 0 en todos los brazos y estratos. Los 3/54 de BM25 son las tres repeticiones de una sola
pregunta; los 3/18 del oracle, las tres repeticiones de otra. Diferencias pareadas descriptivas (media por
pregunta): RRF+BGE − BM25 −1/18 en respondibles; RRF+BGE frente a denso y RRF, 0; MULTI/TIME/LINKS/FULL − CURRENT,
0; sin fuentes − oracle, 0 en respondibles y −1/6 en insuficientes. Fuente:
`e0-cpp268-qwen-responses-v3/summary-v4.json`, `e0-four-baseline-comparison-v1/comparison.json`,
`e0-controls-qwen-v1/summary-v4.json`.

### Tiempos registrados (no controlados)

| Medida | Valor | Fuente |
|---|---|---|
| E0 cinco brazos, mediana por salida `qwen3:8b` | 12,070 s (360 salidas) | `experimento-e0-2026-10-18.md` (nota histórica) |
| E0 controles, mediana por salida | 10,060 s oracle; 6,558 s sin fuentes | ídem |
| E0 BGE sobre 48 pools de 100 candidatos | ≈ 26,24 s y 26,30 s sumados | ídem |
| dev28 Jeff, media por pregunta | 9,025 s y 9,013 s (kernels de referencia PyTorch) | `experimento-dev28-2026-10-18.md` |

## Lectura

- En dev28, con un corpus de 104 pasajes construido desde anclas conocidas, casi toda la evidencia llega al paquete
  (CC 24–25/26 con H0, BGE, Qwen y Jina); los rerankers BGE, Qwen y Jina superan a H0 en criterio completo por
  5–6 respuestas de 78, con IC exploratorios que tocan 0.
- Laya zero-shot y Jeff pierden la mayor parte de la evidencia (CC 2/26 y 8/26) y su calidad de respuesta cae en
  consecuencia (4/78 y 9/78).
- Cambiar `qwen3:8b` por `gemma4:12b-it-qat` no muestra diferencia: todos los IC de G2 − G1 incluyen 0.
- En E0, sobre el corpus completo de 4 fuentes, ningún tratamiento ni recuperador logra respuestas que cumplan el
  criterio completo de forma sostenida (0–3/54, estricto 0); ni siquiera el control oracle (0/54).
- En E0 LINKS es el único tratamiento que sube la cobertura empaquetada (CC 6/18); TIME y FULL la bajan (3/18 y
  2/18) porque la anotación temporal consume presupuesto.

## Límites

- Preguntas conocidas de desarrollo, autores y revisores automatizados de familias cercanas; sin revisión humana ni
  prueba reservada.
- dev28 usa un corpus favorable a la recuperación; sus cifras no valen para búsqueda en el corpus completo.
- Las tres repeticiones no son preguntas independientes; los 8 grupos normativos no están certificados como
  independientes y uno concentra 14 de 26 preguntas. Los IC son exploratorios.
- G1 y G2 difieren también en tokenizador y contexto asignado (8 192 frente a 16 384); no hay aislamiento causal.
- E0: corridas separadas, sin orden ni carga aleatorizados conjuntamente; diferencias solo descriptivas.
- Controles oracle con identidad jurídica poco legible en algunos contextos (`M-ORACLE-IDENTITY-001`): no son techo
  garantizado.
- Latencia y memoria: no medidas de forma controlada. Costo monetario: no medido (modelos locales).

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/`.

- dev28: `dev28-v1/` (`dataset.json`, `models.json`, `hardware.json`, `metrics.json`, `metrics-LAYA-ZS.json`,
  `metrics-JINA*.json`, `metrics-JEFF-OPEN*.json`, `response-review-summary-v1.json`,
  `blind-review-batch-0{1..4}/adjudication-v1.json`); `dev28-gemma4-v1/` (`manifest.json`,
  `response-review-summary-v1.json`, `paired-generators-v2.json`); `dev28-additional-rankers-qwen-v4/`
  (`response-review-summary-v1.json` sha256 `1d8c4c7f…`, `paired-rankers-v1.json` sha256 `0e0a22c2…`).
- E0 cinco brazos: `e0-cpp268-structural-bundles-v3/coverage-v1.json`, `e0-cpp268-temporal-bundles-v1/coverage-v1.json`,
  `e0-cpp268-qwen-responses-v3/summary-v4.json` (`freeze-summary-v4.json` sha256
  `41d7116f01b1cc92b1943564c21bab962543409bc56fcacc070dcf2a08961530`).
- E0 cuatro recuperadores: `e0-baseline-bundles-v1/evidence-evaluation-v2.json`,
  `e0-hybrid-bge-bundles-v2/evidence-evaluation-v1.json`, `e0-baseline-qwen-v2/` (freeze `7bc9a298…`),
  `e0-hybrid-bge-qwen-v1/` (freeze `b607b856…`), `e0-four-baseline-comparison-v1/comparison.json` (`freeze.json`
  sha256 `76eff93b81c06ff9a961b012ccd2a7e105f6d59e7ea02babab7808912f0e9119`).
- E0 controles: `e0-controls-qwen-v1/summary-v4.json` (`freeze-summary-v4.json` sha256
  `5b6cdf7f0c09bf67b86d1982baae0555fbe9f61ed34f34ccc2d24baecf786511`).
- Notas previas (Historical): `docs/research/derecho/experimento-dev28-2026-10-18.md`,
  `experimento-e0-2026-10-18.md`.
- Ids de plan: AJ-04 (resultados base dev28 y E0), AJ-05 (brazos temporales/estructurales de E0).

**Discrepancias.** Ninguna en las cifras comprobadas: las tablas de las notas previas coinciden con los resúmenes
congelados. El paper apenas cita dev28 y E0 (solo `Cap_7_cierre.tex` los menciona como datos de desarrollo).
