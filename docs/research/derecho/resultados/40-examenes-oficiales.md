# Exámenes oficiales peruanos: Atenex + Sonnet frente a ChatGPT y Claude.ai sin archivos, y frente a los postulantes

**Pregunta.** En exámenes jurídicos oficiales peruanos recientes (acceso a la función notarial y evaluación de conocimientos de la JNJ para jueces y fiscales), ¿cómo se compara Atenex en su configuración final, con `claude-sonnet-5-5` por API y buscando en un corpus jurídico peruano, con ChatGPT y Claude.ai usados como los usa cualquier persona, sin archivos? ¿Y con los postulantes humanos de los mismos exámenes?
**Estado.** Verified (preregistrado antes de cualquier respuesta; claves selladas por otro agente y abiertas solo después de congelar todas las respuestas). Las comparaciones con humanos son descriptivas.
**Fecha.** 2026-11-14 / 15.

## Diseño

- **Exámenes (prueba).** Los dos años más recientes de cada familia con clave oficial:
  - Concurso notarial (MINJUSDH): 13-09-2026, 08-11-2026 y 16-11-2025, 60 preguntas cada uno. Los dos de 2026 son posteriores al corte de entrenamiento de los modelos.
  - JNJ, evaluación de conocimientos 2025: cuadernillos P01 (jueces) y M01 (fiscales).
  - JNJ 2024: conv001-P1 (jueces), conv002-M1 (fiscales), conv005-P10 (juez de paz letrado) y conv006-M18 (fiscal adjunto provincial).
  - JNJ fiscal supremo 2025: trabajo escrito, seis temas oficiales, rúbrica oficial.
- **Ítems.** 440 preguntas de cuadernillo; 16 se repiten entre cuadernillos y se preguntan una vez: 424 ítems distintos (notarial 180, JNJ 2025 87, JNJ 2024 157). Un ítem tiene dos alternativas aceptadas por nota oficial (M18-Q15); ninguno de prueba está anulado.
- **Claves.** Extraídas por un agente separado a `sealed-keys/` (modo 400, `SHA256SUMS`). El coordinador no las vio hasta escribir `freeze-answers.json`.
- **Desarrollo.** Notarial 23-07-2023 y 03-09-2023, como máximo 10 preguntas por condición, solo para comprobar el formato y el analizador de la letra. No se puntúa.
- **Mismo texto para todos.** Pregunta con la fecha del examen, alternativas y la instrucción «En la primera línea escribe exactamente "Respuesta: X"… justifica brevemente indicando la norma y el artículo».
- **Un chat nuevo por ítem.** Las respuestas de los chats las captura un driver en la página y un servidor de cola local, sin sobrescribir; se registran enlaces, uso de web y tiempos.
- **Preregistro.** `preregistration-v1.md` (sha256 `fc55dc2ce6d58065f5e8cf9aeb0992f80585763bde633dbd50c5b7012d7aba9c`) y addendum 1 (`4074fab6…`): los chats se usan con sus herramientas, conectores y memoria tal como los tiene el usuario.

## Sistemas y configuraciones comparadas

| id | sistema | evidencia | parámetros |
|---|---|---|---|
| `ATX-SONNET` | Atenex, configuración final de producto (módulos genéricos de `backend/`) + `claude-sonnet-5-5` por Message Batches | corpus de exámenes: 733 documentos, 85 662 pasajes (legal-v3 95 normas, AJ-08 483 documentos, 156 fuentes oficiales nuevas tomadas del temario; ningún examen, solucionario ni material de academia) | Recuperación Q5: BM25 + `embeddinggemma` (RRF, pool 100) + reformulación por Sonnet (esfuerzo low); reranker `BGE-FT`; casi duplicados 0,9 y prior por rol; empaquetado por ventana con techo de evidencia 24 000 tokens; contrato v2 de ids de oración con esquema JSON; generación con esfuerzo medium |
| `SONNET-0` | `claude-sonnet-5-5` por API, sin recuperación | ninguna | mismo esfuerzo; mitad sorteada de los ítems (212) |
| `CHAT-GPT-0` | ChatGPT Plus, modo Chat, «GPT-6 Thinking», razonamiento «Alta» | sin archivos; búsqueda web y herramientas por defecto | 2026-11-14 |
| `CHAT-CL-0` | Claude.ai, Opus 5.5, esfuerzo «Medio» | sin archivos; conectores y memoria del usuario activos | 2026-11-14 |
| `HUMANO` | postulantes de los mismos exámenes | — | resultados oficiales (`human-baselines/`) |

**Paradas presupuestarias preregistradas, aplicadas en orden antes de enviar la prueba.** Con el paquete completo (mediana 46 000 tokens) el lote de Atenex más el resto superaba el tope de USD 84. Se aplicaron: (1) latencia en una submuestra de 20; (2) `SONNET-0` en la mitad sorteada (semilla 20261114); (3) techo de evidencia de 24 000 tokens para todos los ítems de Atenex.

## Métricas

- **Primaria.** Exactitud sobre los 424 ítems distintos. «Sin respuesta» cuenta como error.
- **Contrastes primarios.** `ATX-SONNET − CHAT-GPT-0` y `ATX-SONNET − CHAT-CL-0`. Secundario: `ATX-SONNET − SONNET-0`, que mide el aporte del RAG con el mismo modelo.
- **Método.** Bootstrap pareado por ítem (10 000 remuestreos, semilla 20261114, IC 95 % percentil) y McNemar exacto. Un contraste se «demuestra» si el IC excluye 0. IC de Wilson por condición, calculados para este catálogo.
- **Puntaje oficial por cuadernillo.**
  - Notarial: (aciertos − 0,10 × errores) / 3 sobre 20; se aprueba con 13. La conversión encaja con las notas publicadas, pero no está declarada oficialmente.
  - JNJ: aciertos × 100 / preguntas; se aprueba con 66,66.
  - Los ítems compartidos reutilizan su respuesta.
- **Métricas RAG de Atenex.**
  - Validez de las citas: la cita resuelve al texto literal del pasaje.
  - Fidelidad: un juez `claude-haiku-5-5` comprueba si las citas, por sí solas, sostienen cada afirmación.
  - Soporte del contexto: un juez Haiku, tras el congelado, decide si la evidencia empaquetada contiene la base de la alternativa oficial.
  - Exactitud condicionada al soporte; tamaño del paquete; aviso de insuficiencia; abstención.
- **Ensayos.** Rúbrica oficial: 4 criterios de 0 a 25. Jueces `claude-opus-5-5` (a) y `claude-haiku-5-5` (b), anonimizados y barajados.
- **Latencia.**
  - Atenex: de extremo a extremo con la API estándar, en 20 ítems (3 por examen, luego 20 al azar).
  - Chats: marcas de tiempo del driver (envío, primer token visible, último cambio).
- **Coste.** USD por lote, a los precios de Message Batches.

## Resultados

### Exactitud (424 ítems)

| condición | aciertos | exactitud [IC 95 % Wilson] | sin letra |
|---|---|---|---|
| `ATX-SONNET` | 366/424 | 86,3 % [82,7; 89,3] | 7 (abstenciones por insuficiencia) |
| `SONNET-0` (mitad) | 186/212 | 87,7 % [82,6; 91,5] | 0 |
| `CHAT-GPT-0` | 400/424 | **94,3 %** [91,7; 96,2] | 1 |
| `CHAT-CL-0` | 393/424 | 92,7 % [89,8; 94,8] | 0 |

| contraste | n | diferencia | IC 95 % bootstrap | McNemar p | solo A acierta / solo B | lectura |
|---|---|---|---|---|---|---|
| `ATX − CHAT-GPT-0` (primario) | 424 | −8,0 pp | [−11,1; −5,0] | 1,2·10⁻⁶ | 8 / 42 | **Atenex peor (demostrado)** |
| `ATX − CHAT-CL-0` (primario) | 424 | −6,4 pp | [−9,4; −3,5] | 4,2·10⁻⁵ | 8 / 35 | **Atenex peor (demostrado)** |
| `ATX − SONNET-0` (secundario) | 212 | +0,5 pp | [−4,7; +5,7] | 1,0 | 16 / 15 | no se demuestra diferencia |

### Por familia

| familia | ítems | `ATX-SONNET` | `SONNET-0` | `CHAT-GPT-0` | `CHAT-CL-0` |
|---|---|---|---|---|---|
| Notarial (3 exámenes) | 180 | 86,7 % [80,9; 90,9] | 88,0 % (n = 92) | 93,9 % [89,4; 96,6] | 95,0 % [90,8; 97,3] |
| Notarial 2026 (posterior al corte) | 120 | 90,8 % | — | 94,2 % | 96,7 % |
| JNJ 2025 | 87 | 95,4 % [88,8; 98,2] | 91,7 % (n = 48) | 96,6 % | 97,7 % |
| JNJ 2024 | 157 | 80,9 % [74,0; 86,3] | 84,7 % (n = 72) | 93,6 % [88,7; 96,5] | 87,3 % [81,1; 91,6] |

Por materia (códigos de los ítems notariales), Atenex queda por debajo en procesal civil (9/12 frente a 11/12 de ambos chats), notarial (29/33 frente a 33/33 y 32/33) y penal (3/6 frente a 6/6 y 6/6). Empata en administrativo, laboral, minero y tributario (todo correcto en los tres sistemas). Tabla completa en `data/40-examenes-oficiales.json`.

### Puntaje oficial por cuadernillo y comparación con los postulantes

| cuadernillo | `ATX-SONNET` | `CHAT-GPT-0` | `CHAT-CL-0` | referencia humana (oficial) |
|---|---|---|---|---|
| Notarial 16-11-2025 | 15,27/20 ✔ | 18,53 ✔ | 18,17 ✔ | aprueba ≤ 16,5 % (30 aptos de 182 citados); corte 13 |
| Notarial 13-09-2026 | 18,57/20 ✔ | 18,90 ✔ | 20,00 ✔ | corte 13; MINJUS solo publica la lista de aptos |
| Notarial 08-11-2026 | 17,43/20 ✔ | 18,53 ✔ | 18,53 ✔ | corte 13 |
| JNJ 2025 P01 (jueces) | 94/100 ✔ | 94 ✔ | 96 ✔ | aprobó el 39,65 % (1 870/4 716); media de aprobados 74,51; máximo 94 |
| JNJ 2025 M01 (fiscales) | 96/100 ✔ | 96 ✔ | 98 ✔ | ídem |
| JNJ 2024 conv001-P1 | 80/100 ✔ | 87,5 ✔ | 77,5 ✔ | aprobó el 26 % (837/3 275); máximo 90 |
| JNJ 2024 conv002-M1 | 82,5/100 ✔ | 97,5 ✔ | 90 ✔ | ídem |
| JNJ 2024 conv005-P10 | 85/100 ✔ | 95 ✔ | 97,5 ✔ | ídem |
| JNJ 2024 conv006-M18 | 77,5/100 ✔ | 95 ✔ | 85 ✔ | ídem |

- Los tres sistemas aprueban los 9 cuadernillos.
- **JNJ 2025.** Atenex iguala el máximo humano publicado (94) en P01 y lo supera en M01 (96); los dos chats también.
- **JNJ 2024.** Atenex queda por debajo del máximo humano (90) en los cuatro cuadernillos.
- **Notarial.** Atenex supera la media de los aptos del único examen con notas publicadas (14,27/20, 14-04-2024, otro examen) en los tres cuadernillos.
- **Alcance de la comparación humana.** Las estadísticas humanas son solo de aprobados. Los cuadernillos JNJ son de especialidades distintas a las publicadas en conjunto. En notarial no se publica n ni la nota de los desaprobados.
- `SONNET-0` respondió solo la mitad sorteada; no tiene puntaje por cuadernillo.

### Uso de web en los chats

| chat | respuestas con web | exactitud sin web | Atenex en esos mismos ítems |
|---|---|---|---|
| `CHAT-GPT-0` | 354/424 | 92,9 % (n = 70) | 91,4 % |
| `CHAT-CL-0` | 34/424 | 92,6 % (n = 390) | 85,9 % |

- ChatGPT buscó en la web en la gran mayoría de las preguntas; Claude.ai, en pocas.
- **Contaminación por solucionarios.** Ninguno de los enlaces visibles de Claude.ai apunta a un solucionario, examen o banco de preguntas. Los enlaces de Claude.ai a lpderecho.pe son artículos de normas.
- ChatGPT, en cambio, muestra solo el nombre de la fuente (El Peruano, Gob.pe, LP Derecho…) y no su URL. Por eso no se puede descartar que alguna búsqueda haya llegado a un solucionario publicado.
- La exactitud de ChatGPT sin web (92,9 %) es parecida a la que tiene con web.

### Métricas RAG de Atenex

| métrica | valor |
|---|---|
| Pasajes empaquetados por pregunta | mediana 52 (techo 24 000 tokens; mediana 24 472 tokens con el tokenizador de empaquetado) |
| Entrada facturada por pregunta | mediana 32 798 tokens; salida 781 |
| Citas literales por respuesta | mediana 5; 0 respuestas sin cita |
| Validez de las citas | 2 294/2 295 (99,96 %) resuelven al texto literal del pasaje |
| Fidelidad (juez Haiku, 1 802 afirmaciones) | 68,3 % sostenidas, 31,4 % parcialmente, 0,3 % (6) no sostenidas |
| Aviso de insuficiencia | 46/424; exactitud 69,6 % con aviso frente a 88,4 % sin aviso |
| Abstención (sin letra) | 7/424 |
| Soporte del contexto (juez Haiku) | ver abajo |

**Soporte del contexto.** Lo decidió un juez Haiku, después del congelado, con la alternativa oficial a la vista: ¿contiene la evidencia empaquetada la base normativa de esa alternativa? Se evaluaron 423 ítems; se excluyó el de clave doble.

- **Recall de contexto.** La evidencia contiene la base completa en el 50,8 % de los ítems (215), parcial en el 43,3 % (183) y nula en el 5,9 % (25).
- **Exactitud de Atenex según el soporte.** 95,8 % con soporte completo, 79,2 % con parcial y 56,0 % sin soporte.
- **Errores.** De los 58 errores de Atenex, 49 (84 %) ocurren con soporte parcial o nulo. De los 29 ítems que solo Atenex falla, 25 tienen soporte parcial o nulo.
- **Desvío.** En la primera pasada, 225 de 423 respuestas del juez se cortaron en `max_tokens = 800`. Solo esas se repitieron con 4 000 tokens y el mismo prompt (`run-log.md`).

**Errores.**
- En 29 ítems solo Atenex falla y aciertan los dos chats; en 3, solo Atenex acierta; en 10 fallan los tres.
- Al menos uno de los tres sistemas acierta 414/424 ítems.
- `ATX − SONNET-0` ≈ 0: con este corpus y este modelo, la recuperación no mejora la exactitud de opción múltiple respecto del conocimiento propio de Sonnet. La diferencia con los chats refleja el modelo y las herramientas de cada producto (Opus 5.5, GPT-6 Thinking con web), no la falta de RAG.

### Ensayos (fiscal supremo 2025, 6 temas)

Puntaje sobre 100 con la rúbrica oficial. Jueces LLM, ensayos anonimizados y barajados. El corte del concurso es 66,66.

| condición | juez a (Opus 5.5): media; aprobados | juez b (Haiku 5.5): media; aprobados | palabras (mediana) |
|---|---|---|---|
| `ATX-SONNET` | 51,5; 0/6 | 55,7; 0/6 | ~1 600 (respuesta breve + afirmaciones + citas literales) |
| `SONNET-0` | 83,0; 6/6 | 89,2; 6/6 | 2 785 |
| `CHAT-GPT-0` | 81,0; 6/6 | 87,2; 6/6 | 3 143 |
| `CHAT-CL-0`, captura del chat | 4,8; 0/6 | — | 284 |
| `CHAT-CL-0`, documentos recuperados (después del congelado) | **89,8**; 6/6 | 88,8; 6/6 | ~2 450 |
| Postulantes humanos (jurado; 2 h, máx. 5 páginas) | — | — | aprobaron 14 de 19; media de los aprobados 82,64; máximo 97 |

- **Atenex no redacta un ensayo.** Su contrato devuelve una respuesta breve con afirmaciones citadas. Los jueces lo califican «Deficiente/Regular» por estructura y desarrollo, no por errores de fondo.
- **Sonnet solo, ChatGPT y Claude.ai** producen trabajos que ambos jueces aprueban, en el rango de los aprobados humanos. La escala no es la del jurado humano: un juez LLM no es comparable con profesores que corrigen a mano.
- **Desvío en Claude.ai.** Escribió cada ensayo en un documento de Claude Docs, y la captura del chat guardó solo el anuncio (de ahí los 0–14 puntos). Los seis documentos se exportaron después del congelado y se juzgaron aparte con la misma rúbrica (`responses/chats-essays-recovered/`, `freeze-essays-recovered.json`).
  - Tres documentos tienen más de una revisión (rev 5, 6 y 2). Esto es compatible con las escrituras sucesivas del propio chat, pero no se puede verificar.
  - Algunos ensayos de Claude.ai citan normas o hechos posteriores a la fecha del examen (25-05-2025). Los jueces no lo penalizaron.

### Latencia

| sistema | total p50 | total p95 | primer token p50 |
|---|---|---|---|
| Atenex (API estándar, n = 20) | 16,7 s | 19,3 s | — (respuesta JSON completa) |
| ChatGPT (driver, n = 424) | 27,6 s | 106,6 s | 13,7 s |
| Claude.ai (driver, n = 424) | 11,3 s | 21,3 s | 1,8 s |

Desglose de Atenex (p50):

| etapa | p50 |
|---|---|
| recuperación (total) | 7,7 s |
| — reformulación por API | 2,4 s |
| — reranking `BGE-FT` (RTX 4060) | 3,9 s |
| empaquetado | 2,7 s |
| generación por API | 5,5 s |

### Coste

| partida | USD |
|---|---|
| Atenex, prueba (424) | 15,58, es decir 0,037 por pregunta en batch, más 0,94 de reformulación |
| `SONNET-0`, prueba (212) | 0,74, es decir 0,0035 por pregunta |
| Latencia (20, API estándar) | 1,56 |
| Desarrollo y ensayos | 0,98 |
| Jueces (fidelidad 0,10; contexto 0,66 + reintento 0,37; ensayos 0,70 + recuperados 0,18) | ~2,0 |
| **Total del benchmark** | **21,66** (gasto acumulado del proyecto en la API de Claude: 76,55 de 85) |

El techo de 24 000 tokens redujo la evidencia de una mediana de 46 000 tokens (paquete completo, `jobs-test.json`) a 24 472. La entrada facturada quedó en 32 800 tokens por pregunta. Los chats se usaron con suscripción, sin precio por llamada.

## Lectura

1. **En opción múltiple, Atenex con Sonnet es peor que los dos chats**: −8,0 pp frente a ChatGPT y −6,4 pp frente a Claude.ai, ambos demostrados. Esto invierte el resultado de la prueba reservada ([23](23-prueba-reservada-vs-chats.md)): allí las preguntas se respondían con una disposición del corpus y la métrica exigía respaldo verificable. Aquí basta acertar la letra, y los modelos de frontera ya conocen el derecho peruano que se pregunta.
2. **El RAG no aporta exactitud con el mismo modelo** (+0,5 pp, no demostrado). Sí aporta lo que mide [23](23-prueba-reservada-vs-chats.md): toda respuesta trae citas literales verificadas (99,96 %), y las afirmaciones sin ningún respaldo en la cita son el 0,3 %.
3. **Atenex falla sobre todo cuando su evidencia no contiene la base de la respuesta.** Con la base completa en el paquete acierta el 95,8 %, al nivel de los chats. Con base parcial o nula cae a 76,4 % (159/208). Solo la mitad de las preguntas tiene la base completa en los 24 000 tokens. El límite está en la recuperación y en el techo de evidencia, no en el generador. Esto coincide con [21](21-chats-comerciales-desarrollo.md) y [22](22-presupuesto-de-evidencia-por-ventana.md). Hipótesis no medida: con evidencia parcial, el contrato (que pide basarse en los pasajes) lleva al modelo a apoyarse en ella más que en lo que ya sabe, y por eso Sonnet sin recuperación rinde igual.
4. **Los tres sistemas aprobarían** los nueve cuadernillos con margen. En JNJ 2025 los tres igualan o superan el máximo humano publicado.
5. **En el trabajo escrito**, el contrato de respuesta de Atenex (respuesta breve más afirmaciones citadas) no produce un ensayo. Los jueces lo puntúan por debajo del corte (51,5 y 55,7), mientras Sonnet solo obtiene 83,0 y 89,2. Para tareas de redacción, Atenex necesita un modo de salida largo con citas.

## Límites

- **Una corrida por condición.** Los chats no son fijables: modelo por defecto del 2026-11-14 y herramientas del usuario (addendum 1).
- **Exposición de los chats a los exámenes.** No se puede descartar del todo: JNJ 2024/2025 y notarial 2025 son públicos con sus claves, y ChatGPT no deja ver sus URL. Los dos exámenes notariales de 2026 son posteriores al corte de entrenamiento, y en ellos la diferencia es menor (−3,4 y −5,9 pp).
- `SONNET-0` cubre solo la mitad sorteada, por la parada presupuestaria preregistrada.
- **El techo de 24 000 tokens** puede haber dejado fuera evidencia que el paquete completo (mediana 46 000 tokens) habría incluido. No se midió esa ablación.
- **Jueces LLM.** Fidelidad, contexto y ensayos son jueces LLM sin revisión humana. Los puntajes de ensayo no están en la escala del jurado humano.
- **Notarial.** La conversión a escala vigesimal es una inferencia. No existen estadísticas humanas de los tres exámenes notariales usados.
- **Corpus.** Su cobertura es la de las fuentes oficiales descargables. Algunas normas de El Peruano quedaron fuera por CAPTCHA, que no se evadió (`acquisitions/exams-corpus-v1/gap-analysis.md`).

## Procedencia

- Carpeta: `Atenex-juridico/experiments/exams-benchmark-v1/`.
  - Preregistro y addendum (sha256 arriba).
  - `freeze-pre-run-atenex.json` (`43c198c7…`) y `freeze-pre-run-chats.json` (`9d451e87…`).
  - `freeze-answers.json` (`be6a7719d4efa1d0c67e088e6f879cb83801b579b524b80a99faeb6359392ce3`, 1 534 archivos).
  - `analysis/extracted.json`, `analysis/results.json`, `analysis/extra.json` y `run-log.md`, que registra cada desvío.
- Corpus: `experiments/exams-corpus-v1/` (freeze `e0f388d2…`); unión de pasajes `runs/atenex/union.json` (ids sha256 `a54ffc49…`).
- Líneas base humanas: `human-baselines/human-baselines.json` y `.md`, solo fuentes oficiales con recibo.
- Código: `code/build_items.py`, `run_atenex_exams.py`, `chat_server.py`, `chat_driver.js`, `analyse.py`, `analyse_extra.py`, `judges.py`.
