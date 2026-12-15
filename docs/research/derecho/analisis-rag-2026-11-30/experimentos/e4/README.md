# E4: citas de norma y artículo, chats frente a Atenex (preparación, 2026-12-12)

**Estado.**
- `Implemented`: índice estructural, extractor de citas, resolución determinista, peticiones del juez y estimación de coste.
- `Verified`: precisión y recall del extractor, medidos a mano sobre 60 respuestas, y las 4 citas inexistentes, revisadas una a una. Es la lectura de un solo analista.
- `Planned`: el juez. `requests.jsonl` está escrito pero no se ha enviado. **No se hizo ninguna llamada a ninguna API.**

**Pregunta (plan §2 y §4, E4).** ¿Fundamentan los chats sus citas de «norma y artículo» peor que Atenex, y por cuánto? La métrica es la misma para los tres sistemas: un juez Haiku decide si el texto oficial citado respalda lo que la afirmación le atribuye. Así se sostiene o se refuta la frase «100x menos citas erróneas».

Esta métrica no es la de `resultados/40` (1 de 2 295 citas inválidas). Aquella mide que la oración citada *existe*. Esta mide que la fuente *respalda* la afirmación, y se aplica igual a los chats y a Atenex.

## 1. Datos

Todos se leen sin modificarlos.
- **Chats:** `responses/chats/CHAT-GPT-0__*.json` y `CHAT-CL-0__*.json` (424 respuestas cada uno). El prompt pedía «justifica brevemente indicando la norma y el artículo».
- **Atenex:** `responses/ATX-SONNET/*.json`, con `parsed.claims[]` y `citation_traces`.
- **Corpus:** la caché `forense/corpus.pkl`, con 85 662 pasajes.

Las claves del examen no se usan.

## 2. Método

| paso | script | salida |
|---|---|---|
| índice `(norma, artículo) → texto` | `01_index.py` | `index.json`, `index_summary.json`, `index_texts.json`, `index_build.log` |
| extractor de citas de los chats | `02_extract.py` | `citations_chats.jsonl`, `extract_stats.json` |
| auditoría manual del extractor | `03_audit_sample.py`, `03b_audit_score.py` | `audit/` |
| resolución | `04_resolve.py` | `resolved_chats.jsonl`, `resolve_stats.json`, `inexistentes.md` |
| peticiones del juez y coste | `05_requests.py` | `requests.jsonl`, `requests_map.jsonl`, `cost_estimate.json` |
| análisis tras el lote (`Planned`) | `06_analyze.py RESULTADOS.jsonl` | `analysis.json` |

El orden de ejecución es 01 → 02 → 04 → 05. El paso 03 solo audita. `common.py` copia `build_vocab`, `split` y `resegment` de `forense/15_glue_resegment.py`; no importa ese módulo porque, al cargarse, reconstruye BM25.

### 2.1 Índice estructural

1. **Reconstrucción.** Cada documento se rehace superponiendo sus pasajes por offsets; las ventanas tienen 200 caracteres de solape.
2. **Encabezados.** Se detectan «Artículo N.-», «Art. N°.-», «Artículo N-A.-», «Artículo 2°-A:» y los romanos del Título Preliminar al inicio de línea. Se descartan:
   - las líneas de índice con puntos guía;
   - los artículos de normas modificatorias o promulgatorias transcritas («Artículo 875.- Se agrega…», «Promúlgase…»).
3. **Segmento.** Se elige la primera norma del documento que no sea un decreto aprobatorio ni un reglamento.
4. **Limpieza de la numeración.**
   - Se toma la subsecuencia estrictamente creciente más larga, quedándose con la primera aparición de cada número. Así se eliminan las notas con el texto anterior y las citas internas.
   - Se cortan las colas atípicas: los artículos del Código Penal dentro de la Ley 30364 y los del Código Civil transcritos al final del CPC.
   - Se registran los artículos derogados en bloque («Artículos 1055 al 1090.- Derogados…»).
5. **Completitud.** Una norma cuenta como «completa» si cumple todo esto:
   - le falta como mucho el 2 % de los números 1..máx;
   - ningún hueco supera 10 números seguidos;
   - tras el último artículo vienen las disposiciones finales;
   - el índice propio del documento no da un máximo mayor.

**Resultado:** 56 normas, 10 689 artículos, 37 normas completas. Las principales:

| norma | doc | artículos | máx. | completa | citas GPT (resueltas) | citas CL (resueltas) |
|---|---|---|---|---|---|---|
| Código Civil | EP-60 | 2 147 | 2 122 | sí | 244 (244) | 373 (371) |
| Código Penal | EP-2 | 628 | 452 | sí | 197 (196) | 337 (331) |
| Constitución | EX-CON-MINJUS-21ED-F02 | 212 | 206 | sí | 132 (129) | 251 (249) |
| TUO CPC | EP-120007 | 872 | 847 | sí | 61 (61) | 130 (128) |
| LGS | AJ08-EMP-01-F02 | 461 | 448 | sí | 58 (58) | 89 (88) |
| CNA | EP-8 | 191 | 182 | no | 54 (52) | 74 (74) |
| CPP | EP-70003 | 597 | 566 | sí | 40 (40) | 86 (83) |
| D. Leg. 1049 | EX-NOT-DL1049-MINJUS-F02 | 163 | 156 | sí | 42 (42) | 59 (59) |
| Ley 26662 | EP-120008 | 59 | 57 | sí | 45 (44) | 47 (43) |
| D. Leg. 1106 | EP-20001 | 18 | 18 | no | 43 (43) | 47 (47) |
| TUO Ley 27444 | EP-12 | 275 | 244 | sí | 31 (0) | 40 (0) |
| TUO Ley 30364 | EP-9 | 66 | 62 | sí | 23 (4) | 37 (1) |
| Ley 27287 (títulos valores) | AJ08-EMP-02-F02 | 279 | 279 | sí | 28 (28) | 28 (28) |
| Nuevo C. Procesal Constitucional | EP-7 | 134 | 124 | sí | 18 (18) | 36 (36) |
| NLPT | EP-48 | 73 | 68 | sí | 6 (6) | 19 (18) |

El número de artículos supera al máximo porque cuenta los artículos con letra (108-B…) y los del Título Preliminar.

**Numeración no comparable.** Hay dos normas cuya numeración en el corpus no coincide con la que usan los chats. Sus citas quedan como `no_resoluble` para no fabricar errores de artículo:
- **TUO de la Ley 27444.** El texto del corpus va rotulado «TUO DS 006-2026-JUS», pero su numeración es la original de la Ley 27444: art. 186 «Fin del procedimiento», art. 237-A «Caducidad». Los chats citan la del TUO DS 004-2019-JUS (art. 197, 218, 257).
- **Ley 30364.** El corpus trae el TUO de 2020, que está renumerado. Los chats suelen citar la ley original: «art. 25 prohíbe la conciliación» corresponde a la ley; en el TUO, el art. 25 es «Flagrancia». Solo se compara la cita que dice «TUO».

**Normas que faltan en el corpus.** Las más citadas que no están son el D. Leg. 822 (47 citas) y el Reglamento General de los Registros Públicos (32 citas; el corpus solo lo menciona dentro del compendio SUNARP).

### 2.2 Extractor de citas

- **Texto analizado.** Se toma desde la última línea «Respuesta: X»; en Claude.ai se descartan antes las líneas de estado.
- **Formas que reconoce.**
  - «artículo 927», «art. 446.1», «arts. 200 y 201», «artículos 38, 43 y 44»;
  - «art. 2.24.f», «artículo 2, inciso 24, literal e)», «artículo 950, segundo párrafo»;
  - «artículo 108-B», «artículo IV del Título Preliminar», «Norma II del Título Preliminar»;
  - los rangos de hasta 5 artículos, que se expanden;
  - la forma inversa «CC 927», «CP 20.2».
- **Atribución de la norma**, por orden de preferencia:
  1. *siguiente*: la norma va pegada al artículo («del Código Civil», «de la Ley N.º 26662», «CPP», «del TUO de la Ley 27584»).
  2. *misma*: «del mismo TUO», «de la misma ley».
  3. *anterior*: la última norma de la misma oración, sin contar las que solo modifican («modificado por el D. Leg. 1194»).
  4. *inferida*: la norma mencionada más cerca antes de la cita (rótulo o párrafo anterior).

  Las menciones entre paréntesis («Reglamento… (Res. 097-2013-SUNARP-SN)») se tratan como alias de la norma que las precede.
- **Frase que sostiene.** Es la línea donde aparece la cita. Si es un rótulo, se le añade la siguiente; si pasa de 700 caracteres, se recorta a la oración de la cita y la siguiente.

**Totales extraídos** (`extract_stats.json`):
- GPT: 1 309 menciones en 423 de 424 respuestas.
- Claude.ai: 2 023 menciones en 423 de 424 respuestas.

### 2.3 Resolución

| estado | criterio |
|---|---|
| `resuelta` | el índice tiene ese artículo de esa norma; incluye los derogados, con su nota |
| `inexistente` | se cumplen todas estas condiciones:<br>• la norma va pegada al artículo en la cita;<br>• la norma está completa en el corpus y su numeración se revisó a mano (`VERIFIED` en `04_resolve.py`);<br>• el artículo no existe: número mayor que el último, sufijo («-H») sin ningún encabezado en el documento, o romano del Título Preliminar fuera de rango |
| `no_resoluble` | norma fuera del índice o no identificada; norma incompleta; hueco del índice; rango largo; numeración no comparable; o norma deducida del contexto sin ese artículo |

**Por qué solo con la norma explícita.** En la primera pasada salían 16 «inexistentes». Doce eran errores del extractor: «art. 663» de la Ley 26662, cuando era del CPC; «art. 442» de la Ley 30364, cuando era del CP. En todos, la norma se había deducido del contexto.

### 2.4 Juez

**Formato del lote.** `requests.jsonl` está en formato Message Batches (`{"custom_id", "params"}`):
- modelo `claude-haiku-5-5`, `max_tokens` 4000 (el benchmark truncó 225 respuestas con 800);
- `output_config: {"effort": "low", "format": {"type": "json_schema", ...}}`;
- esquema `{veredicto: respalda | respalda_parcialmente | no_respalda | articulo_equivocado, articulo_correcto, motivo}`.

El prompt es idéntico para todos y no revela qué sistema produjo la afirmación (`PROMPT` en `05_requests.py`). Pide juzgar solo la parte que se apoya en esa fuente. Solo permite conocimiento propio para distinguir `no_respalda` de `articulo_equivocado`.

**Unidades juzgadas** (4 841 en total):
- **Chats.** Cada cita `resuelta`: la frase del chat más el artículo oficial completo. GPT aporta 1 039 y Claude.ai 1 649.
- **Atenex.** Cada par (afirmación, pasaje citado) de `citation_traces` resueltas: 2 153 en total.
  - 1 022 van con el artículo del índice que contiene las oraciones citadas, si caen dentro de uno.
  - 1 131 van con el pasaje completo citado (~1 200 caracteres): jurisprudencia, doctrina, compendios.

**Tratamiento del texto de la fuente.**
- Se resegmentan las palabras pegadas. La resegmentación a veces parte mal una palabra («ante la ció no»); el juez está avisado.
- Los artículos de más de 6 000 caracteres se recortan a la cabecera más una ventana alrededor del inciso citado. Pasa en 138 fuentes.

`requests_map.jsonl` guarda, por `custom_id`, el sistema, el ítem, la norma, el artículo, la atribución (`how`), el tipo de fuente de Atenex y los avisos (`truncated`, `vacio`).

## 3. Resultados deterministas (`Verified`)

### 3.1 Cobertura: qué fracción de las citas de cada chat se resuelve

| | GPT | Claude.ai |
|---|---|---|
| menciones extraídas | 1 309 | 2 023 |
| **resueltas** | **1 039 (79,4 %)** | **1 649 (81,5 %)** |
| — con la norma explícita | 812 | 1 074 |
| inexistentes | 1 | 3 |
| no resolubles: norma fuera del índice | 114 | 155 |
| no resolubles: norma no identificada (OTRA, reglamentos, resoluciones) | 80 | 84 |
| no resolubles: numeración no comparable (LPAG, Ley 30364) | 50 | 76 |
| no resolubles: norma incompleta | 16 | 21 |
| no resolubles: norma deducida sin ese artículo | 6 | 25 |
| no resolubles: rango largo o hueco del índice | 3 | 10 |

### 3.2 Citas a artículos inexistentes (`inexistentes.md`)

Son 4 citas: **GPT 1 y Claude.ai 3**. Las cuatro son artículos del Código Penal que el texto vigente ya no tiene. El corpus anota en el art. 153: «Artículo sin contenido por la reubicación dispuesta por el artículo 2 de la Ley N° 31146, publicada el 30 de marzo de 2021». Todos los exámenes son posteriores a esa fecha.

Ejemplos:
- **GPT, jnj-2024-conv002-M1-Q35:** «la agravante prevista en el artículo 153-A, numeral 4, del Código Penal». El propio GPT añade «(actual artículo 129-B…)».
- **Claude.ai, jnj-2024-conv002-M1-Q35:** «los hechos encajan mejor en el art. 179-A del CP (usuario-cliente)». No hay ningún encabezado 179-A en el texto vigente.
- **Claude.ai** cita además el art. 153-A (M1-Q33) y el 153-H (M1-Q05).

**Citas a artículos vaciados.** Están en el índice, pero el texto vigente dice «Artículo derogado» o «sin contenido»; van al juez con esa nota:
- CP 153: GPT 2, Claude.ai 10;
- CC 1976 (derogado en 2018): Claude.ai 1.

Por construcción, Atenex no puede citar un artículo inexistente: cita pasajes que existen.

## 4. Precisión y recall del extractor (`Verified`, `audit/`)

**Qué se cuenta.** Cada mención (norma, artículo) de un artículo numerado de una norma identificable en el texto, anotada a mano. Se compara como multiconjunto por respuesta y el inciso no cuenta.

**Muestras.**
- **A:** 40 respuestas, 20 por chat, semilla 20261212. Con ella se corrigió el extractor de la v1 a la v2.
- **B, de reserva:** 20 respuestas más, semilla +1. Se anotó leyendo solo el texto, sin la salida del extractor. Es la estimación sin sesgo.

| muestra | extractor | GPT P / R | Claude.ai P / R |
|---|---|---|---|
| A (40) | v1, antes de corregir | 58/60 = 0,967 / 58/61 = 0,951 | 79/88 = 0,898 / 79/88 = 0,898 |
| A (40) | v2, final (optimista) | 60/61 = 0,984 / 60/61 = 0,984 | 83/88 = 0,943 / 83/88 = 0,943 |
| **B (20, reserva)** | **v2, final** | **30/31 = 0,968 / 30/33 = 0,909** | **46/46 = 1,000 / 46/46 = 1,000** |
| A+B | v2 | 90/92 = 0,978 / 90/94 = 0,957 | 129/134 = 0,963 / 129/134 = 0,963 |

**Por clase de atribución** (A+B, v2):
- norma explícita (siguiente, misma, anterior): 170/171 = 0,994;
- norma inferida: 49/55 = 0,89.

Los errores que quedan son casi todos de atribución inferida:
- «art. 20.3» atribuido al CNA en vez de al CP;
- «art. 165» de la Ley Penal Tributaria en vez de del Código Tributario;
- «artículos XII y 42» (romano sin «del Título Preliminar»), que no se extraen.

**Consecuencia para el análisis.** El estrato principal deben ser las citas con norma explícita. Una cita con la norma mal inferida llega al juez con el artículo de otra norma y se contaría como error del chat.

## 5. Coste estimado (`cost_estimate.json`)

**Supuestos:**
- 4 caracteres por token, una aproximación: no se llamó a `count_tokens`;
- 300 tokens de salida por petición;
- Haiku 5.5 por lote a USD 0,05/M de entrada y 0,25/M de salida.

| | peticiones | tokens de entrada (est.) | USD |
|---|---|---|---|
| GPT | 1 039 | 680 028 | 0,112 |
| Claude.ai | 1 649 | 1 095 563 | 0,179 |
| Atenex | 2 153 | 1 572 632 | 0,240 |
| **total** | **4 841** | **3 348 223** (+1 452 300 de salida) | **0,531** |

No hizo falta muestrear: la estimación queda por debajo de USD 0,80. El código muestrearía, estratificado por sistema y con semilla fija, si la superara.

**Sensibilidad.** La mayor incertidumbre es la salida, que incluye el pensamiento adaptativo:

| caracteres por token | tokens de salida por petición | USD |
|---|---|---|
| 3 | 300 | 0,59 |
| 4 | 600 | 0,89 |
| 3 | 600 | 0,95 |

Todos los escenarios quedan por debajo del tope de USD 1. **Recomendación:** enviar antes 10 peticiones (< USD 0,002) y medir `usage.output_tokens`. Si la media pasa de 550, conviene muestrear las unidades de Atenex de tipo pasaje o las citas con norma inferida antes de enviar el lote.

## 6. Plan de análisis (`Planned`, `06_analyze.py`)

**Métricas.**
- Error = `no_respalda` + `articulo_equivocado`.
- Error estricto = error + `respalda_parcialmente`.
- Intervalo de Wilson al 95 %.
- Para los chats, también el error con las inexistentes deterministas sumadas.

**Estratos.**
- Chats: norma explícita frente a inferida.
- Atenex: artículo frente a pasaje. La comparación más limpia es «chats con norma explícita» frente a «Atenex con artículo».
- Fuentes recortadas.

**Regla de decisión para «100x»,** fijada antes de ver los resultados:
- Si Atenex tiene 0 errores en *n* unidades, su cota superior es 3/*n*: 0,14 % con las 2 153, o 0,29 % con las 1 022 de artículo. Para sostener 100x, el límite inferior de Wilson del error de los chats tendría que llegar al 14 % (o al 29 %).
- Con cualquier tasa de Atenex por encima del 1 %, 100x es imposible.
- En cualquier otro caso se informa la razón con su intervalo (Katz), no un «100x».

**Auditoría humana.** Antes de publicar, conviene revisar a mano 20 veredictos por sistema, estratificados por veredicto.

## 7. Límites y sesgos conocidos

- **Versión de la norma.**
  - El corpus trae ediciones de 2025 y 2026; los exámenes van de 2024 a 2026. Un chat que cita bien el texto vigente en 2024 puede salir `no_respalda` si el artículo se modificó después. Atenex no tiene este problema, porque cita el mismo corpus que se usa como referencia. **El sesgo favorece a Atenex:** hay que informar por año de examen.
  - Las citas de la LPAG y de la Ley 30364 quedaron fuera por numeración no comparable.
- **Granularidad distinta.**
  - Los chats se juzgan contra el artículo entero. Atenex, contra el artículo o contra un pasaje de ~1 200 caracteres.
  - La frase de un chat a menudo atribuye contenido a varios artículos a la vez; el juez está instruido para juzgar solo la parte de cada uno.
  - El estilo de las frases delata en parte el origen («Art. 927: …»).
- **Familia del juez.** Haiku es de Anthropic. Juzga a Claude.ai (Opus), a Atenex (Sonnet) y a ChatGPT; un posible sesgo de familia se controla con la auditoría humana.
- **Cobertura.** Entre el 18 y el 21 % de las citas de los chats no se juzgan: norma fuera del corpus, no identificada o no comparable. No se cuentan como errores ni como aciertos.
- **Un solo analista.** La anotación del extractor y la revisión de las inexistentes son de un solo analista; necesitan una segunda lectura.
- **Coste.** El coste es una estimación con 4 caracteres por token.

## 8. Archivos

| archivo | qué contiene |
|---|---|
| `index.json` | por norma y artículo: offsets en el documento, pasajes que lo cubren, versiones, derogado en bloque |
| `index_summary.json` | por norma: documento, segmentos, máximo, huecos, artículos del Título Preliminar, completitud |
| `index_texts.json` | texto bruto de cada artículo |
| `citations_chats.jsonl` | una línea por mención: norma, artículo, sub, inciso, atribución (`how`), frase |
| `resolved_chats.jsonl` | lo mismo, más `status` y `status_reason` |
| `inexistentes.md` | las citas inexistentes deterministas |
| `requests.jsonl` | lote listo para Message Batches (17 MB; 4 841 peticiones) |
| `requests_map.jsonl` | metadatos de cada petición |
| `cost_estimate.json` | estimación de coste |
| `audit/gold_A.json`, `audit/gold_B.json` | anotaciones manuales |
| `audit/score_A.json`, `audit/score_B.json`, `audit/v1/` | puntuaciones del extractor; extractor y puntuación v1 |
| `audit/sample.txt`, `audit/sample_B.txt` | textos de las muestras |
