# Atenex Nova

**Framework de memoria documental para respuestas fundamentadas en fuentes.**

Atenex organiza un corpus, recupera evidencia pertinente y ayuda a un LLM a producir
respuestas con citas comprobables. Su objetivo son preguntas de alta complejidad
conceptual y relacional: conectar documentos, distinguir definiciones, reconocer
excepciones y justificar una conclusión sin ocultar los límites de las fuentes.

La generación tiene adapters Ollama, llama.cpp y OpenAI-compatible seleccionables
por configuración. El último está **Implemented** y probado con transportes
simulados; su validación contra proveedores remotos sigue **Planned**.

## Dos contextos, un propósito

| Contexto | Qué hace | Interfaces |
|---|---|---|
| Atenex documental | Ingesta, memorias, recuperación híbrida, reranking, síntesis y verificación | API FastAPI y frontend React/Vite |
| Repo Context | Contexto verificable de código: archivos, símbolos, relaciones, impacto y pruebas | CLI `atenex-context` y MCP de solo lectura |

Repo Context es una especialización implementada, con modelos y almacenamiento
propios; no ejecuta todo el pipeline documental. Sus resultados sobre código no
miden calidad de respuestas jurídicas. [Visión y componentes](docs/vision-atenex.md)
y [ADR-0008](docs/decisions/0008-document-memory-framework.md) explican la relación.

## Cómo funciona Atenex documental

1. Conserva originales, metadata y procedencia; parsea y segmenta documentos.
2. Construye chunks, proposiciones, resúmenes e índices derivados.
3. Recupera con señales léxicas y semánticas, fusiona candidatos y selecciona evidencia.
4. Planifica la respuesta y solicita la síntesis al adapter del LLM.
5. Verifica afirmaciones y enlaces a evidencia; presenta respuesta, citas e incidencias.

Estas etapas existen con distintos grados de validación. El grafo actual es
heurístico; no demuestra resolución de excepciones entre leyes. La ruta visual
actual usa texto de páginas y no equivale a ColPali sobre imágenes. El detalle está
en [arquitectura backend](docs/architecture-backend.md) y el
[ledger de implementación](docs/auditoria-completa.md).

## Caso de investigación actual: Derecho peruano

El corpus literario de Jesús G. Maestro permitió detectar problemas de ingesta,
recuperación y síntesis. El corpus de Derecho permite formular pruebas más
controladas, priorizando derecho penal y procesal penal: reglas, remisiones,
excepciones, vigencia y efectos de sentencias.

La [revisión de tesis y corpus](docs/research/README.md) contiene:

- Revisión completa del texto de la tesis de 68 páginas y contraste con el código.
- Inventario de 95 fuentes jurídicas: 88 PDF, 7 HTML y 6.138 páginas declaradas.
- Auditoría de integridad de originales/TXT; 14 TXT contienen solo un aviso de OCR.
- Guía técnica apoyada en fuentes primarias y un protocolo de benchmark.
- 28 casos candidatos de desarrollo con 23 unidades de evidencia ancladas a 11 PDF.

El [plan completo de Atenex jurídico](docs/plan-atenex-juridico.md) ordena extracción,
gold experto, baselines, relaciones normativas, detección de vacíos/discrepancias y
evaluación reproducible. Incluye ampliación a arbitraje, empresarial, tributario/SUNAT
y ámbito municipal. La [reconciliación y matriz de cobertura](docs/research/derecho/extraccion-y-cobertura.md)
confirma correspondencia 95/95 entre catálogo y TXT; esto no certifica transcripción
completa. La [ejecución inicial](docs/research/derecho/ejecucion-aj00-aj03-2026-10-18.md)
congeló los 95 originales/TXT y procesó las 6.138 páginas PDF y siete HTML en
derivados separados. Los 14 avisos ya tienen candidatos OCR de sus 233 páginas;
su revisión de fidelidad y aprobación final siguen **Planned**. Dos agentes
GPT-6.1 `ultra`, autorizados por Mark, revisan independientemente los 28 casos de
desarrollo; esto no constituye gold humano ni test reservado.

La revisión **AJ-plan-v2** integra Deep Research: matrices de temporalidad,
ranking BGE/Qwen/Jina, Laya/Jev, control de cascada, aplicabilidad, destilación y
replay con dos generadores. Define CEI/CC, no inferioridad, coste/latencia y
criterios para refutar hipótesis. Esas pruebas siguen **Planned**; terminar OCR o
tests de software no demuestra una mejora de respuesta.

El [experimento diagnóstico dev28](docs/research/derecho/experimento-dev28-2026-10-18.md)
ya implementa bundles con hashes, CEI/CC por spans y un runner local de comparación
H0/BGE/Qwen. Sus 252 respuestas tienen revisión automatizada doble y adjudicación.
En 26 preguntas respondibles con tres repeticiones, el criterio completo obtiene
18/78 para H0 y 24/78 para BGE y Qwen; el intervalo exploratorio de la diferencia
incluye cero. Los casos insuficientes se reportan aparte. Jina y Jeff completaron sus dos
variantes de orden; sus auditorías conservan candidatos y verifican las métricas
de evidencia. Gemma completó las 252 salidas, con 245 estructuras válidas y siete
fallos conservados. Una recuperación tras interrupción preservó las 251 salidas
anteriores. Las 252 respuestas de Gemma tienen doble revisión automatizada y
adjudicación: H0 obtiene 24/78, BGE 27/78 y Qwen 24/78 en respondibles.
Los intervalos exploratorios entre generadores incluyen cero; con Qwen como
reranker, los errores materiales aumentan de 4/78 a 10/78 al cambiar a Gemma.
Son páginas revisadas de desarrollo, sin resultados
confirmatorios ni integración con el runtime vivo.
Las 252 salidas adicionales de Jina/Laya/Jeff tienen doble revisión automatizada
y adjudicación; un fallo de esquema se conserva y los 35 controles reutilizados
pasan y se excluyen. En respondibles, el criterio completo obtiene 23/78, 4/78 y
9/78, respectivamente, frente a 24/78 de BGE y Qwen. La comparación es exploratoria
sobre desarrollo conocido, con agregado auditado independientemente. E0 ya generó
sus 360 respuestas, todas con doble revisión y adjudicación automatizada.
El piloto nuevo ya contiene 240 preguntas con doble revisión automatizada y
adjudicación: 192 respondibles, 46 insuficientes y dos ambiguas. Su baseline BM25
sobre cinco documentos completos conserva evidencia suficiente en 169/192 casos
entre los 100 candidatos y en 123/192 tras empaquetar 3.000 tokens. La agrupación
automatizada produce 154 componentes operativos y 138 en sensibilidad conservadora;
no certifica independencia. El test reservado sigue pendiente; estas cifras BM25
miden recuperación.
El [avance por fase/configuración](docs/research/derecho/execution-progress-v2.json)
conserva los pendientes del objetivo completo.
También existen contratos backend de evidencia jurídica y expansión acotada con
incidencias explícitas y un store local con publicación atómica y rollback.
La comparación temporal requiere evento, fecha y base de selección por pasaje,
sin sustituirlos por la fecha de hechos o de consulta. Los contratos todavía
no resuelven automáticamente la aplicabilidad jurídica.
E0 dispone de 24 referencias de desarrollo con doble revisión automatizada y
adjudicación: 18 respondibles y seis insuficientes. Su diagnóstico BM25 sobre
cuatro PDF completos encuentra evidencia completa en 10/18 casos entre los
100 candidatos y en 4/18 tras empaquetar 3.000 tokens. Las cinco configuraciones
temporales/relacionales de E0 ya tienen un diagnóstico de respuesta completo sobre desarrollo.
El [diagnóstico estructural E0](docs/research/derecho/experimento-e0-2026-10-18.md)
ya ejecutó 48 rankings BGE y preparó 72 bundles de CURRENT/MULTI/LINKS.
La cobertura tras packing es 1/18, 4/18 y 6/18 cadenas completas, recalculada
independientemente. La reproducción corregida conserva los 72 bundles y el reaudit
cerró los tres fallos de sus guardas. Hay 15 hechos documentales temporales revisados e inputs
de las 24 preguntas adjudicados. TIME/FULL prepararon otros 48 bundles con todo el
contexto temporal dentro de los 3.000 tokens: cobertura inicial 3/18 y 2/18,
respectivamente. La auditoría del consumidor reprodujo los 48 paquetes y pasó 26
pruebas adversariales sin hallazgos materiales. Esta regresión de cobertura
se conserva; otra auditoría recalculó las 48 filas y pasó 12 probes de cobertura.
No representa calidad de respuesta. La generación E0 terminó con 360/360 salidas técnicamente completas. Sus
360 respuestas tienen doble revisión y adjudicación automatizada: cero cumplen el
criterio completo, con treinta apariciones de controles aprobadas y excluidas.
El agregado conserva componentes y desconocidos; su auditoría independiente está **Verified**.
357 respuestas omiten al menos un claim obligatorio; las otras tres fallan por soporte.
Los controles oracle/sin fuentes completaron 144 salidas y su doble revisión/adjudicación
automatizada: dos fallos técnicos conservados, 15 controles aprobados/excluidos y 13
juicios materiales desconocidos. Ninguna salida respondible cumple el criterio completo;
el oracle logra tres éxitos en una misma pregunta insuficiente, sensibles a la política
de espacios de citas. Las auditorías finales de agregado y visor están **Verified**; QA visual **Planned**. Los hashes de fuente del oracle carecen
de un mapa legible a instrumento/año en algunos contextos; no se considera un techo
garantizado. No cierra AJ-05 ni constituye test reservado.
Los comparadores BM25/dense/híbrido ya tienen 72 rankings y paquetes reproducidos
sobre los mismos 943 pasajes MULTI. Su evidencia completa empaquetada cubre 3/18,
2/18 y 3/18 preguntas respondibles. Las auditorías confirmaron los datos y detectaron
guardas faltantes, corregidas y verificadas en segunda revisión. Los 216 trabajos
conservan sus prompts. La generación terminó: 216 salidas, 209 completas y siete
fallos conservados. Los ocho lotes tienen doble revisión automatizada y adjudicación:
216 respuestas, 40 controles reutilizados aprobados y excluidos, 84 diferencias
resueltas y 41 juicios de error material desconocidos. En respondibles, BM25 logra
3/54 y dense/híbrido 0/54 según el criterio completo. Los tres éxitos corresponden
a una misma pregunta; son cero bajo el resolver estricto de espacios. En las seis
preguntas insuficientes, los tres brazos obtienen 0/18. Agregado y visor completos
**Verified** por el coordinador y auditoría independiente final **Verified**; QA
visual **Planned**. Las guardas de consumidores pasan 96 pruebas
focalizadas junto con las de referencias; última auditoría de integridad **Verified** en los tres consumidores.
El comparador RRF+BGE ya tiene 24 rankings de 100 candidatos y paquetes con el mismo
límite de 3.000 tokens. 72 generaciones completas y verificadas, sin fallos técnicos. Los tres lotes de
72 respuestas están adjudicados: cero cumplen el criterio completo; 17 juicios de
materialidad, seis de soporte y tres de conclusión quedan desconocidos.
Agregado y comparación de cuatro baselines **Verified**; auditoría final **Verified**. El empaquetado alcanza evidencia completa en 4/18 preguntas respondibles.
La extensión del runner y los consumidores afectados pasan 137 pruebas y 22 subcasos.
La conexión a la API y a SQL/Qdrant permanece **Planned**.
El lector tipado del almacén local fija una generación por lectura y valida
identidades de versión y relaciones antes de publicar. Su prueba con el inventario
E0 cargó 976 pasajes y 15 relaciones; es verificación de integridad, sin medida de
calidad jurídica ni activación en la API.
La auditoría independiente verificó esos pasajes contra los cuatro originales.
Se corrigieron tipos inválidos y referencias de snapshot falsificadas; 30 pruebas
focalizadas y nueve probes independientes pasaron. Un error de sincronización
posterior al cambio de puntero informa durabilidad incierta; el publicador E0
expone su directorio final sólo después de guardar y verificar los recibos.
La comprobación de planes de evidencia revisados está **Implemented**: distingue
fuente ausente, fallo de recuperación, pérdida de packing, texto defectuoso y
hechos pendientes, y conserva cadenas alternativas completas. Sus nueve controles
de perturbación pasaron; todavía no descubre requisitos jurídicos automáticamente.
El adaptador de generación `openai_compatible` está **Implemented** y se puede
seleccionar explícitamente por configuración; 22 pruebas focalizadas del adaptador
y del orquestador pasaron. El replay local entre dos familias está revisado sobre
dev28; la evaluación confirmatoria y el uso de otro proveedor siguen **Planned**.
El resolver de citas evita contar dos veces una misma coincidencia por espacios
en sus extremos; siete pruebas focalizadas pasaron y se conserva la evidencia
anterior a la corrección.

**La lectura jurídica completa del corpus, el gold experto y los resultados del
benchmark siguen Planned.** El escaneo íntegro de TXT no certifica comprensión
jurídica; tampoco garantiza que todas las compilaciones estén vigentes hoy.

## Estado y evidencia

| Capacidad | Estado y alcance |
|---|---|
| Pipeline documental mantenido | **Implemented**; pruebas focalizadas documentadas, calidad integral jurídica **Planned** |
| Repo Context: core, CLI, MCP y semántica requerida | **Implemented**; verificaciones fechadas en su documentación |
| Grafo jurídico, resolución temporal y entailment calibrado | **Planned** |
| Adapters para cualquier LLM | **Planned**; soporte efectivo limitado a adapters existentes |
| Verificador de citas ligado al paquete y versión | **Implemented**; anclas y ambigüedad, soporte semántico sin evaluar; API **Planned** |
| Auditoría del corpus y anclas de las semillas | **Verified** el 2026-10-18; no valida respuestas jurídicas |
| Superioridad frente a baselines | **Planned**; ninguna puntuación jurídica publicada |

Las pruebas registradas de julio/agosto no se han vuelto a ejecutar en esta revisión.
Los resultados previos se conservan en el [ledger](docs/auditoria-completa.md) y en
el [README archivado](docs/archive/README-repo-context-2026-10-18.md).

## Empezar

Para entender el proyecto: [visión](docs/vision-atenex.md) →
[contrato](docs/baseline.md) → [arquitectura](docs/architecture-backend.md).
Para arrancar o detener esta estación: [runbook local](docs/runbook-local.md).
Contiene entornos, dependencias, puertos, API, worker y frontend; no es necesario
arrancar servicios para leer el dossier o verificar los hashes del corpus.

Para la especialización de código: [operación](docs/operations.md),
[contrato MCP](docs/mcp-tools.md) y [evaluación](docs/evaluation-repo-context.md).
El core SQLite es independiente; el runtime MCP publicado requiere Ollama, Qdrant
y proyección semántica compatible. **Repo Context está deshabilitado para Codex**
por decisión de Mark del 2026-10-11; no registrarlo, indexarlo ni activarlo sin una
petición explícita posterior.

Para reproducir las comprobaciones documentales, consultar los comandos del
[protocolo jurídico](docs/research/derecho/benchmark-protocol.md).
Las suites backend/frontend y sus límites de entorno están en el runbook.

## Documentación

[Índice por función](docs/README.md) · [Mapa de todos los Markdown](docs/documentation-map.md)
· [Revisión de tesis](docs/research/revision-tesis-2026-10-18.md)
· [Corpus jurídico](docs/research/derecho/README.md)
· [Guía recomendada](docs/research/derecho/guia-tecnica.md)
· [Plan de correcciones RAG](docs/plan-rag-sintesis-corpus.md)
· [Archivo histórico](docs/archive/README.md).

La partición prospectiva del piloto para desarrollo está **Implemented**: 168
preguntas de entrenamiento, 36 de ajuste y 36 para la puerta de futuros teachers,
sin dividir ninguno de los 138 grupos conservadores. La asignación usa IDs,
grupos y semilla, sin resultados de modelos ni etiquetas de respuesta. Las 240
preguntas siguen siendo desarrollo conocido; no se ha creado el test reservado.
Catorce pruebas pasan; auditoría independiente **Verified** tras corregir dos
dependencias ausentes en un suplemento reproducible. V1 permanece intacto.
Entrenamiento **Planned**.

El piloto tiene una proyección de recuperación **Implemented**: 240 preguntas y
1.591 ventanas de cinco originales completos, idénticas a las del BM25 previo.
El recuperador recibe sólo IDs y preguntas; sus entradas no cambian al alterar
respuestas o etiquetas de referencia. Ocho pruebas pasan. Recuperación técnica
**Verified** por el coordinador: 720 rankings BM25/dense/RRF reconstruidos y
240 rankings RRF+BGE, con 24.000 pares sin truncamiento. La corrección del
desempate RRF conserva el orden original del corpus en 27 preguntas con empates;
los resultados históricos no cambian. Auditoría independiente de recuperación **Verified**, con dos
guardas corregidas y reauditoría. Comparación de evidencia **Verified** por replay;
su auditoría independiente está **Verified**.

Empaquetado común del piloto **Implemented**: cuatro brazos, 240 preguntas y
3.000 tokens, con el mismo formato de fuente/hash y ventanas completas. La política
se congeló antes de medir cobertura; 960 bundles completos y reproducidos con código congelado.
El evaluador exige todos los intervalos de una alternativa completa y excluye
insuficientes/ambiguas de CC/CEI. Conjunto focalizado:57 pruebas y22 subcasos pasan.
En las 192 preguntas respondibles, paquetes completos: BM25 122, dense 116,
híbrido 131 y RRF+BGE 151. BGE gana 21 y pierde una frente a RRF. Las 48 preguntas
insuficientes o ambiguas se excluyen de CC/CEI. Esto mide evidencia, no corrección
de respuestas; no selecciona aún un modelo.

La auditoría del productor de recuperación detectó una guarda de membresía
ausente: ahora el dataset debe figurar explícitamente en el freeze fijado, antes
de cargar modelos. Los runs reales E0/piloto sí cumplen esa condición; se
conservan. También se exige `truncate` exactamente `false` en cachés reutilizadas.
Ambas correcciones y reauditoría **Verified**: 64 pruebas, 22 subcasos y 24 probes
independientes. No se encontró corrupción de los artefactos reales. Los replays históricos usan su código congelado, no mezclan versiones.


Preparación de observaciones del controlador **Implemented**: 240 observaciones
baratas congeladas, sin gold ni scores de reranker; seis campos jurídicos siguen
desconocidos. Auditoría de observaciones y política **Verified**. Regla prospectiva BGE/Qwen
fijada para las 36 preguntas de ajuste,
con exclusión de la validación del teacher. Qwen completó 24.000 pares sin
truncamiento. Replay BGE **Verified**: 960 bundles y 816 filas de cobertura de
train/ajuste; las 36 preguntas del teacher se excluyen antes de medir. Qwen también completó acciones y cobertura; la política de ajuste seleccionó
BGE (17/30 cadenas completas frente a 16/30). Controladores tabulares
**Implemented**: 21 fits, con train/ajuste separados. En ajuste, reglas mantienen
17/30; logit obtiene 16/30 y árboles 15/30. C-EXT completó 39 fits y obtiene
16/30, con seis advertencias de no convergencia MLP registradas. Código y
reproducción de esos fits **Verified**. Laya ZS/CAL completó inferencia: 15/30
con el orden primario, conservando siempre el ranking inicial; una rotación cambia
97/204 rutas. Calibrar conserva todas las decisiones. Calidad end-to-end descriptiva
**Verified** en el replay completo; las profundidades no equivalen a ahorro medido de tiempo o dinero.

FT Laya **Implemented** y ejecutado en tres semillas sobre 133 casos de train,
tras corregir y reauditar la recarga del tokenizer. Las tres mantienen 15/30
cadenas completas en ajuste; no mejoran las 17/30 de always100. El coordinador
verificó filas, cobertura, calibración y trabajo; auditoría independiente de los
resultados FT **Verified** (1.224 filas primarias y 3.060 de sensibilidad). La recarga
del calibrador FT en un proceso nuevo está **Verified**: reproduce las 612 decisiones
sin un nuevo ajuste. El replay C completó las 432 respuestas y preservó las 365
anteriores a la interrupción. Se adjudicaron las432 respuestas de36 preguntas en13
lotes. Agregado físico y atribución de1.728 asignaciones **Verified**: en las
30 preguntas respondibles, profundidades0/20/50/100 logran15/17/19/19 éxitos de90
salidas; profundidad0 conserva un juicio primario desconocido. ALWAYS y RULES
obtienen19/90. Las demás familias conservan ese desconocido y no se calcula una
media completa imputándolo. Son resultados descriptivos de desarrollo reutilizado,
sin IC ni prueba de superioridad. Recomputación numérica:2.286 comprobaciones. El preparador y los consumidores de
revisión están auditados; el cruce prospectivo conserva 16 condiciones de
controlador/semilla y 1.728 asignaciones a respuestas físicas compartidas, sin
contarlas como observaciones independientes. El resumen del componente de
generación está **Implemented** y conserva fallos, cargas y caché observada;
su auditoría y ejecución sobre las 432 salidas completas están **Verified**.
Mediana de petición 11,39 s y p95 17,90 s; coste monetario desconocido. Estos
tiempos no incluyen trabajo interrumpido sin guardar ni miden la cascada completa.

Supervisión compartida para ranking **Verified** dentro de desarrollo: dos agentes
6.1 ultra revisaron los 222 pares de 111 preguntas train y el coordinador adjudicó
cada fila contra las fuentes. Acuerdo previo en 211/222 etiquetas; el export conserva
220 ejemplos, 149 relevantes y 71 no relevantes. Dos casos de aplicabilidad entre
incautación cautelar y probatoria quedan desconocidos y excluidos de ambos modelos.
Los candidatos se eligieron por cobertura y ausencia de solapamiento; esta última
no determina negatividad. Las 22 preguntas sin ventana que contenga un span completo
siguen registradas. No se seleccionó supervisión de ajuste, teacher o test reservado.

El export y sus herramientas están **Verified** con 65 pruebas de candidatos/consumidor,
doble revisión automatizada y adjudicación explícita. La relevancia parcial no certifica
que el pasaje completo sea aplicable ni sustituye revisión humana. Ambos modelos
reciben los mismos 220 ejemplos y sólo pregunta/pasaje como entradas. El entrenamiento
LAYA-FT/SPECIALIST-FT sigue **Planned** como comparación completada. BGE semilla418
completó ocho épocas bajo el protocolo V6: 220 ejemplos, 1.760 accesos y 112
actualizaciones, sin saltos AMP. La auditoría del coordinador verificó orden,
conteos, tasas, tokens y cuatro checkpoints; la revisión independiente B pasó.
El primer intento V5 fallido por memoria se conserva. La comprobación de finitud
por bloques de V6 pasó 95 pruebas, 16 subtests y una prueba CUDA independiente.
El lector de inferencia y el empaquetador pasaron auditoría. BGE semilla 418, época 8,
conserva cadenas completas en 16/30 preguntas de validación frente a 17/30 del BGE
original; una pérdida, ninguna ganancia, verificadas por intervalos. Calidad de
respuesta todavía **Planned**. Laya semillas 418 y 419 también completaron ocho épocas cada una,
1.760 accesos y 112 actualizaciones sin saltos AMP por ejecución. Laya base completó el ranking
piloto: cobertura completa 7/133 en train y 0/30 en validación, frente a 110/133 y
17/30 del BGE original. Resultado desfavorable verificado por intervalos; no es
calidad de respuesta. Laya 418, época 8, conserva 34/133 cadenas en train y
2/30 en validación; frente a BGE original pierde 15 y no gana ninguna en validación.
BGE completó las tres semillas 418–420, con ocho épocas, 112 actualizaciones
sin saltos AMP y cuatro checkpoints por semilla; sus auditorías independientes
están **Verified**. Los intentos fallidos y el cambio de asignador de 419/420
quedan registrados. Laya 420 también completó 112 actualizaciones sin saltos AMP, con auditoría
independiente **Verified**. Las comparaciones completas siguen **Planned**.

Selector de aplicabilidad A: herramientas de empaquetado y preparación/ejecución
de respuestas **Implemented**, con 47 pruebas focalizadas. La preparación y esta
cadena pasaron revisión independiente: 76 pruebas, 36 subtests, 46 probes y replay
de 12.240 secuencias. El ejecutor corregido pasó 26 pruebas y una auditoría
independiente de 47 comprobaciones. Conserva marcadores de fallo y verifica la
identidad de los procesos gráficos permitidos; no certifica carga controlada.
El runtime completo A3 pasó 107 pruebas; su auditoría con dependencias compartidas
ejecutó 119 pruebas y 29 probes. El selector real completó 12.240 evaluaciones, sin entradas omitidas, con lectura
de verificación del runtime. El primer packing se interrumpió con 508 de 1.020 bundles; se conserva y una
nueva ejecución con destinos frescos completó los 1.020 bundles con el mismo
productor congelado: **Verified**, 1.069 miembros y cinco condiciones de 204 preguntas.
La cobertura calculada conserva 17/30 cadenas completas en A-OFF y advertencias;
el reordenamiento baja a 7/30 y 4/30. Su recomputación independiente, la preparación
completa y la generación/calidad de respuestas A siguen **Planned**. El nuevo A-OFF paga el mismo contexto
común y reserva de 256 tokens que los brazos Laya; el modo de advertencia conserva
sus mismos pasajes. El reordenamiento se mide por separado, incluyendo pérdidas
de cadenas completas por presupuesto. La matriz prevista contiene 324 salidas
primarias y 216 descriptivas de reordenamiento; comparte 108 controles A-OFF,
sin tratarlos como observaciones independientes adicionales.

Jina amplía su diagnóstico a204 preguntas train/ajuste del piloto con los mismos
pools de BGE/Qwen: preflight sin truncamiento y25 pruebas **Verified**. Las20.400
puntuaciones por cada orden normal e invertido están **Verified**, con auditoría
independiente completada. Packing de408 bundles y cobertura **Verified**:
normal96/133 cadenas completas en train y15/30 en ajuste; invertido100/133 y15/30.
Es cobertura documental, sin generación ni evaluación de respuestas Jina ampliada.
El validador corregido rechaza avisos omitidos o inventados; 408 paquetes originales
aceptados, 13 ataques rechazados y métricas idénticas tras reevaluación. La inversión
cambia la composición de bloques en 50/204 preguntas; no aísla sólo posición.

El preflight histórico de 222 candidatos cabía sin truncamiento en Laya (máximo 584
tokens) y BGE (422). Tras la revisión, el ajuste usa los 220 ejemplos conocidos;
las ejecuciones completas están registradas arriba. Un adaptador AdamW con estados
CPU pasó12 pruebas y una prueba sintética CUDA con cinco actualizaciones y un
desbordamiento omitido. BGE y Laya completaron dos actualizaciones sintéticas cada
uno con picos CUDA asignados de6,36 y4,01GB; no es entrenamiento jurídico.
La auditoría independiente de las herramientas de supervisión y del optimizador
corregido pasó78 pruebas únicas y14 probes; las etiquetas reales ya están adjudicadas.


Navegación a fuentes jurídicas **Implemented**: el factory de la API acepta un
store de generaciones configurado por el servidor. `/legal-sources/active`
identifica la generación actual y la ruta por generación/pasaje conserva enlaces
a versiones anteriores. Cada lectura verifica el inventario, devuelve versión y
offsets de extracción y falla explícitamente si el store está ausente o corrupto.
La versión V2 pasó 100 pruebas focalizadas y 99 comprobaciones independientes.
El arranque integral de la aplicación está **Verified** con SQLite temporal y dos
ciclos de vida TestClient: 25 comprobaciones del test y 26 del probe independiente.
El guard de red bloqueó un intento IPv6 de urllib3 antes del syscall; urllib3
continuó con IPv6 deshabilitado. Configuración del servidor vivo, imágenes e
integración del visor siguen **Planned**. El verificador de citas tipado sí
completó auditoría independiente: 76 pruebas y 29 probes, sin hallazgos materiales;
su integración en respuestas sigue **Planned**.
Listado de fuentes (`/legal-sources/active/sources` y por generación) y localizador
de citas de solo lectura (`POST .../passages/{passage_id}/citation-locator`)
**Implemented** el 2026-11-11 con 25 pruebas de router: el localizador delega en el
verificador auditado y no juzga afirmaciones; el inventario no registra títulos.
Guard determinista de números y marcadores de polaridad entre afirmación y cita
**Implemented** (25 pruebas): solo emite advertencias para revisión, nunca aprueba;
su evaluación offline y sus límites están en
`experiments/aj06-aj07-closure-v1` del repositorio de investigación.
Respuesta jurídica configurable **Implemented** el 2026-11-13 en `legal_evidence`:
`domain/answer_contract.py` (contrato v1 del piloto y contrato v2 con citas por
identificador de oración; el sistema copia la cita literal), `domain/retrieval_policy.py`
(H0 del piloto y política Q5: reformulación local de la pregunta, RRF k=60 sobre BM25 y
denso de la pregunta y de la reformulación, rerank con la pregunta escrita, eliminación de
casi duplicados y prioridad de la norma frente a manuales), el caso de uso
`application/answer_legal_question.py` con puertos y el adaptador local
`infrastructure/ollama_generator.py`. Los valores por defecto son los del piloto (H0, v1);
las mejoras se activan con `ATENEX_LEGAL_RETRIEVAL_POLICY=q5` y
`ATENEX_LEGAL_ANSWER_CONTRACT=v2`. Equivalencia **Verified** con los experimentos
congelados (`experiments/integration-v1/equivalence-v2.json`): 108/108 prompts v2 y v1,
108/108 respuestas y trazas de citas, 864/864 listas finales y 432/432 pools; prueba en
vivo: 2/2 respuestas idénticas. La reformulación por `/api/chat` no es determinista en
Ollama 0.40.15 aun con temperatura 0 y semilla; su efecto sobre el resultado de
recuperación se mide aparte. Evidencia: contrato v2 *supported* (16.7% → 33.3% correctas
y respaldadas, datos de ajuste); Q5 *supported* pero frágil (+5.6 pp recall@10 en
preguntas llanas). Endpoint HTTP de respuesta jurídica, empaquetador de producción y
adaptadores BM25/denso/reranker sobre la generación publicada siguen **Planned**; no hay
confirmación en prueba reservada.

Generalización de punta a punta **Implemented** el 2026-11-13 (misma fecha, posterior):
las mejoras ya no viven en un módulo jurídico sino en los módulos comunes de Atenex,
válidos para cualquier corpus y cualquier proveedor de LLM. Diagrama de módulos:
[docs/architecture/atenex-modulos.svg](docs/architecture/atenex-modulos.svg).
- `domain/services/sentence_citation.py`: contrato v1/v2 (oraciones numeradas `pN.sM`,
  cita literal reconstruida por Atenex) y esquemas JSON de salida.
- `domain/services/evidence_ranking.py`: RRF, primera etapa, quitar casi duplicados y
  prior por rol de fuente con roles configurables.
- `domain/services/evidence_packing.py`: empaquetado por presupuesto de tokens.
- `domain/value_objects/evidence_profile.py` y `application/policies/evidence_profiles.py`:
  el perfil de corpus (instrucciones, plantilla de reformulación, roles secundarios).
  `legal-pe` es el único validado; `generic-es` existe sin validar.
- `application/evidence_answer.py`: caso de uso agnóstico al proveedor.
- `infrastructure/llm/anthropic_adapter.py`: adaptador de Anthropic, junto a Ollama,
  llama.cpp y OpenAI-compatible (`infrastructure/llm/gateway_factory.py`).

En el RAG documental las opciones están desactivadas por defecto:
- `ATENEX_ANSWER_CITATION_CONTRACT=sentence_ids` activa el contrato v2 en planes de una
  llamada, sin reparación. Las citas literales quedan en
  `evidence_trace.sentence_citations`.
- `ATENEX_RETRIEVAL_GENERATIVE_REWRITE=true` añade la reformulación como variante fusionada;
  el reranker sigue usando la pregunta escrita.
- `ATENEX_RETRIEVAL_NEAR_DUPLICATE_JACCARD` y `ATENEX_RETRIEVAL_DEMOTED_SOURCE_ROLES` añaden el
  postproceso Q5. Leen `metadata.source_role`; poblarlo en la ingesta sigue **Planned**.
- `ATENEX_EVIDENCE_PROFILE` elige el perfil.
- `ATENEX_LLM_BACKEND=anthropic` con `ATENEX_LLM_EFFORT` selecciona Anthropic.
- Presupuesto de evidencia según la ventana de contexto del LLM (**Implemented** 2026-11-13):
  `ATENEX_EVIDENCE_BUDGET_MODE=window` con `ATENEX_LLM_CONTEXT_TOKENS` (en Ollama es `num_ctx`,
  que `OllamaAdapter` ahora envía; antes el servidor podía truncar en silencio). La evidencia
  recibe (ventana − respuesta reservada − prompt) × 0,85; `ATENEX_EVIDENCE_MAX_TOKENS` es un
  techo de costo opcional. En la ruta de evidencia: `ATENEX_EVIDENCE_BUDGET=window`.
  Módulos `domain/services/context_budget.py` e `infrastructure/llm/model_limits.py`.

`legal_evidence` conserva reexportaciones con las firmas originales.

Verificación:
- Equivalencia **Verified** tras la generalización
  (`experiments/integration-v2/equivalence-after-generalization.json`): mismos conteos que
  v2, solo cambian los hashes de archivo.
- 492 pruebas unitarias y 33 de integración pasan. ruff y mypy limpios en los módulos
  nuevos y tocados.

Ya no se planifica un endpoint HTTP jurídico: cualquier entrada de Atenex compone el mismo
pipeline con un perfil. La réplica de varianza de la reformulación
(`experiments/retrieval-lay-v1-rewrite-variance`, freeze 003e5325…) muestra que la
reformulación es determinista dado el estado de caché de Ollama, pero cambia con el orden de
las llamadas. Q5 − Q0 en tier 2, recall@10:
- +5,6 pp en 4 de 5 tiradas;
- +2,3 pp [0,0; +5,1] con orden mezclado;
- media de 5 tiradas: +4,9 pp [+0,5; +11,4].

Comparación con chats comerciales **Verified** el 2026-11-13
(`experiments/chat-vs-atenex-v1`, freeze 22bed086…, preregistrada). 12 preguntas en lenguaje
llano. Respuestas correctas y respaldadas (revisión doble ciega y adjudicada):

| Condición | Correctas y respaldadas |
|---|---|
| ChatGPT con los 4 PDF oficiales | 12/12 |
| ChatGPT sin archivos | 9/12 |
| Claude.ai con PDF | 9/12 |
| Atenex + Opus 5.5 por la API de Anthropic | 7/12 |
| Claude.ai sin archivos | 4/12 |
| Atenex + qwen3:8b local | 3/12 |

- Los contrastes primarios contra Claude con el mismo modelo son inconclusos (+25 pp sin
  archivos, −17 pp con archivos). ChatGPT con archivos supera a Atenex (−42 pp [−67, −17]).
- Diagnóstico: Atenex + Opus acierta 7/7 cuando la evidencia dorada completa entra en su
  paquete de 3 000 tokens y 0/5 cuando no entra. Lo que limita a Atenex es la cobertura de la
  evidencia (preguntas con varios artículos), no la redacción.
- Sus citas literales son 100% verificables, pero nombran el artículo solo en la mitad de los
  casos.

Quedan **Planned**:
- presupuesto de evidencia según la pregunta;
- recuperación por faceta con chequeo de cobertura;
- mostrar el artículo en cada cita.


Arranque reproducible **Verified** en V4: trece pruebas y tres probes nuevos,
además de los diez probes y cinco comprobaciones reales de V3 sin cargar modelos.
V4 fija explícitamente los módulos de anclas del suplemento aun cuando la
generación incluya su propio paquete domain. Rechaza recibos previos antes de ejecutar
y permite la inferencia independiente sin prestar módulos backend del entorno.
La copia de ejecución de inferencia conserva los mismos siete miembros y el mismo
pin; dos caches de bytecode no comprometidos permanecen en la carpeta original.
La equivalencia del BGE original ya permite reutilizar 108 juicios históricos bajo
criterios comunes y referencias idénticas, conservando la diferencia textual de
ámbito de la rúbrica. La comparación integrada sigue **Planned**.


Los siete rankings primarios están ejecutados: Laya base y BGE/Laya ajustados con
semillas 418–420, siempre época 8. En validación, las cadenas completas son
BGE 16/30, 17/30 y 17/30; Laya ajustado 2/30, 6/30 y 4/30; Laya base 0/30,
frente a 17/30 del BGE original. No se selecciona la mejor semilla. Packing
y auditorías por intervalos completos, incluida Laya 420.
La preparación R está **Verified**: 756 solicitudes en 36 preguntas, siete
configuraciones y tres repeticiones; sus 252 celdas contienen 247 prompts distintos.
La primera ejecución guardó 44 resultados técnicos completos antes de
interrumpirse; una intención registrada carece de respuesta capturada. La continuación
auditable mantiene esa observación desconocida sin repetirla. Calidad de respuestas R, curvas de
épocas 1/2/4 y comparación integrada siguen **Planned**. Los runtimes de revisión V7 y costes V3 están
auditados; aún no existen informes reales de costes R/A ni revisión de sus respuestas.


PDF originales por generación **Implemented** y auditoría **Verified**: inventario
schema 2 con archivos opcionales ligados por SHA, descriptor y manifiesto; schema 1
conserva su identidad anterior. La ruta de original devuelve los bytes de la
generación solicitada y rechaza corrupción, incluso una sustitución de igual
longitud. Pasaron 139 pruebas unitarias, el test de arranque integral y 14 probes
independientes. La firma PDF y el hash verifican identidad, sin certificar
estructura PDF, extracción ni vigencia jurídica. Publicación de los cuatro PDF
reales del inventario local **Verified**, con la generación anterior conservada.
La conexión del visor y configuración del servidor vivo siguen **Planned**.


Originales locales: nueva generación
`3d1f4ed089c96017cd6624247faff984c16ce0d1eefbf9367c32d01451aaa309`, cuatro PDF
y 5.165.974 bytes. Conserva los 976 pasajes y 15 relaciones; la anterior
`9fb669de9b8930ab1b35af8f5dcc84f7ba3a387893638be6f4f4d75c505914e8` permanece
legible. Auditoría independiente **Verified**; 25 comprobaciones HTTP offline
confirmaron bytes y cabeceras sin intentos de red. El contrato OpenAPI/documentación
pasó su prueba; el guard bloqueó una comprobación IPv6 de urllib3 antes del syscall,
sin crear base de datos ni importar torch. El servidor vivo y visor siguen **Planned**.


Preparaciones de curvas 420 **Verified**: seis manifiestos, BGE/Laya en épocas
1/2/4, con 1.254 miembros comprobados por hash. Conservan batch 4 y el endpoint
primario fijado en época 8; no seleccionan checkpoint por resultados. Inferencias
de curvas y calidad de sus respuestas siguen **Planned**.


Continuación R: runtime R4 y preparación **Verified**, con 44 respuestas
conservadas, una intención sin observación ni repetición y 711 trabajos nuevos.
La auditoría verificó imports congelados, retención previa de la respuesta y
lectura de miembros autenticados. R2/R3 rechazados permanecen **Historical**.
Los consumidores V9/costes V5 y su auditoría son **Verified**, con 221 pruebas.
R4 se detuvo tras 69 respuestas nuevas cuando OOMD terminó Ollama. Quedan
113 respuestas conservadas, dos resultados sin respuesta observada y 641 trabajos
jamás intentados. Continuación R5 y mitigación por ciclos de siete **Planned**.
Las intenciones no se repiten ni confirman inferencia o coste.

A: packing de 1.020 bundles, cobertura recomputada y preparación de 540 trabajos
**Verified**. No hubo discrepancias en las 1.020 filas. En tune, A-OFF y las dos
variantes primarias conservan evidencia completa en 17/30 preguntas respondibles;
los reordenamientos, en 7/30 y 4/30. El ejecutor A3 requiere corregir retención y
JSON no canónico antes de generar. Calidad de respuestas y puerta A **Planned**.


Ledger de checkpoints de extracción **Verified**: consolida las 6.138 páginas de
88 PDF (5.785 digitales y 353 OCR), con siete HTML separados. Se recomprobaron
6.316 archivos de entrada. Conserva 96 candidatos a página vacía y 39 páginas con
avisos, sin clasificarlos como fallos ni promover elegibilidad. Esta consolidación
no realiza revisión visual o jurídica; comparación de extractores y AJ-01 siguen
**Planned**. El ledger inicial permanece conservado.

A4 **Verified** en un primer ciclo real: siete respuestas conservadas, siete
técnicamente completas, ningún resultado desconocido y descarga/ausencia del modelo
confirmadas. Runtime y consumidores auditados: 35 y 252 pruebas, respectivamente.
La continuación de 533 trabajos está en ejecución (**Planned** hasta completar y
verificar); su evaluación jurídica sigue **Planned**.
R5 conserva 113 respuestas observadas y dos resultados desconocidos, con 641
trabajos nuevos; diseño **Verified**, implementación y ejecución **Planned**.


R5, implementación **Implemented**: runtime multicapa congelado con 22 pruebas y
consumidores fijados a su hash con 290 pruebas y Ruff **Verified**. Preserva las
113 observaciones y los dos intentos sin respuesta; sólo planifica los 641 trabajos
nunca intentados. La retención del primer desconocido queda desconocida; en el
segundo, no iniciada, conservando el intervalo de transporte observado. Auditoría
independiente final, preparación real y generación R5: **Planned**. A4 continúa
con su runtime y consumidores previamente auditados.


Preflight real R5 **Verified** como rechazo: la preparación se detuvo antes de
crear salida por un separador de prompt incompatible con R1. El contraste de los
756 trabajos conserva sus prompts y hashes originales; no hubo generación R5.
La corrección y nueva preparación quedan **Planned**. El helper de identidad A4
ya exige recibo privado incluso sin marcador de origen: 293 pruebas y Ruff, más
retest independiente del hallazgo, **Verified**; generación A4 continúa sin cambios.


A4: generación técnica **Verified** en la recuperación del 24/10/2026: 540 respuestas
guardadas, 538 técnicamente completas y ningún intento sin respuesta observada.
Se verificaron los hashes de 1.162 miembros del replay y siete de su recibo de
ejecución. La auditoría independiente del lote completo, los costes y su evaluación
jurídica siguen **Planned**; ninguna puerta AJ se cierra por este resultado.


A4 **Verified**: auditoría independiente del lote completo (540 capturas, 538
técnicamente conformes, dos truncados conservados) y de los 78 ciclos. Los
consumidores congelados V15/CostV9 produjeron costes del componente de generación
y el primer paquete de revisión; no hay evaluación jurídica nueva ni latencia
end-to-end. R5 **Verified** sólo para su primer ciclo: siete respuestas nuevas,
120 objetos totales y dos intentos heredados desconocidos, sin reintento; quedan
634 trabajos nuevos. La auditoría independiente de este ciclo está **Verified**; su continuación de
634 trabajos está en ejecución, con máximo siete intentos por residencia y sin
reintento automático. El cierre del lote completo sigue **Planned**.

Primer lote jurídico A4: doble anotación y comprobaciones de adjudicación del
coordinador **Verified** sobre 45 salidas de tres preguntas; cinco controles
reutilizados se mantienen separados. Se resolvieron 18 desacuerdos de componentes
y se conservó un juicio desconocido. La auditoría independiente del paquete final
y la evaluación de las 540 salidas siguen **Planned**. R5 continúa activo sin
reintentos. Los componentes V2 de evaluación por página y agregación de extracción
están **Verified** con 19 y 18 pruebas y auditorías independientes; aún no producen
resultados de fidelidad de los cuatro extractores. Las 12 puertas AJ siguen abiertas.

## Cierre de AJ-plan-v2 (2026-11-14)

La frase anterior ("Las 12 puertas AJ siguen abiertas") es **Historical**. Las 12 puertas
AJ-00–AJ-11 están **cerradas con limitaciones**. Cada una tiene carpeta congelada,
preregistro y decisión, y sus hashes fueron verificados de nuevo. Ver
[docs/research/derecho/estado-gates-2026-11-14.md](docs/research/derecho/estado-gates-2026-11-14.md).

AJ-10 v4 (**Verified**): 30 preguntas de la prueba reservada sellada HO-PE-v1, revisión
ciega doble y adjudicación sin la clave de condición.

| Sistema | Correctas y respaldadas | Citas erróneas o inventadas |
|---|---|---|
| Atenex + Opus 5.5 (API, presupuesto según ventana, contrato v2) | 29/30 | 0 % |
| Claude.ai con el documento oráculo | 27/30 | 0 % |
| ChatGPT con el documento oráculo | 26/30 | 3 % |
| ChatGPT sin archivos | 17/30 | 30 % |
| Claude.ai sin archivos | 11/30 | 33 % |

- Frente a los chats con el documento, la diferencia no se demuestra: +6,7 pp [−6,7; +20] y
  +10 pp [0; +23,3].
- Frente a los chats sin archivos, Atenex es mejor por +40 y +60 pp. Las 220/220 citas
  literales de Atenex existen en el texto oficial.

Recomendación de producto:
- usar `ATENEX_EVIDENCE_BUDGET_MODE=window` con modelos de ventana grande;
- la verificación genérica y el reranker enchufable (`ATENEX_PASSAGE_RERANKER`) están
  **Implemented** y desactivados por defecto;
- la recuperación por faceta y el rol de fuente en la ingesta siguen **Planned**.

## Ruta de chat alineada (2026-11-14)

La recomendación anterior está ahora en la ruta de chat de la aplicación (**Implemented**; pruebas con dobles
**Verified**, sin LLM ni reranker reales). La frase "el rol de fuente en la ingesta sigue **Planned**" es
**Historical**; la recuperación por faceta sigue **Planned**.

Para activar la configuración validada, hecha genérica, basta `ATENEX_PIPELINE_PRESET=recommended` en
`backend/.env`. Cualquier valor explícito prevalece sobre el preset.

| Pieza | Qué hace en el chat | Ajuste |
|---|---|---|
| Recuperación Q5 | Reformulación generativa fusionada, casi duplicados, prior por rol de fuente | `ATENEX_RETRIEVAL_*` |
| Reranker enchufable | Pool de 100 por puntuación fusionada, texto completo, `BAAI/bge-reranker-v2-m3` | `ATENEX_PASSAGE_RERANKER*`, `ATENEX_RETRIEVAL_POOL_SIZE` |
| Evidencia según ventana | Pasajes completos en orden de ranking hasta llenar la ventana; el historial cuenta | `ATENEX_EVIDENCE_BUDGET_MODE=window`, `ATENEX_LLM_CONTEXT_TOKENS` |
| Contrato v2 | Oraciones numeradas, JSON con esquema, historial, citas literales copiadas por Atenex | `ATENEX_ANSWER_CITATION_CONTRACT=sentence_ids` |
| Verificación | Anclas, cifras, discrepancias → respuesta, con salvedades o abstención, visible en la UI | `ATENEX_ANSWER_VERIFICATION` |
| Rol de fuente | Subida, importación, reglas o manifiesto `atenex-sources.json` y `PATCH /documents/{id}` | `source_role` |

- Desde el 2026-11-14 el valor por defecto es `recommended` (**Implemented**). `ATENEX_PIPELINE_PRESET=legacy`
  recupera el comportamiento anterior; las pruebas fijan `legacy` en `backend/tests/conftest.py` y
  `test_pipeline_preset.py` comprueba el nuevo valor por defecto. La frase anterior "el valor por defecto sigue
  siendo `legacy`" es **Historical**.
- `backend/.env` usa `ATENEX_LLM_BACKEND=anthropic` y `claude-sonnet-5-5`; la clave se lee del entorno
  (`ANTHROPIC_API_KEY`), nunca del archivo. `GET /health/dependencies` tiene sondas para `anthropic` (sin llamada
  facturada: clave presente y ventana conocida) y `openai_compatible` (`GET {llm_url}/models`).
- **Verified** en vivo el 2026-11-14 (API + worker + frontend, preset `recommended`, Sonnet por API, sobre una copia
  de la base): una consulta en la UI devolvió veredicto verificado con 10/10 afirmaciones ancladas y 15 citas
  literales; un documento subido con `source_role=norma` quedó listo en unos 10 s y la respuesta (6 s) llevó 3/3
  afirmaciones ancladas con el rol en la evidencia. Detalle de calidad sobre exámenes oficiales en
  [resultados/40](docs/research/derecho/resultados/40-examenes-oficiales.md).
- Al arrancar, la API aplicó las migraciones aditivas a `backend/atenex_nova.db` (columnas anulables nuevas en
  `citations` y `documents.source_role`); el historial no cambió (67 consultas, 43 respuestas).
- Con Ollama o llama.cpp, el modo `window` exige `ATENEX_LLM_CONTEXT_TOKENS`; sin él la API no arranca.
- El checkpoint BGE ajustado al corpus jurídico solo se usa si se configura
  (`atenex_nova/legal_evidence/settings_profile.py`).
- El código jurídico es una extensión de investigación: `atenex_nova.main` ya no expone `/legal-sources`; la app
  jurídica se compone en `atenex_nova.legal_evidence.live_app`.

Detalle en [baseline](docs/baseline.md), [arquitectura backend](docs/architecture-backend.md) y
[API](docs/api-endpoints.md).

## Paquete P0: razonamiento, contrato v3 e índice estructural (2026-12-15)

Cambios mínimos para que la ruta de chat pueda reproducir el brazo E3-BX
([E3](docs/research/derecho/analisis-rag-2026-11-30/experimentos/e3/README.md), +2,4 a +2,8 pp sobre Sonnet sin
evidencia; [auditoría §7.3](docs/research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md), P0).
Estado: **Implemented** con pruebas unitarias y dobles (sin API facturada, sin Qdrant ni base viva). La exactitud
de la ruta de producto con estas piezas sigue **Planned**: requiere indexar el corpus del arnés y P1.

- **Razonamiento por llamada.** `AnthropicAdapter.generate(..., effort=, max_output_tokens=)`; nunca envía
  `thinking`, `budget_tokens`, `temperature` ni `top_p` (en Sonnet/Opus 5.5 el pensamiento es adaptativo y solo se
  regula con `output_config.effort`). Ajustes: `ATENEX_LLM_EFFORT` (respuesta; **el valor por defecto pasa de
  `medium` a `xhigh`**), `ATENEX_RETRIEVAL_REWRITE_EFFORT` (`low`; también es el defecto del adaptador para
  cualquier llamada que no fije esfuerzo), `ATENEX_LLM_DRAFT_EFFORT` (`high`) y `ATENEX_LLM_MAX_OUTPUT_TOKENS`
  (32 000, tope absoluto con pensamiento incluido). Con `anthropic` la reserva de salida de la ventana es
  `max(respuesta + 8 000, tope)`. `usage.output_tokens_details.thinking_tokens` queda en el resultado y en
  `evidence_trace.sentence_citations.generation`. Consecuencia en vivo: con `backend/.env` actual (Sonnet, sin
  `ATENEX_LLM_EFFORT`) las respuestas pasan a `xhigh` con más coste y latencia, y la reformulación pasa de `medium`
  a `low`. Que haya `thinking_tokens > 0` en llamadas reales no se ha medido.
- **Contrato v3** (`ATENEX_ANSWER_CITATION_CONTRACT=sentence_ids_v3`; `AnswerContract.V3`,
  `INSTRUCTION_V3` en `legal-pe` y `GENERIC_ES_V3`). Evidencia primero y pregunta al final; esquema con
  `analysis` y `claims` antes de `answer`; cada afirmación con `basis: passages | own_knowledge` (las de pasajes
  citan `pN.sM`/`aN.sM` como en v2; las de conocimiento propio no llevan citas y se muestran con
  `[conocimiento propio]`); el texto oficial aplicable prevalece salvo modificación o derogación anterior a la fecha
  consultada; nunca abstenerse si hay que elegir; `insufficiency` solo informativa. **v2 sigue intacto y es el
  valor por defecto**, también con el preset `recommended` y con `legal-pe`: v3 se activa explícitamente
  (`legal_evidence/settings_profile.legal_pe_reasoning_environment()` da la configuración E3-BX completa), porque
  el texto JSON de v3 no se ha medido en el benchmark (E3 midió un prompt de texto libre).
- **Modo estricto compatible con v3.** Las afirmaciones `own_knowledge` no exigen citas ni anclaje y no producen
  422; una respuesta solo de conocimiento propio pasa con veredicto `unverified` e issue `own_knowledge_only`. Las de
  `passages` siguen verificándose (al menos una anclada; `grounding_score` = fracción anclada de ellas). En v3 la
  verificación estructural corre siempre, al menos como `report`. La API expone `claims[].basis`
  (`anchored=null` en las de conocimiento propio) y `evidence_trace.sentence_citations.own_knowledge_claims`.
- **Índice estructural norma + artículo y flujo «borrador → artículos → respuesta».** Dominio puro portado de E4:
  segmentación en artículos (`article_segmentation.py`), extractor de citas (`norm_citation_extraction.py`) y
  resolución (`norm_citation_resolution.py`); el catálogo de 56 normas, alias, números y abreviaturas es dato del
  perfil `legal-pe` (`corpus_profiles/legal_pe_norms.py`). Puerto `StructuralIndexPort` y adaptador SQLite en un
  archivo aparte (`ATENEX_STRUCTURAL_INDEX_PATH`, por defecto `backend/storage/structural_index.sqlite3`), creado
  bajo demanda: no toca `atenex_nova.db`. Se llena con `backend/scripts/build_structural_index.py` a partir de
  textos planos; la ingesta aún no lo construye (**Planned**, depende del troceado por artículo de P1). Con v3 y un
  perfil que lo admita (`ATENEX_STRUCTURAL_ARTICLE_EVIDENCE=profile`; apagado fuera de `legal-pe`), la respuesta
  genera antes un borrador a libro cerrado (`high`), extrae las citas de la pregunta y del borrador, trae el texto
  oficial de hasta 12 artículos y lo pone como `[aN]` antes de los pasajes `[pN]`. El borrador no llega al prompt
  final (solo sus artículos); si falla o no hay índice, la respuesta sigue con los pasajes.
- **Verified** (2026-12-15, scratchpad, sin red): el port reproduce exactamente los scripts de E4: extracción
  idéntica en 2 544 textos (respuestas de los chats, E1/E1X/E2 y las 424 preguntas; 9 182 citas), segmentación
  idéntica en las 56 normas (10 689 artículos, mismos offsets y completitud) y mismo estado en las 3 332
  resoluciones. Unitarias: 696 pasan (584 previas, 60 nuevas de P0 y 52 de P1 presentes en el checkout). Con `window`, v3 empaqueta pasajes completos igual que v2.

## Primera etapa por perfil de recuperación (P1, 2026-12-15)

**Implemented** (52 pruebas unitarias nuevas; 694 unitarias pasan). Primera etapa de `legal-pe` **Verified** offline:
base completa en el pool de 100 en **60/60** casos de control y **27/38** errores (antes 29/60 y 22/38). El producto
indexado de extremo a extremo con esta configuración sigue **Planned**. Detalle en
[auditoría §10](docs/research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md) y en
[baseline](docs/baseline.md).

| Pieza | `legal-pe` | Ajuste |
|---|---|---|
| Router | todo lo automático a `factual_local`; marcadores con contexto | `ATENEX_RETRIEVAL_ROUTE_DEFAULT` |
| Facetas | apagadas (`generic-es`: peso 0,3, sin cabeceras de plantilla) | `ATENEX_RETRIEVAL_FACETS`, `..._FACET_WEIGHT` |
| Fusión | RRF k=60 de pesos iguales, solo trozos, 1 000 candidatos por canal | `ATENEX_RETRIEVAL_FUSION`, `..._POOL_SOURCE_TYPES`, `..._CANDIDATE_DEPTH` |
| Léxico (colección nueva) | BM25 español con `Modifier.IDF` | `ATENEX_SPARSE_ENCODER=bm25` |
| Denso (colección nueva) | 768-d | `ATENEX_EMBEDDING_DIMENSION_OVERRIDE=768` |
| Troceado (ingesta nueva) | artículo entero y «Artículo N.-» en el texto | `ATENEX_CHUNK_ARTICLE_UNITS=true` |
| Reranker | *checkpoint* por perfil, ventanas sin truncar la pregunta | `ATENEX_PASSAGE_RERANKER_PROFILE_MODELS`, `..._OVERFLOW=windows` |

Las piezas de índice cambian la huella del contrato de embeddings, así que hay que indexar en una colección nueva.
Las colecciones existentes no cambian.

## Medición final en el conjunto reservado (2026-12-15)

**Verified** con el arnés de investigación; no es el endpoint del producto.

El conjunto tiene 1 031 ítems nunca vistos de exámenes oficiales peruanos de 2024, con la clave sellada hasta
congelar las respuestas. Lo midió Atenex final, compuesto así:
- voto de Sonnet `high`, Opus `medium` y E3-BX sobre el corpus ampliado;
- ruta profunda con agente en los ítems inciertos.

| Sistema | Exactitud | Frente a Atenex final |
|---|---|---|
| **Atenex final** | **83,6 %** | — |
| Sonnet solo | 78,7 % | Atenex gana por +4,95 pp, IC [3,0; 7,0], p < 10⁻⁶ |
| Opus solo | 82,4 % | Atenex gana por +1,3 pp, no demostrado |

Detalle en
[resultados/41](docs/research/derecho/resultados/41-atenex-final-razonamiento-y-holdout.md). El siguiente paso es
Atenex como capa para cualquier LLM sobre corpus privados
([plan](docs/research/derecho/analisis-rag-2026-11-30/plan-corpus-privados.md), **Planned**).
