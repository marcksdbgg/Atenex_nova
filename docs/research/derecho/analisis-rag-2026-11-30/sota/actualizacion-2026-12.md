# Actualización del estado del arte (diciembre de 2026): cuándo el RAG añade a un modelo que razona

**Estado.** `Verified` en las cifras marcadas [V] y [M]; `Planned` en el diseño de E3 (§4), cuyas ganancias son estimaciones [E] hasta medirlas.
**Corte.** 2026-12-15. Actualiza y corrige [`informe-sota.md`](informe-sota.md) (corte 2026-11-30) y [`revision-fuentes.md`](revision-fuentes.md); no repite lo que ya está allí salvo para corregirlo. Las fuentes nuevas van numeradas [A1]…[A40]; las del informe anterior se citan como [F1]…[F74].
**Alcance.** Solo investigación documental y análisis sin coste de datos ya existentes en `experimentos/` y `forense/`. No se hizo ninguna llamada facturada a APIs de LLM ni se tocó otro archivo.

Etiquetas:

- **[V]** cifra leída en la fuente primaria (HTML o PDF de arXiv, ACL Anthology, actas, documentación oficial) durante esta revisión. Si solo se leyó el resumen, se indica «resumen».
- **[S]** cifra de una fuente secundaria o de un fragmento de buscador; hay que abrir la primaria antes de citarla fuera.
- **[NV]** no verificada.
- **[M]** medida en los datos propios del proyecto (archivo indicado), recalculada en esta revisión sin llamadas a la API.
- **[E]** estimación propia (aritmética sobre cifras [V] o [M]).

---

## 0. Resumen en diez líneas

1. **La literatura de 2025-2026 coincide en un patrón:** el contexto recuperado aporta en proporción al **hueco de conocimiento** del modelo. Con el pasaje correcto dado a mano, los modelos razonadores de frontera suben de 50–66 % a 83–89 % en el examen de abogacía coreano (+23 a +33 pp) [V, A1]. Pero con recuperación real y un modelo fuerte que ya acierta mucho, el efecto neto es nulo o negativo: DeepSeek-R1 en MedQA **baja** de 89,5 % a 85,6 % con RAG (p = 0,0002) [V, A3]; GPT-4 con MedRAG **baja** 1–3 pp en los tres subconjuntos de examen de MIRAGE [V, A5]; o3 sube +2 pp no significativos en radiología [V, A4].
2. **Atenex está en el peor régimen para que el RAG añada:** base 94,8 %, techo ~97,6–98,3 %, es decir, **6–7 ítems recuperables de 212**.
3. **La recuperación dentro del razonamiento** (Search-o1, Search-R1 y sucesores) gana sobre el RAG de una pasada en multi-salto y ciencia: +5,5 pp en GPQA para QwQ-32B [V, A2]. Pero el RAG simple **daña** al razonador en tareas donde el modelo ya sabe: −8,9 pp en LiveCodeBench [V, A2]. Además, los modelos que razonan **sobre-buscan** [V, A6]. Nada de esto se ha medido con modelos de frontera en exámenes jurídicos.
4. **Votar o promediar modelos fuertes da poco.** La votación de 12 modelos empata con el mejor modelo (88,0 % frente a 88,3 %); el mejor comité de 4, elegido a posteriori, gana +1,1 pp a 3,1× el coste [V, A9]. La autoconsistencia en modelos fuertes da +0,4 a +1,6 pp [V resumen, A10].
5. **Lo nuevo y decisivo sale de los datos propios [M].** La recuperación sin razonamiento (ATX) acierta 6 de los 11 errores de Sonnet con razonamiento (E1). La cota oráculo E1 ∨ ATX es 207/212 (97,6 %). Un voto simple E1 + Opus (E2) + ATX daría 205/212 (96,7 %; +4/−0 frente a E1; p = 0,125), y eso **sin haber pagado una sola llamada nueva**. Es un análisis *post hoc* sobre el conjunto de prueba: sirve de hipótesis, no de resultado.
6. **Implicación de diseño:** el RAG añade a un razonador cuando actúa como **segunda opinión independiente con arbitraje**, no cuando sustituye al razonamiento a libro cerrado ni cuando se le pide «revisar» el borrador. «Return or Revise?» encuentra que elegir entre el borrador y la respuesta RAG rinde más que revisar [V resumen, A8].
7. **Recuperación:** desde el 30-11 no hay cambios que alteren el diseño. Lo único que mueve los 11 casos «a miles de puestos» es el **índice estructural norma + artículo alimentado por las citas que propone el propio modelo**. Ya existe (E4: 56 normas, 10 689 artículos) y contiene los artículos base de 3 de los 11 errores de E1 [M].
8. **Reranking razonador (Rank1 y similares):** se discute que el razonamiento ayude (Rank0 ≥ Rank1) [V resumen, A18]. No compensa su coste aquí.
9. **Contexto largo:** con 1 M de tokens a precio estándar en Sonnet y Opus 5.5 [V, A25], meter el Código Civil entero (~230 k tokens [M]) es viable en coste con caché. La evidencia de que supere al RAG es mixta y casi toda con modelos pequeños o textos no jurídicos [V, A12–A14]. Queda como exploratorio.
10. **Juicio estadístico:** con 212 ítems pareados, superar 94,8 % con p < 0,05 (McNemar exacto, bilateral) exige **≥6 arreglos con 0 roturas (≥97,6 %) o ≥8 con 1 (≥98,1 %)**. En escenarios realistas la potencia está entre 1 % y 30 % [E, §4.4]. **No es plausible demostrar superioridad sobre 94,8 % solo con estos 212 ítems.** Hay que ampliar el conjunto de prueba y registrar de antemano un contraste primario único.

---

## 1. Correcciones y matices al informe del 30-11 (además de los 19 de `revision-fuentes.md`)

| # | Afirmación previa | Corrección | Fuente |
|---|---|---|---|
| C1 | MedRAG: «hasta +18 % sobre CoT en seis LLM y lleva a GPT-3.5 y Mixtral al nivel de GPT-4» (revisión, §4) | Es cierto en la media de MIRAGE (GPT-4: 73,44 → 79,97 %), pero **toda la ganancia de GPT-4 viene de PubMedQA\* (+31 pp) y BioASQ (+8,3 pp)**, conjuntos cuyas preguntas dependen de un resumen científico. En los tres conjuntos **de examen**, MedRAG **empeora** a GPT-4: MMLU-Med 89,44 → 87,24; MedQA-US 83,97 → 82,80; MedMCQA 69,88 → 66,65. Es el análogo más cercano a Atenex y apunta en contra del RAG simple con un modelo fuerte | [V, A5] |
| C2 | Recuperación por alternativa como palanca para opción múltiple (§3) | MedRAG recomienda explícitamente **no** pasar las alternativas a la recuperación. Lo hace por la eficacia medida, no por un principio. Con F33 corregido (+0,7 a +4,8 pp en modelos de 1–7 B y nada en Derecho), el respaldo externo de la consulta por alternativa queda en **débil o contrario**. La forense ya lo midió en casa: no recupera más de 1 de las 11 bases | [V, A5]; [V, F33]; [M, `diagnostico-y-plan.md` §1.3] |
| C3 | Objetivo honesto de «paridad 92–95 %» (§11) | Superado a libro cerrado: Sonnet `high` 94,8 % y Opus `medium` 96,2 % [M]. El listón de E3 es 94,8 % y el techo, 97,6–98,3 %. Las ganancias [E] de §7 (+5 pp con dos canales) se calcularon contra una base sin razonamiento y **ya no aplican** | [M, `experimentos/README.md`] |
| C4 | «El margen de Bar Exam QA (+13 pp con el pasaje base) muestra que el RAG puede superar al modelo» (revisión, corrección 5) | Se mantiene, pero hay que acotarlo: el margen es proporcional al hueco de conocimiento. KCL lo confirma con razonadores de frontera (+23 a +33 pp con precedentes oráculo) **partiendo de 50–66 %**. A 94,8 %, el margen máximo es el techo menos la base (≈3 pp), no +13 | [V, A1]; [V, F30] |
| C5 | Latencia objetivo de 5–7 s (§9, §12) | Con razonamiento, la generación sola tarda 4,6–11,0 s (mediana 9,8 s, n = 5) [M]. Artificial Analysis da a Sonnet 5.5 en `high` 10,16 s hasta el primer token de respuesta [V, revisión]. Cualquier diseño de E3 con razonamiento parte de ~10 s | [M]; revisión-fuentes §1 |
| C6 | «Haiku 5.5 sin recargo de contexto largo hasta 100 k» | Correcto, y hay que añadir que **Sonnet 5.5 y Opus 5.5 cobran el contexto de 1 M a precio estándar**, y que caché y lotes se acumulan. Es lo que hace viable en coste la variante de contexto largo por norma (§3.7) | [V, A25] |
| C7 | Opus 5.5: esfuerzo por defecto `medium` | Confirmado. E2 se midió con `medium`; Opus `high` está sin medir. El pensamiento adaptativo intercala razonamiento entre llamadas a herramientas sin cabecera beta, los bloques de pensamiento de turnos anteriores se facturan como entrada en modelos 4.6 y posteriores, y cambiar el esfuerzo invalida la caché | [V, A26] |

---

## 2. Lo que dicen los datos propios (sin coste, recalculado en esta revisión)

Archivos: `experimentos/scores-closed-book.json`, `forense/master.json`, `forense/classification58.json`, `experimentos/e3/runs/*/prompts.json`, `experimentos/e4/index_texts.json`. Todo es *post hoc* sobre la mitad de prueba (212). Sirve para formular hipótesis y elegir variantes, no para afirmar ganancias.

### 2.1 Combinaciones de respuestas ya pagadas [M]

| regla (sobre los 212) | aciertos | exactitud | frente a E1 (arregla / rompe) | McNemar exacto |
|---|---|---|---|---|
| E1: Sonnet `high`, sin RAG | 201 | 94,8 % | — | — |
| E2: Opus `medium`, sin RAG | 204 | 96,2 % | +6 / −3 | p = 0,51 |
| ATX: RAG sin razonamiento | 187 | 88,2 % | +6 / −20 | p = 0,009 |
| oráculo E1 ∨ ATX | 207 | 97,6 % | +6 / −0 | 0,031 |
| oráculo E1 ∨ E2 ∨ ATX | 210 | 99,1 % | +9 / −0 | 0,004 |
| voto E1, E2, ATX (empate → E2) | **205** | **96,7 %** | +4 / −0 | 0,125 |
| E1 si E1 = ATX; si no, E2 | 205 | 96,7 % | +4 / −0 | 0,125 |
| E1 si E1 = E2; si no, ATX | 205 | 96,7 % | +4 / −0 | 0,125 |

Lecturas:

- **Opus solo no se distingue de Sonnet `high`** (p = 0,51).
- **Frente a Opus solo, el voto con RAG gana un único ítem** (205 frente a 204: +3/−2). La aportación neta del RAG es pequeña aun en el mejor caso observado.
- **Cuando E1 y E2 discrepan (10 ítems), ATX acierta 7**, más que E1 (3) y que E2 (6). Cuando los tres coinciden (180 ítems), aciertan 178 (98,9 %).
  - Es la señal más útil para el diseño: **la evidencia sirve de desempate**, no de respuesta principal.
- Las tres reglas de 96,7 % se eligieron mirando la clave. Cualquier regla de E3 tiene que fijarse **antes** de ver los resultados de prueba.

### 2.2 Anatomía de los 11 errores de E1 [M]

- **6** los acierta ATX: la evidencia, sin razonar, ya contenía la regla.
- **3** son fallos de recuperación del benchmark: CP 444 fuera del pool, DL 1106 art. 3 + Ley 28306 fuera del pool, CC 1972 cortado. **Los tres artículos están en el índice estructural de E4** (comprobado: `CP/444`, `CC/1972` y la norma `DL1106` existen).
- **1** es de generador con la base en el paquete (CP 151-A).
- **1** tiene clave discutible (jnj-2024-conv001-P1-Q22; todos los sistemas eligen D).
- 7 de los 11 son de JNJ 2024.

Cota razonable de un RAG con razonamiento perfecto: 201 + 6 + 3 + 1 = 211. Cota realista: el techo del proyecto, 207–208 (97,6–98,1 %). **Margen útil: 6–7 ítems.**

### 2.3 Tamaños medidos para el coste [M]

| entrada | tokens [M/E] |
|---|---|
| E1 (pregunta sin evidencia) | entrada media 452; salida media 966 (pensamiento 426); coste real en lote USD 0,0053/ítem |
| E2 (Opus) | entrada 452; salida 964 (pensamiento 387); USD 0,0105/ítem en lote |
| E3-A (paquete de 24 k, ya preparado) | ~22 700 tokens de prompt (72 771 caracteres ÷ 3,2) [E] |
| E3-B (artículos estructurales + 12 k) | ~13 500 tokens (43 184 caracteres ÷ 3,2) [E] |
| Código Civil completo (índice de E4) | ~227 000 tokens; CPP ~199 k; CP ~158 k; las 56 normas ~2,46 M [E] |

La conversión de caracteres a tokens es aproximada: el tokenizador de los modelos 4.7 y posteriores produce ~30 % más tokens que el anterior [V, A25]. Hay que contar con `count_tokens` antes de lanzar.

---

## 3. Estado del arte por componente

### 3.0 Tabla resumen

| Componente | Técnica | Cifra clave (fuente, etiqueta) | Condición en que aplica | Coste | Aplicabilidad a E3 (base 94,8 %, margen ≤3–3,5 pp) |
|---|---|---|---|---|---|
| 1. RAG con razonadores | RAG de una pasada a un LRM | MedQA: R1 89,5 → 85,6 % (p = 0,0002); o3-mini-high 78,2 → 76,5 % (n. s.) [V, A3]. Radiología: R1 82 → 79 %; o3 86 → 88 % con RaR (n. s.) [V, A4]. Código: QwQ-32B −8,9 pp en LiveCodeBench [V, A2] | Modelo fuerte que ya sabe; corpus genérico; sin reranker | +contexto (×10–50 de entrada) | **Riesgo de restar.** Solo como canal independiente |
| 1 | Búsqueda dentro del razonamiento (Search-o1) | GPQA 58,1 → 63,6 (QwQ-32B; RAG simple 58,6); multi-salto 2Wiki EM 34,4 → 58,0 [V, A2] | Hueco de conocimiento grande; multi-salto | 2–4 rondas; ×2–4 tokens | Débil: el examen es de un salto y el modelo ya sabe |
| 1 | Agentes de búsqueda con RL (Search-R1, R1-Searcher++, Agentic-R…) | +2 a +3 puntos sobre la segunda mejor línea base [S, A21]; R1-Searcher++ empata con R1-Searcher en media (45,3 frente a 45,6) con menos búsquedas [S, A20] | Requiere entrenar el modelo | Entrenamiento | No aplicable con API cerrada |
| 1 | Investigación jurídica agéntica | Legal Research Bench: el mejor (Opus 4.8) acierta 42,9 % en todo; **más turnos, llamadas y coste no predicen más acierto** [V resumen, A11]. L-MARS: +0,7 pp en Bar Exam QA [V, F42] | Investigación abierta, EE. UU. | Decenas de llamadas | Confirma que no hay que esperar ganancias de «más agente» |
| 1 | Sobre-búsqueda en razonadores | o4-mini: más esfuerzo sube el acierto (74,1 → 74,6) y baja la abstención (46,6 → 45,4); tokens por acierto ×2,9 [V, A6] | Herramienta de búsqueda libre | ×2–3 tokens | Limitar a ≤2 llamadas y forzar la letra |
| 2. Paramétrico + contexto | Consolidación con procedencia (Astute RAG) | +1,6 a +2,9 pp sobre la mejor línea base; cerca de «sin RAG» en el peor caso [V, revisión] | Recuperación ruidosa | 2–3 llamadas | Base del contrato v3; el caso medio gana poco |
| 2 | Elegir entre el borrador y RAG, o revisar | Elegir entre borrador y RAG: +2 (Llama) y +4 (OLMo) sobre el mejor solo; añadir la revisión como tercera opción **no** suma; la política aprendida aplica 38–46 % de revisiones dañinas [V resumen, A8] | Dominio abierto; modelos abiertos | 2 llamadas + selector | **Directa:** canal RAG independiente + selector, no «revisa tu borrador» |
| 2 | Abstención / suficiencia | Pensar baja la abstención correcta 14 pp de media en 8 de 13 modelos; el RAG iterativo la baja en 30 de 40 configuraciones; la exactitud apenas cambia (68,5 → 69,3 %) [V resumen, A7] | Preguntas sin respuesta | — | En examen forzado: prohibir abstenerse de la letra (ya en v3) |
| 2 | RL contra interferencia del contexto (Knowledgeable-R1, FaithfulRAG) | +8,4 % en ConflictQA; +17 % en contrafactual [S, A19] | Entrenamiento | — | No aplicable; confirma que la interferencia existe |
| 3. Opción múltiple | Oráculo de evidencia | KCL-MCQA: Sonnet 4.5 54,9 → 85,2; GPT-5 53,9 → 84,2; o3 50,2 → 83,4; Gemini 2.5 Pro 66,1 → 89,3 [V, A1] | Pasajes **oráculo**, base baja | — | Techo teórico; aquí el hueco es de ~3 pp |
| 3 | MedRAG en subconjuntos de examen | GPT-4: −1,2 a −3,2 pp [V, A5] | Recuperación por pregunta, 32 fragmentos | +contexto | Expectativa realista para un modelo fuerte: ≈0 |
| 3 | Votación de modelos | 12 modelos: 88,0 % frente a 88,3 % del mejor (p = 0,47); mejor comité de 4: +1,1 pp a 3,1× coste, elegido a posteriori [V, A9] | Modelos de frontera, exámenes médicos | ×3–10 | Útil solo con **diversidad de información** (cerrado ∥ RAG), §2.1 |
| 3 | Autoconsistencia | +0,4 (HotpotQA) y +1,6 (MATH-500) en Gemini 2.5; meseta temprana [V resumen, A10]. DeepConf: menos tokens con igual o mejor acierto [S, A27] | Modelos fuertes | ×k | Baja: los errores de E1 son sistemáticos, no de muestreo |
| 3 | Contaminación | Los modelos más fuertes reconstruyen ~1 de cada 4 preguntas a partir de las alternativas; sin alternativas, de 82,3 % a 50,9 % [V, A9] | Exámenes publicados | — | Parte del 94,8 % puede ser memoria del examen; hace falta un conjunto inédito |
| 4. Recuperación | Índice estructural norma + artículo con citas propuestas por el modelo | Sin cifra externa; GPT-5.4 cita la norma correcta en 90,3 % a libro cerrado en derecho colombiano [V, revisión] | El modelo conoce la norma aplicable | ~0 (búsqueda exacta) | **Alta:** única vía para las 11 bases lejanas; ya construido (E4) |
| 4 | Embeddings multilingües | Sin cambios materiales: Qwen3-Embedding-8B 70,6 en MMTEB v2; afirmaciones de modelos nuevos sin verificar [S, A29] | — | Reindexar | Fuera del alcance de E3 |
| 4 | Recuperación de razonamiento (BRIGHT) | Líderes del tablero: sistemas afinados en conjunto (DIVER, BGE-Reasoner) [S, A24] | Consultas que exigen inferencia | Alto | Indirecta: el borrador del modelo hace ese papel |
| 5. Reranking | Rerankers razonadores (Rank1) | Hasta ×2 de nDCG@10 en BRIGHT [S, A17]; pero Rank0 (sin razonar) ≥ Rank1 y quitar el razonamiento mejora [V resumen, A18] | Pasajes de razonamiento | ×10–100 de latencia | No; corregir antes el reranker que expulsa la base (forense) |
| 6. Troceado | Grafos (GraphRAG, LightRAG) en derecho | Victorias de LightRAG con juez LLM en contratos [S, A33]; sin estudio independiente de QA normativo | — | Indexado caro | No para E3 |
| 7. Contexto largo | LC frente a RAG | LaRA: «no hay bala de plata» [V resumen, A12]; LC 73,1 % frente a 65,4 % a 26× tokens (modelos pequeños) [V resumen, A13] | Documento conocido y acotado | 100–400 k tokens/ítem | Exploratorio: Código Civil ~227 k cabe [M] |
| 8. Benchmarks en español | MexRegQA | Con evidencia completa, 11 modelos 95–98/98; sin evidencia, −63 a −81 pp [V resumen, A16] | QA regulatorio con evidencia dada | — | Confirma el techo con evidencia perfecta, no con recuperación |
| 9. Latencia | Canales paralelos + salida temprana | Sin cifra publicada para este patrón [NV]; E1 tarda 9,8 s de mediana [M] | — | ×2 llamadas, latencia = máx. | Sí: cerrado ∥ RAG en t = 0 |

### 3.1 RAG con modelos razonadores y cómputo en inferencia

**Qué es estado del arte.**

- **Prompting agéntico sobre un razonador** (Search-o1, EMNLP 2025): el modelo emite consultas dentro de su cadena de pensamiento y un módulo «Reason-in-Documents» condensa los documentos antes de reinyectarlos [V, A2].
- **Agentes de búsqueda con RL**: Search-R1, R1-Searcher, ReSearch y, en 2026, Agentic-R (recuperadores entrenados para agentes de varios turnos), SearchArt y MaxSail [S, A21]. Requieren afinar pesos. Con Claude por API, lo equivalente es el **pensamiento adaptativo con herramientas propias**, que intercala razonamiento entre llamadas sin cabecera beta [V, A26].

**Evidencia de cuándo ayuda y cuándo daña.**

| Estudio | Modelo | Sin recuperación | Con recuperación | Lectura |
|---|---|---|---|---|
| Search-o1, GPQA [V, A2] | QwQ-32B | 58,1 | RAG 58,6; agéntico 61,6; Search-o1 63,6 | El RAG de una pasada no aporta; la búsqueda dentro del razonamiento, +5,5 |
| Search-o1, LiveCodeBench [V, A2] | QwQ-32B | 33,0 | RAG 24,1; Search-o1 33,0 | El RAG simple **resta 8,9** cuando el modelo ya sabe |
| Search-o1, AIME24 [V, A2] | QwQ-32B | 53,3 | RAG 50,0 | Resta 3,3 |
| He et al. 2026, MedQA (1 000 ítems) [V, A3] | DeepSeek-R1 | 89,5 % | 85,6 % (p = 0,0002) | El RAG ingenuo (sin reranker, top 7) **resta** a un razonador fuerte |
| ídem [V, A3] | o3-mini-high | 78,2 % | 76,5 % (p = 0,18) | No suma |
| RaR, radiología (104) [V, A4] | DeepSeek-R1 | 82 % | 79 % (RAG); 80 % (RaR) | Resta o empata |
| ídem [V, A4] | o3 / GPT-5 | 86 / 82 % | 88 / 88 % (RaR) | +2 / +6, no significativos (p de GPT-5 ≈ 0,08) |
| ídem, media de todos los modelos evaluados [V, A4] | varios (0,5 B a >200 B) | 67 % | 75 % (RaR; p = 1,1 × 10⁻⁷) | La ganancia se concentra en modelos pequeños y medianos; los >200 B «se benefician menos» |
| KCL-MCQA (oráculo) [V, A1] | 9 razonadores | 40,9–66,1 % | 72,4–89,3 % | Con evidencia perfecta y un hueco grande, +23 a +35 pp |
| LRAGE, Bar Exam QA [S, A22] | Llama-3.1-8B | 47,0 | BM25 41,0; agéntico 47,9 | El RAG simple resta; el agéntico empata |

**Regla que se desprende [E]:** ganancia ≈ (probabilidad de que la evidencia contenga la regla que el modelo no sabe) × (probabilidad de que el modelo la use) − (probabilidad de que la evidencia arrastre una respuesta que el modelo sabía). Con el modelo al 94,8 %, el primer término actúa sobre ~11 ítems y el último sobre ~201. **Basta un 1 % de arrastre (2 ítems) para anular la mitad de lo recuperable.** Es lo que pasó en ATX sin razonamiento: arregló 16 y rompió 15 frente a Sonnet sin razonar [M, diagnóstico §1].

**Sobre-búsqueda.** El estudio de Apple y Duke (EACL 2026) muestra que la búsqueda mejora el acierto en preguntas con respuesta pero empeora la abstención, y que la sobre-búsqueda es mayor en los modelos razonadores, en los sistemas de investigación profunda y con recuperación ruidosa. Deep Research llega a 38,9 k tokens por acierto, 221× la configuración base [V, A6]. Para E3: si se deja la herramienta libre, Sonnet buscará en ítems que ya sabe y añadirá contexto que puede arrastrarle. Hay que acotar a 1–2 llamadas y medir el arrastre.

**Investigación jurídica agéntica.** En Legal Research Bench (413 preguntas de EE. UU., 13 modelos de frontera), el mejor modelo acierta 42,9 % con la corrección completa exigida, y **ni más turnos, ni más llamadas, ni más coste predicen más acierto** [V resumen, A11]. Coincide con L-MARS (+0,7 pp en Bar Exam QA) [V, F42] y con «Is Agentic RAG worth it?» [V, F32].

**Aplicabilidad.** Baja como variante principal. Media como variante con herramientas acotadas: `get_article(norma, número)` determinista más una `search` limitada, porque la herramienta de artículo permite que el modelo traiga la regla exacta que ya intuye. Es el mecanismo de los chats que aciertan las bases lejanas: citan CC 927, CP 386… [M, diagnóstico §1.3].

### 3.2 Integración de conocimiento paramétrico y contextual

**Estado del arte.**

- **Consolidación con procedencia** (Astute RAG): +1,6 a +2,9 pp sobre la mejor línea base [V, revisión].
- **Modelado de conflictos por hechos** (FaithfulRAG) [S, A28].
- **RL para resistir el contexto engañoso** (Knowledgeable-R1: +8,4 % en ConflictQA, +17 % en contrafactual, según la versión) [S, A19].
- **Fidelidad situada** («To Trust or Not to Trust?», 2024).
- Ninguno se ha evaluado con Claude 5.x ni en derecho [NV].

**El hallazgo nuevo más útil para E3** es «Return or Revise?» (septiembre de 2026; 25 870 preguntas abiertas; Llama y OLMo):

- **elegir entre el borrador y una respuesta RAG generada sin ver el borrador** rinde unos 2 puntos más (Llama) y 4 (OLMo) que la mejor opción sola;
- añadir la «revisión del borrador con evidencia» como tercera opción **no suma de forma significativa**;
- la política aprendida para decidir cuándo revisar cierra más de un tercio del hueco con el oráculo, pero todavía aplica entre 38 % y 46 % de las revisiones dañinas [V resumen, A8].

Traducción a Atenex [E]:

- Mantener **dos canales independientes**: libro cerrado (E1) y RAG.
- Decidir con un **árbitro**.
- No pedir al canal RAG que «revise» la letra del borrador: lo anclaría.
- Usar el borrador solo para **proponer artículos que buscar**. Es lo que hace la variante B de `e3.py`, que no muestra la letra.

**Contexto como pista frente a contexto como autoridad.** No encontré un estudio controlado que compare las dos instrucciones con un modelo de frontera [NV]. La evidencia indirecta:

- ClashEval: Claude es el menos dócil al contexto perturbado [V, revisión];
- la forense propia: el contrato v2 «solo según los pasajes» causó 9 de los 15 ítems perdidos frente a Sonnet solo, 3 por abstención y 6 por literalismo [M];
- MexRegQA: con evidencia completa, los 11 modelos aciertan 95–98/98, y sin evidencia, en un prompt que permite abstenerse, caen entre 63 y 81 pp [V resumen, A16]. Con permiso para abstenerse, el contexto se vuelve autoridad exclusiva.

El contrato v3 de `e3.py` ya hace lo que esto sugiere:

- usar el conocimiento propio;
- dar prioridad al texto oficial **solo si es aplicable y está vigente**;
- no abstenerse nunca;
- marcar la procedencia: `[aN]`, `[pN]`, `[conocimiento propio]`.

**Abstención.** DeclineCraft (27 LLM): activar el pensamiento **baja** la tasa de abstención correcta en 8 de 13 modelos, 14 pp de media, y la iteración de RAG la baja en 30 de 40 configuraciones sin mejorar la exactitud (68,5 → 69,3 %) [V resumen, A7]. En examen de respuesta forzada no importa; en producción sí, porque el razonamiento más el RAG iterativo producirá menos «no consta».

### 3.3 RAG para opción múltiple y exámenes

- **MIRAGE/MedRAG y sucesores.**
  - El trabajo original sigue siendo la referencia: 7 663 preguntas; recuperación solo con la pregunta, sin alternativas; curva log-lineal hasta 32 fragmentos y caída después; patrón en U por la posición del fragmento correcto [V, A5].
  - Los sucesores de 2025-2026 (RGAR, SEMA-RAG, i-MedRAG) informan +3 pp o menos sobre MedRAG con modelos medianos [S]. No encontré ninguno que mida un razonador de frontera **con y sin** RAG en MIRAGE [NV].
- **Evidencia por alternativa y eliminación.**
  - Hay métodos de 2026 que extraen evidencia específica por alternativa y aplican eliminación (AACL 2026; MedJudgeRAG) [NV, A34]. No vi cifras con modelos fuertes.
  - Con la corrección C2, la consulta por alternativa no tiene hoy respaldo para un modelo de frontera.
- **Votación y árbitros.** Ver la tabla (A9, A10). La lección es que **votar modelos que comparten la misma información aporta poco**, porque sus errores están correlacionados: el estudio de bioingeniería lo atribuye a errores parecidos entre modelos fuertes [S, A9]. Lo que sí aporta, según §2.1, es votar entre canales **con información distinta** (cerrado frente a evidencia).
- **Benchmarks jurídicos de examen.**
  - KCL: los errores sin precedentes reflejan «en gran medida conocimiento ausente» [V, A1].
  - TUSI (persa): la recuperación estructural sube un examen de 33,0 % a 37,7 % [S, A23].
  - En el examen de abogacía coreano con RAG agéntico, el RAG ingenuo funciona bien con el modelo adecuado y su eficacia depende del modelo [S].

### 3.4 Recuperación

Sin cambios que alteren E3 desde el 30-11:

- **Embeddings.** Las tablas de MMTEB de noviembre de 2026 aún sitúan Qwen3-Embedding-8B (70,6) arriba entre los abiertos verificables. Hay modelos nuevos autodeclarados (p. ej., harrier-oss-v1-27b, 74,27) sin verificar [S, A29]. Sigue sin haber cifras en español jurídico.
- **Recuperación dispersa aprendida, interacción tardía, BM25 con analizador español y fusión.** Nada nuevo verificado. Las recomendaciones de F20, F25 y F26 siguen [S].
- **Recuperación «razonadora».** En BRIGHT lideran sistemas afinados en conjunto. Una reproducción con BM25, reescritura con Haiku 5.5 y reranking listwise llega a 39,5 nDCG@10 [S, A24]. En Atenex, el **borrador a libro cerrado de Sonnet** cumple la función de «consulta razonada» sin coste extra, porque ya se genera.
- **Índice estructural (norma + artículo).** En COLIEE 2025 ganó un *pipeline* de prerrecuperación, reranking y LLM de decisión, no la generación de números de artículo [S, A32]. Para Atenex, la palanca es otra: el modelo **ya sabe** citar la norma (los chats lo hacen; GPT-5.4 acierta la norma en 90,3 % en derecho colombiano [V, revisión]). Hay que convertir esa cita en texto oficial por búsqueda exacta. Es «generar y luego recuperar» (GenRead + búsqueda exacta), con riesgo bajo porque el texto lo pone el índice, no el modelo.

### 3.5 Reranking

- **Cross-encoders frente a rerankers LLM.** Sigue igual que en el informe: Qwen3-Reranker-4B con MMTEB-R 72,74 [V, F13]; jina-reranker-v3 [V, F35].
- **Rerankers que razonan.**
  - Rank1 (COLM 2025) duplica nDCG@10 en algunos dominios de BRIGHT [S, A17].
  - Pero Jedidi et al. muestran que el mismo modelo **sin** razonamiento (Rank0) iguala o supera a Rank1, y que desactivar el razonamiento mejora el resultado, porque el razonamiento polariza las puntuaciones [V resumen, A18].
- **Para E3:** la forense ya mostró que el problema del reranker es otro: puntúa contra el prompt entero y expulsa la base en 7 casos [M]. La variante B lo esquiva recortando el paquete y anteponiendo los artículos estructurales.

### 3.6 Troceado e ingesta jurídica

- Nada nuevo con evidencia controlada desde StrucChunk [V, F1] y Contextual Retrieval [V, F3].
- Para grafos (GraphRAG, LightRAG, LegalGraphRAG, LEGO), la evidencia jurídica sigue siendo de victorias con juez LLM sobre contratos o de casos propios, sin QA normativo independiente [S, A33].
- Para E3 no hace falta reindexar. El **12,4 % de pasajes con palabras pegadas** [M] afecta al índice estructural: `Artículo2.-` aparece pegado en `index_texts.json`. Conviene limpiarlo antes de servir artículos al generador.

### 3.7 Contexto largo frente a RAG

**Evidencia.**

- LaRA (ICML 2025) concluye que no hay «bala de plata» y que la elección depende del modelo, la longitud, la tarea y el tipo de texto [V resumen, A12]. Las cifras de 32 k y 128 k (LC +2,4 pp a 32 k; RAG +3,68 pp a 128 k) son [S].
- «Token Tax» (junio de 2026): LC 73,1 % frente a 65,4 % del RAG semántico, a 26× tokens por consulta, con **dos modelos pequeños** [V resumen, A13].
- Pre-Route (mayo de 2026) propone decidir LC o RAG antes de responder usando metadatos [V resumen, A15].
- Ningún estudio mete un código civil completo en 1 M de contexto con un modelo de frontera [NV].

**Lo que lo hace interesante ahora:**

- Sonnet y Opus 5.5 cobran 1 M a precio estándar, y la caché y los lotes se acumulan [V, A25].
- El Código Civil cabe (~227 k tokens [M]).
- Con lectura de caché a USD 0,10/M en Sonnet, 230 k tokens cuestan unos USD 0,023 por ítem, más la escritura inicial (USD 0,58 por norma con TTL de 5 minutos) [E].
- En lotes, la caché no está garantizada. Sin caché, 230 k tokens a USD 1/M cuestan USD 0,23 por ítem [E].

**Riesgos:** context rot con distractores cercanos [S, F46] y la U de posición [V, A5].

**Aplicabilidad:** como variante exploratoria (§4, V5). Es la única que da al razonador **todo** el texto de la norma correcta sin depender de un ranking. Su fallo esperado es la elección de norma y la atención en 200 k.

### 3.8 Benchmarks jurídicos en español y latinoamericanos

- **Nuevos desde el 30-11:** MexRegQA (octubre de 2026; 192 ítems; regulatorio financiero mexicano) [V resumen, A16].
  - Aporta una idea metodológica: **publicar el estado de suficiencia de la evidencia por ítem**. Quitar los ítems con evidencia defectuosa cambió la significación de 14 de 55 comparaciones por pares.
  - Es lo mismo que hace la forense de Atenex con sus cubos.
- **Siguen vigentes:** «Mind the Gap» [V, F68], el benchmark colombiano [V, F69] y SpaLawEx (119 preguntas del examen de abogacía español) [S].
- **Sigue sin existir** un benchmark público peruano [NV].
- Ninguno de estos benchmarks mide RAG frente a libro cerrado con razonadores sobre los mismos ítems. E3 lo haría, y por eso tiene valor publicable aunque el resultado sea nulo.

### 3.9 Latencia con razonamiento

- **Base.** E1 tarda 4,6–11,0 s (mediana 9,8 s) y E2, 8,1–11,8 s (n = 5, API estándar) [M]. El primer token de Sonnet 5.5 en `high` es 10,16 s [V, revisión].
- **Técnicas aplicables sin entrenar:**
  1. **Canales en paralelo en t = 0** (libro cerrado ∥ recuperación + RAG): la latencia es el máximo, no la suma.
  2. **Salida temprana** cuando los canales coinciden, que según §2.1 es el ~85 % de los ítems: árbitro solo en discrepancias.
  3. **Caché del prefijo** (contrato, esquema): 0,05× en lectura; mínimo 512 tokens [V, A25].
  4. `effort` diferenciado: `high` solo en el árbitro.
  5. **Modo rápido** de Opus (2,5× en tokens de salida por segundo; no mejora el primer token; no funciona con lotes) [V, revisión].
- **Speculative RAG** requiere afinar un redactor [V, revisión]; no aplica.
- Un bucle agéntico suma el primer token del pensamiento en cada ronda [E]. Con 2 rondas de Sonnet `high`, la latencia previsible es de 20–30 s [E].

---

## 4. Diseño recomendado de E3

### 4.1 Principios que salen de la evidencia

1. **El canal de libro cerrado con razonamiento es intocable.** Todas las variantes lo incluyen o se comparan contra él. El RAG no debe sustituir al razonamiento [A2, A3, A5].
2. **La evidencia entra como segunda opinión independiente**, sin ver la letra del borrador; el borrador solo propone artículos que buscar [A8].
3. **La evidencia útil es el artículo exacto**, traído por el índice estructural a partir de las citas del modelo y de la pregunta. Los fragmentos del ranking van después y recortados (12 k) [§2.2; M].
4. **La regla de decisión se fija antes de ver la prueba** y se valida en desarrollo [§2.1].
5. **Contraste primario único y conjunto de prueba ampliado**, porque la potencia con 212 ítems es mínima (§4.4).

### 4.2 Variantes, ordenadas por ganancia esperada sobre 94,8 %

Costes por ítem con tokens medidos [M] o estimados [E] (§2.3) y precios oficiales [V, A25]: Sonnet 5.5 2/10, Opus 5.5 4/20 y Haiku 5.5 0,10/0,50 USD por millón de tokens de entrada y salida; lotes al 50 %. Salida supuesta del canal RAG: ~1 300 tokens (E1 mide 966; las citas añaden algo) [E].

| # | Variante | Qué es | Ganancia esperada sobre 94,8 % [E] | Coste por ítem, lote / estándar [E] | Coste en 212 (lote) [E] |
|---|---|---|---|---|---|
| **V1** | **Cascada «dos canales + árbitro»** | E1 (Sonnet `high`, cerrado) ∥ E3-B (Sonnet `high`, artículos estructurales de la pregunta y del borrador + 12 k de fragmentos, contrato v3, sin la letra del borrador). Si coinciden, esa letra. Si discrepan (~10–15 %), árbitro **Opus `high`** con ambas justificaciones y la evidencia | **+1,4 a +2,8 pp** (96,2–97,6 %). Proxy sin coste: 96,7 % con ATX en lugar de E3-B [M] | E1 0,0053 + B 0,020 + árbitro 0,15 × ~0,042 = **~0,031 / ~0,063** | ~6,6 (≈4,2 + 0,9 si se reutiliza E1) |
| **V2** | **Voto de tres canales heterogéneos** | E1 + E2 (Opus `medium`, cerrado) + E3-B; mayoría; empate → E2 | **+0,9 a +2,4 pp** (proxy con ATX: 96,7 %, +4/−0 [M]) | 0,0053 + 0,0105 + 0,020 = **~0,036 / ~0,072** | ~7,6 (≈4,2 si se reutilizan E1 y E2) |
| **V3** | **Sonnet + RAG estructural, una sola llamada** (E3-B tal cual) | Contraste limpio de la pregunta de E3: el mismo modelo, con y sin evidencia | **−1,4 a +1,9 pp**: la literatura apunta a ≈0 con modelos fuertes (A3, A5); los 3 errores con base en el índice y los 6 que ATX acierta dan margen; el arrastre puede comérselo | **~0,020 / ~0,040**, más el borrador (0,0053) | ~4,2 (el borrador de prueba ya existe: E1) |
| **V4** | **Herramientas acotadas con pensamiento intercalado** | Sonnet `high` con `get_article(norma, número)` y `search(consulta)` (máximo 2 llamadas), pensamiento adaptativo; letra forzada | **−1 a +1,9 pp** (A2, A6, A11: más búsqueda no garantiza más acierto) | Varias rondas sin lote: entrada acumulada ~15–35 k y salida ~2–3 k → **~0,05–0,09 estándar** (≈0,03–0,045 si cada ronda va por lotes) | ~11–19 (estándar) |
| **V5** | **Contexto largo por norma** | Haiku elige 1–2 normas; Sonnet `high` recibe la norma o normas completas (≤400 k), cacheadas y con los ítems ordenados por norma | **−2 a +1,4 pp** (A12–A14; context rot) | Lectura de caché ~0,02–0,04 + salida 0,013 ≈ **~0,035–0,055 estándar**, más ~0,6 por escritura de cada norma; sin caché, en lote, ~0,10–0,20 | ~12–20 (estándar con caché) |

Notas:

- **E3-A** (paquete de 24 k, ya preparado en `e3.py`) queda como **ablación de V3** (~USD 0,029 por ítem en lote, ~6,2 en 212). Mide si el paquete del benchmark resta.
- **Opus con RAG-B** (USD ~0,039 por ítem en lote, ~8,3 en 212) solo tiene sentido si el producto va a usar Opus. Su comparador es E2 (96,2 %), no E1. Según §2.1, el RAG solo añadió 1 ítem neto sobre Opus.
- **Recomendación:** V3 + V1 + V2 en lote, con el borrador ya existente. Unos USD 6–7 más el árbitro, dentro del tope de `e3.py` (USD 25). V1 y V2 reutilizan las salidas de E1, E2 y V3, así que su coste marginal es el del árbitro (~USD 0,9). V4 y V5, como mucho, en una submuestra: los ~27 ítems de discrepancia más 30 al azar.
- **Antes de todo, E1-bis** (repetir E1, ~USD 1,1): mide cuántos ítems cambian de letra entre dos ejecuciones del mismo modelo. Si la tasa es del 2–4 % [NV], buena parte de cualquier «+4/−0» puede ser ruido de muestreo.

### 4.3 Protocolo

1. **Desarrollo (119 notariales de 2023):** fijar el prompt del árbitro, el formato de las citas estructurales y la regla de empate. Medir en desarrollo la tasa de discrepancia y el arrastre de V3. Nada se ajusta en la prueba.
2. **Preregistro** antes de lanzar la prueba:
   - un contraste primario, **V1 frente a E1**, McNemar exacto y unilateral si se justifica;
   - secundarios con Holm: V2, V3 y V3 frente a E3-A;
   - métricas secundarias: error de citas (juez de E4), tiempo y coste.
3. **Prueba:** los 212 de la mitad sorteada más **todo lo inédito disponible**, para pasar de ~212 a ~500 ítems:
   - la otra mitad (212), que sirve porque la configuración no se ajusta con ella, aunque su clave esté abierta;
   - el notarial del 01-12-2024 (60);
   - los cuadernillos JNJ 2024 no extraídos (88).
   - E1 y E2 hay que correrlos también en los ítems nuevos (~USD 0,016 por ítem en lote).
4. **Control de contaminación:** comparar la exactitud en ítems publicados con la de ítems inéditos [A9].
5. **Reportar:** diferencia pareada con IC bootstrap; tabla arregla/rompe; latencia p50/p90; coste por ítem; tasa de arrastre (ítems que E1 acierta y el canal RAG falla).

### 4.4 ¿Es plausible superar 94,8 % de forma demostrable con 212 ítems pareados?

**Aritmética del contraste** (McNemar exacto, α = 0,05, base de 201/212) [E, cálculo propio]:

| roturas (E1 acierta y la variante falla) | arreglos mínimos, bilateral | exactitud necesaria | arreglos mínimos, unilateral | exactitud necesaria |
|---|---|---|---|---|
| 0 | 6 | 97,6 % | 5 | 97,2 % |
| 1 | 8 | 98,1 % | 7 | 97,6 % |
| 2 | 10 | 98,6 % | 9 | 98,1 % |
| 3 | 12 | 99,1 % | 10 | 98,1 % |

**Potencia simulada** (20 000 simulaciones; 7 ítems recuperables; probabilidad de arreglo *f* por ítem y de rotura *r* por acierto) [E]:

| escenario | ganancia media | potencia (bilateral) |
|---|---|---|
| f = 0,5, r = 1 % | +0,7 pp | 1 % |
| f = 0,8, r = 1 % | +1,7 pp | 8 % |
| f = 0,9, r = 0,5 % | +2,5 pp | 31 % |
| f = 1,0, r = 0 | +3,3 pp | 100 % |
| 424 ítems, 14 recuperables, f = 0,7, r = 1 % | +2,4 pp | 21 % |

**Juicio:**

- Demostrar superioridad sobre 94,8 % con 212 ítems exige que la variante **alcance el techo (97,6 %) sin romper nada**.
- La mejor combinación observada sin coste, el voto con ATX, se queda en +4/−0 (p = 0,125) **incluso eligiendo la regla mirando la clave**.
- La literatura con modelos fuertes (A3, A4, A5, A9) no da ningún caso de ganancia de esa magnitud con recuperación real.
- **Conclusión: no es plausible demostrarlo con 212 ítems.** Con ~500 ítems y una variante del tipo V1 que arregle ~70 % de lo recuperable rompiendo ≤1 %, la potencia rondaría el 20–35 % [E]. Tampoco es suficiente para prometer un resultado.

**Formulación honesta para E3:**

- **Primario realista:** no inferioridad de V1 o V3 frente a E1 (margen −2 pp), con superioridad como hipótesis secundaria.
- **Afirmación defendible si sale bien:**
  - «el RAG con razonamiento iguala o mejora al modelo solo en la letra (estimación puntual de +x pp, IC [·;·]);
  - reduce el error de cita 1,8–4× frente a los chats (E4);
  - aporta el texto oficial vigente».
- **Lo que haría el RAG claramente superior** no está en este banco de exámenes. Está en las **normas posteriores al corte** (junio de 2026), donde la literatura da 2–3× [V, F11; V, F42 con matices]. Si se quiere un resultado de superioridad demostrable, el experimento siguiente debe ser ese, con 60–100 ítems sobre normas de El Peruano del segundo semestre de 2026.

---

## 5. Huecos que siguen abiertos

- **No hay ningún estudio publicado que mida un modelo de frontera con razonamiento, con y sin RAG sobre corpus propio, en exámenes jurídicos**, ni en inglés ni en español [NV]. E3 sería la primera medición de ese tipo que conozco.
- No hay comparaciones controladas de «contexto como pista» frente a «contexto como autoridad» con Claude 5.x.
- No hay cifras de estabilidad entre ejecuciones de Sonnet y Opus 5.5 con pensamiento adaptativo en preguntas de opción múltiple. E1-bis lo mediría.
- Las cifras de A6, A7, A8, A11, A12, A13, A15, A16 y A18 se leyeron en el resumen o en partes del texto, no en las tablas completas, salvo donde se indica. Las de A17, A19–A24, A27–A29, A32 y A33 son secundarias.

---

## Fuentes

Nuevas en esta actualización:

- [A1] Korean Canonical Legal Benchmark (KCL): Toward Knowledge-Independent Evaluation of LLMs' Legal Reasoning Capabilities — https://arxiv.org/html/2512.24572v2 (tabla 2 leída) [V]
- [A2] Search-o1: Agentic Search-Enhanced Large Reasoning Models (EMNLP 2025) — https://arxiv.org/html/2501.05366v1 ; https://aclanthology.org/2025.emnlp-main.276 (tablas 1 y 3 leídas) [V]
- [A3] He et al., «Locally-deployed vs. cloud-based AI in healthcare: evaluating DeepSeek-R1:8b, DeepSeek-R1, and ChatGPT o3-mini-high», *Frontiers in Digital Health* 8 (2026) — https://www.frontiersin.org/journals/digital-health/articles/10.3389/fdgth.2026.1785443 [V]
- [A4] Multi-step retrieval and reasoning improves radiology question answering with large language models (RaR), *npj Digital Medicine* (2025) — https://arxiv.org/abs/2508.00743 ; https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12749912/ (PDF leído) [V]
- [A5] Benchmarking Retrieval-Augmented Generation for Medicine (MedRAG/MIRAGE; Findings ACL 2024) — https://arxiv.org/html/2402.13178v1 (tabla 6 leída) [V]
- [A6] Xie et al., Over-Searching in Search-Augmented Large Language Models (EACL 2026) — https://aclanthology.org/2026.eacl-long.361.pdf (PDF leído) [V]
- [A7] DeclineCraft: A RAG Abstention Benchmark — https://arxiv.org/abs/2610.28340 [V resumen]
- [A8] Return or Revise? Learning When Revision Helps Retrieval-Augmented QA — https://arxiv.org/abs/2609.30087 [V resumen]
- [A9] From Small to Large: Assessing Medical Reasoning, Benchmark Contamination, and Model Size in Language Models — https://arxiv.org/html/2611.00460 (hallazgo 7 leído) [V]
- [A10] Self-Consistency Is Losing Its Edge — https://arxiv.org/abs/2511.00751 [V resumen]
- [A11] Legal Research Bench: Measuring End-to-End Reliability in Long-Horizon Legal Research Agents — https://arxiv.org/abs/2610.00609 ; tablero: https://www.vals.ai/benchmarks/legal_research [V resumen]
- [A12] LaRA: Benchmarking Retrieval-Augmented Generation and Long-Context LLMs (ICML 2025) — https://arxiv.org/abs/2502.09977 ; https://icml.cc/virtual/2025/poster/46069 [V resumen; cifras por longitud S]
- [A13] The Token Tax of Epistemic Accuracy: Comparing RAG and Long-Context Architectures — https://arxiv.org/abs/2606.20898 [V resumen]
- [A14] Long Context vs. RAG for LLMs: An Evaluation and Revisits — https://arxiv.org/abs/2501.01880 [V resumen]
- [A15] Route Before Retrieve (Pre-Route) — https://arxiv.org/abs/2605.10235 [V resumen]
- [A16] Evidence Sufficiency and Model Comparisons in MexRegQA — https://arxiv.org/abs/2610.25710 [V resumen]
- [A17] Rank1: Test-Time Compute for Reranking in Information Retrieval (COLM 2025) — https://arxiv.org/abs/2502.18418 [S]
- [A18] Don't «Overthink» Passage Reranking: Is Reasoning Truly Necessary? — https://arxiv.org/abs/2505.16886 [V resumen]
- [A19] Knowledgeable-R1 / Resisting Contextual Interference in RAG via Parametric-Knowledge Reinforcement — https://arxiv.org/abs/2506.05154 [S]
- [A20] R1-Searcher++ — https://arxiv.org/abs/2505.17005 [S]
- [A21] Agentic-R (Findings ACL 2026) — https://aclanthology.org/2026.findings-acl.785.pdf ; encuesta de búsqueda agéntica con RL — https://arxiv.org/pdf/2510.16724 [S]
- [A22] LRAGE: Legal Retrieval Augmented Generation Evaluation Tool — https://arxiv.org/abs/2504.01840 [S]
- [A23] TUSI: A Citation-Grounded Graph-Based Benchmark for RAG in Persian Legal QA — https://arxiv.org/abs/2611.21823 [S]
- [A24] BRIGHT, tablero — https://brightbenchmark.github.io/ ; reproducción con Haiku 5.5 — https://github.com/AlessandroTrimarco/bright-retrieval [S]
- [A25] Anthropic, Pricing (incluye contexto de 1 M a precio estándar, caché 0,05× en Sonnet y Opus 5.5 y lotes) — https://platform.claude.com/docs/en/about-claude/pricing [V, consultado el 2026-12-15]
- [A26] Anthropic, Extended thinking (pensamiento adaptativo, intercalado con herramientas, invalidación de caché, migración en 5.x) — https://platform.claude.com/docs/en/build-with-claude/extended-thinking [V, consultado el 2026-12-15]
- [A27] Deep Think with Confidence (DeepConf) — https://arxiv.org/abs/2508.15260 [S]
- [A28] FaithfulRAG: Fact-Level Conflict Modeling for Context-Faithful RAG — https://arxiv.org/abs/2506.08938 [S]
- [A29] Instantáneas de MMTEB de noviembre de 2026 — https://llmlearner.com/rankings/mteb-multilingual-v2 ; https://mteb-leaderboard.hf.space/models [S]
- [A30] To Trust or Not to Trust? Situated Faithfulness to External Contexts — https://arxiv.org/abs/2410.14675 [S]
- [A31] Exploring Knowledge Conflicts for Faithful LLM Reasoning — https://arxiv.org/abs/2604.11209 [S]
- [A32] Overview of the COLIEE 2025 Competition — https://dl.acm.org/doi/10.1145/3769126.3785016 [S]
- [A33] LightRAG (EMNLP 2025) — https://github.com/hkuds/lightrag ; LegalGraphRAG — https://arxiv.org/html/2605.28120v1 [S]
- [A34] Evidencia por alternativa en opción múltiple médica (AACL 2026) — https://aclanthology.org/2026.aacl-long.250.pdf ; MedJudgeRAG — https://www.alphaxiv.org/abs/2607.24838 [NV]
- [A35] Ensemble Voting of LLMs for Multiple-Choice Answer Prediction (*Electronics* 15, 2026) — https://doi.org/10.3390/electronics15204619 [NV]
- [A36] Search Wisely: Mitigating Sub-optimal Agentic Searches — https://arxiv.org/abs/2505.17281 [S]
- [A37] Open-source DeepSeek-R1 Outperforms Proprietary Non-Reasoning LLMs With and Without RAG (medRxiv 2025) — https://www.medrxiv.org/content/10.1101/2025.09.12.25334809 [NV, no accesible]
- [A38] Agentic Reasoning (tabla GPQA por materias con RAG-QwQ) — https://arxiv.org/abs/2502.04644 [S]
- [A39] NELSR: A Nepali Legal Benchmark for Case-to-Statute Retrieval (NLLP 2026) — https://aclanthology.org/2026.nllp-1.43/ [S]
- [A40] SpaLawEx (examen de abogacía español), vía La Leaderboard — https://arxiv.org/abs/2507.00999 [S]

Del informe anterior, citadas aquí: F1, F3, F11, F13, F20, F25, F26, F30, F32, F33, F35, F42, F46, F68 y F69 (véase [`informe-sota.md`](informe-sota.md)) y la revisión de fuentes ([`revision-fuentes.md`](revision-fuentes.md)).

Datos propios [M]:

- `experimentos/README.md`
- `experimentos/scores-closed-book.json`
- `experimentos/ledger.json`
- `experimentos/e3/runs/{A,B}-test/prompts.json`
- `experimentos/e4/index_texts.json`
- `forense/master.json`
- `forense/classification58.json`
- `diagnostico-y-plan.md`
