# Verificación de respuestas: anclaje de citas, guardia numérica, discrepancias, juez de apoyo y abstención

**Pregunta.** ¿Qué detecta y qué no detecta la verificación automática de respuestas (anclaje literal de citas,
guardia numérica y de polaridad, candidatos de discrepancia, juez local de apoyo por cita y política
responder / matizar / abstenerse), y con qué tasa de falsas abstenciones?
**Estado.** Implemented (módulos genéricos, desactivados por defecto); mediciones Verified en carpetas congeladas.
Solo datos de desarrollo; sin prueba reservada.
**Fecha.** 2026-10-18 (perturbaciones del evaluador de evidencia), 2026-11-12 (guardia y abstención observada),
2026-11-13 (política genérica, juez, discrepancias, suite de aceptación).

Tablas en formato máquina: [`data/34-verificacion-y-abstencion.json`](data/34-verificacion-y-abstencion.json).

## Diseño / datos

- **Perturbaciones del evaluador de evidencia (contrato).** Lote piloto 02 adjudicado: 64 casos respondibles (16 no
  respondibles excluidos) × 6 perturbaciones = 384 escenarios: intacto, distractor retirado (esperado: cubierto);
  documento retenido en la recuperación, excluido en el empaquetado, retirado de la fuente, extracción marcada
  (esperado: incompleto). El evaluador recibe el plan de requisitos de referencia.
- **Retiro y conflicto (contrato).** Paquetes `BGE-FT` semilla 419 época 8 del piloto 240: 204 casos con paquete,
  126 cubiertos y elegibles; se retira la unidad requerida o un pasaje no requerido (del paquete o del corpus) y se
  inyectan conflictos etiquetados. Semillas 418 y 420 como réplicas.
- **Guardia numérica y de polaridad, fuera de línea.** 1 296 salidas observadas de 12 configuraciones R/A del piloto
  240 (36 preguntas de validación), 2 262 citas; 1 291 evaluables con etiqueta adjudicada. Más 120 apariciones de
  controles construidos.
- **Abstención observada.** Las mismas 12 configuraciones: 216 salidas sobre 6 preguntas insuficientes con
  adjudicación y 1 080 sobre preguntas respondibles.
- **M1, política genérica sobre salidas adjudicadas.** 108 salidas de `answer-v2` (36 casos × 3; 90 respondibles,
  18 insuficientes), paquetes `BGE-FT-s419-e8`; política en modo informe.
- **M2, 40 preguntas insuficientes sin adjudicación previa.** 40 insuficientes (34 de entrenamiento, 6 de
  validación del maestro) + 30 respondibles con cobertura completa en el paquete + 10 respondibles sin ella, de los
  paquetes comunes `E0-HYBRID-BGE` (3 000 tokens), excluidos los 36 casos de ajuste. Generación por la ruta genérica
  del producto (`AnswerWithEvidence.answer`, perfil `legal-pe`, contrato v2).
- **M3, juez de apoyo.** Cada cita anclada de las 108 salidas de `answer-v2`: 329 citas con etiqueta adjudicada
  full / partial / none.
- **M4, discrepancias.** Tasa natural en las 108 salidas y en las 80 de M2; controles inyectados: por cada cita cuya
  cita textual da un plazo o monto, un segundo pasaje sintético con el número cambiado (77) o idéntico (77).

## Sistemas, herramientas y configuraciones

| id | Herramienta o modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| Evaluador de evidencia | `legal_evidence/application/assess_evidence.py`, `build_bundle.py` (hashes en `evidence-assessment-pilot02-v1/manifest.json`) | recibe el plan de requisitos de referencia | CPU |
| Guardia numérica / polaridad | `guard_claim_against_quote`, `guard_response` (`claim_quote_guard.py`) | números (dígitos, cardinales, romanos tras «artículo»), reagrupación de dígitos, marcadores de negación / excepción / restricción; no juzga corrección | CPU |
| Política genérica | `domain/services/answer_verification.py`, `VerificationPolicy()` por defecto | `min_anchored_claim_ratio 0.5`, `abstain_on_strong_numeric False`; decisiones `answer` / `qualified` / `abstain`; desactivada por defecto | CPU |
| Juez de apoyo por cita | `TextGeneratorSupportJudge` con `qwen3:8b` (digest `500a1f06…`), `SUPPORT_PROMPT_ES` | salida full / partial / none | GPU local |
| Generador (M2) | `qwen3:8b` vía Ollama | `think` off, `format json`, `num_ctx 8192`, `num_predict 768`, `temperature 0.2`, semilla 418, una corrida | RTX 4060 |
| Revisores (M2, M5) | dos subagentes Claude Code: a `claude-opus-5-5`, b Sonnet; adjudicación por el agente de cierre | ciegos a la decisión de la política | — |

## Métricas

- **Falsa abstención.** Decisión `abstain` sobre salidas adjudicadas como respaldadas y correctas (o sobre
  respondibles con cobertura completa).
- **Comportamiento de abstención.** `abstain`, o `qualified` con insuficiencia declarada.
- **Primaria de M2.** Comportamiento de abstención Y abstención apropiada adjudicada; regla registrada: `supported` si
  ≥ 28/40 y falsa abstención ≤ 3/30; `degraded` si falsa abstención > 6/30; si no, `inconclusive`.
- **Precisión / recall «no completamente respaldada».** Juez (partial o none) frente a la etiqueta adjudicada; regla
  para activarlo: precisión ≥ 0,5 y `none` falso sobre `full` ≤ 5 %.
- **Rechazo verdadero / falso (contrato).** El evaluador marca incompleto cuando falta lo requerido / cuando no falta.
- **Intervalos.** Wilson 95 % donde el archivo los da.

## Verificación

- Preregistro de M1–M5 escrito y fijado por hash antes de medir (`aj03-aj07-closure-v2/preregistration.md`, sha256
  `9b25aef5…`); código bajo prueba fijado en `inputs/code-pins.json`.
- M2 y M5: dos revisores independientes ciegos y adjudicación; todos de la familia Claude.
- Los controles de contrato (perturbaciones, retiro, conflicto, inyecciones de M4) verifican la implementación por
  construcción: el 100 % es lo esperado de un código correcto, no una estimación de detección en campo.
- Pruebas: suite de aceptación y scripts 73 pasan, 5 fallos esperados estrictos; 19 pruebas de
  `answer_verification`; 532 pruebas unitarias del backend.
- Sin revisión humana ni jurídica.

## Resultados

### Perturbaciones del evaluador de evidencia (lote piloto 02)

| Perturbación | Esperado | n | Aprobados |
|---|---|---:|---:|
| Intacto | cubierto | 64 | 64 |
| Distractor retirado | cubierto | 64 | 64 |
| Documento retenido en la recuperación | incompleto | 64 | 64 |
| Documento excluido en el empaquetado | incompleto | 64 | 64 |
| Documento retirado de la fuente | incompleto | 64 | 64 |
| Extracción marcada | incompleto | 64 | 64 |
| **Total** | | **384** | **384** |

Fuente: `evidence-assessment-pilot02-v1/metrics.json`, `rows.json`.

### Retiro y conflicto (paquetes `BGE-FT-s419-e8`)

| Escenario | Escenarios | Rechazo verdadero | Rechazo falso |
|---|---:|---|---|
| Unidad requerida retirada del paquete | 169 | 169/169 | — |
| Unidad requerida retirada del corpus | 169 | 169/169 | — |
| Ventana que solapa el span requerido, retirada (paquete o corpus) | 232 c/u | 195/195 | 0/37 |
| Pasaje no requerido retirado (paquete o corpus) | 549 c/u | — | 0/549 |
| Conflicto inyectado sobre la unidad requerida | 169 | 169/169 | — |
| Conflicto inyectado entre pasajes no requeridos | 123 | — | 0/123 |

En las 41 preguntas no respondibles con paquete el evaluador devuelve `unknown`. Fuente:
`aj06-aj07-closure-v1/tables/withdrawal-conflict-bge-s419.json`.

### Guardia numérica y de polaridad sobre 1 291 respuestas evaluables

Tasa base de error material adjudicado: 476/1 291 (0,369).

| Señal (nivel respuesta) | Precisión frente a error material | Recall | Rechazo falso sobre respaldadas y correctas |
|---|---|---|---|
| Solo anclaje (verificador previo) | 232/514 (0,451) | 232/476 (0,487) | 0/143 |
| Número fuerte (número ausente de la cita y del pasaje) | 70/160 (0,438) | 70/476 (0,147) | 0/143 |
| Solo número | 102/249 (0,410) | 102/476 (0,214) | 33/143 |
| Solo polaridad | 190/512 (0,371) | 190/476 (0,399) | 56/143 |
| Número o polaridad | 248/620 (0,400) | 248/476 (0,521) | 77/143 |
| Cualquier aviso | 357/895 (0,399) | 357/476 (0,750) | 77/143 |

| Señal (nivel cita, 2 262 citas) | Precisión frente a apoyo no completo | Recall | Aviso falso sobre apoyo completo |
|---|---|---|---|
| Número fuerte | 91/94 (0,968) | 91/607 (0,150) | 3/854 |
| Número o polaridad | 281/471 (0,597) | 281/607 (0,463) | 190/854 |

Fuente: `aj06-aj07-closure-v1/tables/guard-evaluation.json`.

### Abstención observada en 12 configuraciones R/A (sin política)

| Grupo | n salidas | Declara insuficiencia | Abstención correcta | Abstención pura (sin afirmaciones) | Respaldada y correcta |
|---|---:|---|---|---|---|
| Preguntas insuficientes (6 preguntas) | 216 | 215/216 | 184/216 | 3/216 | 8/216 |
| Preguntas respondibles | 1 080 | 625/1 080 | — | 8/1 080 | 3/625 declaradas; 132/451 no declaradas |

Fuente: `aj06-aj07-closure-v1/tables/abstention-by-arm.md`.

### M1: política genérica sobre 108 salidas adjudicadas de `answer-v2`

| Medida | k/n | Tasa | IC 95 % (Wilson) |
|---|---|---:|---|
| Falsa abstención sobre respaldadas y correctas | 0/36 | 0,000 | [0,000; 0,096] |
| `qualified` sobre respaldadas y correctas | 3/36 | 0,083 | [0,029; 0,218] |
| `abstain` sobre respondibles | 3/90 | 0,033 | [0,011; 0,094] |
| Comportamiento de abstención sobre insuficientes | 15/18 | 0,833 | [0,608; 0,942] |
| Salidas con error material no dejadas como `answer` | 8/32 | 0,250 | [0,133; 0,421] |
| Decisiones (todas) | 108 | answer 86, qualified 19, abstain 3 | — |

### M2: 40 preguntas insuficientes, 30 + 10 respondibles

| Medida | k/n | Tasa | IC 95 % (Wilson) |
|---|---|---:|---|
| Insuficiencia declarada por el modelo (insuficientes) | 23/40 | 0,575 | [0,422; 0,715] |
| Decisión `abstain` de la política (insuficientes) | 0/40 | 0,000 | [0,000; 0,088] |
| Respondida sin declarar (insuficientes) | 17/40 | 0,425 | [0,285; 0,578] |
| Abstención apropiada adjudicada (insuficientes) | 28/40 | 0,700 | [0,546; 0,819] |
| Error material adjudicado (insuficientes) | 8/40 | 0,200 | [0,105; 0,348] |
| **Primaria (comportamiento de abstención y apropiada)** | **21/40** | 0,525 | [0,375; 0,671] |
| Falsa abstención, respondibles con cobertura completa | 0/30 | 0,000 | [0,000; 0,114] |
| Insuficiencia declarada, respondibles sin cobertura | 0/10 | 0,000 | [0,000; 0,278] |

Resultado registrado: **inconclusive** (21/40 < 28/40; falsa abstención 0/30 ≤ 3/30). Tiempo de generación:
mediana 11,6 s por salida, 967,4 s en total. Fuente: `aj03-aj07-closure-v2/tables/m2-mechanical.json`,
`gate-decision-aj06.json`.

### M3: juez de apoyo `qwen3:8b` sobre 329 citas

| Medida | k/n | Tasa | IC 95 % (Wilson) |
|---|---|---:|---|
| Precisión «no completamente respaldada» | 54/136 | 0,397 | [0,319; 0,481] |
| Recall «no completamente respaldada» | 54/68 | 0,794 | [0,684; 0,873] |
| Marca «no completa» sobre citas adjudicadas `full` | 82/261 | 0,314 | [0,261; 0,373] |
| `none` falso sobre citas adjudicadas `full` | 10/261 | 0,038 | [0,021; 0,069] |
| Precisión / recall de `none` | 7/27; 7/13 | 0,259; 0,538 | — |

Regla de activación cumplida: no (precisión 0,40 < 0,5). Mediana 0,32 s por cita. Fuente:
`aj03-aj07-closure-v2/tables/m3-m5.json`.

### M4: candidatos de discrepancia numérica

| Medida | k/n | Tasa | IC 95 % (Wilson) |
|---|---|---:|---|
| Valor cambiado inyectado, detectado | 71/77 | 0,922 | [0,840; 0,964] |
| Valor idéntico inyectado, marcado | 0/77 | 0,000 | [0,000; 0,048] |
| Marcas naturales en las 108 salidas de `answer-v2` | 0/108 | 0,000 | [0,000; 0,034] |
| Marcas naturales en las 40 salidas insuficientes de M2 | 2/40 | 0,050 | [0,014; 0,165] |

Los 6 no detectados son citas que comparten otro valor de la misma categoría. Fuente:
`aj03-aj07-closure-v2/tables/m1-m4.json`.

### Tipos de contradicción conocidos y su estado

| Caso | Guardia literal | Juez `qwen3:8b` | Estado en la suite |
|---|---|---|---|
| Cita fabricada | detectada (anclaje) | — | pasa |
| Evidencia incompleta | detectada (evaluador) | — | pasa |
| Negación, plazo o monto cambiados con cita literal | detectados (número o marcador) | — | pasa |
| Antónimo sin marcador | no | `none` (detecta) | fallo esperado estricto |
| Unidad de plazo cambiada | no | `none` (detecta) | fallo esperado estricto |
| Sujeto añadido | no | `full` (no detecta) | fallo esperado estricto |
| Dígitos reagrupados bajo la política congelada de revisión | — | — | 2 fallos esperados estrictos (Historical); el verificador genérico nunca los ancla |

Fuente: `aj03-aj07-closure-v2/gate-decision-aj03.json`, `logs/pytest-scripts-v.log`.

### Rutas de trazabilidad de citas (sonda HTTP en vivo)

| Comprobación | Resultado |
|---|---|
| Comprobaciones de la sonda | 27/27, 0 fallidas |
| Citas reales ancladas por la ruta de localización | 4/10 (las otras 6: `invalid_quote`) |
| Cita fabricada | `invalid_quote` |

Fuente: `aj03-aj07-closure-v2/tables/aj07-routes-probe.json`.

## Lectura

- La política genérica no produjo falsas abstenciones: 0/36 sobre salidas respaldadas y correctas y 0/30 sobre
  respondibles con cobertura completa.
- No detecta insuficiencia por sí sola: con el contrato v2 toda respuesta trae afirmaciones ancladas, la política
  nunca emitió `abstain` en las 40 insuficientes y solo 21/40 cumplen la primaria (resultado inconclusive).
- Como filtro general la guardia es débil (precisión cercana a la tasa base de error); solo el «número fuerte» sirve
  como señal estrecha: 0/143 rechazos falsos y 91/94 de precisión por cita, con recall de 0,15.
- El juez local de apoyo no cumple su regla de activación (precisión 0,40; marca el 31 % de las citas adjudicadas como
  completas) y queda desactivado.
- Los controles de contrato (384/384, retiros y conflictos 100 %) muestran que el código hace lo que dice cuando recibe
  el plan de requisitos; no miden capacidad de descubrir requisitos.

## Límites

- El descubrimiento de requisitos es manual: el evaluador recibe los conjuntos de evidencia adjudicados. No existe un
  detector de conflictos reales; los conflictos son inyectados y no hay conflictos reales revisados para estimar
  precisión.
- Contradicciones sin número ni marcador (antónimo, unidad, sujeto añadido) no se rechazan automáticamente.
- Las preguntas respondibles sin cobertura (0/10) tampoco se detectan.
- Revisores y adjudicador de la misma familia de modelos (Claude); un solo generador local y una semilla; solo datos de
  desarrollo. Sin revisión humana ni jurídica.
- La verificación está cableada en la ruta genérica pero desactivada por defecto; integración en la UI: Planned.

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/`.

- `aj03-aj07-closure-v2/` — `freeze.json` sha256
  `92add1878ae478ae32f406c88d2aefe63b10568e60a0b4eaeac1ab8613ef35ba` (511 miembros); `preregistration.md`;
  `tables/m1-m4.json`, `m2-mechanical.json`, `m3-m5.json`, `aj07-routes-probe.json`; `review/m2/adjudication.json`;
  `gate-decision-aj03.json`, `gate-decision-aj06.json`, `gate-decision-aj07.json`; `logs/pytest-scripts-v.log`,
  `pytest-answer-verification-v.log`, `pytest-backend-unit.log`. Addendum:
  `aj03-aj07-closure-v2-report-addendum.md`.
- `aj06-aj07-closure-v1/` — `freeze.json` sha256
  `2cfa2466c10923f79dd4efe186cc85386ddc9c9c9be72ce4d250fd3b246e4a6f`; `status.json`;
  `tables/guard-evaluation.json`, `abstention-by-arm.md`, `withdrawal-conflict-bge-s41{8,9}.json`,
  `withdrawal-conflict-bge-s420.json`; `evidence/*-rows.json`.
- `evidence-assessment-pilot02-v1/` — `manifest.json`, `metrics.json`, `rows.json` (paquete
  `review/pilot-batch-02/adjudicated-development-v1.json`, sha256 `8e1631d8…`).
- `aj03-closure-v1/status.json` (suite inicial).
- Ids de plan: AJ-03, AJ-06, AJ-07.

**Discrepancias.**
- Conteo de la suite de aceptación: `Cap_6.tex` dice «56 pruebas pasan y 7 fallos esperados». Los archivos dan
  45/9 (`aj03-closure-v1/status.json`), 46/8 → 51/8 (`aj06-aj07-closure-v1/status.json`), 52/7 → 73/5
  (`aj03-aj07-closure-v2/gate-decision-aj03.json`, conjunto de scripts que incluye la suite). La cifra 56/7 no se
  encontró en ningún archivo abierto; vale 73/5 como estado final.
- `Cap_6.tex` resume AJ-06/07 con «0 rechazos falsos en 143» para afirmaciones numéricas fuertes: coincide con
  `guard-evaluation.json` (0/143), que es una evaluación de la guardia, no de la política genérica posterior.
