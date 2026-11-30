# Selector de aplicabilidad (Laya y Jev): sin selector frente a advertencias y frente a reordenamiento

**Pregunta.** ¿Mejora la respuesta final un selector que evalúa la aplicabilidad de los primeros candidatos y emite advertencias o reordena el prefijo, frente a no usar selector (`A-OFF`)?
**Estado.** Verified (Laya: evidencia y respuesta; Jev: solo evidencia).
**Fecha.** 2026-11-11 (análisis adjudicado de respuestas con Laya) y 2026-11-13 (cobertura con Jev).

## Diseño

- **Datos.** Piloto de 240 casos sobre 5 normas; evaluación en los 36 casos de `tuning_validation` (30 respondibles, 6 insuficientes). Validación de ajuste, no prueba reservada.
- **Orden de partida.** Ranking `E0-HYBRID-BGE` (fusión RRF de BM25 y denso, reordenada por BGE sin ajuste), top-100.
- **Selector.** Evalúa los 10 o 20 primeros candidatos con tres preguntas por pasaje (cabezas): `relevance` (¿aporta evidencia normativa material?), `exception` (¿formula una excepción, límite o condición pertinente?) y `unresolved_risk` (¿deja sin resolver condiciones, identidad, dependencia o vínculo temporal?). Nunca elimina pasajes; aplicabilidad e indispensabilidad quedan «desconocidas».
- **Modos.** *Advertencia:* mismo orden y mismos pasajes que `A-OFF`; añade advertencias de código cerrado (probabilidad > 0,5) en una reserva de 256 tokens que `A-OFF` también reserva. *Reordenamiento:* ordenamiento estable del prefijo evaluado por probabilidad de `relevance`; el resto queda intacto.
- **Respuesta.** 3 repeticiones por caso y brazo = 108 salidas por brazo, 540 en total. Mismo generador y empaquetado que el piloto R.
- **Jev (`A-JEV`).** Puntajes de las mismas tres cabezas con `jev-1.14.0` sobre el top-20 de las 36 preguntas (720 llamadas). Se midió solo la cobertura de la evidencia empaquetada; a nivel de respuesta no se generó ni revisó.

## Sistemas y configuraciones comparadas

| Id | Modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `A-OFF` | Sin selector; orden `E0-HYBRID-BGE` | empaquetado de 3 000 tokens con reserva de 256 | — |
| `A-LAYA-10` / `A-LAYA-20` | `convaiinnovations/laya-multilingual` sin ajuste (rev. `1720e3e3…`), 3 cabezas «noul», temperatura 1, sin calibración | advertencia sobre el top-10 / top-20 | RTX 4060 8 GB |
| `A-LAYA-10-REORDER` / `A-LAYA-20-REORDER` | El mismo | reordenamiento estable del prefijo de 10 / 20 por `relevance` | RTX 4060 8 GB |
| `A-JEV-10-REORDER` / `A-JEV-20-REORDER` | Servicio `jev-1.14.0`, mismas instrucciones de las 3 cabezas; estado = texto plano «Consulta/Pasaje» | reordenamiento estable del prefijo de 10 / 20 | API externa |
| `A-JEV-10` / `A-JEV-20` (advertencia) | El mismo | evidencia idéntica a `A-OFF` por construcción | API externa |
| Generador | `qwen3:8b` (Ollama, digest `500a1f067a9f…`) | `num_ctx` 8192, `num_predict` 768, temperatura 0,2 | RTX 4060 8 GB |

## Métricas

Definidas en `00-metricas-y-revision.md`.

- **Primaria:** correcta y respaldada; diferencia pareada frente a `A-OFF`.
- **Secundarias:** conclusión correcta, error material, afirmaciones respaldadas, cobertura completa.
- **Evidencia:** cadenas completas (CC) y CEI del contexto empaquetado; casos ganados y perdidos frente a `A-OFF`; omisiones nuevas por presupuesto.

## Revisión y calificación

- Revisión ciega doble y adjudicación con el mismo protocolo que la etapa R (ver `10-reranker-etapa-R.md` y `00-metricas-y-revision.md`). Lote A01: revisores `gpt-6.1-sol` originales. Lotes A02–A12: `claude-sonnet-5-5` (a) y `claude-haiku-5-5` (b), arnés v9; A08 quedó con Haiku en ambos espacios por la regla de reemplazo. Controles 60/60 correctos.
- Auditoría semántica ciega (`claude-opus-5-5`): A concordante 40/40 (κ 1,00); A decidida 39/40 (κ 0,875). La única discrepancia resultó un error de adjudicación confirmado por un clasificador ciego; se rejuzgaron las 15 filas de esa pregunta en A11 (7 pasaron a correctas) y las cifras siguientes ya incluyen la corrección.
- Cobertura de evidencia: mecánica, sin jueces.

## Resultados

### Evidencia empaquetada (`tuning_validation`, 30 respondibles)

| Brazo | Cadenas completas | CEI | Δ CEI frente a `A-OFF` (pp) [IC 95 %] | Casos ganados / perdidos | Omisiones nuevas por presupuesto |
|---|---|---|---|---|---|
| `A-OFF` | 17 | 0,728 | — | — | — |
| `A-LAYA-10` / `A-LAYA-20` (advertencia) | 17 | 0,728 | 0 (idéntica) | 0 / 0 | 0 |
| `A-LAYA-10-REORDER` | 7 | 0,372 | no calculado | 0 / 10 | 83 |
| `A-LAYA-20-REORDER` | 4 | 0,223 | no calculado | 0 / 13 | 121 |
| `A-JEV-10-REORDER` | 17 | 0,738 | +1,0 [−2,4; +4,6] | 0 / 0 | 54 |
| `A-JEV-20-REORDER` | 17 | 0,745 | +1,7 [−2,5; +6,3] | 0 / 0 | 76 |

En `train` (133 respondibles): `A-OFF` 103 cadenas completas (CEI 0,895); `A-LAYA-10-REORDER` 41 (0,403); `A-LAYA-20-REORDER` 15 (0,160). La repetición del empaquetado para `A-JEV` reproduce los contextos `A-OFF` en 36/36 preguntas.

### Respuesta final (`tuning_validation`, 36 casos, n = 108 por brazo)

| Brazo | Correcta y respaldada | Conclusión correcta | Error material | Afirm. respaldadas | Cobertura completa | Δ primaria frente a `A-OFF` (pp) [IC 95 %] |
|---|---|---|---|---|---|---|
| `A-OFF` | 22,2 % | 76,9 % | 27,8 % | 27,8 % | 29,6 % | — |
| `A-LAYA-10` | 20,4 % | 75,0 % | 31,5 % | 27,8 % | 29,6 % | −1,9 [−9,3; +4,6] |
| `A-LAYA-20` | 17,6 % | 75,9 % | 30,6 % | 25,9 % | 27,8 % | −4,6 [−12,0; +1,9] |
| `A-LAYA-10-REORDER` | 9,3 % | 55,6 % | 41,7 % | 12,0 % | 14,8 % | −13,0 [−24,1; −3,7] |
| `A-LAYA-20-REORDER` | 1,9 % | 53,7 % | 46,3 % | 5,6 % | 9,3 % | −20,4 [−33,3; −9,3] |

`A-LAYA-20-REORDER` tiene 1 salida con primaria desconocida.

Contrastes secundarios frente a `A-OFF` (pp, IC 95 %):

| Contraste | Conclusión | Error material | Afirm. respaldadas | Cobertura |
|---|---|---|---|---|
| `A-LAYA-10` | −1,9 [−9,3; +4,6] | +3,7 [−5,6; +13,9] | 0,0 [−8,3; +8,3] | 0,0 [−3,7; +4,6] |
| `A-LAYA-20` | −0,9 [−9,3; +7,4] | +2,8 [−8,3; +13,9] | −1,9 [−11,1; +7,4] | −1,9 [−9,3; +3,7] |
| `A-LAYA-10-REORDER` | −21,3 [−37,0; −6,5] | +13,9 [−0,9; +29,6] | −15,7 [−26,9; −6,5] | −14,8 [−25,9; −4,6] |
| `A-LAYA-20-REORDER` | −23,1 [−38,9; −7,4] | +18,5 [+0,9; +35,2] | −22,2 [−35,2; −10,2] | −20,4 [−33,3; −8,3] |

Primer criterio que falla en `A-OFF` (n = 108): correcta y respaldada 24 (22 %), conclusión incorrecta 25 (23 %), error material 7 (6 %), cobertura incompleta 46 (43 %), sin respaldo válido 6 (6 %).

### Costo del selector

- Laya (inferencia por lotes, 204 preguntas × top-20 × 3 cabezas = 12 240 cabezas físicas): 10 860 438 tokens de entrada, 297,6 s de cómputo de GPU, 1 057,2 s de proceso, pico de memoria CUDA 1,36 GB. Latencia en línea: no medida.
- Jev: 720 llamadas, 583 860 tokens de entrada, USD 0,0245, 42,0 s de reloj.

## Lectura

- Ningún brazo del selector mejora a `A-OFF`. Los modos de advertencia quedan por debajo en la estimación puntual (−1,9 y −4,6 pp) con intervalos que incluyen 0: sin beneficio demostrado.
- Reordenar con Laya es dañino: −13,0 y −20,4 pp en la primaria, con intervalos por debajo de 0. El daño viene de sacar del presupuesto evidencia indispensable: las cadenas completas caen de 17 a 7 y a 4.
- Reordenar con Jev no daña la evidencia (0 casos perdidos) pero tampoco la mejora de forma demostrable (+1,0 y +1,7 pp de CEI, intervalos que incluyen 0): inconcluso, y sin medición a nivel de respuesta.
- En el mejor brazo, el fallo dominante vuelve a ser la cobertura incompleta (43 %).

## Límites

- 36 casos de validación de ajuste; sin prueba reservada; sin oro de aplicabilidad, así que no se mide si las advertencias son correctas.
- `A-JEV` solo se midió a nivel de evidencia; el efecto de los modos de advertencia solo puede existir a nivel de respuesta y no se midió.
- Revisores, adjudicadores y auditor son modelos Claude (salvo el lote A01); filas concordantes sin relectura.
- El estado que recibe Jev (texto plano) difiere del panel JSON que recibe Laya.

## Procedencia

- Respuesta: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-r-a-final-analysis-v2/` (`report.md`, `aggregate-A.txt`, `contrasts.txt`, `generated-tables/tab_a.tex`, `generated-tables/tab_fallos.tex`). Raíces: `review/pilot240-applicability-response-adjudication-v1/blind-review-batch-01`, `review/pilot240-applicability-claude-adjudication-v1` (lotes 02, 03, 05, 06, 08, 09, 10, 12) y `review/pilot240-applicability-claude-adjudication-v2` (04, 07, 11).
- Auditoría: `review/pilot240-r-a-adjudication-audit-v1/` (`report.md`, `semantic-audit-scores.json`).
- Cobertura Laya: `experiments/pilot240-applicability-selector-laya-inference-v1-coverage-recovery-v2/results.json` (`freeze.json` sha256 `44c6d9d12a1bbbcd858c1d97fb30e816f35bce6b6afa81eaa4c1dfe6a8bbc6c6`).
- Diseño del selector: `experiments/pilot240-neural-response-review-runtime-v9/code/scripts/prepare_legal_applicability_selector.py`.
- Cobertura Jev: `experiments/aj09-closure-v1/runs/a-jev/coverage.json` (freeze de la carpeta sha256 `69a2bd7b8fa2131e8898cfc61492dab585a541b888cee0a4c5533c6b32dfafff`); puntajes y costo en `experiments/jev-track-v1/status.json`.
- Costo de Laya: ledger `/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/execution-progress-v2.json`, clave `applicability_selector_runtime`.
- Datos tabulados: `data/11-aplicabilidad-etapa-A.json`.
- Id del plan: AJ-09 (rama A; piloto R/A).

## Discrepancias

- El paper (cap. 2) dice que `A-JEV-10` y `A-JEV-20` no se ejecutaron; después se calcularon sus puntajes (`jev-track-v1`) y su cobertura (`aj09-closure-v1`). Lo que no se ejecutó es la generación y revisión de respuestas.
- κ del estrato A decidido: 0,875 en `semantic-audit-scores.json`; el paper lo redondea a 0,87 y `report.md` de la auditoría a 0,88.
