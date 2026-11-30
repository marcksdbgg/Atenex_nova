> **Historical**. Plan anterior a la integración de Deep Research.
> La versión vigente es [plan-atenex-juridico.md](../plan-atenex-juridico.md).
> Se ajustaron únicamente rutas relativas para conservar navegación desde archivo.

# Plan de ejecución y evaluación de Atenex jurídico

Fecha: 2026-10-18. Estado del proyecto descrito: **Planned**. Este plan existe como
artefacto; no representa funcionalidades nuevas implementadas ni benchmarks
ya ejecutados. Responsable de producto: Mark; responsables técnicos y jurídicos
se asignarán al iniciar cada paquete, sin presumir personal contratado.

Actualización de ejecución del mismo día: el
[registro AJ-00–AJ-03](../research/derecho/ejecucion-aj00-aj03-2026-10-18.md) documenta
snapshot y extracción técnica ya **Verified**, con revisión integral y puertas
completas todavía **Planned**. Mark autorizó dos agentes GPT-6.1 `ultra` como
anotadores de esta ronda automatizada; su trabajo no se etiqueta como revisión
humana ni permite promover las semillas de desarrollo a test reservado. Las
tablas siguientes conservan el plan de partida; el registro distingue ejecución.

## 1. Resultado que buscamos y alcance de las conclusiones

Construir Atenex como framework de evidencia documental integrable con distintos
LLM y demostrar, mediante experimentos reproducibles, **dónde mejora respuestas
jurídicas y dónde no**. La aspiración es superar alternativas en comprensión de
relaciones normativas, suficiencia de evidencia y organización de respuestas,
reduciendo errores materiales y haciendo explícitos vacíos y discrepancias.

«Superioridad total» no es una conclusión que pueda garantizarse antes de medir.
Una mejora sobre un corpus y modelos no demuestra dominancia universal sobre todos
los LLM, materias, precios o latencias. El resultado defendible debe expresar:
comparador, dataset, versión, métrica, tamaño de efecto, incertidumbre y recursos.
Publicar también empates y regresiones. Si Atenex no supera una alternativa fuerte,
el resultado sirve para simplificarlo o corregirlo, no para cambiar el test.

La unidad de éxito es una respuesta útil y verificable: conclusión delimitada,
hechos relevantes, reglas y excepciones, jurisprudencia pertinente, citas que
sustentan cada afirmación material, versión aplicable y límites explícitos.
No premiar extensión, estilo persuasivo ni cantidad de citas por sí solos.

Dos tracks separados:

- **Comprensión documental cerrada:** responder según un snapshot identificado,
  sin prometer conocimiento de normas externas ausentes.
- **Aplicabilidad jurídica:** identificar régimen para hechos, fechas, territorio,
  autoridad y procedimiento concretos, una vez completadas fuentes y revisión.

El MVP prioriza penal/procesal y garantías. La ampliación añade arbitraje,
empresarial, tributario/SUNAT y ámbito municipal/económico local por paquetes
independientes. No necesita adquirir toda la legislación peruana para obtener una
primera medición rigurosa; sí necesita completar cada cadena de fuentes evaluada.

## 2. Punto de partida comprobado

| Elemento | Evidencia y estado |
|---|---|
| Documentación organizada | README, visión, contrato, ADR-0008, mapa documental y dossier existentes; lectura jurídica integral **Planned** |
| Catálogo externo | 95 registros HTML/JSON, 95 originales y 95 TXT asociados correctamente, hashes de originales coincidentes: **Verified** |
| Extracción útil | 14 TXT contienen solo aviso, correspondientes a 233 páginas; los otros 81 requieren revisión de fidelidad y completitud |
| Corpus total | 88 PDF y 7 HTML; 6.138 páginas PDF declaradas, con duplicación temática, compilaciones y versiones |
| Casos iniciales | 28 candidatos de desarrollo con anclas; no gold adjudicado ni test reservado |
| Motor documental | Parsing, índices, RRF, adapter de reranking, síntesis y verificación existen; sus límites están en baseline y ledger |
| Docling | Dependencia y adapter presentes; no se ha validado su extracción de este corpus |
| Generadores | Adapters Ollama y llama.cpp; adapter genérico de generación OpenAI-compatible **Planned** |
| Deuda que bloquea resultados | Scorers léxicos inadecuados para negaciones/números, publicación por generación pendiente, reranker vivo sin evaluación jurídica, grafo heurístico |

Fuentes de estado: [baseline](../baseline.md), [guía técnica](../research/derecho/guia-tecnica.md),
[reconciliación](../research/derecho/catalog-reconciliation.json),
[diagnóstico de scorers](../research/derecho/scorer-diagnostic.json) y
[ledger G0–G6](../plan-rag-sintesis-corpus.md). No reutilizar las métricas Repo Context
ni las tablas de la tesis como puntuaciones jurídicas. Los cambios del launcher
preexistentes quedan fuera de este trabajo. Repo Context continúa desactivado para
Codex y no es una dependencia de la ingesta jurídica.

## 3. Corpus y política de ampliación

La [matriz de extracción y cobertura](../research/derecho/extraccion-y-cobertura.md)
define herramientas, paquetes, fuentes oficiales y defectos. Se conserva la
biblioteca original. Cada adquisición incorpora procedencia, fecha, licencia de
redistribución, hash, instrumento, versión, rol documental y límites de cobertura.
Una URL accesible o un documento oficial no certifican vigencia ni completitud.

Orden propuesto:

1. **P0:** reparar los 14 TXT y revisar los 95 derivados; cerrar huecos penales ya
   identificados y preparar cadenas completas para el piloto.
2. **P1 arbitraje:** DL 1071 y reformas; control judicial; reglamento de institución
   cuando el convenio lo incorpore; contratación pública y régimen transitorio en
   un subtrack separado. Mantener distinguidas conciliación y arbitraje.
3. **P1 empresarial:** LGS, títulos valores, contratos y representación, consumidor
   y concursal, con precedentes pertinentes. CC/consumidor/concursal ya tienen base.
4. **P1 tributario:** Código Tributario y modificaciones, Renta e IGV/ISC y sus
   reglamentos, resoluciones SUNAT operativas, informes y jurisprudencia del TF.
   Cubrir derechos, deberes, fiscalización, sanciones e impugnaciones de forma
   equilibrada; cada regla depende de hechos y periodo fiscal.
5. **P2 local/económico:** seleccionar municipios y años, completar ordenanzas,
   ratificaciones, TUPA y reglas nacionales relacionadas. Añadir otras materias
   regulatorias solo con preguntas y fuentes identificadas. Datos económicos
   permanecen separados de normas; usar unidades y fechas explícitas.

No fijar un número de documentos como sustituto de completitud. El criterio de
cierre de cada paquete es que las preguntas previstas tengan sus dependencias
identificadas y revisadas, o una insuficiencia anotada. Crear `coverage_manifest`
por tema/periodo/territorio y `source_requests` priorizados por preguntas afectadas.
Toda cobertura se declara respecto de ese ámbito, nunca «todo el derecho peruano».

## 4. Arquitectura y contratos que hay que implementar

Mantener monolito modular y límites hexagonales. Extender el contexto documental;
no modelar disposiciones jurídicas como símbolos de Repo Context. Antes de editar,
leer fuentes, dependencias y pruebas vigentes: las rutas siguientes delimitan
responsabilidades, no prometen archivos futuros que ya existen.

| Componente | Trabajo y contrato objetivo | Área existente de partida |
|---|---|---|
| Ingesta verificable | Comparar parsers, ledger por página, derivados TXT/MD/JSON, IDs/anclas estables, QC y cuarentena de errores | `infrastructure/parsing`, `workers/jobs/ingestion_job.py` |
| Modelo jurídico | Separar archivo, instrumento, versión, disposición, sentencia y pasaje; hechos/fechas/territorio y rol de autoridad | Dominio documental y persistencia; nuevo módulo jurídico con puertos propios |
| Publicación coherente | Generación común, staging, readiness, reconciliación y rollback; no mezclar SQL/vectores/grafo de snapshots distintos | Ledger G1/G2 y stores documentales |
| Recuperación base | Identificadores exactos + BM25 + dense + RRF; chunks por disposición, expansión de padre y conservación de incisos/notas | Retrieval y embeddings existentes |
| Reranking | Modelo multilingüe fijado, truncamiento medido, batch, capacidades y fallo explícito; baseline sin reranking | `infrastructure/embeddings/reranker_adapter.py` |
| Relaciones y temporalidad | Edges con evidencia, ámbito y revisión; versiones y transitorios; expansión acotada y detección de ciclos | Grafo documental a extender, no confundir heurística actual con solución jurídica |
| Suficiencia y discrepancias | Detectores separados, evidencias a favor/en contra, búsqueda complementaria y límites explícitos | Planner, evidence pack y auditoría de claims |
| Generación portable | Puerto común, adapters y pruebas de capacidades; respuesta estructurada con citas y uso de recursos | Generación Ollama/llama.cpp y composition root documental |
| Evaluación | qrels por span/ID, claims, citas, gold versionado, evaluador independiente y trazas | `evaluation/`; sustituir métricas jurídicas defectuosas sin borrar historia |
| Presentación | Respuesta, citas navegables, fuentes/versiones, faltantes y discrepancias; mostrar texto e imagen/página cuando corresponda | API y frontend documental React/Vite |

Pipeline objetivo:

```mermaid
flowchart TD
  Q[Pregunta, hechos y fechas] --> P[Plan y comprobación de ámbito]
  P --> R[Exacta + BM25 + dense + reranking]
  R --> X[Versiones, remisiones, excepciones y jurisprudencia]
  X --> S[Suficiencia y discrepancias]
  S -->|Falta evidencia recuperable| R
  S -->|Evidencia suficiente| G[LLM y respuesta con citas]
  S -->|Falta fuente o hecho decisivo| L[Límite explícito o pregunta concreta]
  G --> V[Verificación de claims, citas y aplicabilidad]
  V --> A[Respuesta auditable y traza de evaluación]
  L --> A
```

Todo bucle tiene límites de pasos, tiempo, tokens y documentos. Al agotarse, declarar
insuficiencia de búsqueda; no convertirla automáticamente en inexistencia de norma.
Los summaries y proposiciones sirven para encontrar evidencia; la cita final apunta
al original y su versión. No reutilizar offsets tras cambiar extracción.

## 5. Reconocer lo que falta y las discrepancias

El detector debe separar causas que requieren acciones distintas:

| Situación | Evidencia necesaria | Conducta y evaluación |
|---|---|---|
| Falta de hechos | Condición decisiva no informada: fecha, régimen, municipio, convenio, etc. | Preguntar lo mínimo o dar ramas condicionales; medir precisión de preguntas y resolución tras contestarlas |
| Fuente ausente del snapshot | Remisión identificada cuyo destino falta, o dependencia adjudicada no adquirida | Declarar qué instrumento/unidad falta y qué conclusión impide; no decir que la norma no existe |
| Texto defectuoso | Página vacía injustificada, OCR ilegible, tabla rota o salto de numeración | Advertir y recuperar original/otra extracción; no rellenar texto por plausibilidad |
| Falla de recuperación | La evidencia está en corpus pero no en candidatos/pack | Ampliar búsqueda con presupuesto; la etiqueta se confirma en evaluación con gold, no por autoconfianza |
| Versión/ámbito desconocido | Falta reforma, transitorio, fecha o territorio suficiente | Abstenerse de aplicar una versión o responder condicionado; diferenciar fecha de consulta y de hechos |
| Discrepancia documental | Dos pasajes difieren y sus identidades/ediciones están localizadas | Mostrar ambos; clasificar posible error de extracción, versión distinta o diferencia de alcance |
| Conflicto jurídico candidato | Reglas incompatibles bajo los mismos hechos/tiempo/ámbito | Buscar resolución y autoridad aplicable; conservar desacuerdo si no existe soporte suficiente |
| Discrepancia interpretativa | Fallo, voto, instancia, precedente o doctrina divergen | Atribuir cada postura y alcance; no presentar voto singular como decisión vinculante |
| Fuera de alcance | Tema o periodo ajeno a cobertura declarada | Delimitar respuesta y proponer fuentes; medir falsos positivos de rechazo |

Un edge candidato `contradice` no es antinomia validada. No resolver automáticamente
todos los conflictos con «norma posterior» o «norma superior»: especialidad,
competencia, transitorios, efectos de sentencias y hechos pueden cambiar el análisis.
El modelo propone; el sistema exige evidencia y el gold exige revisión jurídica.

Contrato de incidencia propuesto:

```json
{
  "issue_id": "...",
  "kind": "missing_source",
  "snapshot_id": "...",
  "affected_claim_ids": ["c2"],
  "observed_evidence_ids": ["span-17"],
  "missing_target_literal": "...",
  "scope": {"territory": null, "fact_date": null},
  "search_attempts": [],
  "resolution": null,
  "review_status": "Planned"
}
```

La salida al usuario debe explicar qué se sabe, qué falta y por qué afecta la
conclusión. Para una discrepancia, citar ambas fuentes; para ausencia, citar la
remisión o el manifiesto que la evidencia. Nunca fabricar una cita para lo ausente.

Evaluar mediante: retirar una fuente decisiva de un corpus conocido; retirar solo
un distractor como control; ocultar un hecho relevante; agregar versión histórica;
mezclar fallo y voto; introducir corrupción OCR; ofrecer alternativas válidas de
evidencia. Una retirada no vuelve el caso irresoluble si queda otra cadena suficiente.
Las perturbaciones son fixtures etiquetados, nunca modificaciones de los originales.

## 6. Benchmarks públicos y protocolo peruano

No existe un único benchmark «oficial» que certifique superioridad jurídica global.
Distinguir protocolos de organizadores/autores, publicaciones y nuestra evaluación
local. Una reproducción interna no equivale a participación ni puesto oficial.

| Suite de origen | Uso en Atenex | Regla de comparación |
|---|---|---|
| [LegalBench-RAG](https://github.com/zeroentropy-ai/legalbenchrag) | Recuperación de spans; mini para humo y conjunto completo para reporte | Mantener corpus, queries, offsets y scorer del autor; mostrar métricas adicionales aparte |
| [COLIEE 2026](https://coliee.org/COLIEE2026/overview), [task 3](https://coliee.org/COLIEE2026/tasks/task3), [task 4](https://coliee.org/COLIEE2026/tasks/task4) | Recuperación de disposiciones y entailment; posteriormente casos judiciales | Cumplir acceso, licencias, modalidad y split de la edición. Si test/gold no están disponibles, reportar esa limitación, sin inventar resultado oficial |
| [Legal RAG Bench](https://github.com/isaacus-dev/legal-rag-bench) / [paper](https://arxiv.org/abs/2603.01710) | End-to-end penal; separar contribuciones de retrieval/generador | Respetar preguntas, pasajes y evaluación del release; evaluación humana complementaria |
| [ContractNLI](https://stanfordnlp.github.io/contract-nli/) | Entailment, contradicción y ausencia en contratos | No equiparar contradicción textual con conflicto normativo peruano |
| [ALCE](https://arxiv.org/abs/2305.14627) | Calidad de citas, soporte y cobertura | Ejecutar su protocolo para comparación externa; una rúbrica inspirada en ALCE se etiqueta como adaptación |
| Atenex-PE, nuevo | Relaciones, excepciones, temporalidad, autoridad, vacíos y conflictos en Perú | Gold experto propio; nunca denominarlo benchmark oficial o adjudicado antes de serlo |

Comprobar licencia por dataset, dependencias, disponibilidad de gold y coste antes
de ejecutar. No traducir preguntas extranjeras y presentar el resultado como el
score original. Datos públicos pueden haber formado parte de entrenamiento; por
eso reportar posible contaminación y complementar con casos nuevos reservados.
Los términos, modelos y protocolos se fijarán al descargar cada release.

### Corpus de evaluación peruano

Conservar el [protocolo inicial](../research/derecho/benchmark-protocol.md): piloto de
240 preguntas nuevas, con al menos 150 penales/procesales o cruces constitucionales;
los 28 candidatos previos permanecen en desarrollo. No convertir un piloto visto
por el desarrollador en test final. Este plan amplía el alcance, no declara gold
nuevas preguntas ni invalida las anclas existentes.

Para una segunda versión, objetivo de planificación: **1.200 preguntas**, repartidas
como punto de partida en penal/garantías 480, arbitraje 240, empresarial 180,
tributario 240 y municipal/económico local 60. Distribución reajustable tras el
piloto **antes** de reservar el test; no es una cantidad ya existente ni una prueba
de potencia estadística suficiente. Los cruces tienen una materia primaria y
etiquetas secundarias, sin doble conteo.

Split objetivo por grupos: 300 desarrollo, 300 calibración/validación y 600 test,
aproximado si grupos indivisibles impiden cifras exactas. Mantener juntos normas
relacionadas, versiones, paráfrasis y pares mínimos. Documentar componentes gigantes
y puentes como Constitución/CPP; separar generalización a normas nuevas de hechos
nuevos sobre normas conocidas. El test queda bajo custodia del revisor independiente.

Cubrir las ocho familias del protocolo inicial y añadir etiquetas de discrepancias,
faltantes, materia y complejidad (1, 2, 3+ pasos). Objetivo inicial: al menos 20 %
de casos con insuficiencia/conflicto deliberado y 20 % con cadenas de 3+ evidencias;
estas etiquetas pueden solaparse. Su prevalencia sintética se reporta; no representa
la frecuencia real de consultas. Incluir consultas naturales, de seguimiento y
pares que cambien negación, fecha, monto, condición o autoridad.

Dos juristas anotan independientemente; un tercero adjudica. Guardar respuestas
aceptables, errores materiales, claims obligatorios/prohibidos y conjuntos
**alternativos completos** de evidencia suficiente. Separar acuerdo previo a
adjudicación y score final. Las normas y respuestas nunca se establecen únicamente
por mayoría de modelos. Los casos ambiguos se adjudican o se excluyen con motivo.

### Comparadores y aislamiento causal

Primero congelar un generador y ejecutar, con el mismo snapshot, hechos, prompt de
respuesta y presupuesto de evidencia:

1. LLM sin retrieval: control paramétrico; se espera que no tenga acceso a evidencia.
2. BM25 y dense por separado.
3. Hybrid/RRF.
4. Hybrid + reranker especializado, como baseline principal fuerte.
5. Atenex con versiones y expansión explícita de referencias.
6. Atenex con suficiencia, discrepancias y verificación.
7. Contexto gold: límite de respuesta cuando la evidencia está bien seleccionada.

Long-context se compara solo donde el subconjunto completo quepa, informando coste,
acceso a documentos y truncamiento. Añadir una implementación pública identificada
de GraphRAG/recuperación relacional si supera los requisitos de reproducibilidad;
no llamar «GraphRAG oficial» a una aproximación propia. Evaluar interfaz completa
con recuperación externa en track distinto, no mezclarla con corpus cerrado.

Después replicar finalistas con al menos un segundo generador de otra familia,
preferentemente incluyendo uno local y otro de mayor capacidad si hay proveedor
configurado para ese corpus. Cambiar de LLM no puede atribuirse a Atenex. Mantener
herramientas y esfuerzo de razonamiento comparables; registrar versiones, prompts,
parámetros y límites. Medir tanto presupuesto fijo como curvas calidad/coste.

Ablaciones: sin reranker, sin estructura, sin temporalidad, sin expansión, sin
verificación y sin detector de faltantes. Igualar candidatos para el experimento de
ranking y fuentes para el experimento end-to-end. Reportar también pares completos
de respuestas, anonimizados y en orden aleatorio, incluyendo fallos y no solo demos.

### Métricas y criterio de mejora

| Frente | Métricas y control |
|---|---|
| Extracción | Cobertura de páginas; CER/WER; exactitud de números/negaciones/referencias; orden; tiempo y memoria |
| Recuperación | Recall@k, nDCG@k, MRR por qrels; precisión/recall de spans; conjunto suficiente completo dentro del presupuesto |
| Respuesta jurídica | Porcentaje de casos sin error material y con conclusión correcta; recall de claims obligatorios; versión/autoridad/condición correcta |
| Citas | Existencia y resolución de ancla; precisión de soporte claim→span; cobertura de claims materiales; cero crédito por citas inventadas |
| Organización y utilidad | Revisión ciega de claridad, separación regla/excepción/aplicación/límite y facilidad de verificar; medir tiempo del revisor y errores detectados, no longitud |
| Faltantes | Precision/recall y macro-F1 por causa; respuesta correcta en respondibles; curvas riesgo/cobertura para evitar premiar abstenerse siempre |
| Discrepancias | Detección y clasificación; exactitud de ambas evidencias; resolución sustentada o mantenimiento correcto del desacuerdo |
| Eficiencia | Latencia p50/p95 end-to-end y por etapa, coste por pregunta y por respuesta correcta, ingesta/indexación, tokens, RAM/VRAM y fallos |
| Calibración | Brier/ECE con bins predefinidos si hay probabilidades, fiabilidad por dominio y rendimiento bajo cambio de distribución |

Métrica primaria propuesta: **proporción de respuestas sin error material, correctas
y con soporte suficiente de todas sus afirmaciones materiales** en casos
respondibles del test peruano. Reportar sus componentes para evitar esconder la
causa de fallo; usar un desenlace separado para casos no respondibles. La corrección
jurídica la determina la rúbrica experta, no overlap ni autoconfianza.

Prerregistrar comparador principal, márgenes de relevancia práctica y no inferioridad,
latencia/coste aceptables y subgrupos críticos tras el piloto y antes de ver el test.
Estimar tamaño muestral/potencia con diferencias pareadas y dependencia entre casos;
si el test es insuficiente, concluir incertidumbre. No hay un umbral universal de
2 puntos que garantice significación. Mantener potencia y decisiones en un archivo
versionado firmado por los responsables de evaluación.

Reportar diferencias pareadas e IC 95 % con bootstrap por grupos; para múltiples
comparaciones confirmatorias aplicar corrección predefinida, por ejemplo Holm.
Al menos tres repeticiones cuando la generación sea variable, con semillas cuando
se admitan; no contar las repeticiones como nuevas preguntas independientes. Guardar
también timestamps, concurrencia, caché fría/caliente y hardware. Comparar p95 requiere
suficientes ejecuciones y condiciones de carga controladas.

Un claim de superioridad requiere mejora estadística y prácticamente relevante
frente al baseline fuerte en el ámbito declarado, sin degradación material oculta
en subgrupos críticos. Una mejora de calidad con más coste se presenta como tal;
una reducción de coste exige no inferioridad de calidad demostrada. Si los IC no
permiten distinguir sistemas, el resultado es inconcluso, no «equivalentes».

## 7. Experimento opcional con Jeff, Jev y Laya

Seguir el [survey](../research/survey-rag-decision-models-2026-10-18.md). Comparar por
separado: (a) sustitución directa del reranker; (b) controlador de profundidad,
expansión o escalamiento; (c) teacher offline para destilar un reranker compacto.
Un modelo que ordena pasajes sigue desempeñando reranking. Comparar con especialista
compacto, reglas y controlador sencillo, no solo con un LLM generativo costoso.

Probar negación, opciones reordenadas, etiquetas engañosas, idioma español jurídico,
fechas y pérdida de excepciones. Calibrar en validación; no tratar probabilidad como
certeza jurídica. Medir latencia del controlador más todas las llamadas posteriores,
no solo milisegundos de su forward pass. Incluir coste de etiquetado/entrenamiento
y amortización. La pérdida de una evidencia indispensable puede invalidar el ahorro.
Esta fase no es requisito para construir el primer baseline.

## 8. Paquetes de ejecución, dependencias y puertas

Todos los paquetes de implementación siguientes están **Planned**. J0–J6 de la guía
y G0–G6 del ledger se mantienen como referencias; AJ detalla este proyecto ampliado.

| ID / prioridad | Entregables concretos | Dependencia | Puerta de salida y rol responsable |
|---|---|---|---|
| AJ-00 / P0 | Snapshot, manifiesto de cobertura, riesgos y configuración experimental | Reconciliación existente | IDs/hashes consistentes, alcance explícito y protocolo versionado; datos + evaluación |
| AJ-01 / P0 | Comparación de extractores, 14 reparaciones, ledger de páginas y lectura | AJ-00 | Todas las fuentes utilizadas tienen anclas y revisión; pendientes excluidos o etiquetados; datos + juristas |
| AJ-02 / P0 | Piloto 240, qrels, claims, adjudicación y splits | AJ-01 para fuentes de cada caso | Doble revisión, resolución de desacuerdos y controles negativos; juristas + evaluación |
| AJ-03 / P0 | Runner independiente, adapters de datasets y reporte por pregunta | AJ-00, AJ-02 | Rechaza cita falsa, negación invertida, plazo cambiado y evidencia incompleta; evaluación + backend |
| AJ-04 / P0 | Generaciones coherentes y baseline reproducible hybrid/reranker | AJ-01, AJ-03 | Prueba de crash/reanudación, sin mezcla de versiones, ejecución base con trazas; backend |
| AJ-05 / P1 | Instrumentos/versiones, relaciones explícitas y expansión acotada | AJ-04 | Edges soportados; evaluación de saltos, transitorios y TUO frente al baseline; backend + juristas |
| AJ-06 / P1 | Suficiencia, discrepancias, abstención y verificador de citas | AJ-05 | Controles de retirada de evidencia y conflicto, sin esconder falsos rechazos; backend + evaluación |
| AJ-07 / P1 | Respuesta estructurada, visor de fuentes y segundo adapter | AJ-04; consume AJ-06 | Contratos, navegación a pasaje, errores/uso/cancelación y revisión ciega de respuestas; API/UI |
| AJ-08 / P1–P2 | Paquetes arbitral, empresarial, tributario y municipal; gold ampliado | AJ-01/02 repetidos por paquete | Cobertura declarada y validación específica antes de afirmar calidad por materia; datos + juristas |
| AJ-09 / P2 | Experimentos de decisor, cascada y destilación | AJ-04, AJ-06 y baseline estable | Ablaciones coste/calidad con detección de pérdida de evidencia; investigación |
| AJ-10 / P1 | Ejecución pública y peruana reservada; informe reproducible | AJ-03–08 y congelación de configuración | Revisión independiente, resultados completos y límites; evaluación + revisor |
| AJ-11 / P1 | Release, runbook y procedimiento de actualización del corpus | AJ-10 | Reproducción limpia, rollback y regresiones ante nuevas fuentes; backend + operaciones |

AJ-03 y diseño de AJ-04 pueden avanzar mientras se anota AJ-02; el test final no se
abre para depurar. AJ-08 empieza con adquisición dirigida pero no mezcla corpus
ampliado con mediciones del snapshot inicial. La publicación de conclusiones no
espera obligatoriamente AJ-09: la innovación debe justificar su complejidad.

Cierre del MVP: AJ-00–07 y AJ-10 sobre un alcance penal acotado, con resultados
positivos o negativos publicables. Cierre del alcance ampliado: añadir AJ-08 y
repetir AJ-10 por dominio. Cerrar la lectura jurídica integral de los 95 documentos
requiere su ledger completo aunque el MVP use un subconjunto validado.

## 9. Recursos, costes y controles de ejecución

Equipo lógico: ingeniería de datos/backend, responsable de evaluación independiente,
dos anotadores jurídicos, adjudicador y apoyo UI/operación según fase. No asumir que
una sola revisión automática sustituye esas funciones. Empezar midiendo anotación
y extracción antes de estimar calendario total.

Modelo de coste: adquisición + extracción + anotación/adjudicación + indexación +
ejecuciones + almacenamiento + revisión de resultados. Ejemplo **solo presupuestal**:
1.200 casos × 20 minutos × 2 revisores = 800 horas de anotación; sumar adjudicación,
lectura y control. Los 20 minutos son una hipótesis a medir, no una productividad
prometida. El piloto permite reducir/ajustar alcance sin degradar el test.

Computación: inspeccionar carga de la máquina antes de lanzar OCR, modelos o índices;
un lote pesado a la vez inicialmente y sin añadir trabajos si ya hay dos activos.
Medir un lote pequeño y proyectar tiempo/VRAM; fijar límites y reanudación por
archivo. No descargar modelos grandes para una simple revisión documental.
Las llamadas remotas forman un track explícito con proveedor, datos permitidos,
retención y presupuesto; el plan no envía por sí mismo el corpus a terceros.

Riesgos principales y respuesta: extracción incorrecta → revisión de páginas;
corpus desactualizado → historia y fecha de corte; contaminación → test reservado;
juez LLM sesgado → revisión ciega experta; fuga por versiones → split agrupado;
complejidad sin beneficio → ablaciones; conflicto no resuelto → límite explícito;
coste de anotación alto → piloto y priorización de paquetes completos.

## 10. Entrega reproducible y mantenimiento

Cada run conservará manifiesto de corpus/dataset/modelos/código y cambios locales,
configuración, candidatos con scores, evidencia empaquetada, salida original,
claims/citas, incidencias, tiempos, recursos, evaluación y versiones de anotación.
Un reporte enlazará respuestas comparables lado a lado y sus originales. Publicar
muestras representativas y fallos; los resultados completos pueden mantenerse
locales si licencias o datos personales impiden redistribución.

Artefactos objetivo: `dataset_card`, `experiment_manifest`, `runs/*.jsonl`,
`metrics.json`, informe de errores, reporte comparativo y runbook de reproducción.
Son nombres de contrato propuestos, no comandos o runners ya entregados. El runner
futuro debe reanudar, fijar límites, detectar contaminación de snapshot y producir
fallo explícito cuando un baseline o modelo no esté realmente disponible.

Actualizaciones: añadir una fuente en staging, resolver versiones, invalidar solo
artefactos dependientes, ejecutar regresiones de referencias/excepciones y publicar
una generación coherente. Registrar qué respuestas previas pueden cambiar y por
qué. No activar vigilancia periódica ni descarga automática hasta implementar y
configurar esa operación. Al cambiar gold o dataset, incrementar versión; no
reescribir resultados históricos bajo el mismo identificador.

**Siguiente paso ejecutable:** AJ-00/AJ-01: congelar derivados, comparar extracción
en la muestra y reparar los 14 documentos. En paralelo lógico, preparar rúbrica
jurídica y runner del piloto. La implementación del resto requiere cumplir las
puertas; este documento completa el plan, no certifica su ejecución.
