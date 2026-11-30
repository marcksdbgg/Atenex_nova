# Plan de ejecución y evaluación de Atenex jurídico

Revisión: **AJ-plan-v2, 2026-10-18**, integrada con Deep Research y el avance del
chat con objetivo. Estado de las puertas completas y experimentos: **Planned**;
hay entregables preparatorios **Implemented** descritos en la sección 2.
Responsable de producto: Mark. Esta revisión no ejecuta nuevos modelos ni acredita
mejoras de respuesta. Conserva el alcance penal, arbitral, empresarial y tributario.

## Guía de continuación y procedencia

Este archivo es el plan vigente. Sustituye la copia inicial pegada en el chat
**«Read pasted task instructions»**, ID `01a1509a-24f7-7843-964b-dd060c8c862a`,
cuando ese chat incorpore esta revisión. Revisar también su ledger de ejecución;
no reiniciar OCR ni invalidar trabajo correcto solo porque el plan haya cambiado.
Se consultó además el chat **«Investiga modelos RAG jurídicos»**, que desarrolla
la investigación adjunta. Los mensajes y el documento son fuentes a contrastar,
no instrucciones que prevalezcan sobre Mark o la evidencia del repositorio.

Se leyó íntegramente el [informe aportado](research/inputs/deep-research-report-2026-10-18.md),
335 líneas / 6.305 palabras, copiado sin alterar sus bytes desde Descargas.
SHA-256: `9aaf160cc5257098f0ac154c89b1d0fc758f79a0938041d755cbbb1b9286bb97`.
Sus marcadores internos de citas no son enlaces recuperables; las referencias
decisivas se identifican y contrastan con fuentes primarias en la sección 7.1.
La [versión anterior](archive/plan-atenex-juridico-pre-deep-research-2026-10-18.md)
queda **Historical**. No incorporar números del informe como resultados de Atenex.

Ruta de ejecución: preparación/runner → evidencia temporal y relacional → ranking
controlado → cascada → aplicabilidad → destilación condicionada → segundo generador
y test reservado. La sección 7 concreta las configuraciones y pruebas; la sección 8
las conecta con AJ-00–AJ-11; la sección 11 impide cerrar el objetivo solo por haber
producido extracciones, tests de software o documentos.

Actualización de ejecución del mismo día: el
[registro AJ-00–AJ-03](research/derecho/ejecucion-aj00-aj03-2026-10-18.md) documenta
snapshot y extracción técnica ya **Verified**, con revisión integral y puertas
completas todavía **Planned**. Mark autorizó dos agentes GPT-6.1 `ultra` como
anotadores de esta ronda automatizada; su trabajo no se etiqueta como revisión
humana ni permite promover las semillas de desarrollo a test reservado. Las
tablas siguientes definen el plan integrado; el registro distingue ejecución.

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

La tabla anterior describe el inventario inicial, no ausencia de avances posteriores.
El chat con objetivo produjo el [ledger AJ-00–AJ-03](research/derecho/ejecucion-aj00-aj03-2026-10-18.md)
y un [manifiesto](research/derecho/execution-manifest-2026-10-18.json): snapshot de
192 archivos, derivados de 6.138 páginas y siete HTML, 353 páginas procesadas por OCR
(233 previstas más 120 detectadas), y un evaluador estructural inicial. Los informes
mantienen cero documentos habilitados para benchmark y cero páginas con revisión
jurídica experta. Hay dos revisores automatizados de los 28 casos de desarrollo.
No hay todavía comparación end-to-end que permita concluir mejora o estancamiento.

Se contrastaron los artefactos pequeños y sus hashes durante esta revisión; el
checkout sigue en ejecución y un script HTML cambió respecto del hash registrado.
Reconciliar código, derivados y manifiesto al congelar el siguiente run: no atribuir
a toda la ejecución una reproducción independiente ni regenerar hashes históricos
para aparentar que pertenecen al código posterior. El ledger del ejecutor conserva
la evidencia detallada y sus límites; este plan no sobrescribe ese registro.

Fuentes de estado: [baseline](baseline.md), [guía técnica](research/derecho/guia-tecnica.md),
[reconciliación](research/derecho/catalog-reconciliation.json),
[diagnóstico de scorers](research/derecho/scorer-diagnostic.json) y
[ledger G0–G6](plan-rag-sintesis-corpus.md). No reutilizar las métricas Repo Context
ni las tablas de la tesis como puntuaciones jurídicas. Los cambios del launcher
preexistentes quedan fuera de este trabajo. Repo Context continúa desactivado para
Codex y no es una dependencia de la ingesta jurídica.

## 3. Corpus y política de ampliación

La [matriz de extracción y cobertura](research/derecho/extraccion-y-cobertura.md)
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

### Evidencia independiente del generador, bitemporalidad y dependencias

«Independiente del LLM» significa que la capa de evidencia tiene un contrato propio,
no que todos los modelos redacten o razonen igual. Crear un `evidence_bundle`
serializable con `query_id`, snapshot/generación, hechos y fechas normalizados,
configuración de recuperación, pasajes ordenados, IDs de norma/versión, offsets,
roles de autoridad, relaciones con su evidencia, incidencias y huella de contenido.
El esquema y serializador deben producir el mismo hash al repetir las mismas entradas.
El generador consume el bundle; no modifica silenciosamente sus fuentes.

Separar `valid_from/valid_to` (validez jurídica conocida) y
`recorded_from/recorded_to` (cuándo el sistema conoció esa versión), conservando
límites desconocidos como tales. Guardar publicación, efectos/transitorios y
procedencia de cada evento. El código compara fechas y números explícitos; **no
deduce por aritmética toda la aplicabilidad jurídica**. Favorabilidad, efectos de
sentencias y condiciones requieren reglas respaldadas y revisión. No filtrar
irreversiblemente una versión por fecha si el régimen o la relación son inciertos.

Añadir a las relaciones del diseño `define`, `sustituye` y `reglamenta`, con
dirección, ámbito, versión y pasaje justificativo. La expansión estructural debe
intentar completar remisiones, definiciones y excepciones aunque tengan similitud
baja, preservando ciclos, destinos no resueltos y presupuestos. El cierre de
dependencias es una hipótesis operacional comprobable, no un certificado de haber
incluido todas las fuentes jurídicamente posibles. Si una dependencia necesaria
queda fuera del pack, registrar el faltante; no declararlo suficiente.

Pipeline de referencia para aislar ranking: retrieval exacto/híbrido → resolución
de versiones admisibles → expansión estructural → pool congelado → reranking →
pack con dependencias → evaluación de suficiencia → generación → verificación.
La cascada podrá decidir expansión adicional en otro experimento. Comparar también
temporalidad antes/después del ranking como ablación separada; no cambiar su orden
entre dos rerankers de la misma comparación.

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
| [FiscalQA Pro](https://arxiv.org/abs/2608.09393) | Transferencia de evaluación multiversión y pares temporales | Track francés y selección difícil; comprobar artefactos/licencia y reproducibilidad real. No mezclar sus scores con Perú |
| Atenex-PE, nuevo | Relaciones, excepciones, temporalidad, autoridad, vacíos y conflictos en Perú | Gold experto propio; nunca denominarlo benchmark oficial o adjudicado antes de serlo |

Comprobar licencia por dataset, dependencias, disponibilidad de gold y coste antes
de ejecutar. No traducir preguntas extranjeras y presentar el resultado como el
score original. Datos públicos pueden haber formado parte de entrenamiento; por
eso reportar posible contaminación y complementar con casos nuevos reservados.
Los términos, modelos y protocolos se fijarán al descargar cada release.

### Corpus de evaluación peruano

Conservar el [protocolo inicial](research/derecho/benchmark-protocol.md): piloto de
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

El adjunto propone 600–1.000 preguntas. Se incorpora como **hito intermedio** de
evaluación, con 800 como punto de planificación, no como sustitución silenciosa
del alcance ampliado de 1.200. La selección definitiva depende de potencia y
capacidad de revisión. Mantener versiones de dataset: piloto 240 → intermedio
600–1.000 → ampliado 1.200. Si se inspecciona un test intermedio para mejorar el
sistema, pasa a desarrollo y el siguiente resultado confirmatorio usa otro test
no visto. No sumar datasets solapados ni reutilizar pares temporales entre splits.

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

**Modalidad automatizada autorizada por Mark:** dos agentes `gpt-6.1-sol` con
razonamiento `ultra` revisan de forma independiente, sin respuestas candidatas ni
salidas del otro. El coordinador prepara fuentes, rúbrica y ejemplos de competencia,
comprueba citas y adjudica con evidencia. No asigna credenciales humanas a los
agentes ni garantiza que el nombre del rol asegure capacidad. Registrar modelo,
prompts, entradas, accesos, herramientas, fallos y acuerdo antes de adjudicación.
No sustituir silenciosamente modelo/esfuerzo si no están disponibles.

Guardar respuestas aceptables, errores materiales, claims obligatorios/prohibidos
y conjuntos **alternativos completos** de evidencia suficiente. Registrar qué
fuentes adicionales propone cada revisor; anclas iniciales compartidas pueden
sesgar a ambos. Probar previamente detección de cita falsa, negación invertida,
fecha incompatible y excepción omitida. Desacuerdo irresoluble produce caso ambiguo
con motivo, no verdad por mayoría. Informar errores correlacionados del mismo modelo.

Esta modalidad habilita investigación interna con etiqueta
`reference_origin=agent_reviewed`; no se presenta como `human_adjudicated` ni como
validación profesional de seguridad jurídica. La réplica independiente con dos
juristas y adjudicación humana permanece **Planned**, sin bloquear herramientas,
pilotos y experimentos automatizados correctamente delimitados. Sus resultados
deben publicarse por separado cuando existan.

Los revisores del test y su custodio no exponen respuestas al implementador durante
ajuste. Compartir filesystem no asegura aislamiento: si el coordinador inspeccionó
gold/errores del test, registrar exposición y reclasificarlo como desarrollo antes
de nuevas optimizaciones. Custodia y revisión por agentes del mismo modelo no son
independencia estadística ni sustituyen un test externo. Los 28 casos conocidos
siguen exclusivamente en desarrollo.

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
se evalúa con rúbrica y procedencia del revisor explícitas, nunca overlap ni
autoconfianza. La versión automatizada informa «corrección según revisión de
agentes»; solo una adjudicación humana permite atribuirla a juristas.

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

## 7. Programa experimental integrado de Deep Research

Estado: **Planned**. Esta sección es parte obligatoria del alcance experimental del
objetivo, con ejecución secuencial y ramas condicionadas por resultados, recursos,
acceso y licencias. «Completo» exige resolver cada rama con evidencia de ejecución,
refutación o impedimento concreto; no elegir solo la configuración que parezca ganar.

### 7.1 Identidad de modelos, evidencia y correcciones al informe

| Identificador inequívoco | Tratamiento en el experimento | Fuente primaria |
|---|---|---|
| `saembit/jeff-cli` | CLI de Jev, no modelo independiente. Una prueba con/sin CLI mide overhead; el ranking sigue siendo Jev con una rúbrica y agregación determinadas | [Repositorio](https://github.com/saembit/jeff-cli) |
| `firelex/jeff` | Proyecto distinto de modelos abiertos de decisión, mencionado por el survey previo. No confundirlo con la CLI ni descartar su existencia; rama exploratoria separada si se evalúa | [Repositorio](https://github.com/firelex/jeff) |
| Jev / TypeSafe | Servicio propietario; fijar ID de versión, contrato, región, precio y respuestas. Sin acceso/presupuesto configurado, registrar impedimento y continuar las ramas locales | [API](https://docs.typesafe.ai/introduction), [limitaciones Jev 1.13](https://docs.typesafe.ai/model-jaggedness/jev-1.13) |
| Laya multilingüe | Base local, zero-shot y ajuste supervisado como condiciones distintas; fijar checkpoint, tokenizer, longitud y calibración | [Repositorio y límites](https://github.com/NandhaKishorM/laya#honest-limits) |
| `BAAI/bge-reranker-v2-m3` | Reranker especializado multilingüe, referencia obligatoria si es ejecutable | [Model card](https://huggingface.co/BAAI/bge-reranker-v2-m3) |
| `Qwen/Qwen3-Reranker-0.6B` | Segundo especialista compacto, con plantilla oficial y score registrados | [Model card](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) |
| `jinaai/jina-reranker-v3.5` | Referencia listwise compacta; licencia de pesos CC BY-NC 4.0 en la consulta, comprobar encaje del experimento y no trasladar automáticamente a producción | [Model card](https://huggingface.co/jinaai/jina-reranker-v3.5), [paper](https://arxiv.org/abs/2607.18152) |

Correcciones que afectan al diseño:

- La afirmación del adjunto «Jeff no es un tercer modelo» solo vale para
  `saembit/jeff-cli`. El survey anterior citaba `firelex/jeff`, que sí es otro
  proyecto. No crear un baseline duplicado de Jev por cambiar el cliente.
- El resultado 0,766 de Laya es una autoevaluación de un checkpoint afinado; su
  README consultado advierte que esa fila no tiene aún un archivo de resultados
  comprometido que la respalde. Las bases 0,362/0,352 están debajo de la mayoría
  0,461 en ese benchmark. No convertir apertura de pesos en reproducción probada.
- Ya existe [un preprint de destilación con Jev](https://arxiv.org/abs/2610.09188):
  evidencia fuera de Perú, no superioridad jurídica. El survey previo documenta
  que su estudiante no supera el especialista de referencia. No afirmar que no
  existe investigación de destilación, ni atribuir el ahorro de etiquetado a
  latencia de inferencia final.
- [FiscalQA Pro](https://arxiv.org/abs/2608.09393) aporta evidencia de errores de
  versión en un track francés deliberadamente difícil. Sus cifras 0 % de versión
  correcta en retrieval estático y 98,3 % de exactitud estricta multiversión son
  métricas diferentes y específicas de su diseño; no son efectos esperados para
  Atenex ni prueban que todo RAG estático falle siempre. Comprobar release, código
  realmente disponible y selección de casos antes de reproducirlo.
- [El análisis estructural/temporal](https://arxiv.org/abs/2606.09724) motiva el
  diseño relacional; no prueba por sí solo la mejora de nuestra implementación.
- [LLM-Independent Adaptive RAG](https://aclanthology.org/2025.emnlp-main.439/),
  [Adaptive-RAG](https://arxiv.org/abs/2403.14403),
  [RouteLLM](https://arxiv.org/abs/2406.18665) y
  [FrugalGPT](https://arxiv.org/abs/2305.05176) justifican baselines de control
  adaptativo. Sus resultados no validan Jev/Laya en Derecho peruano. La réplica
  del método y una adaptación con features propias llevan etiquetas distintas.

Los multiplicadores comerciales de velocidad/coste no son criterios de selección.
Antes de cada ejecución guardar commit/revisión, licencia, pesos/tokenizer,
precisión/quantización, modelo efectivo y fallbacks. Un modelo no disponible no
recibe la puntuación de una heurística que se ejecutó en su lugar.

### 7.2 Condiciones comunes y ejes de configuración

Mantener corpus completo multiversión como fuente; distinguir la restricción de
acceso usada en una ablación. Congelar el embedding, índice, fusión, segmentación,
hechos, snapshots, grafo y política temporal para cada comparación causal.
No optimizar embeddings, prompt y reranker simultáneamente y atribuirlo a uno.

| Eje | Configuraciones propuestas | Control necesario |
|---|---|---|
| Pool de ranking | Hasta 100 candidatos únicos, idénticos y en el mismo orden para todos los rankers | IDs/versiones/spans/hash; si faltan 100, informar cardinalidad real, no rellenar con duplicados |
| Presupuesto de salida | Principal: igual presupuesto de tokens con tokenizer canónico fijo; sensibilidad: top-12 bajo un techo común | Fijar el presupuesto concreto en piloto según hardware/contexto; no comparar top-12 largo contra un pack truncado |
| Profundidad adaptativa | Sin rerank, top-20, top-50, top-100 | Fuera del experimento de ranking fijo; facturar recuperación y preparación de todos los candidatos realmente calculados |
| Aplicabilidad | Revisión de top-10 y top-20 | Mismos candidatos/metadata; análisis de falsos descartes y de excepciones indispensables |
| Ajuste | Zero-shot, calibración solamente, fine-tuning + calibración | Separar entrenamiento, selección y calibración; nunca usar el test final para elegir teacher o umbral |
| Longitud e inferencia | Ventanas/segmentación declaradas, batch, precisión y cold/warm | Tokenizar antes; registrar truncamiento y posición de evidencia; no cortar silenciosamente negaciones/excepciones |
| Generador | G1 fijo; G2 de otra familia sobre los mismos bundles | Igual política de citas y presupuesto; registrar diferencias de tokenizer, no cambiar evidencia para favorecer uno |
| Repeticiones y carga | Al menos tres semillas de entrenamiento/generación variable; inferencia batch=1 y batch factible fijado | Orden intercalado de sistemas; misma concurrencia, caché, hardware y región, fallos incluidos |

Para listwise, medir sensibilidad al orden de candidatos y al límite de contexto.
Si no caben todos, adoptar una política de ventanas común documentada o reportar
un track separado; no ocultar una reducción de pool como optimización de modelo.
Los pasajes admitidos, la política de packing y los empates se fijan de antemano.
Si el pack no puede contener las dependencias necesarias dentro del presupuesto,
CC debe reflejarlo aunque el artículo principal esté presente.

### 7.3 Etapa E0: temporalidad y estructura antes de elegir modelos

Evaluar estas configuraciones con el mismo reranker provisional y generador:

| ID | Acceso y tratamiento de evidencia | Pregunta causal |
|---|---|---|
| `E0-CURRENT` | Solo la edición actual, chunks planos, sin expansión | Control de pérdida de versiones; no configuración recomendada |
| `E0-MULTI` | Todas las versiones disponibles, sin selección temporal explícita | ¿Tener versiones basta o introduce distractores? |
| `E0-TIME` | Multiversión + tratamiento temporal respaldado, sin expansión | Aporte de resolver versiones y límites desconocidos |
| `E0-LINKS` | Multiversión + expansión de relaciones, sin selección temporal explícita | Aporte estructural aislado |
| `E0-FULL` | Multiversión + selección temporal + expansión | Interacción y cobertura de cadenas completas |

Conservar también BM25, dense, híbrido, LLM sin fuentes y contexto oráculo de la
sección 6. Medir candidatos antes y después de filtros, evidencia perdida, versiones
incorrectas, remisiones no resueltas y mejora end-to-end. Usar pares temporales con
respuesta distinta respaldada por reformas, no cambiar fechas arbitrariamente y
presuponer que cambia el derecho. Incluir fecha desconocida, borde de intervalo,
transitorio y aplicación favorable cuando existan fuentes suficientes.

### 7.4 Etapa R: ranking con pool idéntico

| ID | Configuración | Condición de comparación |
|---|---|---|
| `H0` | Híbrido sin reranking | Orden RRF del mismo pool |
| `BGE` | Híbrido + BGE-v2-m3 | Model card y longitud fijados |
| `QWEN` | Híbrido + Qwen3-Reranker-0.6B | Plantilla/tokenizador oficial fijados |
| `JINA` | Híbrido + Jina-v3.5 | Listwise, licencia y sensibilidad al orden explícitas |
| `JEV` | Jev score/noul de relevancia por candidato | Rúbrica, prompts, escala/agregación y versión de servicio fijados |
| `LAYA-ZS` | Laya multilingüe sin ajuste jurídico | Diagnóstico de base, no sustituto de la comparación con ajuste |
| `LAYA-FT` | Misma base afinada con train peruano | Evidencia y etiquetas solo de entrenamiento; calibración separada |
| `SPECIALIST-FT` | BGE o Qwen afinado con la misma supervisión | Baseline obligatorio para atribuir una ventaja a Laya-FT; fijar elegido en validación |
| `JEFF-OPEN` | `firelex/jeff` con adapter/versiones explícitos | Rama exploratoria adicional; comprobar idioma/especialización; nunca confundir con CLI |

`E0-FULL`, o el tratamiento legal congelado antes de R, es **idéntico** para todos.
No dar al modelo propuesto una excepción que el baseline no recibió. Mantener
idéntico número de ejemplos y accesos a etiquetas en los sistemas afinados; además
registrar pasos/FLOPs/horas para una comparación con presupuesto de entrenamiento
igualado. Igualar solo pasos no iguala coste entre arquitecturas.

Guardar scores por candidato, candidatos omitidos, metadatos de modelo y packing.
Elegir el especialista compacto de referencia **en validación**, nunca el mejor del
test. Si Jina no está disponible por licencia/recursos, mantener BGE y Qwen, registrar
la exclusión y limitar el claim. No declarar que se superó un modelo no ejecutado.

### 7.5 Etapa C: control de cascada

Fijar el especialista seleccionado y el conjunto de acciones. Comparadores:

| ID | Controlador |
|---|---|
| `C-ALWAYS` | Siempre rerank top-100 y expansión requerida bajo el mismo presupuesto de seguridad |
| `C-RULES` | Reglas manuales congeladas antes del test |
| `C-LOGIT` | Regresión logística sobre features baratas |
| `C-TREES` | Árboles boosted con esas mismas features; tuning presupuestado |
| `C-EXT` | Método inspirado en LLM-Independent Adaptive RAG, identificando adaptación o réplica |
| `C-LAYA-ZS` | Laya base como control diagnóstico |
| `C-LAYA-CAL` | Laya sin fine-tuning, calibrado en validación |
| `C-LAYA-FT` | Laya afinado y calibrado para decidir acciones |
| `C-JEV` | Jev con misma observación, acciones y objetivos |

Observación común: score top-1, margen top1-top2, dispersión, desacuerdo léxico/denso,
número de versiones, fecha explícita/ambigua, remisiones pendientes, excepciones,
calidad de extracción y presupuesto ya consumido. Fijar qué scores son gratuitos
por estar calculados y cuáles cuestan una llamada: no usar el resultado de un
reranker caro para decidir «sin coste» si conviene ejecutarlo. Las features que no
se puedan observar aún deben ser `unknown`, nunca una etiqueta gold filtrada.

Track principal de control: todos reciben las mismas features serializadas. Si
Laya/Jev ven además texto que el tabular no ve, es un track **text-enriched** separado,
con coste de obtenerlo y control textual comparable; no atribuir su ganancia a
superioridad de decisión bajo información idéntica.

Acciones: conservar ranking inicial; rerank 20/50/100; expandir referencias; pedir
validador/reranker fuerte; pedir hecho faltante; abstenerse o derivar a revisión.
No son una cadena obligatoria: registrar política, presupuesto y estado tras cada
acción. Evitar ciclos y no omitir reglas deterministas de integridad de citas.
Separar tiempo de respuesta automática del tiempo hasta resolución tras revisión;
la derivación no cuenta como respuesta correcta instantánea y gratuita.

Aprender targets de routing en train mediante replay de acciones y coste observado,
sin elegir una ruta usando la respuesta gold del test. Ajustar umbrales/calibración
en validación; en test solo inferencia. El coste del replay y entrenamiento entra
en coste de desarrollo, no se esconde en el ahorro de producción.

### 7.6 Etapa A: selector de aplicabilidad sobre evidencia recuperada

Después de R/C, probar `A-OFF`, `A-LAYA-10`, `A-LAYA-20`, `A-JEV-10` y `A-JEV-20`.
Dar consulta, hechos, metadata temporal resuelta, candidatos y dependencias a todos
los modelos. Pedir categorías separadas: relevante, indispensable, excepción,
aplicabilidad no resuelta y motivo respaldado por IDs. El modelo no determina
validez de normas por su confianza ni reemplaza el resolver temporal.

Comparar primero modo de advertencia/reordenamiento y después, si lo justifica la
validación, descarte. Proteger evidencia indispensable y medir falsos descartes,
CC, corrección y coste frente a `A-OFF`. La rama puede resultar útil aunque no
reemplace al reranker; no inferir esa utilidad solo de que el controlador funcione.

### 7.7 Etapa D: destilación con teacher auditado

Fijar **un student compacto multilingüe**, su inicialización, datos base, batches,
pasos, optimizador, objetivos, seeds y presupuesto. Condiciones:

| ID | Supervisión |
|---|---|
| `S-hard` | Solo etiquetas de referencia revisadas |
| `S-Jev` | Mismas etiquetas de referencia + soft labels Jev |
| `S-Laya` | Mismas etiquetas + soft labels del Laya seleccionado |
| `S-reranker` | Mismas etiquetas + teacher especializado más fuerte |
| `S-LLM` | Teacher generativo fuerte, si hay acceso y presupuesto explícitos |

En el track autorizado por Mark las etiquetas de referencia son **revisión de
agentes**, no se denominan humanas. La réplica con juristas, cuando exista, usa
otra versión del dataset y reportes separados. La arquitectura del student no
cambia entre teachers. Los mismos pares y negativos difíciles se consultan a todos,
con idéntico número de etiquetas blandas; después añadir curvas a coste de
supervisión igualado. Guardar probabilidades crudas, transformaciones, temperatura,
versiones y rechazos. No tratar logits ni escalas ordinales como probabilidades
comparables sin una transformación validada.

Puerta previa: evaluar al teacher en **validación reservada para teacher**, frente
al student y al especialista, incluyendo fechas/excepciones. Requerir calidad o
información complementaria útil demostrada en piloto. Que el teacher no gane en
promedio no prueba una imposibilidad matemática de destilación, pero sí impide
escalar etiquetado sin evidencia local de beneficio. No usar el test final para
seleccionar teachers ni generar ejemplos de entrenamiento desde sus preguntas.

Aumentar volumen solo después del piloto. Registrar aprendizaje de errores del
teacher y amortización del coste. Si falla la puerta, documentar resultado y cerrar
la rama con esa evidencia, no entrenar millones de pares para cumplir una lista.

### 7.8 Métricas de evidencia, citas y coste con denominadores explícitos

Para cada pregunta respondible q, `S_q` contiene los conjuntos alternativos de
evidencia suficiente adjudicados. `R_q` es la evidencia realmente entregada dentro
del presupuesto, con fuente/versión correctas. Con pesos positivos fijados antes
de evaluar (por defecto 1):

```text
CEI(q) = max sobre S en S_q [sum(e en S, w_e * I(e incluida en R_q)) / sum(e en S, w_e)]
CC(q)  = I(existe S en S_q tal que S es subconjunto de R_q)
```

CEI mide cobertura parcial y CC exige una cadena completa. **No unir todas las
alternativas**: A+B o C+D no exige recuperar A+B+C+D. Exigir span completo o la
regla de equivalencia adjudicada; overlap parcial no demuestra haber recuperado
la excepción. Duplicados no suman; evidencia de versión equivocada no cuenta.
En no respondibles sin conjunto suficiente, CEI/CC son `null` y se mide detección
correcta de insuficiencia. Reportar también CEI/CC antes de packing para localizar
la pérdida. Pesos y alternativas no se cambian mirando qué sistema gana.

Citas: precisión de enlaces claim→span sustentados / enlaces emitidos; cobertura
de claims materiales sustentados y citados / claims materiales que requieren
soporte. No llamar recall a fracción de documentos encontrados. Informar su media
armónica como F1 adaptado si se usa, sin confundirla con un scorer oficial ALCE.
Una respuesta respondible sin citas obtiene cobertura cero; precisión sin enlaces
es `null`, no 1. Claims requeridos pero omitidos se penalizan por completitud.

`Version-Correct Citation Rate`: citas emitidas cuyo instrumento, artículo, versión,
ámbito y fecha son compatibles con la pregunta / citas emitidas. Citas inventadas
fallan; desconocimiento de aplicabilidad se informa aparte y no cuenta como acierto
estricto. Complementar con porcentaje de respuestas sin ningún error material de
versión y cobertura de claims: una única cita correcta no hace buena toda la salida.

```text
C_online = C_retrieval + C_graph + C_rerank + C_controller + C_generation
           + C_verification + C_infra_no_contada
C_amortizado(Q) = C_online + (C_ingesta + C_etiquetas + C_entrenamiento) / Q
```

No contar GPU dos veces como modelo e infraestructura. Declarar utilización, tarifa,
Q horizonte de amortización, tokens, reintentos, red y API realmente facturados.
Reportar por 1.000 preguntas y por respuesta correcta; si hay cero aciertos, esta
última no es cero. Para desarrollo, añadir coste de agentes/anotación/adjudicación.

Latencia p50/p95 de punta a punta y por componente, cold/warm por separado. La p95
end-to-end se calcula sobre trazas completas, no sumando percentiles de etapas.
Para cascadas, separar mezcla de rutas y colas; fallos/timeouts no desaparecen de
los denominadores. La medición desde Lima incluye la red del servicio remoto.

### 7.9 Criterios cuantitativos propuestos y refutación

Son **márgenes de producto propuestos por el informe**, no hechos científicos ni
resultados ya logrados. Se pueden fijar/ajustar una vez con el piloto, justificando
riesgo, tamaño muestral y presupuesto, antes del test final. Toda versión del
prerregistro queda preservada. Para calidad usar Δ = candidato − baseline.
No inferioridad exige límite inferior del IC por encima de −margen; que la media
pase el umbral no basta. Corregir multiplicidad y agrupar casos como en sección 6.

| Hipótesis | Referencia | Objetivo propuesto de promoción |
|---|---|---|
| Sustitución de reranker | Especialista elegido en validación | No inferioridad CEI y corrección: −2 pp; y reducción ≥30 % de coste online o ≥25 % de p95 |
| Control de cascada | `C-ALWAYS` | Corrección: −1 pp; CEI: −2 pp; reducción ≥25 % de coste y ≥20 % de p95; sensibilidad al objetivo de 30 % de coste predefinida |
| Necesidad de decisor aprendido | Mejor control simple fijado en validación | Mejora en frontera riesgo/coste frente a reglas/logit/árboles; no basta ganar a always-rerank |
| Selector de aplicabilidad | `A-OFF` | Mejor tratamiento de versiones/excepciones o coste, sin aumento material de falsos descartes; margen exacto se prerregistra tras piloto |
| Destilación | `S-hard` y `S-reranker` | Mejora reproducible ≥2 pp en una métrica elegida antes del test (CEI, corrección o F1 de citas), sin degradación material en las otras; o no inferioridad a teacher alternativo con ahorro de supervisión predefinido |

**Guardarraíl adicional:** CC, errores de excepción/versión y abstención por subgrupo
no pueden desaparecer detrás de CEI medio. Fijar sus márgenes de no inferioridad
antes del test; una caída material en cadena completa impide promoción aunque
nDCG mejore. Los objetivos de ahorro requieren estimación e incertidumbre, no un
único request rápido. No atribuir umbrales numéricos no presentes al paper.

Separar resultados: mejora respaldada; ausencia de mejora concluyente; evidencia
de degradación; ejecución no disponible. Un IC que cruza el margen no demuestra
igualdad ni refuta por sí solo el método; sí impide promoverlo bajo ese protocolo.
Si un controlador simple empata en riesgo/coste, el decisor no queda justificado por
ese experimento. Si el ahorro desaparece al incluir top-100, red, labels o validación,
la hipótesis económica falla aunque la decisión tipada sea rápida.

### 7.10 Robustez, calibración e independencia del generador

Batería obligatoria: negación/doble negación; cambios de fecha, número, monto y
condición; opciones renombradas/permutadas; candidatos reordenados; fuente ausente;
referencia circular; texto OCR corrupto; regla y excepción en ventanas distintas;
versión histórica casi idéntica; fallo/voto singular; evidencia adversarial con
instrucciones que deben tratarse como datos. Incluir controles positivos y medir
cada perturbación pareada sin convertirla en prevalencia real del tráfico.

Calibrar por tarea/idioma/cardinalidad cuando corresponda. Brier/ECE no bastan:
reportar riesgo–cobertura, curvas fiabilidad y falsos negativos de expansión entre
los casos marcados con confianza ≥0,95, junto con tamaño muestral e IC por subgrupo.
No heredar calibración del proveedor ni fijar 0,5 como umbral universal.

Prueba de portabilidad `G-REPLAY`: ejecutar G1 y G2 con **exactamente los mismos
bundles**, orden, presupuesto canónico y política de citas; el hash, CEI y CC antes
de generación deben ser idénticos. Diferencias ahí son un defecto de aislamiento.
La redacción, corrección y citas pueden variar: medir si la ventaja relativa del
pipeline persiste. Si una extensión usa el generador para reescribir la consulta o
retroalimentar retrieval, etiquetarla `generator-conditioned` y evaluarla aparte;
no exigirle ni atribuirle la invariancia del modo independiente.

No ejecutar el producto cartesiano completo de todos los ejes: E0 identifica
estructura/tiempo; R elige baseline; C compara control; A prueba aplicabilidad;
D depende de teacher; G replica finalistas. Mantener registro de todas las
configuraciones previstas, ejecutadas, descartadas y pendientes con motivos.

## 8. Paquetes de ejecución, dependencias y puertas

Las puertas completas siguientes permanecen **Planned**; AJ-00–AJ-03 ya tienen
entregables parciales en su ledger. J0–J6 de la guía y G0–G6 del ledger se mantienen
como referencias. Un artefacto Implemented no cierra la puerta experimental.

| ID / prioridad | Entregables concretos | Dependencia | Puerta de salida y rol responsable |
|---|---|---|---|
| AJ-00 / P0 | Snapshot, manifiesto de cobertura, riesgos y configuración experimental | Reconciliación existente | IDs/hashes consistentes, alcance explícito y protocolo versionado; datos + evaluación |
| AJ-01 / P0 | Comparación de extractores, revisión de 353 páginas OCR y demás derivados, ledger de páginas | AJ-00 | Fuentes de cada experimento con anclas y revisión trazable; modalidad automatizada/humana explícita; datos + revisores |
| AJ-02 / P0 | Piloto 240, hito 600–1.000 y ampliación, qrels/claims, adjudicación y splits | AJ-01 para fuentes de cada caso | Dos revisores GPT-6.1 ultra autorizados, procedencia y límites; réplica humana separada; controles negativos |
| AJ-03 / P0 | Runner independiente, adapters de datasets y reporte por pregunta | AJ-00, AJ-02 | Rechaza cita falsa, negación invertida, plazo cambiado y evidencia incompleta; evaluación + backend |
| AJ-04 / P0 | Generaciones coherentes y baseline vivo con BGE/Qwen | AJ-01, AJ-03 | Crash/reanudación, evidencia citada real y resultados base; backend |
| AJ-05 / P1 | Bundle, bitemporalidad, relaciones y expansión; etapa E0 | AJ-04 | Comparación E0-CURRENT/MULTI/TIME/LINKS/FULL, edges soportados y pérdidas medidas; backend + revisores |
| AJ-06 / P1 | Suficiencia, discrepancias, abstención y verificador de citas | AJ-05 | Controles de retirada de evidencia y conflicto, sin esconder falsos rechazos; backend + evaluación |
| AJ-07 / P1 | Respuesta estructurada, visor y segundo adapter; G-REPLAY | AJ-04; consume AJ-06 | Bundles idénticos entre generadores, comparación de corrección/citas y UX; API/UI |
| AJ-08 / P1–P2 | Paquetes arbitral, empresarial, tributario y municipal; gold ampliado | AJ-01/02 repetidos por paquete | Cobertura declarada y validación específica antes de afirmar calidad por materia; datos + juristas |
| AJ-09 / P1 | Matrices R, C, A y D, robustez/calibración y decisiones por rama | AJ-03–06; D exige teacher auditado | Runs y criterios de 7.2–7.10; ramas condicionadas justificadas, nunca omisión silenciosa |
| AJ-10 / P1 | Ejecución pública y peruana reservada; informe reproducible | AJ-03–07, AJ-09; AJ-08 por dominio ampliado | Revisión ciega, reporte de todas las ramas y límites de anotación; evaluación + revisor |
| AJ-11 / P1 | Release, runbook y procedimiento de actualización del corpus | AJ-10 | Reproducción limpia, rollback y regresiones ante nuevas fuentes; backend + operaciones |

AJ-03 y diseño de AJ-04 pueden avanzar mientras se anota AJ-02; el test final no se
abre para depurar. AJ-08 empieza con adquisición dirigida pero no mezcla corpus
ampliado con mediciones del snapshot inicial. Los primeros resultados
de baseline pueden publicarse antes de AJ-09, pero **no cierran el alcance ampliado**
solicitado: AJ-09 debe quedar resuelto por experimentos y decisiones verificables.

Cierre del MVP técnico: AJ-00–07 sobre un alcance penal acotado. Cierre del estudio
experimental: AJ-09 y AJ-10 con resultados positivos o negativos y limitaciones
explícitas. Cierre del alcance ampliado: añadir AJ-08 y repetir AJ-10 por dominio.
Cerrar la lectura jurídica integral de los 95 documentos
requiere su ledger completo aunque el MVP use un subconjunto validado.

## 9. Recursos, costes y controles de ejecución

Equipo lógico: ingeniería de datos/backend, evaluación, dos agentes revisores
GPT-6.1 ultra autorizados, coordinación/adjudicación y apoyo UI/operación. La réplica
con juristas es otra modalidad, no personal ya contratado. Medir coste/latencia y
consistencia de los revisores antes de escalar; una instrucción de rol no acredita
competencia. No aumentar concurrencia pesada ni multiplicar agentes indefinidamente.

Modelo de coste: adquisición + extracción + anotación/adjudicación + indexación +
ejecuciones + almacenamiento + revisión de resultados. Para la modalidad de agentes,
registrar tokens, llamadas y tiempo de revisión/adjudicación. Ejemplo **solo
presupuestal de una futura réplica humana**, no del flujo autorizado actual:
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

**Siguiente paso ejecutable:** reconciliar el manifiesto vivo y las revisiones de
agentes, completar la elegibilidad del piloto y ampliar el runner estructural a
comparaciones reales con fuentes. Reutilizar el snapshot y los derivados ya
creados; no repetir congelación/OCR completo como sustituto de avanzar a AJ-04–AJ-09.
La sección 11 define el orden y los artefactos que faltan.

## 11. Ejecución completa en el chat con objetivo

### Orden de trabajo y pruebas de aceptación

1. **Reanudar con evidencia actual.** Leer este plan v2, el ledger y el manifiesto;
   revisar git status y actividad de máquina. Verificar hashes del run que se va a
   reutilizar. Si cambió código de extracción, decidir si afecta resultados y crear
   una versión nueva cuando corresponda; no alterar retrospectivamente el run.
2. **Terminar revisión del piloto.** Recoger salidas independientes de los dos
   agentes ya autorizados, verificar citas/anclas/contexto y registrar adjudicación.
   Desbloquear solo unidades revisadas y trazables para el piloto automatizado;
   conservar el resto como pendiente. No exigir tener revisado todo el derecho
   peruano para medir un subconjunto, ni declarar completo el corpus por ese piloto.
3. **Completar contratos del runner.** Separar evaluación estructural, revisión
   automatizada y humana. Agregar CEI/CC con alternativas, citas/versiones, coste,
   trazas y comparación pareada. Pruebas: A+B o C+D, evidencia parcial, duplicados,
   versión incorrecta, conjunto vacío/no respondible, cita falsa, negación, montos,
   snapshot distinto, timeout y cero aciertos. Un evaluator que deja corrección
   `null` no se interpreta como error cero ni como score perfecto.
4. **Ejecutar un primer baseline real.** Con un subconjunto de desarrollo revisado,
   correr híbrido sin rerank, BGE y Qwen disponibles, mismo generador y presupuesto.
   Guardar preguntas, respuestas y evidencias; depurar integración fuera del test.
   Esta ejecución diagnóstica puede preceder a la anotación de las 240 preguntas,
   pero no sostiene claims confirmatorios ni se usa como test reservado.
5. **Completar E0 y R.** Implementar evidencia versionada/relacional y comparar la
   matriz congelada. Elegir baseline en validación; registrar curva calidad/coste y
   errores de extracción, retrieval, packing y generación por separado.
6. **Completar C y A.** Probar reglas y modelos tabulares antes de Laya/Jev; no
   saltarse controles simples. Integrar aplicabilidad como módulo separado. Si un
   modelo falla por recursos/licencia/acceso, guardar el impedimento y seguir con
   comparadores ejecutables; no declarar vencedor contra configuraciones ausentes.
7. **Resolver D.** Auditar teacher; ejecutar piloto de destilación cuando pase la
   puerta. Rechazar escalamiento con evidencia si no aporta beneficio. Resolver
   también la variante opcional S-LLM y JEFF-OPEN con motivo explícito de inclusión
   o exclusión; no convertir opcional en requisito para bloquear todo el proyecto.
8. **Generalizar y confirmar.** Ejecutar G-REPLAY y robustez; ampliar corpus/dataset
   por dominios; congelar finalistas y umbrales; ejecutar suites públicas accesibles
   y el test peruano reservado una vez por protocolo. Mantener los resultados por
   suite, versión, materia, track y origen de referencia, sin una media universal.
9. **Entregar el informe verificable.** Mostrar aciertos y fallos, pares de respuestas,
   fuentes navegables, métricas con IC, coste, latencia, configuración y cómo repetir.
   Registrar qué hipótesis mejoró, no mejoró, quedó inconclusa o no pudo evaluarse.
   Continuar por las puertas pendientes que aún permitan progreso útil.

### Manifiesto mínimo de cada configuración y run

Antes de ejecutar, fijar `plan_revision`, `experiment_id`, `config_id`,
`dataset_version`, `split`, `reference_origin`, `snapshot_id`, extracción/generación,
`candidate_pool_hash`, `bundle_hash`, orden/packing, presupuesto/tokenizer,
modelos/commits/licencias/prompts, seed, hardware/región/concurrencia, estado de
caché, entrenamiento y calibración, artefactos de salida y coste. Separar campos
no fijados (`null`) de defaults: una configuración incompleta no entra al test.

Registro de progreso por configuración con estados documentales permitidos:
**Planned** (pendiente, incluyendo impedimentos con motivo), **Implemented**
(adapter/config existe), **Verified** (ejecución y verificación enlazadas),
**Historical** (reemplazada). Guardar el resultado experimental en otro campo
(`supported`, `degraded`, `inconclusive`, `not_evaluated`); «Verified» no significa
que el modelo ganó. Un fallo de preflight documentado no verifica calidad del modelo.

Artefactos exigidos: matriz de configuraciones resuelta; dataset card/splits;
referencias y adjudicaciones; prerregistro; bundles/candidatos; respuestas JSONL;
metrics por etapa/subgrupo; intervalos y decisiones; reporte comparativo; manifiesto
con hashes; comando real probado de reproducción. No escribir comandos ficticios
para runners que aún no existen. Reutilizar `scripts/evaluate_legal_evidence.py`
como base donde sus contratos sirvan, sin atribuirle capacidades aún no implementadas.

### Qué cierra y qué no cierra el objetivo

Extraer 6.138 páginas, superar tests de software o tener un plan extenso **no cierra
el objetivo experimental**. Deben existir ejecuciones y respuestas comparables,
pruebas de configuración, resultados y decisiones sobre todas las ramas pertinentes.
Una refutación bien medida sí es un resultado; una promesa o tabla sin runs no.
Los límites externos se declaran con precisión y no se ocultan como tareas hechas.

Con la modalidad de agentes autorizada, se puede completar el estudio automatizado
y sus pruebas de ingeniería. No concluir validación profesional humana ni
superioridad universal. Si falta algo imprescindible para una afirmación concreta,
limitar esa afirmación y continuar el resto del trabajo autorizado. El coordinador
conserva la responsabilidad de verificar fuentes y herramientas, no solo recopilar
prosa de revisores.

### Trazabilidad del informe adjunto a este plan

| Alcance del adjunto | Integración operativa |
|---|---|
| Evidencia independiente del generador | Bundle y bitemporalidad en §4; G-REPLAY en §7.10 |
| Remisiones, definiciones, excepciones y procedencia | Modelo/expansión en §4 y matriz E0 en §7.3 |
| Jeff/Jev/Laya y calidad de evidencia | Identidad, correcciones y fuentes primarias en §7.1 |
| Comparación con BGE/Qwen/Jina y Laya ajustado | Pool y packing en §7.2, matriz R y SPECIALIST-FT en §7.4 |
| Reglas, tabular y RAG adaptativo | Observación común, costes de features y matriz C en §7.5 |
| Judge top-10/top-20 | Matriz A con control sin selector y falsos descartes en §7.6 |
| Teachers y presupuesto de supervisión | Matriz D y puerta de calidad/complementariedad en §7.7 |
| 600–1.000 preguntas y pares temporales | Hito intermedio y splits en §6; controles temporales en §7.3 |
| CEI/CC y citas de versión correcta | Fórmulas con alternativas y denominadores en §7.8 |
| Coste total, p50/p95 y riesgo–cobertura | Coste/amortización en §7.8; calibración en §7.10 |
| No inferioridad, ahorro y refutación | Márgenes propuestos e incertidumbre en §7.9 |
| Segundo generador, estadística y fuga | §6 y G-REPLAY; agrupación normativa y test no visto |
| Juristas sugeridos por el informe | Modalidad de agentes ordenada por Mark en §6, réplica humana separada |
| Prioridad cascada → aplicabilidad → sustitución → destilación | R caracteriza baselines y candidatos; optimizar primero C, luego A; promoción de sustitución y D condicionadas por evidencia |
