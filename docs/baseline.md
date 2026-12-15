# Atenex Nova — contrato de producto

Estado del documento: **Implemented** como contrato vigente. El core determinista
existe y su smoke acceptance está **Verified**; proveedores semánticos vivos,
reranking concreto y la matriz exhaustiva de release siguen marcados por separado.

## Producto

Atenex Nova es un framework de memoria documental para respuestas fundamentadas
sobre corpus complejos. La orientación aprobada el 2026-10-18 prioriza el motor
documental y su integración futura con distintos LLM; [ADR-0008](decisions/0008-document-memory-framework.md)
contextualiza la anterior prioridad de Repo Context. Ver [visión y componentes](vision-atenex.md).

`atenex-context` es la especialización implementada para código: construye un índice
verificable del worktree y lo expone por CLI/MCP. Mantiene su bounded context,
modelos y contratos; no es un wrapper del pipeline documental. El motor de código
es general: Atenex y `client-romero` son targets de aceptación, no reglas especiales.

El RAG documental es un subsistema mantenido y la base del caso de investigación
jurídico, prioritariamente penal/procesal penal peruano. Sus capacidades jurídicas
nuevas y la portabilidad universal del generador son **Planned**. La generación
actual tiene adapters Ollama, llama.cpp y OpenAI-compatible. Este último está
**Implemented** con verificación mediante transportes simulados; no implica
validación viva de todos los proveedores compatibles.

Su adapter de respuestas Ollama
solicita texto visible (`think=false`); Atenex conserva en su propia capa de
aplicación la planificación, evidencia y verificación. Los marcadores heurísticos
de ruta se comparan como palabras o frases completas, no como subcadenas. La UI
reconcilia respuestas persistidas cuando se interrumpe el transporte y no elimina
el turno pendiente mientras el backend continúa procesándolo.
El perfil de idioma explícito de una colección prevalece sobre la detección de la
consulta; en un corpus `es`, generación, reparación y respuesta se mantienen en
español sin una etapa de traducción. Las preguntas simples no se convierten en
`multi_hop` por llevar signo de interrogación ni adoptan síntesis global solo porque
se recuperó un resumen. El grounding combina de forma conservadora la señal
determinista y la revisión LLM: esta última puede reducir, pero no inflar, score o
veredicto. Cada marcador `[n]` —incluidos grupos como `[2, 4]`— debe corresponder a
evidencia citable y a un enlace resuelto; el sistema no fabrica marcadores al final
de una respuesta.

### Contrato vigente del RAG documental

Estado de implementación: **Implemented**. Estado de validación: **Verified** en
pruebas focalizadas del checkout. Estado del corpus vivo reconstruido con este
contrato: **Planned**. La calidad comparable a NotebookLM y el aprendizaje continuo
no forman parte de los claims actuales.

La implementación mantenida:

- aplica una allowlist al importar corpus y excluye metadata administrativa,
  sidecars, bases, archives, dependencias, builds y symlinks fuera del root;
- reconoce transcripciones y conserva timestamps, offsets de fuente y metadata
  estructural fuera del cuerpo dominante;
- subdivide incluso un nodo individual sobredimensionado con hard cap de 800 tokens,
  overlap de 80 y spans trazables;
- separa inputs de embedding para query y documento, registra el fingerprint de
  compatibilidad `emb-v2`, procesa Ollama en lotes ordenados y validados y omite
  perfiles PurePy legados incompatibles;
- usa dense Qdrant como camino primario cuando está disponible, valida schema/dimensión
  publica upserts en lotes idempotentes y limita el fallback PurePy exhaustivo por
  cardinalidad;
- evita inicializar Docling para TXT y usa un lock advisory de proceso que permite
  reiniciar el único worker SQLite después de un crash sin confundir archivo
  persistente con dueño vivo;
- pagina el inventario completo de documentos y summaries, contextualiza follow-ups
  y ejecuta variantes deterministas acotadas para rutas complejas; la fusión RRF
  conserva la procedencia de cada etapa;
- crea exactamente un summary de sección por chunk y uno de documento con procedencia;
  una operación explícita reduce esos summaries a una memoria extractiva de colección
  única y embebible;
- evalúa una barrera temporal de readiness para chunks, propositions, summaries,
  embeddings, graph y visual cuando corresponda, y en reanudación degrada `READY` y
  agenda la reparación mínima de artefactos incompletos;
- bloquea consultas mientras haya rebuild, estados transitorios, una colección vacía
  o ningún documento `READY`; los documentos `FAILED` quedan fuera y se informan como
  corpus gap. Toda evidencia recuperada se valida y rehidrata desde SQL, y un payload
  con fingerprint incompatible se descarta;
- limpia de forma simétrica e idempotente chunks, propositions, summaries, visuales,
  aristas y sus representaciones candidate/Qdrant antes de reparse o rebuild;
- empaqueta evidencia por relevancia, cobertura y citabilidad; las rutas global,
  jerárquica y argumentativa ejecutan maps acotados y una reducción final;
- segmenta la salida en claims, audita citation binding y soporte léxico por claim y
  permite que el verificador LLM reduzca, pero no eleve, el veredicto determinista;
- devuelve metadata de evidencia compacta y hace visible en la UI un verdict
  `unverified`, `conflicting`, sin citas o con grounding bajo.

La memoria de colección entregada es extractiva y su procedencia es explícita; no es
todavía una jerarquía temática aprendida. La barrera de readiness usa artefactos y
timestamps de jobs, no un `generation_id` común con activación atómica en SQL,
Qdrant, candidate indexes, summaries y graph. El grafo permanece heurístico e
intra-documento. El reranker neural vivo y calibrado tampoco está **Verified**.

Por tanto permanecen **Planned**: `generation_id` y activación atómica definitivos,
reconciliación completa entre stores, rebuild limpio del corpus vivo, benchmark Jesús
G de 150 preguntas con revisión humana, reranker vivo calibrado, grafo cross-document
evaluado y comparación reproducible con NotebookLM/EOS. El estado por entrega y las
puertas G0–G6 se registran en
[plan-rag-sintesis-corpus.md](plan-rag-sintesis-corpus.md). La evidencia causal está
en [auditoria-rag-respuestas-sota-2026-08-02.md](auditoria-rag-respuestas-sota-2026-08-02.md).

## Investigación jurídica y contrato de evidencia

El [dossier](research/README.md) y la [guía](research/derecho/guia-tecnica.md)
definen el siguiente caso de uso. El inventario y sus hashes están **Verified**;
la lectura jurídica completa, gold experto, resolución normativa/temporal y
benchmark end-to-end siguen **Planned**. Los ejemplos semilla no son un test ciego.

Toda afirmación de calidad deberá identificar corpus/snapshot, configuración,
baseline, métrica y evidencia de ejecución. Ni las tablas de la tesis ni las
pruebas de código se convierten automáticamente en resultados jurídicos. Para
ese dominio se separan cita existente, soporte del claim y aplicabilidad de la
fuente a los hechos. Las memorias derivadas no sustituyen los originales.

El [plan Atenex jurídico](plan-atenex-juridico.md) desarrolla el alcance **Planned**:
penal/procesal como MVP y ampliaciones arbitral, empresarial, tributaria/SUNAT y
municipal. Exige distinguir fuente ausente, hechos insuficientes, error de extracción,
fallo de recuperación, diferencia de versión y conflicto jurídico candidato.
La comparación usa benchmarks de sus autores/organizadores y un gold peruano propio;
ningún resultado permite anticipar superioridad universal. La correspondencia de los
95 originales/TXT y el HTML está **Verified**, pero su fidelidad integral no lo está.

La [ejecución técnica inicial](research/derecho/ejecucion-aj00-aj03-2026-10-18.md)
está **Implemented / Verified**: snapshot de 192 archivos, inventario por página,
derivados de 88 PDF/6.138 páginas y siete HTML, incluyendo 353 páginas OCR. Las
233 páginas de los 14 TXT de aviso tienen derivados nuevos, sin reemplazar los
legados ni certificar fidelidad. Las anclas se vinculan al hash fuente y a la
extracción; el prototipo de evaluación comprueba evidencia estructural y deja
corrección jurídica sin puntuación. Pasaron 25 pruebas técnicas focalizadas.
Por indicación de Mark, dos agentes GPT-6.1 `ultra` realizan esta ronda de revisión
independiente de desarrollo, ya contrastada por el coordinador con 84 citas
verificadas. La validez jurídica externa, la revisión integral y las puertas
AJ-00–AJ-03 completas permanecen **Planned**. Este trabajo no modifica el runtime
de ingesta documental ni publica generaciones en SQL/Qdrant.

La revisión **AJ-plan-v2** integra la investigación externa y obliga a separar
ranking, cascada, aplicabilidad y destilación, con configuraciones y evidencia de
ejecución por rama. El [runner diagnóstico dev28](research/derecho/experimento-dev28-2026-10-18.md)
implementa bundles independientes con hash y CEI/CC por spans/conjuntos alternativos,
con pruebas focalizadas; su integración al pipeline vivo sigue **Planned**.
El piloto de desarrollo reúne 240 preguntas con doble revisión automatizada y
adjudicación: 192 respondibles, 46 insuficientes y dos ambiguas. La normalización
conserva 369 unidades y 370 spans verificados. Su baseline BM25 sobre cinco fuentes
completas obtiene cadena suficiente en 169/192 casos entre los candidatos y
123/192 tras packing de 3.000 tokens; rankings y cobertura fueron recalculados
independientemente. La adjudicación automatizada de agrupación está **Verified**
sobre candidatos acotados: 154 componentes operativos y 138 conservadores. No
certifica independencia ni búsqueda exhaustiva de pares. El test reservado y el
split aprobado siguen **Planned**.
Dev28 tiene 252/252 respuestas adjudicadas sobre 28 preguntas y tres repeticiones
por configuración. En respondibles, el criterio completo es 18/78 para H0 y 24/78
para BGE y Qwen; los intervalos exploratorios no permiten afirmar superioridad.
Los dos casos insuficientes tienen desenlace separado. No son 252 preguntas
independientes ni una evaluación confirmatoria.
El replay entre generadores está **Verified** en ejecución técnica: Gemma completó
252 salidas con los prompts/bundles congelados; 245 cumplen el esquema y siete
fallan. El proceso original terminó con código 143 tras 251 salidas; la recuperación
generó solo la pendiente y verificó que las anteriores conservaran sus hashes.
Las comparaciones causales completas siguen **Planned**.
El empaquetado de revisión de réplicas está **Implemented**: conserva fallos de
formato y truncamientos, verifica identidad de prompts/bundles y separa estado
técnico de corrección jurídica. Cinco pruebas focalizadas pasaron. El primer
paquete de Gemma contiene 108 salidas observadas y los otros dos, 72 cada uno,
todos con doble revisión automatizada y adjudicación. Cada lote incluye cinco controles
reutilizados excluidos del resultado; no son nueva calibración independiente.
El visor conserva la salida original y distingue fallos técnicos de juicios
jurídicos incluso con claims malformados; tres regresiones pasan. La captura G2
final `comparison-capture-04.html` contiene las 252 salidas, sus 252 juicios,
415 citas canónicas y los siete fallos de formato; su QA visual sigue **Planned**.
En las 26 preguntas respondibles, con tres repeticiones, Gemma obtiene 24/78,
27/78 y 24/78 respuestas completas y soportadas para H0, BGE y Qwen. Frente al
primer generador, las diferencias son +6/78, +3/78 y 0; los intervalos
exploratorios por ocho grupos incluyen cero. Los errores materiales pasan de
10/9/4 a 5/5/10 respectivamente: la regresión con Qwen como reranker se conserva.
Prompts y evidencia son idénticos, pero familia, tokenización y contexto difieren
(8.192 frente a 16.384); no se atribuye un efecto aislado al modelo o a Atenex.
El soporte semántico se juzga contra el pasaje suministrado identificado por la
cita, separando fidelidad de la cita y cobertura; no es entailment de la cita corta
por sí sola. Los dos casos insuficientes se reportan aparte.
La generación adicional Jina/Laya/Jeff está **Verified** en terminación de sus 252
salidas con protocolo Qwen original; 251 cumplen esquema y una conserva fallo.
Los siete lotes están **Verified** como revisión automatizada: 252 salidas sobre
28 preguntas, doble anotación, adjudicación y 35 controles reutilizados superados
y excluidos. En las 26 respondibles, el criterio completo obtiene Jina23/78,
Laya4/78 y Jeff9/78; los seis resultados por configuración de las dos preguntas
insuficientes se separan. Jeff conserva tres juicios de conclusión/error material
no resueltos en respondibles y dos de error material en insuficientes; no se imputan.
La comparación con H0/BGE/Qwen está **Verified** como diagnóstico automatizado: la
auditoría independiente reprodujo agregado y nueve pares sin diferencias.
Las ambigüedades de anclaje por espacios tienen coordenadas alternativas y una
sensibilidad estricta separada. Las guardas rechazan crédito de cita inválida y
consumo de adjudicaciones alteradas; el visor separa crédito y soporte semántico.
E0 tiene 360 trabajos congelados, generación técnica completa y doble revisión,
adjudicación y agregado automatizados **Verified** sobre desarrollo conocido.
Los contratos inmutables de `legal_evidence` y la expansión acotada con incidencias
están **Implemented**, con store local de generaciones por hash, publicación
atómica, reanudación y rollback. La conexión a la API y la publicación conjunta
en SQL/Qdrant permanecen **Planned**. El resolver
de citas permite equivalencia solo de espacios con offsets originales; soporte
semántico y aplicabilidad siguen separados. Dieciséis pruebas focalizadas verifican
estos componentes, sin acreditar calidad jurídica end-to-end.
La deduplicación de una coincidencia exacta y su variante sin espacios extremos
está **Verified** mediante siete pruebas del resolver, incluidas dos regresiones
nuevas. Se preservan coincidencias en ubicaciones distintas y auditorías anteriores.
`assess_evidence` está **Implemented** y comprueba un plan revisado contra el
inventario completo de una generación. Separa fuentes ausentes, fallos de retrieval,
pérdidas de packing, texto defectuoso y hechos faltantes; basta una cadena alternativa
completa y conserva conflictos candidatos sin resolverlos. Nueve pruebas adicionales
de retirada, alternativas, corrupción y alcance temporal pasaron. La salida
`covered_by_plan` expresa cobertura del plan, no suficiencia jurídica universal;
descubrimiento de requisitos e integración en el pipeline vivo siguen **Planned**.
La referencia temporal explícita por pasaje está **Implemented**. Builder y
assessor comparan intervalos con el evento y fecha declarados para ese pasaje;
sin evento, fecha o identificadores de base de selección, mantienen estado
desconocido. `fact_date` y `known_at` no suplen esa selección. No se eliminan
pasajes fuera de ventana ni se resuelven automáticamente transitorios o
favorabilidad. Los IDs de base son trazabilidad declarada, no validación de su
contenido jurídico. **Verified**: 29 pruebas focalizadas de temporalidad, bundles,
assessment y store; ruff limpio y mypy sin errores en diez archivos del módulo.
Los artefactos experimentales anteriores conservan sus contratos y hashes.
La revisión independiente confirmó el rechazo de referencias de otra generación,
incluso cuando el pasaje no se empaqueta; no quedaron hallazgos abiertos en ese
cambio acotado. No sustituye una auditoría integral del pipeline.
Las referencias E0 están **Verified** como adjudicación automatizada de desarrollo:
24 preguntas, 18 respondibles, seis insuficientes, 62 claims y 29 unidades exactas.
Las anotaciones temporales y el soporte de ausencia por pregunta/manifiesto se
conservan como referencias, sin convertirlos en hechos de entrada de recuperación.
Siete pruebas focalizadas verifican el normalizador. Se adjudicaron 15 relaciones
documentales, seis con destino desconocido, y cuatro observaciones separadas;
están publicadas solo en el inventario local tipado, sin pipeline vivo. El diagnóstico BM25 sobre cuatro PDF
completos conserva evidencia suficiente en 10/18 casos entre top100 y 4/18 tras
packing de 3.000 tokens. Rankings y cobertura se recalcularon independientemente;
no se volvió a medir tokenización/decisiones greedy en esa auditoría. La ejecución
completa de E0-CURRENT/MULTI/TIME/LINKS/FULL y su calidad de respuesta siguen **Planned**.
La preparación de candidatos y bundles CURRENT/MULTI/LINKS está **Implemented**.
CURRENT conserva 808 ventanas editoriales y MULTI 943 multiversión; BGE ordenó
48 pools de 100 candidatos, sin truncamiento, y se prepararon 72 bundles con
presupuesto de 3.000 tokens. La cobertura completa tras packing es
1/18, 4/18 y 6/18; la auditoría independiente de los 72 resultados está **Verified**.
Tres fallos de las guardas fueron corregidos mediante schema estricto y replay
desde rankings congelados; v3 conserva por bytes los 72 bundles. El reaudit de
esas correcciones está **Verified**: 1.505 comprobaciones, 27 probes y 44 pruebas
de la selección auditada pasan. Las 162 relaciones consideradas de LINKS no
son cadenas completas: solo cuatro tienen extremos y procedencia dentro del pack.
El preparador rechaza metadata alterada y reclasificación de anclas;
23 probes independientes y 11 pruebas pasaron, con 50 archivos de datos/pools
idénticos en la reproducción corregida. La temporalidad documental tiene 15 hechos
de las cuatro fuentes originales revisados independientemente, vinculados a
sujetos concretos; no activa selección jurídica ni completa intervalos desconocidos.
El compilador exige recibo de review fijado por hash y verifica fechas/aritmética;
20 probes independientes cerraron dos fallos de integridad, sin cambios semánticos
en los 15 hechos/30 unidades. Los inputs de las 24 preguntas tienen doble extracción
y adjudicación automatizada: 15 fechas completas coinciden; no se seleccionó aún
un evento gobernante ni ley aplicable. El consumidor temporal está **Implemented**
como diagnóstico: 48 paquetes TIME/FULL cuentan pasajes, anotaciones de preguntas,
fechas y límites dentro de 3.000 tokens. La revisión documental fijó 32 bindings,
24 bloques y 52 unidades de prueba; diez afirmaciones acotadas conservan las
exigencias de las originales. Sólo se proyectan identidad, fechas y límites;
las afirmaciones materiales no se copian como respuestas anotadas. Cobertura
inicial TIME 3/18 y FULL 2/18; la auditoría de implementación reprodujo 48 paquetes
byte por byte, con 1.368 checks, 26 probes y 34 pruebas aprobadas. No hay
generación E0, filtro jurídico ni cierre de la comparación end-to-end.
La auditoría independiente de cobertura está **Verified**: 48 filas recalculadas,
728 pasajes fuente y 307 ocurrencias empaquetadas comprobadas, 12 probes superados.
Ver [experimento E0](research/derecho/experimento-e0-2026-10-18.md).
La serialización/lectura tipada local está **Implemented**: los registros se
guardan sin un hash de generación autorreferencial; después de verificarlos se
vinculan a una referencia inmutable. El lector consulta el puntero activo una
sola vez. Rechaza versiones con identidad compartida y contenido incompatible,
relaciones revisadas con cita inválida, destinos resueltos ausentes y mezclas de
snapshot/generación antes de activar. **Verified**: 30 pruebas focalizadas de
serialización/store/publicador, ruff limpio y mypy sin errores en 11 archivos. La publicación
local E0 leyó de vuelta 943 ventanas y 33 anclas, con 15 relaciones; nueve raíces
pasaron expansión de prueba. El presupuesto de ese smoke se midió en caracteres,
sin presentarlo como tokens de modelo. La auditoría independiente verificó 976
spans contra cuatro originales y reprodujo dos fallos corregidos: tipos inválidos
aceptados y referencia directa no vinculada al snapshot del manifiesto. Nueve
probes de reaudit pasaron. El error posterior a reemplazar el puntero declara
durabilidad incierta y conserva la referencia visible; no promete rollback de
un commit ya visible. El publicador E0 prepara inventario y recibos en staging;
un fallo conserva diagnóstico y permite reintento sin exponer output parcial.
La republicación v2 reproduce el mismo hash de generación; API y publicación
SQL/Qdrant siguen pendientes. No se certificó pérdida súbita de energía.
El adaptador `OpenAICompatibleAdapter` y su selección explícita en el orquestador
están **Implemented**. Preservan uso ausente como `null`, fallos y cancelación;
una salida truncada no retorna como éxito. Veintidós pruebas de generación y
orquestación pasaron desde la raíz del repositorio, sin llamadas externas.
El replay local Qwen/Gemma tiene 252 salidas por generador revisadas; su carácter
confirmatorio y la integración end-to-end de estas capacidades siguen **Planned**.
La modalidad de referencia automatizada autorizada lleva procedencia explícita;
no se presenta como adjudicación humana. Ver secciones 6–11 del plan jurídico.

## Invariantes Repo Context

1. **Local-first.** La indexación determinista funciona sin red, GPU, Ollama ni
   Qdrant.
2. **Fuente verificable.** Código, pruebas y configuración actuales prevalecen sobre
   resúmenes, memoria e índice.
3. **Worktree real.** La identidad de una consulta incluye `HEAD` y un fingerprint de
   cambios confirmados y no confirmados.
4. **Índice derivado.** El índice puede reconstruirse. No contiene decisiones que no
   existan también en archivos versionados.
5. **Lectura segura.** MCP v1 no escribe archivos, no ejecuta comandos solicitados por
   el cliente y no sale del root autorizado.
6. **Evidencia.** Resultados estructurales incluyen ruta relativa, rango de líneas,
   hash de contenido y procedencia de la relación.
7. **Degradación explícita.** Un parser o servicio opcional ausente reduce cobertura,
   pero nunca se disfraza como recuperación completa.
8. **Generaciones coherentes.** Los lectores solo observan generaciones completas y
   atómicamente activadas.
9. **Presupuesto estricto.** RepoMap y paquetes de contexto respetan el presupuesto
   solicitado y declaran truncamiento.
10. **Sin segunda verdad.** Resúmenes sirven para navegar; antes de modificar, el
    agente debe leer la fuente exacta.

## Alcance funcional Repo Context v1

### Core determinista

Estado: **Implemented / Verified** en la suite focalizada y los dos repositorios
de aceptación.

- Descubrimiento Git-aware de archivos rastreados y no rastreados no ignorados.
- Fallback seguro para directorios sin Git.
- Snapshots por hashes de contenido, estado Git y fingerprint del worktree.
- Indexación incremental, no-op seguro para snapshots idénticos y reutilización por
  hash cuando existe un cambio parcial.
- SQLite sidecar con FTS5, símbolos, fragmentos, relaciones y componentes.
- Extracción sintáctica para Python, TypeScript, TSX, JavaScript, SQL y Java.
- Representación estructural-léxica para Markdown, JSON/JSONC, YAML, TOML, CSS y
  shell.
- Búsqueda exacta sobre la fuente viva y FTS5 adaptativo: intersección estricta,
  relajación determinista, prefijos, cobertura de términos y vocabulario bilingüe
  acotado; consulta del grafo por separado.
- Descomposición determinista de focos transversales y fusión RRF por path para
  separar offline, transporte, persistencia y autorización sin depender de un LLM.
- RepoMap reproducible con centralidad, foco fusionado, diversidad por subsistema y
  límite de tokens.
- CLI de indexación, servicio, estado y diagnóstico.
- MCP stdio de solo lectura con seis herramientas.
- Skill de proyecto portable para imponer el flujo overview → búsqueda → fuente →
  impacto/pruebas en Codex y Claude.

### Semántica requerida

Estado: **Implemented / Verified** para la composición obligatoria de Ollama, Qdrant,
readiness y RRF, tanto con fakes como con servicios vivos sobre Atenex Nova y
`client-romero`. El reranker concreto sigue **Planned**.

- Embeddings locales con contexto de archivo, símbolo y rol.
- Qdrant separado por repositorio y generación.
- Fusión RRF de señales exactas, léxicas, estructurales y semánticas.
- Puerto para reranking de un conjunto pequeño de
  candidatos; el adapter concreto sigue **Planned**.
- La indexación falla si no puede completar o reutilizar la proyección semántica.
- Un lock advisory de proceso por sidecar serializa como una sola operación la
  publicación SQLite y su proyección semántica requerida.
- El servidor no publica herramientas sin sentinel semántico compatible.
- `search_repo` y el foco de `repo_overview` usan fusión híbrida por defecto.

## Interfaces públicas

El ejecutable canónico es `atenex-context`:

```text
atenex-context index --repo PATH [--data-dir PATH] [--full]
atenex-context serve --repo PATH [--data-dir PATH] [--transport stdio]
atenex-context status --repo PATH [--data-dir PATH] [--json]
atenex-context doctor --repo PATH [--data-dir PATH] [--json]
```

MCP v1:

- `repo_overview`
- `search_repo`
- `get_symbol`
- `trace_symbol`
- `analyze_impact`
- `related_tests`

`trace_symbol` admite orientación entrante, saliente o `both`. `analyze_impact`
resuelve rutas exactas mediante el índice de paths, incluye siempre el archivo
objetivo y acepta archivos estructurales sin símbolos extraídos.

El contrato detallado y los envelopes de respuesta están en
[mcp-tools.md](mcp-tools.md).

Una integración local puede ejecutar `index` incremental inmediatamente antes de
abrir el transporte `stdio`, como hace
`backend/scripts/serve_repo_context_mcp.sh`. Esa preparación ocurre fuera de la
superficie MCP; durante la conversación las seis herramientas permanecen de solo
lectura. Para roots relativos, el launcher resuelve el directorio de trabajo del
proceso y exige que sea un checkout Git. Una configuración de proyecto puede pasar
además el checkout principal esperado para restringir el root a ese checkout o sus
worktrees. El registro global de Codex con `.` es **Historical**. Mark deshabilitó Repo Context
para Codex el 2026-10-11: no registrarlo, iniciarlo ni indexar con él sin petición
explícita posterior.

## Datos y seguridad

La ubicación predeterminada es:

```text
<repo>/.atenex/context/index.sqlite3
```

`--data-dir` permite mantener el sidecar fuera del repositorio. El scanner:

- normaliza rutas relativas POSIX;
- respeta `.gitignore`;
- excluye secretos, binarios, dependencias, builds, bases de datos y archivos
  demasiado grandes;
- rechaza escapes mediante `..` o enlaces simbólicos;
- ejecuta procesos con argumentos, nunca mediante shell;
- registra exclusiones y fallos de análisis.

Véase [indexing-and-storage.md](indexing-and-storage.md).

## Criterios de aceptación

El smoke manifest versionado cumple actualmente 13/13 hits, Recall@20 medio 1.0 y
MRR 0.90384615 sobre Atenex Nova y `client-romero`. Incluye regresiones para una
consulta natural de punta a punta del flujo offline y su `repo_overview`. Esto
demuestra la primera versión
usable, no sustituye el held-out set ni las mediciones de rendimiento descritas en
el protocolo completo.

- El conjunto gold de identificadores exactos obtiene 100 % de recuperación.
- Al menos 95 % de los archivos elegibles se analizan sintácticamente; todo resto
  queda diagnosticado y disponible por búsqueda léxica.
- Recall@20 mínimo de 0.85 y MRR mínimo de 0.65 en el conjunto versionado.
- Al menos 80 % de las tareas incluyen un archivo correcto dentro de 8 000 tokens.
- El modo híbrido no es inferior a la mejor señal individual en el conjunto global.
- MCP no modifica la fuente ni accede fuera del root.
- El mismo snapshot, configuración y consulta producen el mismo RepoMap.
- Atenex Nova y `client-romero` completan sus escenarios E2E.

El procedimiento y los goldens se definen en
[evaluation-repo-context.md](evaluation-repo-context.md).

## Fuera de alcance de v1

- Nueva interfaz web para Repo Context.
- Transporte MCP remoto o multiusuario.
- Escritura de memoria, archivos o decisiones desde MCP.
- Ejecución de pruebas o comandos mediante herramientas MCP.
- Inferencia completa de llamadas dinámicas.
- Garantía de resolución total para metaprogramación, reflexión o SQL construido
  dinámicamente.
- Sustituir o reescribir el RAG documental heredado.

## Autoridad documental

1. Este archivo define el contrato.
2. [plan-repo-context-mcp.md](plan-repo-context-mcp.md) define la secuencia de
   implementación.
3. [architecture-repo-context.md](architecture-repo-context.md) define límites y
   componentes.
4. [README.md](../README.md) describe el snapshot ejecutable y la puesta en marcha.
5. [auditoria-completa.md](auditoria-completa.md) contrasta el contrato con la
   implementación y enlaza la auditoría viva e histórica del RAG.
6. [auditoria-rag-respuestas-sota-2026-08-02.md](auditoria-rag-respuestas-sota-2026-08-02.md)
   es la evidencia vigente sobre calidad de respuesta documental.
7. [plan-rag-sintesis-corpus.md](plan-rag-sintesis-corpus.md) es el ledger de
   ejecución: distingue artefactos **Implemented** y pruebas **Verified** de las
   puertas G0–G6 todavía **Planned**.

E0, diagnóstico completo sobre desarrollo **Verified**: 360 respuestas (24 preguntas × 5 brazos × 3 repeticiones)
con doble anotación y adjudicación automatizada; ninguna cumple el criterio completo.
Treinta apariciones de controles pasan y quedan excluidas; 132 desacuerdos resueltos.
Dieciocho juicios de error material y dos de soporte permanecen desconocidos por ambigüedad.
El agregado distingue 18 preguntas respondibles y seis insuficientes, promedia las
repeticiones dentro de cada pregunta y no calcula intervalos sin grupos independientes.
Captura04 conserva las 360 salidas/adjudicaciones con QA de contenido/DOM simulado;
QA visual **Planned**. Auditorías independientes del agregado y captura04 **Verified**.
El consumidor v4 rechaza identidades y controles alterados, denominadores ajenos al
paquete y crédito canónico incompatible con soporte semántico; conserva todas las
métricas previas. 357 salidas omiten claims y las tres restantes fallan por soporte.
Los controles oracle/sin fuentes tienen preparación **Verified** de 144 trabajos;
su auditoría técnica independiente pasa 48 pruebas. La generación terminó con
144 salidas: 142 cumplen el esquema y dos conservan sus fallos. Doble revisión y
adjudicación completas: 15 controles aprobados/excluidos, 13 juicios materiales
desconocidos y cero éxitos completos en las 54 salidas respondibles de cada brazo.
Oracle obtiene 3/18 en insuficientes: tres repeticiones de una pregunta; con resolución
collapse-only pasa a cero. Agregado v4 y visor05 completos con auditorías finales **Verified**; QA visual
**Planned**. Contextos completos de hasta 1.261 tokens,
parámetros Qwen idénticos y respuestas de referencia fuera del prompt. Algunos contextos
identifican fuentes sólo con hashes, sin instrumento/año legibles: la cobertura de
referencias no garantiza un techo oracle. La suite focalizada actual pasa 89 pruebas.
Este diagnóstico no cierra AJ-05 ni acredita aplicabilidad o superioridad general.

Comparadores E0 BM25/dense/híbrido **Implemented**: 72 rankings y 72 paquetes
reproducidos sobre los 943 pasajes MULTI. Sin gold en ranking ni cambio de presupuesto
(3.000 tokens). Cobertura completa empaquetada 3/18, 2/18 y 3/18; CEI 0,430556,
0,324074 y 0,476852. EmbeddingGemma usa manifiesto exacto nuevo, explícitamente
distinto de dev28. Auditorías iniciales verificaron datos y cobertura; detectaron
cuatro grupos de guardas de integridad/ciclo de vida. Correcciones implementadas,
55 pruebas de preparación/ranking/runner/revisión pasaron en el cierre preflight.
La nueva suite focalizada de consumidores y referencias pasa 96 pruebas.
Evaluación V2 conserva todas las métricas y la preparación V2 los 216 trabajos.
Segunda auditoría de correcciones **Verified**, sin hallazgos materiales abiertos
en ese alcance. Humo de tres respuestas: dos completas y una truncada en 768 tokens,
con contexto íntegro en las tres. Generación ampliada **Verified**: 216/216 salidas,
209 completas y siete fallos; identidad de trabajos y hashes comprobados, modelo descargado.
Los ocho lotes están adjudicados y congelados: 216 respuestas, 84 diferencias
resueltas, 41 juicios materiales y diez de soporte global desconocidos, 40 controles
aprobados/excluidos. En respondibles, BM25 obtiene 3/54 y dense/híbrido 0/54; los
éxitos son tres repeticiones de una pregunta, con ancla única por normalización de
todos los espacios. Bajo el resolver estricto son cero. En insuficientes, todos
obtienen 0/18. Agregado y visor completo **Verified** por el coordinador;
auditoría independiente final **Verified**, sin claim de superioridad.
La primera decisión sobre cita inventada fue rechazada por el control y conservada;
se corrigió su clasificación como error documental material. La nueva guarda exige el hash del
paquete dentro de cada entrega semántica: repetir auditorías mecánicas de citas
no permite transferir el veredicto a texto modificado. Verificación independiente
**Verified**: 72 pruebas, 27 defectos rechazados y seis aceptaciones válidas,
1591 archivos congelados comprobados. Alcance sintético, sin QA visual.


Comparador fuerte RRF+BGE **Implemented**, ejecución de ranking y empaquetado
**Verified**: 24 preguntas, mismos 100 candidatos RRF por pregunta, BGE
`953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, FP16/CUDA, batch4, máximo observado
483 tokens por par y cero truncamiento. Presupuesto de evidencia 3.000 tokens;
paquetes V2 idénticos a V1 con guardas adicionales de procedencia. Generación de
72 respuestas **Verified**, todas completas técnicamente. Auditoría técnica
independiente **Verified**; 72 respuestas adjudicadas, cero cumplen el criterio
completo; 17 juicios de materialidad, seis de soporte y tres de conclusión quedan
desconocidos. Agregado y comparación de cuatro baselines **Verified**; auditoría
final **Verified**. Perfil explícito del runner acepta los tres baselines completos o
únicamente RRF+BGE, conservando contexto8192, salida768, temperatura0.2 y semillas
418–420. Los runners históricos congelados se conservan. Pruebas focalizadas de
la extensión y consumidores:137 pasan, más22 subcasos; ruff limpio.

Evaluación de evidencia RRF+BGE **Verified** mediante replay de fuentes:4/18
preguntas respondibles con conjunto completo en paquete, CEI0.44907407. RRF
tenía3/18 y CEI0.47685185: efecto mixto, sin conclusión de superioridad. Seis
preguntas insuficientes quedan fuera de ese denominador.

Guarda de membresía de evidencia **Implemented**: preparación y carga de trabajos
exigen que cada envelope esté incluido en el freeze de bundles fijado. La auditoría
reprodujo aceptación de un envelope no comprometido en un fixture; los artefactos
reales sí tienen membresía completa y replay idéntico. La corrección pasa 47 pruebas
focalizadas de bindings/generación y ruff. Reauditoría independiente **Verified**:
12 mutaciones antes aceptadas ahora se rechazan; 144 pruebas y 22 subcasos pasan,
y los 72 trabajos fuertes y 216 baseline son válidos.
Los outputs y snapshots históricos permanecen intactos.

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


Verificación tipada de citas **Implemented**: `ResponseDraft` vincula consulta, hash
del paquete y contenido de respuesta. El verificador sólo busca en los pasajes
suministrados; conserva todas las ocurrencias y los offsets originales, rechaza
anclas inventadas y deja la equivalencia de blancos desactivada por defecto.
Una coincidencia no evalúa soporte semántico, corrección jurídica ni afirmaciones
no declaradas en la lista de claims. Sin claims, el diagnóstico queda desconocido.
76 pruebas focalizadas sobre copia aislada y Ruff/mypy de 13 módulos pasaron;
auditoría independiente **Verified**; integración del verificador en API **Planned**.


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
[docs/research/derecho/estado-gates-2026-11-14.md](research/derecho/estado-gates-2026-11-14.md).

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

## Ruta de chat alineada con la configuración validada (2026-11-14)

**Implemented** en la ruta de chat que usa el frontend (`POST /queries/answer`), con todos los interruptores
cubiertos por pruebas con dobles (**Verified**: 583 unitarias, 41 de integración, 9 e2e; frontend build, lint y 7
pruebas). Sin LLM, reranker ni Qdrant reales: calidad, latencia y memoria GPU en vivo siguen **Planned**, igual que
las comprobaciones manuales de la UI (la app no arranca hasta corregir `backend/.env`).

- Una sola fuente de configuración. `ATENEX_PIPELINE_PRESET=recommended` rellena solo lo no fijado explícitamente:
  contrato `sentence_ids`, reformulación generativa, casi duplicados 0,9, pool 100, reranker `cross_encoder` con
  `BAAI/bge-reranker-v2-m3` (1.024 tokens, `truncate`), presupuesto `window`, verificación `report`, perfil
  `generic-es` (no validado). Desde el 2026-11-14 el valor por defecto es `recommended` (**Implemented**;
  `ATENEX_PIPELINE_PRESET=legacy` restaura el anterior; las pruebas fijan `legacy` en `tests/conftest.py`). La
  frase previa "el valor por defecto sigue siendo `legacy`" es **Historical**.
- **Verified** en vivo (2026-11-14, Sonnet por API, copia de la base): consulta en la UI con veredicto verificado,
  10/10 afirmaciones ancladas; ingesta de un documento con `source_role=norma` lista en ~10 s y respuesta en 6 s con
  3/3 afirmaciones ancladas. La API aplicó migraciones aditivas a `backend/atenex_nova.db` (columnas anulables; el
  historial no cambió). Sondas de salud nuevas para `anthropic` (sin llamada facturada) y `openai_compatible`.
- Exámenes oficiales peruanos (notarial, JNJ; 424 preguntas, a ciegas): Atenex + Sonnet 86,3 %, frente a ChatGPT
  94,3 % y Claude.ai 92,7 % sin archivos (**Verified**, diferencia demostrada en contra de Atenex); detalle en
  [resultados/40](research/derecho/resultados/40-examenes-oficiales.md).
- El reranker enchufable entra en producción: puntúa el texto completo de los candidatos (pool por puntuación
  fusionada) contra la pregunta escrita, sin mezcla heurística; trunca y cuenta los pares demasiado largos.
- Con `window`, el paquete son pasajes completos en orden de ranking hasta llenar la ventana (sin topes por ruta ni
  documento) y el historial del chat se descuenta de la ventana.
- Contrato v2 completo: pasajes completos con el título del documento, salida JSON con esquema donde el proveedor lo
  admite, historial del chat, una sola llamada para todos los planes en `window`.
- Citas literales y decisión de verificación llegan a la API (`quote`, `claim_index`, `sentence_ids`, `anchor`,
  `claims`, `verification`) y a la UI ("Con salvedades", "Abstención", marcadores clicables). Columnas nuevas
  anulables en `citations`.
- Rol de fuente en la ingesta (`source_role` en subida, importación y carpetas con reglas o manifiesto
  `atenex-sources.json`/`.csv`, `PATCH /documents/{id}`); la recuperación lo lee de la fila del documento sin
  reindexar. Los roles del perfil se aplican si no hay roles configurados.
- La composición del producto ya no es jurídica: `main.create_app()` no expone `/legal-sources`; el código legal es
  una extensión de investigación (`legal_evidence/live_app.py`), los textos `legal-pe` están en un registro neutral
  de perfiles y `evidence_profile` se valida contra él.

Las frases anteriores de este contrato que decían que poblar `metadata.source_role` en la ingesta sigue **Planned**,
que el reranker enchufable solo se alcanza desde experimentos o que las rutas `/legal-sources` forman parte de la
app principal son **Historical** desde esta fecha. Detalle: [arquitectura backend](architecture-backend.md),
[API](api-endpoints.md), [frontend](architecture-frontend.md) y el
[plan](plan-version-final-2026-11-14.md) (pasos 2–7).

## Paquete P0: razonamiento, contrato v3 e índice estructural (2026-12-15)

Cambios mínimos para que la ruta de chat pueda reproducir el brazo E3-BX
([E3](research/derecho/analisis-rag-2026-11-30/experimentos/e3/README.md), +2,4 a +2,8 pp sobre Sonnet sin
evidencia; [auditoría §7.3](research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md), P0).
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

**Implemented** con 52 pruebas unitarias nuevas (**Verified**: 694 unitarias pasan en el checkout, 636 con los cambios
P0 en curso revertidos; `ruff` limpio; `mypy` con los 2 errores previos de `colpali_adapter.py:264`). Primera etapa
del perfil `legal-pe` **Verified** offline sobre el corpus y los conjuntos de la auditoría: base completa en el pool
de 100 en **60/60** casos de control y **27/38** errores, frente a 29/60 y 22/38 antes
([auditoría §10](research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md)). Indexar una colección
nueva con esta configuración y medir el producto de extremo a extremo sigue **Planned**.

- Cada perfil de evidencia tiene un perfil de recuperación (`application/policies/retrieval_profiles.py`), que
  cualquier ajuste `ATENEX_RETRIEVAL_*` puede sobrescribir. `generic-es` conserva la primera etapa anterior, salvo
  que las facetas pesan 0,3. `legal-pe` usa la ruta `factual_local` para toda consulta automática, sin facetas, con
  RRF k=60 de pesos iguales sin heurística léxica ni doble conteo, un pool solo de trozos (sin aristas «Relación:»,
  proposiciones ni resúmenes) y 1 000 candidatos por canal y variante.
- Router: «según», «considera», «contra», «general» y «figura» solo cuentan dentro de su construcción
  («según Cervantes», «X considera que», «en contra», «en general», «figura 3»). Las cabeceras de plantilla y las
  instrucciones de formato no se convierten en facetas.
- Índice (solo colecciones nuevas, cambia la huella `emb-v2`; con la configuración anterior la huella es idéntica):
  `ATENEX_SPARSE_ENCODER=bm25` (BM25 español con `Modifier.IDF`, conserva siglas y números cortos, sin tope de
  tokens; SPLADE inglés solo con `splade`), `ATENEX_EMBEDDING_DIMENSION_OVERRIDE` (hasta 768, con error si el modelo
  devuelve menos) y `ATENEX_CHUNK_ARTICLE_UNITS=true` (no parte un artículo que cabe y reescribe «Artículo N.-» en el
  texto). Una colección existente nunca se altera; un modificador IDF distinto se rechaza.
- Reranker: `ATENEX_PASSAGE_RERANKER_PROFILE_MODELS` elige el *checkpoint* por perfil (una ruta inexistente es
  error) y `overflow=windows` puntúa ventanas solapadas del pasaje. La pregunta nunca se trunca. Los lotes van
  ordenados por longitud. No está medido con BGE-FT (**Planned**).
- El prompt muestra `fuente=<título> · Artículo N` (o la ruta de secciones). Las aristas del grafo y la bonificación
  de contradicción usan marcadores por palabra completa en español («tributario» ya no marca contradicción).

Las frases anteriores que describen el canal disperso solo como SPLADE o hash TF sin IDF, el reranker con modelo
único y truncado del pasaje, o la cabecera del pasaje solo con el título del documento siguen siendo ciertas para la
configuración por defecto. Dejan de describir el único comportamiento posible desde esta fecha.
