# Contrato de respuesta v2 (citas por id de oración copiadas por el sistema, disciplina de insuficiencia) frente a v1, con la misma evidencia

**Pregunta.** Con la misma evidencia y el mismo generador, ¿cambiar solo la forma de pedir la respuesta (citas por id de oración que el sistema copia literalmente, insuficiencia solo cuando falta un hecho o la regla, enumeración de condiciones) aumenta las respuestas correctas y respaldadas?
**Estado.** Verified (análisis reproducido desde entradas selladas; datos de desarrollo).
**Fecha.** 2026-11-12 (preregistro, antes de generar) – 2026-11-13 (decisión).

## Diseño

- **Datos.** Los 36 casos de `tuning_validation` del piloto (30 respondibles, 6 con evidencia insuficiente), 3 repeticiones por caso (semillas 418/419/420) = 108 salidas por brazo. Validación de ajuste, no prueba reservada.
- **Fijo en ambos brazos.** Ranking y paquetes de evidencia de `BGE-FT-s419-e8` (los mismos archivos, sin cambios), generador y opciones.
- **Línea base.** `BGE-FT-s419-e8` con el contrato v1: 108 salidas ya adjudicadas en el piloto R.
- **Brazo nuevo `ANSWER-V2`.** Tres cambios simultáneos:
  1. *Citas por id de oración.* Cada pasaje se divide en oraciones numeradas (`[p3.s2]`); el modelo cita ids y el sistema construye la cita copiando esas oraciones. El modelo nunca escribe la cita. Un id inexistente queda como cita inválida, sin reparación.
  2. *Disciplina de insuficiencia.* `insufficiency` queda nulo salvo que falte un hecho necesario o ningún pasaje enuncie la regla; nunca para matizar una respuesta que los pasajes sostienen.
  3. *Instrucción de cobertura.* Antes de responder, listar cada condición, excepción, plazo y monto que las oraciones citadas asocian a la regla.
  El esquema de salida y lo que ven los revisores no cambian (respuesta, afirmaciones con `passage_id` y cita, insuficiencia).
- **Congelamiento.** Plantilla del prompt y segmentador de oraciones con hash en el manifiesto antes de la primera generación; una sola versión; redacción desarrollada solo con casos de `train`.
- **Motivación (datos sellados del piloto).** 514 de 1 291 respuestas tenían alguna cita que el verificador rechaza; en preguntas respondibles, el campo de insuficiencia se llenó en 625 de 1 080 salidas, de las que solo 3 fueron correctas y respaldadas (frente a 132 de 451 sin insuficiencia); en el mejor brazo R el 45 % de las respuestas falla primero por cobertura incompleta.

## Sistemas y configuraciones comparadas

| Id | Modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `BGE-FT-s419-e8` (v1) | Evidencia: `BAAI/bge-reranker-v2-m3` ajustado, semilla 419, época 8, sobre `H0` top-100, empaquetado de 3 000 tokens. Generador `qwen3:8b` (digest `500a1f067a9f…`), prompt v1 | `num_ctx` 8192, `num_predict` 768, temperatura 0,2, `think` falso, JSON | RTX 4060 8 GB |
| `ANSWER-V2` (v2) | Misma evidencia y generador; prompt v2 (`answer_v2.py` sha256 `8412055b…`, `sentence_splitter.py` sha256 `cb4543fa…`) | iguales; Ollama 0.40.15 | RTX 4060 8 GB |

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Primaria:** correcta y respaldada, pareada por caso con la línea base.
- **Secundarias:** conclusión correcta, error material, todas las afirmaciones materiales respaldadas, cobertura completa; por subconjunto respondible/insuficiente.
- **Mecánicas (sin juicio jurídico):** proporción de citas con anclaje válido, salidas con alguna cita inválida, insuficiencia declarada, afirmaciones y citas por salida.
- **Regla preregistrada.** *Supported* si la ganancia primaria es ≥ +5 pp con IC que excluye 0 y el error material no sube más de 2 pp. *Inconclusive* si el IC incluye 0. *Degraded* si el IC queda bajo 0 o el error material sube más de 5 pp.

## Revisión y calificación

- Revisión ciega doble con el arnés v9 (`claude-sonnet-5-5` = a, `claude-haiku-5-5` = b), 5 controles reutilizados por paquete, adjudicación por coordinador con el mismo kit y pasada de consistencia. Dos filas del lote 02 excedían el límite de tamaño del esquema de la API y se revisaron con la versión v10, que solo cambia la codificación del esquema.
- Controles 10/10; acuerdo entre revisores en la primaria 91,5 %; 61 de 108 filas decididas por el coordinador; 1 fila cambió la primaria contra ambos revisores.
- La línea base v1 se adjudicó en otros paquetes y por otros coordinadores (3 de sus casos con revisores `gpt-6.1-sol` vía Codex, lote R01); por eso se registraron variantes solo con revisores.
- Sin auditoría independiente específica de esta adjudicación.

## Resultados

Intervalos: bootstrap por caso, 10 000 remuestreos, percentil 95 %.

### Conteos mecánicos (108 salidas por brazo, misma evidencia)

| Medida | v1 | v2 |
|---|---|---|
| Citas con anclaje válido | 63,3 % (126/199; 0 exactas, 126 solo espacios, 73 inválidas) | 96,2 % (329/342 exactas; 13 inválidas) |
| Salidas con alguna cita no válida | 52 | 9 |
| Insuficiencia declarada, preguntas respondibles | 42/90 (46,7 %) | 0/90 (0,0 %) |
| Insuficiencia declarada, preguntas insuficientes | 18/18 (100 %) | 15/18 (83,3 %) |
| Afirmaciones por salida | 1,82 | 2,90 |
| Citas por salida | 1,84 | 3,17 |
| Caracteres por cita | 185,9 | 268,2 |

### Respuesta adjudicada

| Medida | v1 | v2 | Diferencia (pp) [IC 95 %] |
|---|---|---|---|
| **Correcta y respaldada** (36 casos) | 16,7 % | 33,3 % | **+16,7 [+3,7; +30,6]** |
| Conclusión correcta | 75,9 % | 73,1 % | −2,8 [−9,3; +1,9] |
| Error material | 27,8 % | 29,6 % | +1,9 [−11,1; +15,7] |
| Afirmaciones materiales respaldadas | 23,1 % | 49,1 % | +25,9 [+10,2; +41,7] |
| Cobertura completa | 28,7 % | 38,9 % | +10,2 [−0,9; +22,2] |

| Subconjunto | Medida | v1 | v2 | Diferencia (pp) [IC 95 %] |
|---|---|---|---|---|
| Respondibles (30 casos, 90 salidas) | Correcta y respaldada | 18,9 % | 34,4 % | +15,6 [+1,1; +31,1] |
| | Conclusión correcta | 71,1 % | 67,8 % | −3,3 [−11,1; +2,2] |
| | Error material | 33,3 % | 34,4 % | +1,1 [−14,4; +16,7] |
| | Afirmaciones respaldadas | 24,4 % | 53,3 % | +28,9 [+12,2; +46,7] |
| | Cobertura completa | 33,3 % | 35,6 % | +2,2 [−7,8; +12,2] |
| Insuficientes (6 casos, 18 salidas) | Correcta y respaldada | 5,6 % | 27,8 % | +22,2 [0,0; +44,4] |
| | Error material | 0,0 % | 5,6 % | +5,6 [0,0; +16,7] |
| | Afirmaciones respaldadas | 16,7 % | 27,8 % | +11,1 [−22,2; +44,4] |
| | Cobertura completa | 5,6 % | 55,6 % | +50,0 [+16,7; +83,3] |

Decisión preregistrada: **supported** (+16,7 pp con IC que excluye 0; error material +1,9 pp, dentro del margen de 2 pp en la estimación puntual, con IC amplio).

### Sensibilidad de la primaria (post hoc)

| Variante | Casos | v1 | v2 | Diferencia (pp) [IC 95 %] |
|---|---|---|---|---|
| Registrada (recalculada) | 36 | 16,7 % | 33,3 % | +16,7 [+3,7; +30,6] |
| Revertir la fila cambiada contra ambos revisores | 36 | 16,7 % | 32,4 % | +15,7 [+2,8; +29,6] |
| Solo revisores: ambos la dan por correcta | 36 | 13,9 % | 25,0 % | +11,1 [+0,9; +23,1] |
| Solo revisores: basta uno | 36 | 15,7 % | 34,3 % | +18,5 [+6,5; +31,5] |
| Solo revisor a | 36 | 13,9 % | 26,9 % | +13,0 [+3,7; +24,1] |
| Solo revisor b | 36 | 15,7 % | 32,4 % | +16,7 [+3,7; +29,6] |
| Sin los 3 casos cuya línea base revisó Codex | 33 | 16,2 % | 28,3 % | +12,1 [−1,0; +26,3] |

## Lectura

- Con la misma evidencia, el contrato v2 duplica las respuestas correctas y respaldadas (16,7 % → 33,3 %; +16,7 pp, IC [+3,7; +30,6]). La mejora se mantiene sin adjudicación (solo revisores) en todas las variantes, y su IC excluye 0 en todas salvo la que quita los 3 casos con línea base revisada por Codex.
- La ganancia viene del respaldo (+25,9 pp en afirmaciones respaldadas): las citas copiadas por el sistema pasan de 63 % a 96 % de anclaje válido.
- En preguntas insuficientes, v2 cubre lo que la respuesta debe decir sobre lo que falta (cobertura de 5,6 % a 55,6 %), pero deja de declarar la insuficiencia en 3 de 18 salidas.
- La conclusión, el error material y la cobertura de condiciones en preguntas respondibles (+2,2 pp, IC [−7,8; +12,2]) no cambian: la instrucción de enumerar condiciones no funcionó. El contrato hace verificables las respuestas; no hace razonar mejor al modelo.

## Límites

- Datos de ajuste (no reservados), 36 casos, un generador y un solo brazo de recuperación.
- Los tres cambios van juntos en un solo brazo: el diseño no separa sus efectos.
- La línea base se adjudicó en otros paquetes y por otros coordinadores; las variantes solo con revisores acotan, no eliminan, ese sesgo.
- Revisores y adjudicadores son modelos Claude; sin auditoría independiente de esta adjudicación.
- El intervalo del error material es amplio ([−11,1; +15,7]): no excluye un aumento relevante.

## Procedencia

- Carpeta: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/answer-v2`.
  - Preregistro `preregistration-v1.md` (sha256 `21dd48dd47cd8d5eb6c9dca1f65211bff794061bffffdb9c2865de0d28db4ae3`).
  - Manifiesto de generación `run-v1/run-manifest-pre-generation.json`; conteos mecánicos `run-v1/mechanical-v1-vs-v2.json`.
  - Análisis `analysis-v1/analysis.json` (freeze sha256 `69c375e6fd5b201ed307dfc88eae920616b1d37d1b103847bc5fb99668e75312`); sensibilidad `sensitivity-v1/sensitivity.json` (freeze sha256 `e680c4becc7e56fa06ddedfcb78b60ee4ed57265d779a237ff28d261396f3f8d`); decisión `decision-v1.json` (sha256 `92be2c6ac02d404c838b3341f55f5f13e006ad6fb881f2304a5dea2c13b3f3b0`).
- Motivación: `experiments/aj06-aj07-closure-v1/tables/guard-evaluation.md`, `experiments/aj06-aj07-closure-v1/tables/abstention-by-arm.md`, `review/pilot240-r-a-final-analysis-v2/generated-tables/tab_fallos.tex`.
- Versión del arnés para 2 filas: ledger `/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/execution-progress-v2.json`, clave `answer_v2`.
- Datos tabulados: `data/14-contrato-de-respuesta-v2.json`.
- Id del plan: fuera de las ramas R/C/A/D; experimento posterior al piloto (registrado en el ledger como `answer_v2`).

## Discrepancias

Ninguna entre el paper (cap. 6) y los archivos de resultados.
