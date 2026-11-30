# RAG jurídico en español: estado del arte a noviembre de 2026 y decisiones de ingeniería

Fecha de corte de la revisión: 2026-11-30. Alcance: solo investigación documental (web y fuentes primarias). No se hicieron llamadas facturadas a ningún LLM ni se tocó ningún archivo aparte de este informe.

Convenciones:

- **[V]** cifra leída en la fuente primaria o en la documentación oficial durante esta revisión.
- **[S]** cifra tomada de una fuente secundaria o de un resumen; conviene abrir la primaria antes de citarla fuera.
- **[NV]** no verificada.
- **[E]** estimación propia, derivada por aritmética de las cifras del sistema o de la literatura. No es un resultado medido.

Las fuentes están numeradas al final ([F1]…[F60]).

---

## 0. Lectura de las cifras del sistema antes de tocar nada

Tres observaciones condicionan todo lo demás.

**0.1 La diferencia entre el RAG y el modelo solo no es estadísticamente distinguible.** 86,3 % sobre 424 ítems tiene un error estándar de 1,7 pp; 87,7 % sobre 212 ítems, de 2,3 pp. La diferencia (−1,4 pp) tiene un intervalo del 95 % de aproximadamente [−6,9; +4,1] pp [E]. No se puede afirmar que el RAG empeore al modelo, ni que lo mejore. Sí es significativa la distancia con ChatGPT con web (94,3 % frente a 86,3 %, unos 8 pp con error estándar cercano a 2 pp si ambos se midieron sobre los 424 ítems) [E]. Como los ítems son los mismos, la prueba correcta es pareada (McNemar sobre la tabla 2×2 de aciertos por ítem), no la comparación de porcentajes.

**0.2 Descomposición por suficiencia de evidencia.** Con 50,8 % de ítems con base completa (95,8 %), y exactitudes de 79,2 % (parcial) y 56,0 % (nula), para que el total cierre en 86,3 % los cubos parcial y nulo deben pesar cerca de 43,4 % (≈184 ítems) y 5,8 % (≈25 ítems) [E]. Consecuencias:

- El cubo que más puntos cuesta es el **parcial**, no el nulo: 184 ítems × (95,8 − 79,2) ≈ 7,2 pp de exactitud total si todos pasaran a base completa; el nulo aporta como máximo ≈2,3 pp [E].
- 95,8 % no es un techo causal: las preguntas para las que la recuperación encuentra toda la base probablemente son también las más fáciles (efecto de selección). Hay que medir la exactitud a libro cerrado **por cubo y sobre los mismos ítems**.

**0.3 La hipótesis de supresión del conocimiento paramétrico tiene respaldo en la literatura.** «Sufficient Context» (Google, ICLR 2025) mide que los modelos grandes aciertan entre el 35 % y el 62 % de las veces aun con contexto insuficiente [V, F21], y que añadir contexto insuficiente puede subir la tasa de respuestas incorrectas (Gemma: de 10,2 % sin contexto a 66,1 % con contexto insuficiente) [V, F22]. ClashEval (NeurIPS 2024) encuentra que seis LLM punteros adoptan contenido recuperado incorrecto por encima de su conocimiento previo correcto más del 60 % de las veces [S, F23]. Astute RAG (Google, ACL 2025) reporta que ~70 % de los pasajes recuperados no contienen directamente la respuesta incluso con Google Search, y que su método (elicitar primero el conocimiento interno y consolidarlo con el externo anotando la procedencia) es el único RAG que iguala o supera al modelo sin recuperación en el peor caso [S, F24]. La hipótesis es plausible; lo que falta es el experimento pareado del punto 0.2.

---

## 1. Troceado e indexación

### Estado del arte y evidencia

- **Troceado estructural para texto normativo.** StrucChunk (2026) modela la norma como grafo de disposiciones, mantiene cada artículo o sección entero cuando cabe, antepone una «miga de pan» jerárquica (ley > capítulo > sección) y añade resúmenes de hasta tres disposiciones referenciadas. En LegalBench-RAG sube Char-Recall@8 de 23,59 % (mejor línea base: recursivo + denso) a 48,18 %, y en un código procesal sube Recall@5 por sección de 0,557 a 0,804; ~88 % de esa ganancia viene del troceado, no del híbrido. La precisión por carácter baja (P@1 4,51 % frente a 6,64 %) porque los trozos son más largos [V, F1]. Límites declarados: solo recuperación, consultas en parte generadas con IA y un solo anotador.
- **Comparación amplia de estrategias.** Un estudio de 36 estrategias × 6 dominios × 5 embeddings (1 080 configuraciones) encuentra que agrupar por párrafos obtiene el mejor nDCG@5 medio (≈0,459) frente al troceado por caracteres fijos (0,244); en el dominio legal, Hit@5 ≈78 % [V, F2]. Juez LLM, no anotadores humanos.
- **Contextual Retrieval (Anthropic).** Prefijo de 50–100 tokens generado por LLM por pasaje, aplicado al embedding y al índice BM25. Fallos de recuperación en top-20: 5,7 % → 3,7 % (embeddings contextuales, −35 %) → 2,9 % (+ BM25 contextual, −49 %) → 1,9 % (+ reranker, −67 %). Coste único ≈1,02 USD por millón de tokens de documento con caché de prompt. Pasar 20 pasajes al modelo fue mejor que 5 o 10; el reranker actuaba sobre 150 candidatos [V, F3].
- **Prefijo de resumen de documento.** «Towards Reliable Retrieval in RAG Systems for Large Legal Datasets» define el *Document-Level Retrieval Mismatch* (pasajes recuperados del documento equivocado; más del 95 % en ContractNLI con RAG estándar) y muestra que anteponer un resumen de ~150 caracteres del documento lo reduce aproximadamente a la mitad. Los resúmenes «guiados por experto» no superaron a los genéricos [V, F4].
- **Late chunking (Jina).** Mejora relativa media de nDCG@10 de 2,7–3,6 % sobre troceado ingenuo, mayor con trozos pequeños [S, F5]. Requiere un modelo de contexto largo (≥8 192 tokens), *mean pooling* y acceso a embeddings por token [V, F6]. **No es aplicable con EmbeddingGemma**, cuyo máximo de entrada es 2 048 tokens [V, F7]. Equivalente gestionado: `voyage-context-4` (un vector por trozo con contexto del documento completo) [S, F8].
- **Proposiciones, RAPTOR, padre-hijo.** No encontré una comparación controlada reciente que las enfrente entre sí; la evidencia de padre-hijo es de blogs [NV]. Las proposiciones exigen una llamada LLM por pasaje y rompen la cita literal.
- **Grafos de referencias y vigencia temporal.** SAT-Graph RAG (Senado Federal de Brasil) distingue la norma abstracta de sus versiones y modela los actos legislativos como nodos consultables; su evaluación es un estudio de caso sobre la Constitución brasileña [S, F9]. Un preprint de 2026 con aristas SUPERSEDES/REFERS_TO declara +70 % de exactitud sobre RAG vectorial en el CFR estadounidense [NV, F10]. El resultado más sólido es alemán (ICAIL 2026): en preguntas sobre normas modificadas tras el corte de entrenamiento, un RAG con **filtro «a fecha de»** (solo versiones vigentes en la fecha de los hechos) logra 83–87 % de resultados correctos frente a 24–40 % del modelo solo, y quitar el filtro hace caer la exactitud [V, F11].

### Recomendación para este sistema

1. Retrocear las normas por **artículo/inciso** (artículo entero si cabe; división por inciso si excede ~1,5× el límite). Jurisprudencia y doctrina: por párrafos agrupados.
2. Prefijo **determinista** en cada pasaje: norma, rango, título/capítulo, artículo, estado (vigente, modificado, derogado) y fechas. Coste cero y sin riesgo de alucinación.
3. Prefijo **generado** (50–100 tokens) con Claude Haiku 5.5 por lotes y con caché del documento, indexado tanto en denso como en BM25. Con 85 662 pasajes y ~460 tokens por pasaje (24 000/52), el corpus ronda los 39 M de tokens [E]; a la tarifa que publicó Anthropic el coste sería del orden de 40 USD, y menos con los precios actuales de Haiku 5.5 y la API por lotes [E, F12].
4. Metadatos y aristas: `remite_a`, `modifica`, `deroga`, `vigente_desde/hasta`. En consulta: expansión de un salto (traer los artículos citados por los top-k) y filtro por fecha.
5. Padre-hijo: recuperar por inciso, empaquetar el artículo completo.

**Ganancia esperada.** Entre −35 % y −49 % de fallos de recuperación según Anthropic en dominios generales [V, F3]; hasta ×2 de recall@8 en texto normativo según StrucChunk [V, F1]. Para este sistema, pasar la cobertura de base completa de 50,8 % a 60–70 % es un objetivo razonable [E]; cada 10 puntos de cobertura movidos de «parcial» a «completa» valen ≈1,7 pp de exactitud [E]. **Latencia:** nula en consulta. **Riesgo:** bajo. **Esfuerzo:** medio (reindexado completo, 1–2 semanas); el grafo de vigencia es el componente caro.

---

## 2. Primera etapa

### Estado del arte y evidencia

- **Embeddings abiertos.** MTEB (Multilingual, v2), media por tarea: Qwen3-Embedding-8B 70,58 [V, F13]; jina-embeddings-v5-text-small (0,6 B) 67,0 [S, F14]; Qwen3-Embedding-0.6B ≈64,3 [S, F15]; **EmbeddingGemma-300m 61,15** [V, F7]. Qwen3-Embedding (0,6 B / 4 B / 8 B) admite 32 k tokens, dimensiones 1024/2560/4096 con MRL y licencia Apache 2.0 [V, F13]. jina-v5-nano se distribuye con CC BY-NC 4.0 [S, F14]; hay que revisar la licencia de la variante *small* antes de uso comercial.
- **Advertencia sobre promedios.** Un trabajo de AACL 2026 muestra inversiones de ranking entre idiomas ocultas por la media de MTEB [S, F16]. Ninguna tabla pública mide español jurídico.
- **Embeddings jurídicos.** MLEB: Kanon 2 Embedder 86,03 NDCG@10, voyage-3-large 85,71, voyage-3.5 84,07 [S, F17]. El benchmark es en inglés.
- **Por API.** `voyage-4-large` 0,12 USD/M tokens, `voyage-4` 0,06, `voyage-4-lite` 0,02, `voyage-context-4` 0,12, `voyage-law-2` 0,12 [V, F18]. Cohere `embed-v4.0`: 128 k de contexto, 256–1536 dimensiones [V, F19]. Reindexar ~39 M de tokens costaría del orden de 5 USD [E].
- **Detalle operativo de EmbeddingGemma.** La ficha exige prefijos: `task: search result | query: …` para consultas y `title: … | text: …` para documentos, y afirma que dar título mejora el resultado [V, F7]. **Verificar que la ruta por Ollama los aplica**; si no, es una mejora gratuita.
- **Sparse aprendido.** MILCO (ICLR 2026, 560 M, 39 idiomas) supera en MIRACL a BGE-M3 sparse en +34,1 % nDCG@10 y afirma que el componente sparse de BGE-M3 rinde poco [S, F20]. SPLADE-v3 es esencialmente inglés.
- **Late interaction.** Jina-ColBERT-v2 es multilingüe y usable con PyLate [S, F25]; LFM2-ColBERT-350M reporta NDCG@10 en español entre 0,563 y 0,711 en NanoBEIR según la tabla de su ficha (las dos tablas no coinciden) [S, F26]. No hay evidencia en español jurídico.
- **Ajuste fino con negativos duros.** Un proveedor reporta que afinar Qwen3-Embedding-8B para recuperación de citas legales sube nDCG@100 de 0,462 a 0,644 (+39 %) usando solo negativos del lote [S, F27]. En derecho vietnamita se usan consultas sintéticas más negativos duros minados con BGE-M3 [S, F28].
- **Tamaño del pool.** «Drowning in Documents» muestra que los rerankers mejoran al principio y luego se degradan al puntuar cada vez más candidatos [S, F29]. 100–150 es un rango sensato; no hay motivo para subir a 500.
- **Preguntas de examen.** En Bar Exam QA, BM25 logra Recall@10 de 5,03 y E5-large-v2 de 7,00, frente a 40–69 en Natural Questions: el enunciado de un caso comparte muy poco léxico con la regla que lo resuelve [V, F30]. Es el mismo tipo de consulta que el banco de 424 preguntas.

### Recomendación

1. Diagnóstico previo: medir **recall@100 de la primera etapa frente a la base completa**. Si la base está en el pool pero se pierde en el rerank o en el empaquetado, el problema no es el embedding.
2. Sustituir EmbeddingGemma por **Qwen3-Embedding-0.6B** (cabe en 8 GB junto al reranker) y evaluar la variante 4B cuantizada para el índice. Como alternativa de bajo esfuerzo, `voyage-4-large` o `voyage-context-4` por API.
3. **Afinar el embedder con los mismos datos del reranker afinado**, añadiendo negativos duros minados del propio corpus (artículos vecinos, versiones derogadas, normas de materia parecida).
4. Mantener BM25 con analizador en español y tokenización jurídica («art. 1969», «D. Leg. 1071»), sobre el texto contextualizado. No invertir ahora en sparse aprendido ni en ColBERT.
5. RRF con más listas (consulta original, reformulada, por alternativa; ver §3).

**Ganancia esperada:** el cambio de modelo aporta unos puntos de recall (no hay cifra publicada para español jurídico); el ajuste fino en dominio es la palanca mayor de esta etapa [E]. **Latencia:** igual o menor. **Riesgo:** medio (reindexado y regresión). **Esfuerzo:** bajo para cambiar el modelo, medio para afinarlo.

---

## 3. Transformación de la consulta

### Evidencia

- **HyDE y expansión.** Con recuperadores fuertes, sustituir la consulta por el documento hipotético es neutro o negativo; conservar la consulta original junto a la expansión funciona mejor, y HyDE mejora con algoritmos de realimentación que ponderan términos (Jedidi y Lin, SIGIR 2026) [S, F31]. Un caso de 2026 observa que HyDE sube el recall del pool sin mejorar nDCG@10 [S, F31].
- **Expansión por razonamiento jurídico.** En Bar Exam QA, generar un «desarrollo de razonamiento» estructurado (identificar la cuestión y enunciar la regla) sube Recall@10 en +6,28 (BM25) y +8,86 (E5-large-v2) puntos sobre líneas base de 5–7 [V, F30].
- **Reescritura agéntica.** +2,8 puntos de NDCG@10 de media frente a un RAG «mejorado» sin agente (50,3 → 52,8 → 55,6) [V, F32].
- **Opción múltiple.** Recuperación consciente de las alternativas (una consulta por pregunta + opción, y reranking sobre tripletas pregunta/opción/pasaje) supera a la recuperación solo con la pregunta; el trabajo de ACL Findings 2026 reporta mejoras de «dos a tres veces» sobre RAG estándar con modelos pequeños en árabe [V, F33]. OADR (2025) es una variante con embeddings afinados [S, F34].

### Recomendación

Una sola llamada LLM (Claude Haiku 5.5 con esfuerzo bajo) que devuelva en JSON: (a) institución jurídica y normas candidatas, (b) un enunciado hipotético de la regla aplicable, (c) una consulta por alternativa. Fusionar con RRF junto a la consulta original, que nunca se descarta. En el empaquetado, reservar cupo de evidencia para cada alternativa.

**Paralelización:** lanzar la recuperación con la consulta original en t = 0; lanzar cada consulta derivada en cuanto se complete su campo en el flujo JSON; cinco o seis recuperaciones más son decenas de milisegundos. **Ganancia:** es la palanca directa para pasar ítems de «parcial» a «completa» en opción múltiple. **Latencia:** de 2,4 s a ~0,8–1,2 s [E]. **Riesgo:** bajo. **Esfuerzo:** bajo.

---

## 4. Reranking

### Evidencia

| Modelo | Tamaño | Dato multilingüe | Fuente |
|---|---|---|---|
| bge-reranker-v2-m3 | 0,6 B | MMTEB-R 58,36; MIRACL 69,32 | [V, F13], [V, F35] |
| gte-multilingual-reranker-base | 0,3 B | MMTEB-R 59,44; MLDR 66,33 | [V, F13] |
| Qwen3-Reranker-0.6B / 4B | 0,6 B / 4 B | MMTEB-R 66,36 / 72,74 | [V, F13] |
| jina-reranker-v3 (listwise, 64 documentos por pasada) | 0,6 B | BEIR 61,94; MIRACL 66,83 | [V, F35] |
| mxbai-rerank-large-v2 | 1,5 B | BEIR 57,49; Mr.TyDi 29,79 (bge-v2-m3: 30,99) | [V, F36] |

Las tres tablas son de los propios fabricantes y usan primeras etapas distintas; no son comparables entre sí. En los datos multilingües (MIRACL, Mr.TyDi), bge-reranker-v2-m3 sigue siendo competitivo, y además el reranker actual está afinado en dominio, algo que ningún modelo genérico tiene.

- **Velocidad.** En una A100, mxbai-rerank-base-v2 tarda 0,67 s por consulta y bge-reranker-v2-m3 3,05 s (4,5× más lento) [V, F36]. Una comparación de terceros da 167 ms (jina-v3), 445 ms (Qwen3-0.6B) y 527 ms (bge-v2-m3), sin especificar hardware [S, F37]. Jina declara 15× el caudal de bge-v2-m3 para su reranker v2 de 278 M [S, F38], pero ese modelo queda muy por debajo en calidad multilingüe en evaluaciones independientes [S, F39]. Conclusión: 3,9 s por 100 pasajes largos en una 4060 es coherente con lo publicado, y bge-v2-m3 es de los más lentos de su clase.
- **Cuantización, ONNX, TensorRT.** No encontré cifras publicadas de TensorRT FP16/INT8 para este modelo en GPU NVIDIA [NV]. La ficha oficial solo dice que `use_fp16` acelera con una degradación leve [S, F40]. Hay que medirlo localmente.
- **Por API.** Cohere `rerank-v5.0-pro`/`fast` y `rerank-v4.0` (32 k de contexto) [V, F19]. Voyage `rerank-3` 0,05 USD/M tokens y `rerank-3-lite` 0,02 [V, F18]: 100 pasajes × 460 tokens ≈ 0,0023 USD por consulta [E]. Latencia desde Perú no publicada.
- **Rerankers LLM.** Los cross-encoders siguen siendo competitivos y mucho más eficientes [S, F41]; FIRST reduce la latencia del listwise en 50 % [S, F41]; los listwise LLM son más robustos al aumentar candidatos [S, F29].

### Recomendación (por orden de esfuerzo)

1. **Higiene de inferencia:** FP16, lotes ordenados por longitud, tope de 512 tokens (prefijo contextual + inicio del artículo), modelo residente en GPU. Una estimación por FLOPs sugiere que un XLM-R large a 512 tokens debería procesar bastante más de 26 pasajes/s en una 4060 [E]; 1,5–3× de mejora es plausible.
2. **Cascada:** recortar 100 → 40 con la puntuación RRF o un cross-encoder de 0,3 B, y aplicar el reranker afinado solo a esos 40 (≈40 % del tiempo) [E].
3. **Destilación:** usar el reranker afinado como maestro para afinar gte-multilingual-reranker-base o Qwen3-Reranker-0.6B.
4. Exportar a ONNX Runtime o TensorRT FP16 y medir.
5. Ejecución especulativa: empezar a rerankear el pool de la consulta original mientras llega la reformulación.

**Objetivo:** ≤1,0–1,5 s por 100 pasajes [E]. **Ganancia en calidad:** nula o ligera; el objetivo es latencia. **Riesgo:** regresión de ranking; exigir nDCG y cobertura de base no inferiores. **Esfuerzo:** bajo (1, 2, 5), medio (3, 4).

---

## 5. Recuperación agéntica o iterativa

### Evidencia

- **Coste frente a ganancia.** «Is Agentic RAG worth it?» (ACL 2026 Industry): el agéntico gana en reescritura (+2,8 NDCG@10) pero pierde en refinado de la lista (49,5 frente a 43,9 a favor del reranker clásico); cuesta 1,4–1,5× en tiempo y 2,7–3,9× en tokens de entrada. Conclusión de los autores: ninguno es universalmente superior y un RAG bien optimizado iguala o supera al agéntico con menos coste [V, F32].
- **Derecho, dos regímenes.** L-MARS: en Bar Exam QA (594 preguntas de razonamiento) la búsqueda agéntica aporta +0,7 pp (55,2 % → 55,9 %); en 50 preguntas dependientes de novedades posteriores al corte aporta +38 pp (58 % → 96 %). La búsqueda profunda tarda 30,4 s frente a 0,75 s de la básica [V, F42].
- **Latencia extrema.** Un sistema agéntico de recuperación: 107,45 s por consulta frente a 0,67 s de la recuperación estándar [S, F43].
- **Cuándo parar.** «Sufficient Context» recomienda comprobar la suficiencia antes de generar y recuperar más o reordenar si falta; su autoevaluador concuerda con humanos al menos en 93 % [V, F22].
- Self-RAG, CRAG, FLARE y Adaptive-RAG: las ganancias sobre RAG estándar dependen del conjunto de datos y de la implementación, y tienden a encogerse en reproducciones controladas [S, F44].

### Recomendación

No adoptar un bucle libre. Adoptar una **segunda pasada condicional y acotada**: si la primera generación deja alternativas sin evidencia, o si la respuesta fundamentada discrepa de la de libro cerrado (§7), el modelo emite las normas o consultas que faltan, se recupera una vez más y se regenera. Límite de una ronda extra (dos como máximo); parar si no entran pasajes nuevos en el top-k.

**Ganancia esperada:** convertir parte del 43 % «parcial» en «completa»; +1–3 pp [E]. **Latencia:** +6–8 s solo en los casos disparados; con un 30–40 % de disparo, +2–3 s de media [E], asumible solo después de recortar la base (§9). **Riesgo:** medio. **Esfuerzo:** medio.

---

## 6. Empaquetado y contexto largo

### Evidencia

- **Cuánto contexto.** Anthropic obtuvo su mejor resultado pasando 20 pasajes [V, F3]. Databricks (20 modelos): la mayoría mejora y luego empeora al crecer el contexto; solo los más recientes se mantienen por encima de 64 k tokens [S, F45]. Chroma («Context Rot», 2025): el rendimiento se vuelve menos fiable al crecer la entrada y empeora con distractores temáticamente cercanos a la respuesta [S, F46], que es exactamente lo que produce un corpus normativo con artículos parecidos.
- **«Lost in the middle».** La evidencia de 2025–2026 es mixta: un preprint no encuentra el efecto en Gemini 2.5 Flash para preguntas factuales simples; otro observa que el sesgo cambia de forma cerca del límite de la ventana [S, F47]. No encontré un estudio revisado por pares sobre sensibilidad al orden en los Claude actuales [NV].
- **Orden.** La guía de Anthropic recomienda documentos largos arriba y la pregunta al final; la cifra de «hasta 30 %» aparece en fuentes secundarias [S, F48].
- **CAG.** «Don't Do RAG» (WWW 2025) precarga todo el conocimiento y su caché KV; los autores lo limitan a bases «manejables» [S, F49]. Anthropic sugiere prescindir de RAG por debajo de ~200 000 tokens [V, F3]. Un corpus de ~39 M de tokens [E] queda fuera.
- **Caché de prompt.** TTL de 5 minutos o 1 hora; escritura a 1,25× / 2×; lectura a 0,05× en Sonnet 5.5 (0,10 USD/M); mínimo cacheable de 512 tokens en Sonnet 5.5; hasta 4 puntos de corte; precalentado con `max_tokens: 0` [V, F50, F12]. Anuncio original: hasta −85 % de latencia y −90 % de coste; el ejemplo de 100 000 tokens pasó de 11,5 s a 2,4 s hasta el primer token (−79 %) con Claude 3.5 Sonnet [S, F51].

### Recomendación

1. **No subir a 200 k.** Probar 12 k, 24 k y 48 k midiendo cobertura de base completa y exactitud. Con mejor recuperación, lo esperable es que 12–16 k baste [E].
2. Empaquetar por **artículo completo**, agrupado por norma y en orden estructural dentro de cada norma; lo más relevante arriba, la pregunta y las alternativas al final; cupo por alternativa.
3. No comprimir de forma abstractiva: rompe la cita literal y puede eliminar condiciones y excepciones.
4. Instrucciones, esquema y ejemplos en un prefijo de sistema estable y cacheado.
5. **Los 2,7 s de empaquetado son una anomalía de ingeniería**, no un coste inherente: es selección y concatenación. Con conteos de tokens precalculados en el índice y datos en memoria debería estar por debajo de 50 ms [E].

**Ganancia:** principalmente latencia (−2,6 s) y menos distractores. **Riesgo:** bajo. **Esfuerzo:** bajo.

---

## 7. Generación fundamentada sin perder conocimiento paramétrico

### Qué dice hoy la documentación de Anthropic (verificado el 2026-11-30)

- **Modelos y precios** [V, F12, F52]: Claude Sonnet 5.5 (`claude-sonnet-5-5`) 2 / 10 USD por millón de tokens de entrada / salida; Claude Opus 5.5 4 / 20; Claude Haiku 5.5 0,10 / 0,50 (prompts hasta 100 k tokens; 0,50 / 2,50 por encima); Claude Fable 5.2 8 / 40. Todos con ventana de 1 M y salida máxima de 128 k; corte de conocimiento fiable: junio de 2026. API por lotes: −50 %.
- **Pensamiento y esfuerzo** [V, F52]: pensamiento adaptativo en toda la gama; esfuerzo por defecto `high` en Sonnet 5.5 y Fable 5.2, `medium` en Opus 5.5 y Haiku 5.5. Latencia comparativa oficial: Haiku «la más rápida», Sonnet «rápida», Opus y Fable «moderada».
- **Modo rápido** [V, F12]: hasta 2,5× de velocidad de salida en Opus 5.5 (8 / 40 USD) y Fable 5.2 (16 / 80). No disponible para Sonnet 5.5.
- **Citas nativas (Citations)** [V, F53]: disponibles en todos los modelos activos; `cited_text` no cuenta como tokens de salida; las citas «están garantizadas para contener punteros válidos» a los documentos; documentos de «contenido personalizado» permiten fijar la granularidad (un bloque por inciso u oración); compatibles con caché, conteo de tokens, lotes y streaming (`citations_delta`). **Incompatibles con salidas estructuradas**: activar citas junto con `output_config.format` devuelve error 400. Anthropic afirma que en sus evaluaciones la función cita los fragmentos más relevantes con más probabilidad que los enfoques por prompt; el anuncio habla de hasta +15 % de «recall accuracy» y cita a un cliente que pasó de 10 % a 0 % de alucinaciones de fuente (cifras de parte) [S, F54].
- **Salidas estructuradas** [S, F55]: el primer uso de un esquema añade latencia por compilación de la gramática; la gramática queda en caché 24 h desde el último uso.
- **Velocidad medida por terceros** (Artificial Analysis) [S, F56]: Sonnet 5.5 ≈100–143 tokens/s, primer token ≈1,05 s con esfuerzo bajo; Haiku 5.5 ≈234–237 tokens/s. Con esfuerzo alto de razonamiento, el primer token de respuesta puede tardar mucho más.

### Evidencia sobre combinar conocimiento propio y evidencia

Ya resumida en §0.3 [F21–F24]. Además:

- Autoconsistencia: +5–17 pp en el trabajo original, con ganancias menores en modelos más fuertes; en 2026, usar el acuerdo entre ejecuciones como **filtro** rinde 6–14 pp frente a 0–2 pp del voto simple; mezclar modelos más débiles en el ensamble empeora [S, F57].
- Cascadas con escalado al modelo fuerte en casos dudosos retienen 97–99 % de la exactitud del modelo fuerte [S, F57].

### Recomendación: generación en dos canales con arbitraje

1. **Canal A, libro cerrado**, lanzado en t = 0 en paralelo con la recuperación: letra, regla en que se apoya y confianza. Coste marginal ≈0,002 USD [E]; latencia añadida nula.
2. **Canal B, fundamentado**, como hoy, con el contrato reformulado: «los pasajes son la autoridad primaria; donde callan, usa tu conocimiento jurídico y márcalo como no respaldado por el corpus». En respuesta forzada, nunca abstenerse de la letra.
3. **Arbitraje:**
   - A = B → responder; cada afirmación queda etiquetada como respaldada o no.
   - A ≠ B y B tiene evidencia completa y verificada → B (la norma vigente manda sobre la memoria del modelo).
   - A ≠ B y la evidencia de B es parcial → segunda pasada de recuperación dirigida a las alternativas en disputa (§5); si persiste, escalar a Opus 5.5 con ambas justificaciones.
4. **Citar por identificador de oración y resolver el texto literal en el servidor**, en lugar de pedir al modelo que escriba la cita. A ~100–140 tokens/s, 300–500 tokens de citas son 2–5 s de salida [E]. Da la misma garantía que Citations sin renunciar al JSON con esquema.
5. Subir el esfuerzo o escalar de modelo solo en los casos en disputa, no globalmente.

**Ganancia esperada [E]:** si el cubo parcial sube de 79 % al nivel de libro cerrado (~88 %) y el nulo de 56 % a ~80 %, el total sube ≈+5 pp (≈91 %). Sumado a la mejora de cobertura (§1–§3) y al arbitraje con Opus, el rango plausible es 92–95 %, es decir, paridad con los productos de frontera. Antes de construir nada, calcular con los datos por ítem ya existentes la **cota oráculo** (porcentaje de ítems en que acierta A o acierta B). **Latencia:** nula en el caso A = B; +3–8 s en disputas. **Riesgo:** que una respuesta «de memoria» pase por respaldada; se controla con el etiquetado por afirmación. **Esfuerzo:** bajo-medio.

---

## 8. Verificación y abstención

### Evidencia

- **Las herramientas jurídicas con RAG también alucinan.** Stanford (Magesh et al., *Journal of Empirical Legal Studies*, 2025): Lexis+ AI, Westlaw AI-Assisted Research y Ask Practical Law AI alucinan entre el 17 % y el 33 % de las veces [V, F58]; el resumen de Stanford HAI da «más de 17 %» para Lexis+ AI y Ask Practical Law AI y «más de 34 %» para Westlaw [V, F59]; exactitud de 65 % (Lexis+ AI) y 42 % (Westlaw) [S, F59]. Su definición incluye la respuesta *mal fundamentada*: derecho correcto, pero la fuente citada no lo sostiene.
- **Correcto no es fiel.** Wallat et al. (ICTIR 2025): hasta 57 % de las citas no son fieles (el modelo racionaliza a posteriori con lo que ya sabía), en un montaje adversarial [S, F60].
- **Verificación automática.** LePhantomCite (Princeton, 1 300 extractos): GPT-5 agéntico detecta 82,8 % de las alucinaciones inyectadas; 100 % de las citas inexistentes, 82,6 % de las citas textuales alteradas, 84,0 % de las tergiversaciones de contenido y solo 18,2 % de las páginas exactas incorrectas [V, F61].
- **Abstención selectiva.** Combinar la señal de suficiencia con la confianza del modelo mejora 2–10 % la fracción de aciertos entre lo respondido; con contexto insuficiente, Claude 3.5 Sonnet se abstenía 53,8 % y alucinaba 36,5 % [V, F21].

### Recomendación

1. **Capa determinista (ya existe):** la cita literal debe ser subcadena del pasaje. Garantiza cero citas inexistentes por construcción.
2. **Capa de implicación:** un modelo pequeño (Haiku 5.5) comprueba, afirmación por afirmación, que la cita **sostiene** lo afirmado. Asíncrona, después de mostrar la respuesta: no bloquea el primer token.
3. **Capa de suficiencia:** dispara recuperación adicional (§5), no abstención.
4. **Abstención solo a nivel de afirmación**, nunca de la letra en respuesta forzada. Reportar la curva exactitud selectiva frente a cobertura.

**Ganancia:** en fiabilidad demostrable (tasa de mal fundamentadas), no en letra. **Latencia:** nula en el camino crítico. **Esfuerzo:** bajo-medio.

---

## 9. Latencia

### Presupuesto actual y objetivo

| Etapa | Hoy | Objetivo [E] | Palanca |
|---|---|---|---|
| Reformulación | 2,4 s | 0,8–1,2 s | Haiku 5.5 con esfuerzo bajo; JSON en streaming; recuperación especulativa con la consulta original |
| Recuperación híbrida | ~0,1–0,3 s | 0,1 s | Índices en memoria; consultas en lote |
| Reranking | 3,9 s | 1,0–1,5 s | FP16, lotes por longitud, tope de 512 tokens, cascada, destilación |
| Empaquetado | 2,7 s | <0,05 s | Conteos precalculados; nada de E/S ni tokenización en caliente |
| Generación | 5,5 s | 2,5–3,5 s total; primer token ~1–1,5 s | Citar por identificador, streaming, prefijo cacheado, esfuerzo bajo |
| Resto | ~2 s | ~0,5 s | Paralelización; verificación asíncrona |
| **Total p50** | **16,7 s** | **≈5–7 s** | |

Tiempo hasta el primer contenido útil: ~3,5–4,5 s para la respuesta fundamentada [E]; ~1,5–2 s si se muestra el canal de libro cerrado como respuesta preliminar marcada como «sin verificar» [E].

### Evidencia publicada

- Speculative RAG (Google, ICLR 2025): −50,83 % de latencia en PubHealth con borradores paralelos de un modelo pequeño verificados por uno grande [S, F62].
- Caché semántica: tasas de acierto de 0,2–0,3 con preguntas diversas y 0,5–0,6 con preguntas parecidas, con umbral de coseno 0,8 [S, F63]. Para bancos de examen que se repiten, una caché exacta devuelve respuestas verificadas en milisegundos.
- Presupuestos de producción: **no encontré un presupuesto por etapas publicado por una fuente de autoridad** [NV]. Lo disponible son trabajos académicos (el coste del reranker crece casi linealmente con los candidatos y el primer token con el tamaño del prompt) [S, F64] y anécdotas de blogs (generación ≈72 % de un p95 de 2 s; rerankers de 240–420 ms) [NV].
- Referencia humana: en el estudio de Vals AI los abogados tardaron de media ~1 400 s por pregunta de investigación jurídica; las herramientas de IA, segundos o minutos [S, F65].

**Lectura franca:** una mejora realista de extremo a extremo es de ~3× (16,7 s → 5–7 s), no de 100×. Frente a un LLM solo, un RAG es siempre más lento, porque añade etapas.

---

## 10. Evaluación

### Benchmarks existentes

| Benchmark | Qué mide | Dato útil | Fuente |
|---|---|---|---|
| LegalBench-RAG | Recuperación por tramo de caracteres (6 858 pares; 79 M de caracteres; contratos en inglés) | Precisión baja en general; el recall es la métrica informativa | [S, F66] |
| Bar Exam QA / Housing Statute QA | Recuperación con razonamiento (~10 000 ejemplos) | Recall@10: BM25 5,03; E5-large-v2 7,00 | [V, F30] |
| CLERC | Recuperación de casos | Recall@10: BM25 11,8 | [V, F30] |
| LexRAG | Consulta jurídica multi-turno en chino (1 013 diálogos; 17 228 artículos) | Limitaciones claras de los RAG actuales | [S, F67] |
| MLEB | Embeddings jurídicos (10 conjuntos, inglés) | Kanon 2 86,03; voyage-3-large 85,71 | [S, F17] |
| «Mind the Gap» (taller de ICML 2026) | 458 preguntas tipo examen de Bolivia, Colombia y Puerto Rico | Mejor modelo 79,7 %; penal 66,1 %, administrativo 60,0 %; no existía benchmark de QA jurídico para Hispanoamérica | [V, F68] |
| Benchmark de derecho colombiano (2026) | 1 042 ítems (cerradas, semiabiertas, abiertas) | Cerradas: hasta 0,905; texto libre: ningún modelo supera 0,45; solo cerca de la mitad de las normas citadas son correctas; correlación de rangos cerradas ↔ texto libre ρ = 0,94 | [V, F69] |
| Vals Legal AI Report (oct. 2025) | 210 preguntas de investigación jurídica; productos frente a abogados | IA ≈80 % (ChatGPT 80 %, productos jurídicos 79–81 %), abogados 71 % | [S, F65] |

No encontré ningún benchmark de derecho peruano [NV]. El banco de 424 preguntas es, por tanto, un activo propio.

### Estudios de alucinación jurídica

- Dahl et al. (*Journal of Legal Analysis*, 2024): los LLM generalistas alucinan al menos el 58 % de las veces en preguntas jurídicas verificables; 69 % (ChatGPT 3.5) a 88 % (Llama 2) en la versión preliminar [S, F70].
- Magesh et al. (2025): 17–33 % en herramientas jurídicas comerciales con RAG [V, F58].
- HalluHard (2026), dominio de casos legales, tasa de afirmaciones no fundamentadas: GPT-5.2-thinking 33,5 %; Claude Opus 4.5 44,8 %; Gemini 3 Pro 46,0 %; GPT-5 52,8 %. **Con búsqueda web siguen en 33,0 % (Claude Opus 4.5) y 35,6 % (GPT-5.2-thinking)** [V, F71].
- LePhantomCite (2026): citas alucinadas en documentos legales generados por ChatGPT, entre 1,23 % (primeros GPT-4o) y 6,57 % (GPT-5.1) sobre ~8 000 citas [V, F61].
- La tasa medida depende del oráculo: dos instantáneas del mismo registro movieron la tasa de 15–21 % a 0,1–1,1 % sobre el mismo texto [S, F72].
- Base de datos de Charlotin: más de 1 200 casos judiciales con contenido alucinado en el mundo a mediados de 2026 (37 en 2024, 524 en 2025, 668 en lo que iba de 2026) [S, F73].
- Ensayo aleatorizado (Schwarcz et al.): la herramienta con RAG y el modelo de razonamiento mejoraron la productividad entre 34 % y 140 %; los participantes con RAG produjeron 3 alucinaciones frente a 11 con el modelo de razonamiento solo [S, F74].

### Métricas que distinguen de verdad un RAG de un LLM solo

1. **Tasa de afirmaciones con cita literal verificada** (existencia, por construcción).
2. **Tasa de mal fundamentadas** (la cita existe pero no sostiene la afirmación), con juez y muestra humana.
3. **Corrección de la norma citada** (norma + artículo + versión).
4. **Exactitud en el tramo posterior al corte**: normas publicadas desde julio de 2026 (el corte declarado de Sonnet 5.5 es junio de 2026) [V, F52].
5. **Exactitud «a fecha de»**: aplicar la versión vigente en la fecha de los hechos.
6. **Tiempo hasta respuesta verificada** para un revisor humano.
7. **Coste por respuesta verificada.**
8. En opción múltiple: prueba pareada (McNemar), intervalos de confianza y partición fija de desarrollo y prueba.

**Contaminación:** los exámenes oficiales publicados pueden estar en los datos de entrenamiento y en la web; «Mind the Gap» lo advierte para sus propias preguntas [V, F68]. Parte de la ventaja de un chatbot con búsqueda puede ser recuperar la clave publicada. Hace falta un subconjunto de preguntas inéditas.

---

## 11. La pregunta de fondo: «llegar al 100 %» y «100× mejor»

### Lo que no es defendible

- **100× en exactitud de la letra.** Con una línea base de 94,3 % (5,7 % de error), dividir el error por 100 exige 99,94 % de acierto. En 424 preguntas la resolución mínima es 0,24 % (un fallo). Para afirmar ≥99 % con 95 % de confianza hacen falta ~300 aciertos consecutivos sin fallo; para 99,9 %, ~3 000 (regla de tres) [E]. Además, los exámenes oficiales tienen ítems ambiguos o con clave discutible: el techo real está por debajo de 100 %.
- **Que el RAG supere con holgura al modelo de frontera en exámenes sobre derecho estable.** La literatura dice lo contrario: +0,7 pp en Bar Exam QA [V, F42]; ChatGPT generalista empata con los productos jurídicos en Vals (80 %) [S, F65]. Las cifras propias dicen lo mismo (86,3 % frente a 87,7 %, sin diferencia significativa). En ese terreno el objetivo honesto es **paridad** (92–95 %), no superioridad.
- **100× más rápido que un LLM solo.** Un RAG es más lento por diseño. El objetivo realista es ~3× sobre su propia línea base.
- **«Cero alucinaciones».** Las herramientas comerciales que lo prometieron midieron 17–33 % [V, F58]. Lo demostrable es «cero citas inexistentes», no «cero errores».

### Lo que sí es defendible y medible

1. **Citas inexistentes o no verificables: órdenes de magnitud, por construcción.** Línea base publicada: 33–53 % de afirmaciones no fundamentadas en casos legales para modelos de frontera, y 33–36 % aun con búsqueda web [V, F71]; cerca de la mitad de las normas citadas incorrectas en derecho colombiano [V, F69]; 58–88 % en la generación anterior [S, F70]. Un sistema que solo emite citas resueltas contra el corpus tiene 0 % de citas inexistentes. Si además mide menos de 0,5 % de citas mal fundamentadas, la razón frente a 33–50 % es de ~100× [E]. **Condición:** medir también la mal fundamentación; ahí fallaron Lexis y Westlaw.
2. **Normas posteriores al corte o modificadas.** Derecho alemán: resultado correcto 24–40 % (modelo solo) frente a 83–87 % (RAG); versión correcta aplicada 5–14 % frente a 70–75 %; razonamiento perfecto 0 % frente a 46–51 % [V, F11]. L-MARS: 58 % frente a 96 % [V, F42]. Formulación defendible: «2–3× en acierto y 5–14× en aplicar la versión vigente en normas posteriores a junio de 2026». No es 100×, pero es grande, publicable y replicable con normas de El Peruano del segundo semestre de 2026.
3. **Tiempo frente a un profesional humano.** Abogados: ~1 400 s por pregunta, con 71 % de exactitud frente a 80 % de la IA [S, F65]. Con 16,7 s la razón es ~84×; con 6 s, ~230× [E]. «Dos órdenes de magnitud más rápido que un abogado que busca y cita la norma, con exactitud igual o superior» es defendible si se replica localmente con abogados peruanos (30–50 preguntas bastan para el orden de magnitud). Es una comparación contra el humano, no contra el LLM.
4. **Coste por respuesta verificada.** ~0,06 USD por consulta (24 000 tokens de entrada a 2 USD/M + ~800 de salida a 10 USD/M) [E, F12], frente a 23 minutos de un profesional: a 50 USD/h son ~19 USD, una razón de ~300× [E, tarifa ilustrativa]. Frente al LLM solo el RAG es **más caro** por consulta; la ventaja aparece al contar el tiempo humano de verificar citas que el LLM solo no entrega verificadas. Ese tiempo hay que medirlo; no encontré cifra publicada [NV].
5. **Tiempo frente a productos agénticos con búsqueda web**, a exactitud comparable. La búsqueda profunda cuesta decenas de segundos (30,4 s en L-MARS; 107 s en un sistema agéntico de recuperación) [V, F42; S, F43]. Un RAG local de 5–7 s puede ser 5–15× más rápido que un «thinking con web» [E], pero hay que cronometrar el producto real.

### Propuesta de titular honesto

> «Paridad de exactitud con los mejores modelos del mercado en exámenes oficiales (objetivo 92–95 %), con el 100 % de las citas verificadas contra el texto de la norma, 2–3× más acierto en normas publicadas después del corte de los modelos, y dos órdenes de magnitud más rápido y barato que un profesional que busca y cita la norma.»

Cada cláusula tiene una métrica y un protocolo de medición. Ninguna depende de ganar por 100× en la letra.

---

## 12. Las cinco palancas de mayor retorno, en orden

1. **Generación en dos canales con arbitraje y contrato relajado** (§7). Ataca los cubos parcial y nulo (≈49 % de los ítems); latencia añadida nula en el caso común. Antes: calcular la cota oráculo con los datos por ítem que ya existen.
2. **Recuperación por alternativa + hipótesis de regla, sobre un índice retroceado por artículo con prefijo contextual** (§1, §3). Sube la cobertura de base completa, que hoy es el cuello de botella de la aportación del RAG.
3. **Ingeniería de latencia sin coste de calidad** (§9): empaquetado (−2,6 s), citar por identificador (−2 a −3 s), reformulación con Haiku y recuperación especulativa (−1,2 s), reranker en FP16 con cascada (−2,5 s). De 16,7 s a 5–7 s.
4. **Segunda pasada condicional y escalado a Opus 5.5 solo en disputas** (§5, §7).
5. **Rediseño de la evaluación** (§10): tramo posterior al corte, mal fundamentación, tiempo y coste frente a profesional, prueba pareada. Es lo que convierte el trabajo técnico en una afirmación defendible.

Siguiente escalón: ajuste fino del embedder con negativos duros (§2) y destilación del reranker (§4).

---

## Fuentes

- [F1] StrucChunk: Structure-Aware Retrieval for Legal Document RAG — https://arxiv.org/html/2610.26313
- [F2] A Systematic Investigation of Document Chunking Strategies and Embedding Sensitivity — https://arxiv.org/html/2603.06976
- [F3] Anthropic, «Introducing Contextual Retrieval» — https://www.anthropic.com/engineering/contextual-retrieval
- [F4] Towards Reliable Retrieval in RAG Systems for Large Legal Datasets — https://arxiv.org/html/2510.06999
- [F5] Late Chunking: Contextual Chunk Embeddings Using Long-Context Embedding Models — https://arxiv.org/abs/2409.04701
- [F6] Jina AI, «What Late Chunking Really Is & What It's Not: Part II» — https://jina.ai/news/what-late-chunking-really-is-and-what-its-not-part-ii/
- [F7] Ficha de modelo google/embeddinggemma-300m — https://huggingface.co/google/embeddinggemma-300m
- [F8] MongoDB, «Now GA: voyage-context-4» — https://www.mongodb.com/products/updates/now-ga-voyage-context-4/
- [F9] Graph RAG for Legal Norms (SAT-Graph RAG) — https://arxiv.org/abs/2505.00039
- [F10] Preprint sobre grafo de conocimiento agéntico con aristas SUPERSEDES/REFERS_TO — https://arxiv.org/html/2604.14220
- [F11] Asking For An Old Friend: Diagnosing and Mitigating Temporal Failure Modes in LLM-based Statutory Question Answering — https://arxiv.org/html/2605.23497
- [F12] Anthropic, Pricing — https://platform.claude.com/docs/en/about-claude/pricing
- [F13] Qwen, «Qwen3 Embedding» (tablas de embeddings y rerankers) — https://qwenlm.github.io/blog/qwen3-embedding/ ; artículo: https://arxiv.org/pdf/2506.05176
- [F14] Jina AI, jina-embeddings-v5-text — https://jina.ai/news/jina-embeddings-v5-text-distilling-4b-quality-into-sub-1b-multilingual-embeddings ; https://arxiv.org/html/2602.15547v1
- [F15] Agregador de MTEB (Multilingual, v2) — https://www.llmreference.com/benchmark/mteb-multilingual-v2
- [F16] AACL 2026, inversiones de ranking por idioma en MTEB — https://aclanthology.org/2026.aacl-short.28.pdf
- [F17] The Massive Legal Embedding Benchmark (MLEB) — https://arxiv.org/abs/2510.19365
- [F18] Voyage AI, Pricing — https://docs.voyageai.com/docs/pricing
- [F19] Cohere, Models — https://docs.cohere.com/docs/models
- [F20] MILCO: Learned Sparse Retrieval Across Languages via a Multilingual Connector — https://arxiv.org/abs/2510.00671
- [F21] Sufficient Context: A New Lens on Retrieval Augmented Generation Systems — https://arxiv.org/abs/2411.06037
- [F22] Google Research, «Deeper insights into retrieval augmented generation: The role of sufficient context» — https://research.google/blog/deeper-insights-into-retrieval-augmented-generation-the-role-of-sufficient-context/
- [F23] ClashEval: Quantifying the tug-of-war between an LLM's internal prior and external evidence — https://arxiv.org/abs/2404.10198
- [F24] Astute RAG: Overcoming Imperfect Retrieval Augmentation and Knowledge Conflicts for Large Language Models — https://arxiv.org/abs/2410.07176
- [F25] Jina-ColBERT-v2: A General-Purpose Multilingual Late Interaction Retriever — https://arxiv.org/abs/2408.16672
- [F26] Ficha LiquidAI/LFM2.5-ColBERT-350M — https://huggingface.co/LiquidAI/LFM2.5-ColBERT-350M
- [F27] Fireworks AI, ajuste fino de un modelo de embeddings — https://fireworks.ai/blog/fine-tune-embedding-model
- [F28] Improving Vietnamese Legal Document Retrieval using Synthetic Data — https://arxiv.org/pdf/2412.00657
- [F29] Drowning in Documents: Consequences of Scaling Reranker Inference — https://arxiv.org/abs/2411.11767
- [F30] A Reasoning-Focused Legal Retrieval Benchmark (Bar Exam QA, Housing Statute QA) — https://arxiv.org/html/2505.03970v1
- [F31] Revisiting Feedback Models for HyDE — https://arxiv.org/abs/2511.19349 ; caso de astrofísica: https://arxiv.org/pdf/2609.28579
- [F32] Is Agentic RAG worth it? An experimental comparison of RAG approaches — https://arxiv.org/html/2601.07711v1
- [F33] Candidate-Aware Retrieval and Reranking for Multiple-Choice Question Answering: Arabic as a Case Study — https://aclanthology.org/2026.findings-acl.435.pdf
- [F34] Options-Aware Dense Retrieval for Multiple-Choice query Answering — https://arxiv.org/abs/2501.16111
- [F35] Jina AI, jina-reranker-v3 — https://jina.ai/news/jina-reranker-v3-0-6b-listwise-reranker-for-sota-multilingual-retrieval/
- [F36] Mixedbread, mxbai-rerank-v2 — https://mixedbread.com/blog/mxbai-rerank-v2
- [F37] AIMultiple, comparación de rerankers — https://aimultiple.com/rerankers
- [F38] Jina AI, jina-reranker-v2-base-multilingual — https://jina.ai/models/jina-reranker-v2-base-multilingual/
- [F39] LAMAR: An Open Language-Aware Multilingual Alignment Reranker — https://arxiv.org/pdf/2607.22042
- [F40] Ficha BAAI/bge-reranker-v2-m3 — https://huggingface.co/BAAI/bge-reranker-v2-m3
- [F41] A Thorough Comparison of Cross-Encoders and LLMs for Reranking SPLADE — https://arxiv.org/html/2403.10407v1 ; Rank-without-GPT — https://arxiv.org/pdf/2312.02969
- [F42] L-MARS: Legal Multi-Agent System with Agentic Search — https://arxiv.org/html/2509.00761v3
- [F43] Beyond Semantic Similarity: Performance and Costs of Agentic Retrieval for Complex Tasks — https://arxiv.org/pdf/2610.05750
- [F44] RAGLAB — https://arxiv.org/pdf/2408.11381 ; reproducción de CRAG — https://arxiv.org/pdf/2603.16169v1
- [F45] Long Context RAG Performance of Large Language Models — https://arxiv.org/html/2411.03538v1
- [F46] Chroma, «Context Rot: How Increasing Input Tokens Impacts LLM Performance» — https://research.trychroma.com/context-rot
- [F47] Retrieval Quality at Context Limit — https://arxiv.org/html/2511.05850v1 ; Positional Biases Shift as Inputs Approach Context Window Limits — https://arxiv.org/html/2508.07479v1
- [F48] Anthropic, consejos para contexto largo — https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/long-context-tips ; nota secundaria: https://simonwillison.net/2024/Aug/26/long-context-prompting-tips/
- [F49] Don't Do RAG: When Cache-Augmented Generation is All You Need for Knowledge Tasks — https://arxiv.org/abs/2412.15605
- [F50] Anthropic, Prompt caching — https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- [F51] Anthropic, anuncio de prompt caching — https://www.anthropic.com/news/prompt-caching
- [F52] Anthropic, Models overview — https://platform.claude.com/docs/en/about-claude/models/overview
- [F53] Anthropic, Citations — https://platform.claude.com/docs/en/build-with-claude/citations
- [F54] Anthropic, «Introducing Citations on the Anthropic API» — https://claude.com/blog/introducing-citations-api
- [F55] Anthropic, Structured outputs — https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- [F56] Artificial Analysis, Anthropic — https://artificialanalysis.ai/providers/anthropic ; DeepLearning.AI, The Batch — https://www.deeplearning.ai/the-batch/claude-fills-out-its-model-family/
- [F57] Self-Consistency Improves Chain of Thought Reasoning — https://arxiv.org/pdf/2203.11171 ; When Agents Disagree With Themselves — https://arxiv.org/pdf/2602.11619 ; cascada sensible al coste — https://arxiv.org/abs/2606.27457
- [F58] Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools — https://arxiv.org/abs/2405.20362
- [F59] Stanford HAI, «AI on Trial: Legal Models Hallucinate in 1 out of 6 (or More) Benchmarking Queries» — https://hai.stanford.edu/news/ai-trial-legal-models-hallucinate-1-out-6-or-more-benchmarking-queries
- [F60] Correctness is not Faithfulness in RAG Attributions — https://arxiv.org/abs/2412.18004
- [F61] Princeton CITP, «Can AI reduce burdens on courts by automatically verifying citations?» (LePhantomCite) — https://blog.citp.princeton.edu/?p=19171
- [F62] Speculative RAG: Enhancing Retrieval Augmented Generation through Drafting — https://arxiv.org/abs/2407.08223
- [F63] Semantic Caching of Contextual Summaries for Efficient Question-Answering with Language Models — https://arxiv.org/html/2505.11271v1
- [F64] Practical RAG Evaluation: cost-latency-quality trade-offs — https://arxiv.org/pdf/2511.09545 ; Towards Understanding Systems Trade-offs in RAG Model Inference — https://arxiv.org/pdf/2412.11854
- [F65] LawNext, «Vals AI's latest benchmark finds legal and general AI now outperform lawyers in legal research accuracy» — https://www.lawnext.com/2025/10/vals-ais-latest-benchmark-finds-legal-and-general-ai-now-outperform-lawyers-in-legal-research-accuracy.html ; informe: https://www.vals.ai/industry-reports/vlair-10-14-25
- [F66] LegalBench-RAG: A Benchmark for Retrieval-Augmented Generation in the Legal Domain — https://arxiv.org/abs/2408.10343
- [F67] LexRAG: Benchmarking Retrieval-Augmented Generation in Multi-Turn Legal Consultation Conversation — https://arxiv.org/abs/2502.20640
- [F68] Mind the Gap: A Systematic Review and Benchmark of Spanish-Language Legal Question Answering in Latin America — https://icml.cc/virtual/2026/80586
- [F69] Do Large Language Models Know Colombian Law? A Reliability Benchmark for the Colombian Legal System — https://arxiv.org/abs/2610.03639
- [F70] Large Legal Fictions: Profiling Legal Hallucinations in Large Language Models — https://arxiv.org/abs/2401.01301
- [F71] HalluHard: A Hard Multi-Turn Hallucination Benchmark — https://arxiv.org/html/2602.01031v1
- [F72] Citation Grounding Measures the Oracle: Graph Coverage Determines Reported LLM Hallucination Rates in Law — https://arxiv.org/pdf/2606.00898
- [F73] Base de datos de casos con alucinaciones de IA (Charlotin), vía: https://library.law.unc.edu/2026/06/handling-hallucinations-a-reflection/ y https://msba.org/site/content/News-and-Publications/News/General-News/Confronting_the_Hard%20Numbers_Behind_Lawyers_AI_and_Phantom_Precedents.aspx
- [F74] AI-Powered Lawyering: AI Reasoning Models, Retrieval Augmented Generation, and the Future of Legal Practice — https://repository.law.umich.edu/facarticles/3173

### Huecos que conviene conocer

- No hay benchmark público de recuperación ni de QA en derecho peruano; ninguna cifra de embeddings o rerankers citada está medida en español jurídico.
- No hay cifras publicadas de TensorRT/ONNX para bge-reranker-v2-m3 en GPU de consumo, ni latencias de los rerankers por API desde Sudamérica.
- No hay estudio revisado por pares sobre sensibilidad al orden de documentos en los modelos Claude actuales.
- No hay presupuesto de latencia por etapas publicado por un sistema RAG de producción con autoridad.
- Las cifras de Vals AI se leyeron en la cobertura de LawNext, no en el informe original.
- No verifiqué en fuente oficial nada relativo a los productos de OpenAI que aparecen en la línea base.
