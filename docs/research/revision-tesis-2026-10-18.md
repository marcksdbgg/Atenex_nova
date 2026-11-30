# Revisión de la tesis de Atenex Nova

Fecha: 2026-10-18. Estado: **Verified** para lectura y contraste documental;
reproducción experimental: **Planned**.

Fuente: `/mnt/ssd/UCSP/Tesis/tesis_2025/Tesis.pdf`, 68 páginas.
Título: *Atenex Nova: memoria documental local-first para RAG multi-motor
verificable en hardware de consumo*. Se extrajo y leyó el texto completo; se
inspeccionaron visualmente páginas seleccionadas de arquitectura y resultados.
Las páginas PDF siguientes cuentan desde la portada; las impresas empiezan después
de los preliminares. El PDF original no se modificó.

## Lectura por capítulos

| Sección | PDF / páginas impresas | Contenido y evaluación |
|---|---|---|
| Preliminares | 1–14 | Portada, resumen, estructura y objetivos. La portada dice diciembre de 2025; el texto incluye bibliografía de 2026. Identificar versión académica antes de citar una fecha de entrega. |
| 1. Introducción | 15–20 / 1–6 | Problema de respuestas verificables sobre documentación privada y hardware de consumo. La contribución es integración arquitectónica y evaluación, no un modelo fundacional nuevo. |
| 2. Marco teórico | 21–27 / 7–13 | Recuperación léxica y densa, fusión, reranking, parsing, memoria proposicional/global, visual, citas y privacidad. Son mecanismos distintos que necesitan evaluación separada. |
| 3. Estado del arte | 28–33 / 14–19 | Fundamenta una combinación de enfoques. No demuestra que cada algoritmo citado esté implementado ni que la combinación supere universalmente a otros sistemas. |
| 4. Propuesta | 34–42 / 20–28 | Monolito modular, capas de memoria y seis modos: exact, factual_local, multi_hop, global, argumentative y visual. Los perfiles de hardware son hipótesis que deben medirse con modelos/configuraciones concretos. |
| 5. Metodología | 43–49 / 29–35 | Comparaciones pareadas, mismo generador y hardware, tres repeticiones, bootstrap 95 %, baselines y ablaciones. Es una buena base para el protocolo jurídico si se preservan conjuntos ciegos y trazas por pregunta. |
| 6. Resultados | 50–59 / 36–45 | Tablas de calidad, citas, recursos y errores. Requieren datasets, ejecuciones y definición operacional de cada métrica antes de usarse como evidencia del checkout. |
| 7. Discusión y cierre | 60–63 / 46–49 | Interpreta aportes y limitaciones; debe ajustar el alcance de las conclusiones a lo efectivamente reproducido. |
| Bibliografía | 64–68 / 50–54 | Permite rastrear técnicas; contiene al menos dos referencias cuya autoría/año/título necesitan corrección. |

## Hipótesis que merece conservarse

La combinación de recuperación especializada, memoria derivada, selección de contexto
y verificación puede mejorar respuestas sobre un corpus frente a un RAG simple,
dentro de un presupuesto local. La ventaja debe aparecer en preguntas que el
baseline no resuelve: cobertura de varios documentos, excepciones, comparaciones,
síntesis y evidencia precisa. Añadir componentes sin medir su aporte no prueba la
hipótesis.

En Derecho, la contribución se puede hacer más precisa: medir si el sistema recupera
el conjunto completo de disposiciones necesarias y si conserva sus condiciones,
ámbito temporal y autoridad al responder. Un índice grande de proposiciones no
demuestra esa capacidad; una relación por similitud tampoco demuestra una excepción.

## Contraste con el checkout

| Propuesta / claim | Evidencia inspeccionada | Conclusión limitada |
|---|---|---|
| Recuperación híbrida y memorias | Orquestación, workers y ledger de correcciones | Existen componentes; la calidad jurídica no se midió |
| Grafo de razonamiento | `BuildGraphJobHandler` y `_build_cross_reference_edges` | Usa proposiciones del documento, adyacencia y palabras compartidas; no resuelve por sí mismo reglas jurídicas entre normas |
| ToPG / GraphRAG | Diseño y referencias de la tesis | No equiparar sus algoritmos con el grafo heurístico del checkout |
| Visual / ColPali | `VisualPageRetriever` en `infrastructure/visual/colpali_adapter.py` | Embebe texto de páginas; no es un encoder ColPali de píxeles |
| LLM intercambiable | `infrastructure/llm/llm_gateway.py` | Ollama y llama.cpp implementados; soporte genérico OpenAI de generación pendiente |
| Verificación de respuestas | AnswerScorer y verificación de aplicación son piezas distintas | Scoring léxico no certifica implicación jurídica; tampoco debe confundirse con el binding de citas de producción |
| Recuperación en evaluación | `evaluation_service.py` pasa `search_result` a respuesta | El antiguo diagnóstico de doble retrieval no se debe repetir como fallo actual |
| Seguridad institucional completa | Arquitectura propuesta y auditoría anterior | No elevar propuestas RBAC/ABAC/cifrado a garantías verificadas sin pruebas concretas |

Las rutas anteriores son relativas a `backend/atenex_nova/`. El
[ledger vigente](../auditoria-completa.md) conserva la evidencia de correcciones;
el diagnóstico de agosto no describe automáticamente el código de octubre.

## Resultados: qué se puede y qué no se puede afirmar

La tabla del conjunto suma **640 preguntas en total**: 210 de recuperación,
170 documentales, 110 de multi-hop/robustez, 90 visuales y 60 institucionales.
No son 640 públicas más otras 60 institucionales. Esta precisión corrige la lectura
de ese conteo en la auditoría anterior.

La tesis reporta, entre otras cifras, Recall@10 0,914; Answer Correctness 0,846;
Faithfulness 0,934; Citation Precision 0,921; nDCG 0,748; p50 8,9 s y p95 22,4 s.
Son **resultados reportados por el documento**, no resultados reproducidos aquí.
No se localizaron en la evidencia examinada los artefactos suficientes para
reconstruir esas tablas pregunta por pregunta: split exacto, qrels, outputs,
configuración de índices y modelos, seeds, jueces, adjudicación y mediciones de recursos.
Esto es una limitación de reproducibilidad, no una afirmación de falsedad.

Para cerrar el experimento hacen falta:

1. Manifest del corpus y datasets con hashes, versiones y reglas de exclusión.
2. Identificadores y respuestas de las 640 preguntas; splits y procedencia.
3. Implementación de métricas, prompts y modelos de jueces, calibración humana.
4. Runs por pregunta con evidencia recuperada/citada, salida y latencia.
5. Repeticiones, intervalos e incertidumbre prometidos en metodología.
6. Configuración idéntica en comparaciones, incluidos presupuesto de contexto y
   acceso a fuentes/citas del baseline long-context.

`Context Recall` y `Recall@10` coinciden en las filas mostradas; no son métricas
intercambiables por definición. Debe aclararse cómo se calculó cada una.
`NotebookLM-style` y `GraphRAG-style` son proxies si no se ejecutaron los productos
o implementaciones oficiales; no permiten afirmar superioridad sobre ellos.

## Bibliografía y actualidad

La referencia QLoRA debe cotejarse con **Tim Dettmers, Artidoro Pagnoni, Ari
Holtzman y Luke Zettlemoyer**, *QLoRA: Efficient Finetuning of Quantized LLMs*,
NeurIPS 2023, no la autoría y el ICML 2024 indicados en el PDF.
[Publicación primaria](https://arxiv.org/abs/2305.14314).

FinanceBench corresponde a **Pranab Islam, Anand Kannappan, Douwe Kiela,
Rebecca Qian, Nino Scherrer y Bertie Vidgen**, *FinanceBench: A New Benchmark for
Financial Question Answering* (2023). Corregir título/autoría de la referencia.
[Publicación primaria](https://arxiv.org/abs/2311.11944).

ToPG (2026) trabaja con proposiciones, entidades y pasajes y recuperación iterativa;
sirve como candidato experimental, no como etiqueta para cualquier grafo.
[Fuente primaria](https://arxiv.org/abs/2601.04859).

La actualización relevante para este corpus incluye evaluación temporal y jurídica,
no solo otro modelo de embeddings: ver la revisión dirigida de
[benchmarks](derecho/benchmark-protocol.md) y la [guía técnica](derecho/guia-tecnica.md).
Los trabajos recientes deben tratarse según su evidencia y madurez; que un preprint
sea nuevo no establece que sea la mejor solución para Perú.
