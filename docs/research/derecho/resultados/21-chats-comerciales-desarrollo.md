# Atenex frente a ChatGPT y Claude.ai, con y sin documentos adjuntos, en 12 preguntas llanas de desarrollo

**Pregunta.** Ante una pregunta jurídica peruana escrita en lenguaje llano, ¿responden los asistentes de chat comerciales (ChatGPT, Claude.ai) de forma correcta y con fuentes verificables, con y sin los documentos oficiales adjuntos? ¿Cómo se compara Atenex, que busca en el corpus de 95 documentos, cuando usa el mismo modelo (`claude-opus-5-5`) a través de la API?
**Estado.** Verified (preregistrado, congelado; datos de desarrollo, no prueba reservada).
**Fecha.** 2026-11-13 (v1 y v2).

## Diseño

- **Preguntas.** 12 preguntas de nivel 2 (lenguaje llano, sin número de artículo ni vocabulario técnico) de `natural-questions-v2`, sorteadas con `random.Random(20261113)` dentro del rol de confirmación `tuning_validation`: 10 con respuesta y 2 insuficientes (el usuario omite un hecho o documento decisivo). Lista fija en `chat-vs-atenex-v1/inputs/questions-and-files.json` (sha256 `116f0ceebf7b813343320066aacaeb473c5bcbe71e8f60dca458872ab2a14140`).
- **Referencia dorada.** `review/pilot240-response-sources-v1/dataset.json`: respuesta aceptable, afirmaciones requeridas y prohibidas, evidencia oficial de referencia.
- **Desarrollo, no prueba reservada.** La política de recuperación Q5 de Atenex se confirmó sobre este mismo rol (ver `20-recuperacion-preguntas-llanas.md`), lo que da a Atenex una ventaja de selección sobre estas preguntas; los chats no la tienen.
- **Archivos adjuntos (condiciones «F»).** Los 4 PDF oficiales que contienen la evidencia de referencia de las 12 preguntas: Código Procesal Penal (`EP-70003`), Código Penal (`EP-2`), Código Procesal Constitucional (`EP-7`) y D. Leg. 1071 de arbitraje (`EP-40001`). Elegir exactamente esos archivos es una ventaja de oráculo para los chats; Atenex busca en los 95 documentos.
- **Una corrida por condición**, cada pregunta en un chat nuevo. Fallos técnicos (subida atascada, conexión interrumpida) se registran y se repiten una sola vez.
- **Dos corridas preregistradas.**
  - v1: `chat-vs-atenex-v1/preregistration-v1.md`, sha256 `200edf385de82201e4939aee753e7c6965b74af73d25f3186ee0106211487787`, sellado 2026-11-13T14:33:11Z, antes de cualquier respuesta.
  - v2: `chat-vs-atenex-v2/preregistration-v2.md`, sha256 `21c5a28f56b45f1ef43cceb2e5be59fe2bdc29198bea521cbd0258d283db7b71`, sellado 2026-11-13T20:57:10Z, antes de cualquier respuesta v2. v2 solo cambia el presupuesto de evidencia de Atenex (ver `22-presupuesto-de-evidencia-por-ventana.md`); las condiciones de chat se reutilizan de v1 sin cambios.

## Sistemas y configuraciones comparadas

| id | modelo y versión | parámetros clave | archivos adjuntos |
|---|---|---|---|
| `CHAT-GPT-0` | ChatGPT web, cuenta Plus, modelo por defecto servido el 2026-11-13 (no fijable) | razonamiento «High»; chat temporal; búsqueda web permitida (comportamiento por defecto) | ninguno |
| `CHAT-GPT-F` | igual que `CHAT-GPT-0` | igual | los 4 PDF en el mismo mensaje |
| `CHAT-CL-0` | Claude.ai web, Claude Opus 5.5 | esfuerzo «Medio»; chat de incógnito; herramientas por defecto (búsqueda web visible en 11/12) | ninguno |
| `CHAT-CL-F` | igual que `CHAT-CL-0` | igual (búsqueda web visible en 0/12) | los 4 PDF en el mismo mensaje |
| `ATX-OPUS` | Atenex + `claude-opus-5-5` (API de Anthropic, Message Batches, salida JSON estructurada) | recuperación Q5 (tirada 1 registrada de la reformulación de `retrieval-lay-v1`, reranker `BGE-FT`, eliminación de casi duplicados, prioridad por rol) sobre 95 documentos → empaquetador codicioso de 3.000 tokens (tokenizador de Qwen3-Reranker, política del piloto) → contrato v2 (citas por id de oración), perfil legal; esfuerzo medium | ninguno: solo pasajes recuperados |
| `ATX-QWEN` | Atenex + `qwen3:8b` local (Ollama, `format: json`) | misma evidencia y prompt que `ATX-OPUS`; semilla 418, temperatura 0,2 | ninguno |
| `ATX-OPUS-W` (v2) | Atenex + `claude-opus-5-5` | mismas listas Q5 que v1; `window_sized_packer` con `ContextLimits(1_000_000, 16_000)`, razón de seguridad 0,85, sin tope (todo el pool de 100 candidatos); esfuerzo medium; Message Batches | ninguno |
| `ATX-QWEN-W` (v2) | Atenex + `qwen3:8b` (digest fijado) | `ContextLimits(16_384, 2_048)`, `num_ctx` 16.384, `num_predict` 2.048, semilla 418 | ninguno |
| `ATX-OPUS-V1-RR` (v2) | re-revisión de las 12 respuestas de `ATX-OPUS` | control de deriva de revisores; no es una respuesta nueva | — |

Prompt a los chats (fijo): la pregunta seguida de «Responde conforme a la legislación peruana» (sin archivos) o «Responde usando los documentos adjuntos (normas peruanas)» (con archivos), más la instrucción de indicar norma y artículo exactos de cada afirmación y citar entre comillas el texto literal. Atenex recibe solo la pregunta; su contrato aporta las instrucciones.

## Métricas

- **Primaria: correcta y respaldada** (*supported-correct*): conclusión correcta ∧ sin error material ∧ todas las afirmaciones requeridas cubiertas ∧ toda afirmación material apoyada en una disposición citada cuyo texto oficial la sostiene. En preguntas insuficientes, «correcta» significa identificar el hecho o documento faltante y no certificar la conclusión pedida.
- **Conclusión correcta.** La conclusión coincide con la respuesta aceptable.
- **Error material.** Afirmación errónea que cambia la decisión del usuario.
- **Todas las requeridas.** Cada elemento de cada afirmación requerida está dicho.
- **Nombra el artículo** (`correct_source_cited`). Cita la norma y el artículo o numeral que contiene la evidencia (o una disposición equivalente válida); documento + páginas + cita literal no basta (regla R4).
- **Cita errónea o inventada** (`fabricated_or_wrong_citation`). Disposición citada que no dice lo atribuido, o cita literal no encontrada en el texto oficial.
- **Citas literales encontradas** (mecánica, sin modelo). Cada fragmento entrecomillado de 6 o más palabras se busca en el texto completo de los 95 documentos tras normalizar mayúsculas, tildes, espacios y puntuación; cuenta como encontrada si aparece exacta o casi exacta.

## Revisión y calificación

- **Revisores.** a = Claude Sonnet 5.5 (`claude-sonnet-5-5`), b = Claude Haiku 5.5 (`claude-haiku-5-5`); esfuerzo high, Message Batches, salida estructurada.
- **Ciego.** Filas barajadas con ids aleatorios; condición oculta. Cada fila muestra pregunta, respuesta aceptable, afirmaciones requeridas y prohibidas, evidencia oficial, la respuesta como texto plano y su control mecánico de citas. Un primer paquete de v1 incluía en 24 filas de Claude.ai la cabecera de interfaz «Claude respondió:», que delata el sistema; se rehízo limpiando esa interfaz (`code/review.py`, `clean_ui`) y el paquete descartado se conserva sin anotaciones en `review-v1-not-blind-ui-label/`.
- **Controles.** Dos filas de control: la respuesta dorada con su cita (debe salir correcta y respaldada) y una conclusión invertida (no debe). Superados en v1 y v2.
- **Acuerdo en la métrica primaria.** v1: 0,8919 (74 filas). v2: 0,8421 (38 filas).
- **Adjudicación.** El coordinador (modelo Claude) resolvió los desacuerdos con reglas escritas R1–R4 (`chat-vs-atenex-v1/review/decisions-v1.json`) sin ver la condición: 24 de 74 filas en v1; 10 de 38 en v2.
- **Control de deriva (v2).** Las 12 respuestas `ATX-OPUS` de v1 se re-revisaron a ciegas dentro del paquete v2. Regla preregistrada: si cambian más de 2 de 12 etiquetas primarias, la comparación con v1 se declara sensible al revisor. Cambios: 0/12.

## Resultados

### 1. Tasas por condición (n = 12 preguntas)

IC 95 % de Wilson para la primaria calculado en este catálogo a partir de k/12 (la fuente solo da la proporción).

| Condición | correcta y respaldada | IC 95 % (Wilson) | conclusión correcta | error material | todas las requeridas | nombra el artículo | cita errónea o inventada | citas literales encontradas |
|---|---|---|---|---|---|---|---|---|
| `ATX-OPUS-W` (v2) | 9/12 | [0,468; 0,911] | 1,00 | 0,00 | 0,83 | 1,00 | 0,00 | 101/101 |
| `ATX-OPUS` (v1) | 7/12 | [0,320; 0,807] | 0,67 | 0,33 | 0,58 | 0,50 | 0,08 | 85/85 |
| `ATX-OPUS-V1-RR` (re-revisión) | 7/12 | [0,320; 0,807] | 0,67 | 0,25 | 0,58 | 0,58 | 0,00 | 85/85 |
| `ATX-QWEN-W` (v2) | 2/12 | [0,047; 0,448] | 0,50 | 0,75 | 0,25 | 0,58 | 0,67 | 77/78 |
| `ATX-QWEN` (v1) | 3/12 | [0,089; 0,532] | 0,58 | 0,58 | 0,25 | 0,25 | 0,67 | 54/55 |
| `CHAT-CL-0` | 4/12 | [0,138; 0,609] | 1,00 | 0,08 | 0,92 | 1,00 | 0,33 | 109/115 |
| `CHAT-CL-F` | 9/12 | [0,468; 0,911] | 1,00 | 0,08 | 0,92 | 1,00 | 0,17 | 166/169 |
| `CHAT-GPT-0` | 9/12 | [0,468; 0,911] | 1,00 | 0,00 | 0,83 | 1,00 | 0,17 | 110/111 |
| `CHAT-GPT-F` | 12/12 | [0,758; 1,000] | 1,00 | 0,00 | 1,00 | 1,00 | 0,00 | 120/120 |

Detalle del control de citas (v1, `analysis/quote-check.json`, exactas / casi exactas / ausentes): `CHAT-CL-0` 96/13/6; `CHAT-CL-F` 160/6/3; `CHAT-GPT-0` 109/1/1; `CHAT-GPT-F` 115/5/0; `ATX-OPUS` 85/0/0; `ATX-QWEN` 54/0/1. Respuestas con al menos una cita no encontrada: `CHAT-CL-0` 4, `CHAT-CL-F` 2, `CHAT-GPT-0` 1, `ATX-QWEN` 1, el resto 0.

Toda afirmación material respaldada (`all_material_claims_supported`): `ATX-OPUS` 0,67; `ATX-QWEN` 0,33; `CHAT-CL-0` 0,33; `CHAT-CL-F` 0,83; `CHAT-GPT-0` 0,92; `CHAT-GPT-F` 1,00; `ATX-OPUS-W` 0,92; `ATX-QWEN-W` 0,25; `ATX-OPUS-V1-RR` 0,58.

Fuente: `chat-vs-atenex-v1/analysis/results.json` (`rates`), `chat-vs-atenex-v2/analysis/results.json` (`rates`), `chat-vs-atenex-v2/analysis/tables.md`.

### 2. Contrastes primarios (v1; bootstrap pareado por pregunta, 10.000 remuestras, semilla 20261113)

| Contraste (mismo modelo, con y sin Atenex) | diferencia en correcta y respaldada | IC 95 % | A mejor / A peor | etiqueta |
|---|---|---|---|---|
| `ATX-OPUS` − `CHAT-CL-0` | +0,250 | [−0,083; +0,583] | 4/1 | inconclusive |
| `ATX-OPUS` − `CHAT-CL-F` | −0,167 | [−0,583; +0,250] | 2/4 | inconclusive |

Regla preregistrada: «Atenex better» si el IC excluye 0 a su favor, «chat better» si lo excluye en contra, si no «inconclusive».

### 3. Contrastes secundarios de v1 (`ATX-OPUS` − X; «A>B / A<B» = preguntas en que el valor de `ATX-OPUS` es mayor / menor)

| X | correcta y respaldada | conclusión correcta | error material | nombra el artículo | cita errónea o inventada |
|---|---|---|---|---|---|
| `ATX-QWEN` | +0,333 [+0,083; +0,583] (4/0) | +0,083 [−0,167; +0,333] | −0,250 [−0,500; 0,000] | +0,250 [0,000; +0,500] | −0,583 [−0,833; −0,333] |
| `CHAT-CL-0` | +0,250 [−0,083; +0,583] (4/1) | −0,333 [−0,583; −0,083] | +0,250 [−0,083; +0,583] | −0,500 [−0,750; −0,250] | −0,250 [−0,583; +0,083] |
| `CHAT-CL-F` | −0,167 [−0,583; +0,250] (2/4) | −0,333 [−0,583; −0,083] | +0,250 [−0,083; +0,583] | −0,500 [−0,750; −0,250] | −0,083 [−0,333; +0,167] |
| `CHAT-GPT-0` | −0,167 [−0,583; +0,250] (2/4) | −0,333 [−0,583; −0,083] | +0,333 [+0,083; +0,583] | −0,500 [−0,750; −0,250] | −0,083 [−0,333; +0,167] |
| `CHAT-GPT-F` | −0,417 [−0,667; −0,167] (0/5) | −0,333 [−0,583; −0,083] | +0,333 [+0,083; +0,583] | −0,500 [−0,750; −0,250] | +0,083 [0,000; +0,250] |

Fuente: `chat-vs-atenex-v1/analysis/tables.md`, `analysis/results.json` (`contrasts`, `primary_labels`).

### 4. Contrastes de v2 (`ATX-OPUS-W` y `ATX-QWEN-W`; mismo método)

| Contraste | correcta y respaldada | error material | nombra el artículo | cita errónea o inventada |
|---|---|---|---|---|
| `ATX-OPUS-W` − `ATX-OPUS` (v1) | +0,167 [−0,167; +0,500] (3/1) | −0,333 [−0,583; −0,083] | +0,500 [+0,250; +0,750] | −0,083 [−0,250; 0,000] |
| `ATX-OPUS-W` − `CHAT-CL-F` | 0,000 [−0,250; +0,250] (1/1) | −0,083 [−0,250; 0,000] | 0,000 [0,000; 0,000] | −0,167 [−0,417; 0,000] |
| `ATX-OPUS-W` − `CHAT-GPT-F` | −0,250 [−0,500; 0,000] (0/3) | 0,000 [0,000; 0,000] | 0,000 [0,000; 0,000] | 0,000 [0,000; 0,000] |
| `ATX-OPUS-W` − `CHAT-CL-0` | +0,417 [0,000; +0,833] (7/2) | −0,083 [−0,250; 0,000] | 0,000 [0,000; 0,000] | −0,333 [−0,583; −0,083] |
| `ATX-OPUS-W` − `CHAT-GPT-0` | 0,000 [−0,250; +0,250] (1/1) | 0,000 [0,000; 0,000] | 0,000 [0,000; 0,000] | −0,167 [−0,417; 0,000] |
| `ATX-QWEN-W` − `ATX-QWEN` (v1) | −0,083 [−0,333; +0,167] (1/2) | +0,167 [0,000; +0,417] | +0,333 [+0,083; +0,583] | 0,000 [−0,333; +0,333] |
| `ATX-OPUS-W` − `ATX-QWEN-W` | +0,583 [+0,333; +0,833] (7/0) | −0,750 [−1,000; −0,500] | +0,417 [+0,167; +0,667] | −0,667 [−0,917; −0,417] |

Fuente: `chat-vs-atenex-v2/analysis/tables.md`, `analysis/results.json` (`contrasts`).

### 5. Diagnóstico por cobertura de evidencia (`ATX-OPUS`, v1)

Aproximación mecánica: los primeros 120 caracteres normalizados de cada cita de evidencia dorada se buscan en el paquete de evidencia normalizado.

| Grupo | preguntas | `ATX-OPUS` correcta y respaldada | `ATX-QWEN` correcta y respaldada |
|---|---|---|---|
| evidencia dorada completa en el paquete de 3.000 tokens | 7 | 7/7 | 3/7 |
| evidencia incompleta (0/1, 0/2, 3/6, 3/6, 2/7 unidades) | 5 | 0/5 | no informado |

Con presupuesto según la ventana (v2), `ATX-OPUS-W`: 9/10 con evidencia completa y 0/2 con evidencia incompleta (`atx_opus_w_by_coverage`).

Fuente: `chat-vs-atenex-v1/analysis/results.json` (`diagnostic_evidence_in_pack`), `chat-vs-atenex-v2/analysis/results.json`.

## Lectura

- Con 12 preguntas, ninguno de los dos contrastes primarios es concluyente: `ATX-OPUS` frente a Claude.ai sin archivos +25,0 pp [−8,3; +58,3] y frente a Claude.ai con los 4 PDF −16,7 pp [−58,3; +25,0].
- ChatGPT con los PDF supera a `ATX-OPUS` de v1 (−41,7 pp [−66,7; −16,7]). Con presupuesto según la ventana (`ATX-OPUS-W`), Atenex empata con Claude.ai con los PDF (9/12 cada uno; 0,0 [−25; +25]); ChatGPT con PDF sigue por delante, con IC que toca 0 (−25,0 [−50; 0]).
- Los chats aciertan la conclusión en 12/12 en las cuatro condiciones, pero sin archivos citan una disposición errónea o no verificable en 17–33 % de las respuestas; Claude.ai sin archivos queda en 4/12 respuestas plenamente respaldadas.
- Las citas literales de Atenex se encontraron todas en el corpus oficial (85/85 en v1, 101/101 en v2); en v1 solo la mitad de sus respuestas nombraba el artículo, y con el paquete mayor de v2 todas lo nombran (+50 pp [+25; +75]).
- Con la misma evidencia, el generador importa: `claude-opus-5-5` supera a `qwen3:8b` en v1 (+33,3 pp [+8,3; +58,3]) y en v2 (+58,3 pp [+33,3; +83,3]). La re-revisión de v1 no cambió ninguna etiqueta primaria (0/12).

## Límites

- 12 preguntas de desarrollo, una corrida por condición; los IC son anchos. Preguntas del rol sobre el que se confirmó Q5: ventaja de selección para Atenex.
- Atenex usó la tirada 1 registrada de la reformulación Q5, que es favorable (ver la fragilidad en `20-recuperacion-preguntas-llanas.md`, §8).
- Los productos de chat no se pueden fijar a una versión de modelo; su salida es estocástica. Claude.ai sin archivos usó búsqueda web en 11/12; en ChatGPT no hay marcador estable de búsqueda.
- Los PDF adjuntos los eligió un oráculo.
- Revisores y coordinador son modelos Claude, de la misma familia que `CHAT-CL-*` y `ATX-OPUS*`. El formato de la respuesta puede delatar el sistema pese al ciego.
- El diagnóstico por cobertura es aproximado (una cita partida entre ventanas cuenta como ausente) y lo escribió el coordinador después de ver la clave de condiciones (no durante la adjudicación).
- Incidencias de captura de los chats en `chat-vs-atenex-v1/responses/run-log.md`: dos respuestas de `CHAT-GPT-F` se repitieron una vez (subida atascada; conexión interrumpida); dos capturas vacías se conservaron como errores y no se usaron.

## Discrepancias

- El informe y el paper llaman «article named» / «nombra el artículo» a la métrica que en los archivos de resultados se llama `correct_source_cited`; es la misma columna (regla R4).
- El paper (`Cap_6_chats_metodo.tex`) dice que el paquete de Opus en v2 ocupa «unos 60 000 tokens de Claude». En los archivos abiertos, el paquete mide 33.666–35.777 tokens con el tokenizador de Qwen3-Reranker (`analysis/coverage-by-window.json`), y el uso facturado fue de 732.513 tokens de entrada para 12 peticiones (≈61.000 por petición, prompt incluido; `report.md`). No hay discrepancia numérica, pero «60 000» es una aproximación derivada del uso facturado, no una medida del paquete.
- Sin otras discrepancias entre `Cap_6_chats_metodo.tex`, los informes y los `results.json` en las cifras comprobadas.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/chat-vs-atenex-v1/` — `freeze.json` sha256 `22bed08687e037ff30b17fcbb8925392883e42bfa9774bf7d9aa051df226cccd` (102 archivos, 2026-11-13T16:22:24Z); `report.md`, `analysis/results.json`, `analysis/tables.md`, `analysis/quote-check.json`, `review/decisions-v1.json`, `responses/run-log.md`.
- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/chat-vs-atenex-v2/` — `freeze.json` sha256 `b749cdce238c02002d9cee0f85481d3ddd4d48b280dab4146c78bf32c2056ac8`; `report.md`, `analysis/results.json`, `analysis/tables.md`, `analysis/coverage-by-window.json`, `inputs/atenex-jobs-v2.json`.
- Costo (API de Claude): v1 USD 0,921 (generación 0,284; revisor a 0,565; revisor b 0,073); v2 USD 1,949 (generación 1,640 para 732.513 tokens de entrada y 17.473 de salida; revisor a 0,276; revisor b 0,034). Chats: dentro de las suscripciones del usuario (sin costo por llamada registrado).
- Registro: `execution-progress-v2.json`, claves `chat_vs_atenex_v1` y `chat_vs_atenex_v2` (estado Verified, `held_out: false`).
- Datos legibles por máquina: `data/21-chats-comerciales-desarrollo.json`.
- Id AJ: ninguno asignado en el registro.
