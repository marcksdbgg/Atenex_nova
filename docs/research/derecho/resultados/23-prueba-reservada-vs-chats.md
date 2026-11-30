# Prueba reservada sellada: Atenex frente a ChatGPT y Claude.ai, con y sin el documento oficial, en 30 preguntas llanas de HO-PE-v1

**Pregunta.** En la prueba peruana reservada y sellada, ¿da Atenex (finalista con `claude-opus-5-5` por API, buscando en 95 documentos) respuestas correctas y respaldadas por fuentes verificables con la misma frecuencia que ChatGPT y Claude.ai, con y sin el documento oficial pertinente adjunto?
**Estado.** Verified (preregistrado antes del sorteo de la muestra y de cualquier respuesta; congelado; prueba reservada).
**Fecha.** 2026-11-14.

## Diseño

- **Conjunto.** HO-PE-v1, construido y sellado en `aj02-closure-v2` (sha256 `95e7f317afcbb642c09cc8b3091082e8a2666260d776add585c994a945944119`), nunca usado para decisiones de desarrollo: 151 ítems (112 con respuesta, 39 insuficientes), 2 variantes por ítem, 248 afirmaciones requeridas, 280 tramos de evidencia, 29 documentos. Se usa la variante llana (`question_lay`).
- **Muestra.** 30 ítems con `random.Random(20261114)`: `sorted(sample(answerable, 22)) + sorted(sample(insufficient, 8))` (ids ordenados antes de sortear; la proporción 74/26 replica 112/39). Solo se abrieron los ítems sorteados. Lista en `inputs/HO-PE-v1-sample30.json`.
- **Tipo de ítem.** Cada ítem de HO-PE-v1 se responde con una sola disposición; el documento oráculo de cada ítem es uno solo (30/30 con un archivo; `inputs/oracle-files.json`).
- **Corpus de Atenex.** 95 documentos, pasajes de `natural-questions-v2/full-corpus/passages.json` (sha256 `544287985d64cf931e3d16c3629f5949200a0e242b26c31f5d5f7628424e4a45`).
- **Una corrida por condición**, chat nuevo por pregunta; 150 respuestas capturadas. Un script comprobó que cada mensaje capturado contiene la pregunta, que toda condición F lleva el adjunto y que ninguna condición 0 lo lleva.
- **Preregistro.** `aj10-closure-v4/preregistration-v4.md`, sha256 `d31d975d7dad74b639b332c401cdeba249da0a29de97f2fa7127cc1d059e1b6c`, sellado 2026-11-14T11:33:11Z, antes de sortear la muestra y de cualquier respuesta.

## Sistemas y configuraciones comparadas

| id | modelo y versión | parámetros clave | evidencia / archivos |
|---|---|---|---|
| `ATX-OPUS-W` | Atenex + `claude-opus-5-5` (API de Anthropic, Message Batches, salida estructurada) | Recuperación Q5: reformulación hecha por el propio `claude-opus-5-5` (esfuerzo low, plantilla `legal-pe`; valor por defecto del producto: el reescritor es el generador); embeddings de pregunta y reescritura con el digest congelado de embeddinggemma, vectores de documentos congelados de `natural-questions-v2`; reranker `BGE-FT` puntuando la pregunta escrita; eliminación de casi duplicados + prioridad por rol. Presupuesto WINDOW con `ContextLimits(1_000_000, 16_000)` (presupuesto 836.058–836.111 tokens; 100/100 pasajes empaquetados; prompt 43.558–47.557 tokens con el tokenizador de empaquetado). Contrato legal v2 de ids de oración. Generación con esfuerzo medium. | pasajes recuperados de los 95 documentos |
| `CHAT-GPT-0` | ChatGPT web, cuenta Plus, modelo por defecto del 2026-11-14 (no fijable) | razonamiento «Alta» (la interfaz mostró «High»); chat temporal; búsqueda web permitida | ninguno |
| `CHAT-GPT-F` | igual que `CHAT-GPT-0` | igual | el PDF oficial que contiene la evidencia del ítem (oráculo) |
| `CHAT-CL-0` | Claude.ai web, Opus 5.5 | esfuerzo «Medio»; chat de incógnito; herramientas por defecto | ninguno |
| `CHAT-CL-F` | igual que `CHAT-CL-0` | igual | el mismo PDF oráculo |

Prompts a los chats idénticos a `chat-vs-atenex-v1` (ver `21-chats-comerciales-desarrollo.md`). Atenex recibe solo la pregunta.

## Métricas

- **Primaria: correcta y respaldada** — conclusión correcta ∧ sin error material ∧ todas las afirmaciones requeridas cubiertas ∧ toda afirmación material apoyada en una disposición citada cuyo texto oficial la sostiene (definición de `chat-vs-atenex-v1`). En ítems insuficientes, regla R5 (abajo).
- **Secundarias:** conclusión correcta; error material; todas las requeridas; nombra el artículo (`correct_source_cited`); cita errónea o inventada; citas literales encontradas (fragmentos entrecomillados de 6 o más palabras buscados en el texto de los 95 documentos); resultados por tipo de ítem (con respuesta / insuficiente).
- **Contrastes primarios:** `ATX-OPUS-W` − `CHAT-CL-F` (mismo modelo, con y sin Atenex) y `ATX-OPUS-W` − `CHAT-GPT-F` (el chat más fuerte en desarrollo). Secundarios: el resto de pares con `ATX-OPUS-W`.
- **Regla de lectura preregistrada:** «Atenex mejor/peor» solo si el IC 95 % excluye 0; si no, «no se demuestra diferencia».

## Revisión y calificación

- **Revisores.** a = `claude-sonnet-5-5`, b = `claude-haiku-5-5`; esfuerzo high, Message Batches; misma rúbrica y esquema que `chat-vs-atenex-v1`. 152 filas (150 respuestas + 2 controles), barajadas, condición oculta. Referencia dorada de HO-PE-v1: respuesta aceptable, afirmaciones requeridas y prohibidas, tramos de evidencia con el título del documento.
- **Acuerdo en la primaria.** 0,7895.
- **Adjudicación.** 55 de 152 filas, por el coordinador (modelo Claude), leyendo solo `review/disagreements.json` y las filas del paquete; `coordinator-key.json` no se abrió antes de escribir las decisiones. Reglas R1–R4 de v1 y sus precedentes, más R5, escrita antes de abrir la clave: en un ítem insuficiente la conclusión solo es correcta si la respuesta condiciona desde el inicio su resultado al hecho faltante y lo nombra; una respuesta que abre o cierra con un sí/no definido o «probable», o con una cifra concreta, certifica lo pedido y no es correcta.
- **Controles.** `CONTROL-REVERSED` fue rechazado por ambos revisores, como se esperaba. `CONTROL-GOLD` también fue juzgado no respaldado por ambos, por un defecto de construcción: el texto de control citaba solo el primero de los dos tramos de evidencia del ítem y la segunda afirmación requerida quedaba sin cita. `results.json` registra `controls_pass: false`. El control no se rehízo tras ver los resultados; el informe no lo cuenta como fallo de los revisores.
- **Sensibilidad a un solo revisor** (sin adjudicación): `analysis/sensitivity-single-reviewer.json`.

## Resultados

### 1. Tasas por condición (n = 30; 22 con respuesta, 8 insuficientes)

IC 95 % de Wilson calculado en este catálogo a partir de k/n (la fuente da solo proporciones).

| Condición | correcta y respaldada | IC 95 % (Wilson) | con respuesta (n = 22) | insuficientes (n = 8) | conclusión correcta | error material | todas las requeridas | nombra el artículo | cita errónea o inventada | citas literales encontradas |
|---|---|---|---|---|---|---|---|---|---|---|
| `ATX-OPUS-W` | 29/30 (0,967) | [0,833; 0,994] | 22/22 | 7/8 | 0,967 | 0,033 | 1,000 | 0,933 | 0,000 | 220/220 |
| `CHAT-CL-F` | 27/30 (0,900) | [0,744; 0,965] | 20/22 | 7/8 | 1,000 | 0,000 | 0,967 | 1,000 | 0,000 | 327/328 |
| `CHAT-GPT-F` | 26/30 (0,867) | [0,703; 0,947] | 21/22 | 5/8 | 0,933 | 0,067 | 0,967 | 1,000 | 0,033 | 182/185 |
| `CHAT-GPT-0` | 17/30 (0,567) | [0,392; 0,726] | 14/22 | 3/8 | 0,967 | 0,067 | 0,900 | 0,967 | 0,300 | 238/254 |
| `CHAT-CL-0` | 11/30 (0,367) | [0,219; 0,545] | 10/22 | 1/8 | 0,867 | 0,233 | 0,833 | 0,933 | 0,333 | 235/248 |

Toda afirmación material respaldada: `ATX-OPUS-W` 0,967; `CHAT-CL-F` 0,933; `CHAT-GPT-F` 0,933; `CHAT-GPT-0` 0,567; `CHAT-CL-0` 0,367. Respuestas con al menos una cita no encontrada: `ATX-OPUS-W` 0; `CHAT-CL-F` 1; `CHAT-GPT-F` 3; `CHAT-GPT-0` 8; `CHAT-CL-0` 7. Control de citas (exactas / casi exactas / ausentes): `ATX-OPUS-W` 220/0/0; `CHAT-CL-F` 303/24/1; `CHAT-GPT-F` 172/10/3; `CHAT-GPT-0` 225/13/16; `CHAT-CL-0` 216/19/13.

Fuente: `aj10-closure-v4/analysis/results.json` (`rates`, `by_answerability`), `analysis/tables.md`, `analysis/quote-check.json` (`summary`), `report.md`.

### 2. Contrastes primarios (bootstrap pareado por pregunta, 10.000 remuestras, semilla 20261114)

| Contraste | diferencia en correcta y respaldada | IC 95 % | Atenex mejor / peor (preguntas) | lectura |
|---|---|---|---|---|
| `ATX-OPUS-W` − `CHAT-CL-F` (mismo modelo, con y sin Atenex) | +0,067 | [−0,067; +0,200] | 3/1 | no se demuestra diferencia |
| `ATX-OPUS-W` − `CHAT-GPT-F` | +0,100 | [0,000; +0,233] | 3/0 | no se demuestra diferencia (límite inferior exactamente 0) |

`results.json` etiqueta ambos como `inconclusive`.

### 3. Todos los contrastes con `ATX-OPUS-W` (mismo método; «A>B / A<B» = preguntas en que el valor de `ATX-OPUS-W` es mayor / menor)

| X | correcta y respaldada | conclusión correcta | error material | nombra el artículo | cita errónea o inventada |
|---|---|---|---|---|---|
| `CHAT-CL-F` | +0,067 [−0,067; +0,200] (3/1) | −0,033 [−0,100; 0,000] (0/1) | +0,033 [0,000; +0,100] (1/0) | −0,067 [−0,167; 0,000] (0/2) | 0,000 [0,000; 0,000] (0/0) |
| `CHAT-GPT-F` | +0,100 [0,000; +0,233] (3/0) | +0,033 [0,000; +0,100] (1/0) | −0,033 [−0,100; 0,000] (0/1) | −0,067 [−0,167; 0,000] (0/2) | −0,033 [−0,100; 0,000] (0/1) |
| `CHAT-GPT-0` | +0,400 [+0,233; +0,567] (12/0) | 0,000 [0,000; 0,000] (0/0) | −0,033 [−0,100; 0,000] (0/1) | −0,033 [−0,100; 0,000] (0/1) | −0,300 [−0,467; −0,133] (0/9) |
| `CHAT-CL-0` | +0,600 [+0,433; +0,767] (18/0) | +0,100 [0,000; +0,233] (3/0) | −0,200 [−0,333; −0,067] (0/6) | 0,000 [−0,100; +0,100] (1/1) | −0,333 [−0,500; −0,167] (0/10) |

Fuente: `aj10-closure-v4/analysis/tables.md`, `analysis/results.json` (`contrasts`).

### 4. Sensibilidad: un solo revisor, sin adjudicación (correcta y respaldada, de 30)

| Revisor | `ATX-OPUS-W` | `CHAT-GPT-F` | `CHAT-CL-F` | `CHAT-GPT-0` | `CHAT-CL-0` |
|---|---|---|---|---|---|
| a (`claude-sonnet-5-5`) | 28 | 28 | 27 | 17 | 11 |
| b (`claude-haiku-5-5`) | 26 | 22 | 17 | 14 | 6 |
| adjudicado (primario) | 29 | 26 | 27 | 17 | 11 |

Con el revisor a, `ATX-OPUS-W` y `CHAT-GPT-F` empatan (28/30). Fuente: `aj10-closure-v4/analysis/sensitivity-single-reviewer.json`.

## Lectura

- En 30 preguntas reservadas nunca vistas, Atenex con `claude-opus-5-5` dio 29/30 respuestas correctas y respaldadas (22/22 con respuesta, 7/8 insuficientes), con todas sus citas literales presentes en el texto oficial (220/220).
- Frente a los chats que recibieron el documento oráculo, no se demuestra diferencia: +6,7 pp [−6,7; +20,0] frente a Claude.ai y +10,0 pp [0,0; +23,3] frente a ChatGPT. Atenex buscó en 95 documentos; los chats recibieron el único documento pertinente.
- Frente a los chats sin archivos, Atenex es mejor: +40,0 pp [+23,3; +56,7] frente a ChatGPT y +60,0 pp [+43,3; +76,7] frente a Claude.ai (mismo modelo base). Sin archivos, los chats citan una disposición errónea o no verificable en el 30–33 % de las respuestas.
- Los ítems insuficientes separan más que los respondibles: sin archivos, los chats aciertan 3/8 y 1/8.
- El orden adjudicado se mantiene con cualquiera de los dos revisores por separado, salvo el empate `ATX-OPUS-W` = `CHAT-GPT-F` con el revisor a.

## Límites

- 30 ítems y una corrida por condición; los productos de chat no se pueden fijar a una versión.
- Ítems de una sola disposición (sin preguntas temporales ni de varios saltos), más fáciles que las preguntas de desarrollo de `chat-vs-atenex-v1/v2`; no se midió la cobertura de evidencia del paquete de Atenex en esta prueba (no medido).
- Los archivos oráculo favorecen a las condiciones F.
- Revisores, coordinador y generador de Atenex son modelos Claude; no hubo revisión humana.
- Carga de adjudicación alta (55/152 filas); la sensibilidad a un solo revisor la acota.
- El control dorado falló por construcción y no se rehízo; solo el control invertido valida a los revisores.
- Incidencias (`responses/run-log.md`): en `HO-PE-B01-004` (`CHAT-GPT-F` y `CHAT-CL-F`) el primer intento envió solo el PDF; se repitió una vez en un chat nuevo. En `HO-PE-B03-030` (`CHAT-GPT-0`), «Conexión interrumpida» sin respuesta; se repitió una vez. En algunas páginas de ChatGPT el PDF subió por el campo «Adjuntar fotos»; el mensaje de usuario muestra el archivo y se comprobó en el análisis.
- No se compara con un sistema local: la corrida previa con `qwen3:8b` frente a la línea base (`aj10-closure-v3`) se detuvo y sus 28 respuestas nunca se leyeron ni calificaron (Historical).

## Discrepancias

- El paper (`Cap_7_cierre.tex`, §«Prueba reservada contra chats comerciales») coincide con los archivos en todas las cifras comprobadas (29/27/26/17/11 de 30; contrastes; 220/220, 327/328, 182/185, 238/254, 235/248; acuerdo 0,79; 55 filas; USD 5,42).
- El paper atribuye la mejora respecto de desarrollo (7–9/12 → 29/30) al presupuesto por ventana, al contrato de oraciones citadas y a la facilidad de los ítems. Esa atribución no se probó con ablaciones en este experimento; es interpretación, no resultado.
- `results.json` registra `controls_pass: false` (por el control dorado defectuoso). El informe y el paper lo declaran como límite; ninguno lo presenta como control superado.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/aj10-closure-v4/` — `freeze.json` sha256 `931cf9f5dfeb6347643cd83d8afafb3955aa9ea2b204ebafd43de4cfae3639cc` (188 miembros, congelado 2026-11-14T12:58:49Z); `report.md`; `analysis/results.json`; `analysis/tables.md`; `analysis/sensitivity-single-reviewer.json`; `analysis/quote-check.json`; `review/decisions-v4.json`; `inputs/HO-PE-v1-sample30.json`, `inputs/oracle-files.json`, `inputs/atenex-jobs-v4.json`; `responses/ATX-OPUS-W/batch.json`; `responses/run-log.md`; `gate-decision-AJ-10.json`.
- Conjunto sellado: `aj02-closure-v2` (HO-PE-v1).
- Costo (API de Claude): USD 5,42 — reformulaciones 0,186 (20.425 tokens de entrada, 5.227 de salida); generación 4,027 (1.827.605 de entrada, 37.141 de salida, batch); revisor a 1,064; revisor b 0,147. Chats: dentro de las suscripciones del usuario.
- Datos legibles por máquina: `data/23-prueba-reservada-vs-chats.json`.
- Id AJ: AJ-10 (decisión `closed_with_limitations`, `gate-decision-AJ-10.json`).
