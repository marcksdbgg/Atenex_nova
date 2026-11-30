# Guía técnica de Atenex para corpus jurídicos complejos

Fecha de corte de investigación: 2026-10-18. Estado de la propuesta: **Planned**.
Es una recomendación de ingeniería basada en el código y en investigación primaria;
no una implementación nueva ni un dictamen sobre vigencia integral del corpus.

El [plan de ejecución completo](../../plan-atenex-juridico.md) detalla paquetes,
dependencias, responsables por rol y ampliación arbitral/empresarial/tributaria.
La [matriz de extracción y cobertura](extraccion-y-cobertura.md) desarrolla J0;
estas extensiones mantienen las capacidades nuevas como **Planned**.

## Decisión recomendada

Desarrollar Atenex como framework documental con un núcleo de evidencia y adapters
de LLM. Usar Derecho peruano, prioritariamente penal/procesal penal, para probar
si el sistema recupera y aplica correctamente cadenas de reglas. Mantener Repo
Context separado y reutilizar sus principios de frescura, generaciones y evidencia,
sin reutilizar sus modelos de símbolos como modelos jurídicos.

El primer comparador serio debe ser **recuperación híbrida + reranking + fuentes
versionadas + generación con citas**. Añadir expansión explícita de referencias y
razonamiento por condiciones solo cuando el benchmark muestre qué errores corrigen.
No comenzar por un gran grafo generado de todo el corpus: podría multiplicar
relaciones incorrectas, costo de ingesta y dificultad de auditoría.

## Lectura del estado del arte y consecuencias

| Evidencia primaria | Qué aporta al diseño | Qué no demuestra |
|---|---|---|
| [ToPG, 2026](https://arxiv.org/abs/2601.04859) | Evaluar recuperación iterativa con proposiciones, entidades y pasajes | Que el grafo actual reproduzca ToPG o mejore preguntas peruanas |
| [A Reasoning-Focused Legal Retrieval Benchmark, 2025](https://arxiv.org/abs/2505.03970) | Casos de investigación jurídica con razonamiento, no solo búsqueda por nombre | Transferencia automática de resultados al castellano o a Perú |
| [Legal RAG Bench, 2026](https://arxiv.org/abs/2603.01710) | Separar error de recuperación del de generación con evaluaciones controladas | Calidad de Atenex sin ejecutarlo |
| [Asking For An Old Friend, v2, septiembre 2026](https://arxiv.org/abs/2605.23497v2) | Extraer fecha de hechos y filtrar versiones; evitar sesgo hacia la ley más reciente | Que fecha de publicación determine por sí sola aplicabilidad |
| [TIDE, agosto 2026](https://arxiv.org/abs/2608.08512v3) | Medir resolución de versiones y rechazo de texto oficial inaplicable | Que un juez LLM sea suficiente para derecho peruano |
| [TimelyRAG, septiembre 2026](https://arxiv.org/abs/2609.11572v1) | Experimentar ranking temporal cuando reformas conservan gran solapamiento textual | Que proximidad temporal sustituya derogaciones, transitorios o retroactividad favorable |
| [SAG, agosto 2026](https://arxiv.org/abs/2608.12129) | Alternativa experimental: enlazar evidencia a demanda mediante estructura y entidades | Necesidad de construir un grafo global o eficacia jurídica comprobada |
| [LaborBench/STARA, 2026](https://arxiv.org/abs/2603.03300) | Revisar también el gold: errores aparentes pueden revelar omisiones del anotador | Que la revisión experta deje de ser necesaria |

Consulta dirigida de las páginas primarias y sus resúmenes; no reproducción de sus
experimentos ni revisión sistemática exhaustiva. Antes de implementar una técnica
experimental, revisar paper completo, código, licencia y versión exacta. La elección
final se hará por ablaciones locales, no por el nombre del método.

## Modelo de conocimiento propuesto

Separar **archivo**, **obra normativa**, **versión** y **disposición**. Un PDF puede
contener ley y reglamento con artículos homónimos. Un TUO puede tener numeración
diferente de la ley original. Una sentencia contiene antecedentes, argumentos de
partes, fundamentos, fallo y votos separados, con diferente función.

Cada disposición debería incluir:

- Identidad estable de norma, tipo de instrumento, número, emisor y jurisdicción.
- Versión, hash fuente, fecha de publicación y fecha/condición de entrada en vigor.
- Intervalo de validez conocido, fecha de incorporación al corpus y corte de la
  compilación. Lo desconocido permanece desconocido, no se rellena con la descarga.
- Libro/título/capítulo/artículo/inciso, ancla textual exacta y página física del PDF.
- Rol de la fuente: norma, reforma, sentencia/fallo, voto, manual, doctrina o índice.
- Relaciones respaldadas por pasaje: remite_a, modifica, deroga, renumera,
  excepciona, condiciona, interpreta y declara_inconstitucional.
- Alcance de la relación, vigencia, confianza, método de extracción y revisión.

Una mención textual solo produce un candidato `remite_a`; no autoriza inferir
`deroga` o `contradice`. Relaciones no resueltas conservan destino literal y motivo.
Para versiones legales, separar tiempo de validez y tiempo de conocimiento del
sistema. La regla de favorabilidad penal impide elegir siempre la versión más nueva
o simplemente la vigente en la fecha de los hechos: hay que justificar el régimen.

## Pipeline propuesto

1. **Integridad y lectura.** Resolver los 14 TXT vacíos de contenido y revisar orden
   de columnas, tablas y notas. Conservar originales y derivados con hashes;
   registrar fallas por página. OCR no implica transcripción jurídicamente correcta.
2. **Estructura.** Segmentar por disposición y jerarquía, conservando incisos,
   excepciones y notas. Recuperar unidades pequeñas y expandir al artículo padre
   cuando sea necesario. Nunca cortar «salvo» de su condición.
3. **Recuperación base.** Búsqueda exacta de identificadores + BM25 + embeddings;
   fusión RRF y reranker multilingüe probado. Medir cada canal y evitar que las
   actualizaciones muy similares ocupen todo el contexto.
4. **Aplicabilidad.** Resolver instrumento y versión, fecha de hechos, materia,
   etapa procesal, territorio y rol de la autoridad. Si faltan hechos decisivos,
   pedirlos o responder condicionalmente; no inventarlos.
5. **Expansión acotada.** Desde los artículos candidatos, recuperar referencias,
   excepciones y reformas pertinentes. Presupuesto de saltos/tokens y detección de
   ciclos. Priorizar cubrir un conjunto suficiente de evidencia, no solo similitud.
6. **Respuesta estructurada.** Separar regla, requisitos, excepción, aplicación a
   los hechos y conclusión. Cada afirmación material referencia pasajes concretos.
   Explicación pública breve y auditable; no pedir cadenas internas de pensamiento.
7. **Verificación.** Comprobar existencia/binding de citas, texto citado, soporte
   del claim, condiciones, negaciones, cantidades, versión y autoridad. Un puntaje
   de overlap no sustituye estas comprobaciones. Rechazar o limitar conclusiones
   cuando la evidencia no sea suficiente.
8. **Persistencia evaluable.** Guardar snapshot, configuraciones, candidatos,
   reranking, evidencia usada, versión del generador, salida y errores por etapa.

```mermaid
flowchart TD
  Q[Pregunta y fecha de hechos] --> H[Exacta + léxica + semántica]
  H --> R[Reranking]
  R --> T[Versión y ámbito aplicable]
  T --> X[Referencias, condiciones y excepciones]
  X --> E[Conjunto suficiente de evidencia]
  E --> G[Adapter generativo]
  G --> V[Claims, citas y aplicabilidad]
  V --> A[Respuesta o límite explícito]
  X -->|Falta fuente decisiva| A
```

## Lo que aporta Repo Context

Reutilizar como principios sus hashes, frescura explícita, staging/activación atómica,
evidencia acotada y rechazo de datos incompatibles. No usar su scanner de código para
ingerir PDFs, ni sus edges de llamadas para representar excepciones legales. La
infraestructura compartida solo se extraería tras mostrar duplicación real y con
pruebas; la base sidecar de código permanece separada de la documental.

El RAG ya tiene barreras de readiness y rehidratación de evidencia. Su publicación
completamente atómica por generación sigue pendiente según el ledger; es una
dependencia importante antes de comparar versiones del corpus.

## Portabilidad hacia distintos LLM

Definir un puerto de generación con mensajes, salida, uso de tokens, límites,
streaming/cancelación y errores tipados. Los adapters declaran capacidades; Atenex
mantiene planificación, recuperación, citas y evaluación fuera del proveedor.
Agregar OpenAI-compatible como adapter concreto con pruebas de contrato, no como
promesa de que todos los servidores implementan exactamente la misma API.

Evaluar primero el mismo generador en todos los sistemas; después repetir con al
menos otro generador. Así se distingue mejora del framework de mejora del modelo.
El usuario debe elegir explícitamente un proveedor remoto antes de enviar corpus
local; esta investigación trabaja con archivos locales sin esa transferencia.

## Orden y puertas

| Etapa | Entrega | Criterio verificable para avanzar |
|---|---|---|
| J0 | Inventario, extracción y ledger de lectura | Todas las fuentes del split tienen texto revisado y anclas; los huecos se excluyen o se etiquetan como abstención |
| J1 | Gold penal inicial y pares mínimos | Dos revisores, adjudicación, versión congelada y test reservado sin filtraciones |
| J2 | Baselines y runner jurídico | Métricas por span/claim, outputs por pregunta y counterexamples que no reciben pleno crédito |
| J3 | Hybrid + reranker | Ganancia pareada en cobertura/coste frente a lexical y dense; ninguna afirmación de ganancia antes de correr |
| J4 | Versiones y referencias explícitas | Casos temporales, TUO y excepciones mejoran; fallos de vigencia se reportan separadamente |
| J5 | Expansión/proposiciones/síntesis | Ablación justifica cada capa; límites de latencia/memoria medidos |
| J6 | Segundo adapter y evaluación externa | Portabilidad comprobada y resultados reproducibles fuera del conjunto de desarrollo |

J0–J6 están **Planned** como puertas cerradas: los artefactos iniciales de esta
revisión no completan ninguna validación jurídica ni ejecución integral.
Mantener [G0–G6 del plan RAG](../../plan-rag-sintesis-corpus.md) para los problemas
de implementación ya identificados; J0–J6 especializan la evaluación del corpus.
EOS, fine-tuning y un encoder visual nuevo no son requisitos del primer baseline.
