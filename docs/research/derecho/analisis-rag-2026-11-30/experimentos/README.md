# Fase 1: experimentos E1, E2 y E4 (2026-12-15)

**Estado.** Verified. Las respuestas de la API se recogieron completas (E1 212/212, E2 212/212, E4 4 841/4 841, sin errores ni truncados) y se puntuaron con el analizador de letra del benchmark (`code/analyse.py`, reglas R1/R2 copiadas en `closed_book.py`).
**Autorización.** El usuario autorizó el 2026-12-15 «E1+E2+E4, ~USD 5».
**Gasto.** **USD 4,30**, desglosado en [`ledger.json`](ledger.json): pilotos 0,17; E1 1,12; E2 2,23; E4 0,77. Total del proyecto en la API de Claude: 80,845 de 85 (`execution-progress-v2.json`).

## E1 y E2: libro cerrado con razonamiento

**Diseño.** Misma mitad sorteada que `SONNET-0` (212 ítems, `runs/atenex/s0-test/half.json`) y mismo prompt, sin evidencia. Las comparaciones son pareadas, ítem a ítem, con las cuatro condiciones del benchmark.
- **E1:** `claude-sonnet-5-5` con `effort: high`.
- **E2:** `claude-opus-5-5` con `effort: medium`, el esfuerzo de Claude.ai en el benchmark.
- **Lote:** Message Batches.

Medir estos 212 ítems no requiere un conjunto reservado: no se ajustó nada, se midió una configuración fija.

| condición | aciertos (212) | exactitud | con pensamiento | tokens de pensamiento, p50 | salida, p50 |
|---|---|---|---|---|---|
| `SONNET-0` (benchmark, `effort: medium`) | 186 | 87,7 % | 0/212 | 0 | 598 |
| `ATX-SONNET` (benchmark) | 187 | 88,2 % | 0/212 | 0 | 781 |
| **E1** Sonnet `high` | **201** | **94,8 %** | 123/212 | 463 | 864 |
| **E2** Opus `medium` | **204** | **96,2 %** | 206/212 | 329 | 946 |
| `CHAT-CL-0` (Claude.ai, Opus 5.5) | 203 | 95,8 % | — | — | — |
| `CHAT-GPT-0` (GPT-6 Thinking, web) | 205 | 96,7 % | — | — | — |

**Contrastes pareados** (bootstrap con 10 000 remuestreos y semilla 20261114; McNemar exacto). Fuente: [`contrastes-closed-book.json`](contrastes-closed-book.json).

| contraste | diferencia | IC 95 % | solo A / solo B | p |
|---|---|---|---|---|
| E1 − SONNET-0 | **+7,1 pp** | [3,8; 10,8] | 16 / 1 | 0,00027 |
| E1 − ATX-SONNET | **+6,6 pp** | [2,4; 11,3] | 20 / 6 | 0,0094 |
| E1 − CHAT-GPT-0 | −1,9 pp | [−4,7; 0,9] | 3 / 7 | 0,34 |
| E1 − CHAT-CL-0 | −0,9 pp | [−3,8; 1,4] | 3 / 5 | 0,73 |
| E2 − SONNET-0 | **+8,5 pp** | [4,2; 13,2] | 22 / 4 | 0,00053 |
| E2 − ATX-SONNET | **+8,0 pp** | [3,3; 12,7] | 23 / 6 | 0,0023 |
| E2 − CHAT-GPT-0 | −0,5 pp | [−3,3; 2,4] | 4 / 5 | 1,0 |
| E2 − CHAT-CL-0 | +0,5 pp | [−1,4; 2,4] | 3 / 2 | 1,0 |

**Por familia** (aciertos sobre n):

| familia | n | E1 | E2 | ATX | S0 | GPT | CL |
|---|---|---|---|---|---|---|---|
| notarial | 92 | 90 | 91 | 80 | 81 | 89 | 90 |
| JNJ 2025 | 48 | 46 | 46 | 44 | 44 | 46 | 46 |
| JNJ 2024 | 72 | 65 | 67 | 63 | 61 | 70 | 67 |

**Por cubo de soporte del juez de contexto** (aciertos E1 / S0): completo 107/100 de 108; parcial 82/76 de 92; nulo 12/10 de 12.

**E1 frente a E2.** Coinciden en 202 de 212 ítems y aciertan 198 de esos 202 (98,0 %). El oráculo de los dos es 207/212 (97,6 %).

**Latencia** (pilotos por la API estándar, n = 5 cada uno; no es una muestra de latencia):
- E1: 4,6 a 11,0 s por respuesta completa, mediana 9,8 s;
- E2: 8,1 a 11,8 s, mediana 10,2 s.

Como referencia, Claude.ai da 11,3 s p50 de extremo a extremo y la generación de Atenex sin razonamiento, 5,5 s.

### Lectura

1. **La causa principal del resultado del benchmark era que Sonnet respondía sin razonar.**
   - El mismo modelo, con el mismo prompt y sin evidencia, pasa del 87,7 % al 94,8 % solo con `effort: high` (+7,1 pp, demostrado).
   - En los 424 ítems ninguna respuesta de Sonnet había usado pensamiento: `build_request` solo fija `effort: medium`, y con ese esfuerzo el modelo no piensa en estas preguntas.
2. **Con razonamiento, Sonnet solo alcanza a los chats.** No hay diferencia demostrada con ChatGPT (−1,9 pp) ni con Claude.ai (−0,9 pp). Opus 5.5 solo (96,2 %) iguala a Claude.ai y a ChatGPT.
3. **El listón del RAG sube.** Atenex tiene que superar el 94,8 % de Sonnet con razonamiento sin evidencia, no el 87,7 % del benchmark.
   - Es la pregunta del experimento E3 (RAG + razonamiento + contrato v3), todavía sin correr.
4. **JNJ 2024 sigue siendo la familia difícil para Sonnet** (65/72). Opus (67) iguala a Claude.ai; ChatGPT, con web, saca 70.

## E4: citas de norma y artículo con la misma métrica

**Método** (detalle en [`e4/README.md`](e4/README.md)):
- Se extrajeron las citas `(norma, artículo)` de las justificaciones de ChatGPT y de Claude.ai. Precisión y recall del extractor, en torno a 0,96–0,98, auditados a mano.
- Se buscó el texto oficial de cada artículo en un índice estructural del corpus: 56 normas y 10 689 artículos.
- Un juez `claude-haiku-5-5` (`effort: low`, esquema JSON) decide si el artículo **respalda** la afirmación, la respalda **parcialmente**, **no la respalda** o si el contenido es correcto pero está en **otro artículo**.
- Las afirmaciones de Atenex pasaron por el mismo prompt y el mismo esquema, con el texto del artículo o del pasaje citado.
- No se puntúan las citas cuyo artículo no se encuentra (21 % de las de ChatGPT y 18 % de las de Claude.ai).

| sistema | citas juzgadas | error (no respalda + otro artículo) [IC 95 %] | error estricto (además, respalda parcialmente) |
|---|---|---|---|
| **Atenex** | 2 153 | **6,0 %** [5,1; 7,1] | 31,0 % |
| ChatGPT | 1 039 | 10,9 % [9,1; 12,9] | 35,2 % |
| Claude.ai | 1 649 | 24,3 % [22,3; 26,5] | 64,3 % |

- **Razones de error frente a Atenex:** ChatGPT **1,8x** [1,4; 2,3] y Claude.ai **4,1x** [3,4; 4,9]. Con solo las citas en que la norma va escrita junto al artículo: 1,9x y 3,5x.
- **Citas a artículos que no existen** (deterministas, sin juez): ChatGPT 1 y Claude.ai 3, todas artículos del Código Penal reubicados en 2021. Atenex, 0 por construcción.

### Lectura

- **Atenex fundamenta mejor sus citas que los dos chats: unas 2 veces menos error que ChatGPT y 4 veces menos que Claude.ai.** No son 100 veces.
- Las citas inexistentes son casi nulas en los chats. Ahí no hay margen para una afirmación de órdenes de magnitud.
- El 6,0 % de Atenex no contradice el 0,3 % de afirmaciones «no sostenidas» del juez de fidelidad del benchmark. Son métricas distintas: aquella comparaba la afirmación con las oraciones citadas, y esta, con el artículo o el pasaje completo, y cuenta «otro artículo».

**Límites.**
- El juez es un solo LLM (Haiku) sin revisión humana.
- Las afirmaciones de Atenex se escriben a partir de su cita, mientras que las de los chats mezclan razonamiento y cita. Eso favorece a Atenex.
- El corpus tiene ediciones de 2025-2026 y los exámenes empiezan en 2024. Algún «no respalda» de los chats puede deberse a una versión anterior del artículo.
- Las citas no resueltas quedan fuera.

## Reproducción

```bash
cd docs/research/derecho/analisis-rag-2026-11-30/experimentos
python3 closed_book.py score          # tabla de E1/E2 desde responses/
cd e4 && python3 06_analyze.py runs/results.jsonl   # results.jsonl solo en local; verdicts.jsonl.gz versionado
```

Los lotes: E1 `msgbatch_01G8pvUTyFP2UsWGNcu2icB5`, E2 `msgbatch_01QujphesZxAGrhEusSXjWHn` y E4 `msgbatch_01GZ9uAUUe6cpTKb39LGt3vN`.
