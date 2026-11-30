# Atenex Nova: propósito, componentes y límites

Fecha: 2026-10-18. Estado: **Implemented** como orientación documental;
las capacidades futuras indicadas aquí son **Planned**.

## Qué es Atenex

Atenex Nova es un framework de memoria documental y recuperación de evidencia que
ayuda a un modelo de lenguaje a responder preguntas sobre un corpus. Su objetivo
es producir respuestas útiles, completas y justificadas por fuentes identificables,
incluyendo preguntas que requieren conectar varios documentos, distinguir conceptos
y aplicar condiciones o excepciones. El LLM sintetiza; Atenex organiza las fuentes,
recupera contexto, controla su procedencia y verifica lo que puede verificarse.

La independencia del generador es un objetivo arquitectónico. No significa que el
checkout ya integre cualquier proveedor: actualmente existen adapters de generación
Ollama y llama.cpp. El transporte OpenAI-compatible de embeddings no demuestra que
exista un adapter universal de generación. Un contrato común de generación,
capacidades y presupuesto, con adapters probados, es **Planned**.

La contribución defendible es la integración y su evaluación reproducible en
problemas difíciles. Ni combinar BM25 con embeddings ni añadir reranking constituye
por sí solo una novedad científica o demuestra superioridad.

## Atenex y Repo Context

| Dimensión | Atenex documental | Repo Context (`atenex-context`) |
|---|---|---|
| Unidad fuente | Documentos, páginas, pasajes y versiones | Archivos, símbolos y snapshot Git/worktree |
| Pregunta | Qué dicen las fuentes y qué conclusión permiten | Dónde está el código, cómo se relaciona y qué impacta |
| Memoria | Chunks, proposiciones, resúmenes y evidencias | SQLite FTS5, AST, relaciones y RepoMap |
| Salida | Respuesta, citas, evidencia e incidencias | Contexto acotado, localizadores y diagnósticos |
| Interfaces existentes | API FastAPI y frontend React | CLI y MCP de seis herramientas |
| Riesgo distintivo | Conclusión sin soporte, excepción omitida, versión inaplicable | Fuente obsoleta, resolución incorrecta, contexto truncado |
| Estado | Código mantenido; calidad integral pendiente de benchmark | Especialización implementada; verificaciones fechadas propias |

Repo Context es una especialización dentro de la visión de Atenex, no una medida de
que Atenex sea mejor o peor. Surgió como una entrega acotada para agentes de código;
en el checkout tiene modelos, almacenamiento y composition root propios. No es una
mera interfaz que invoque todo el pipeline documental. No se pueden trasplantar sus
resultados de recuperación de código a preguntas jurídicas.

La decisión de julio que lo presentaba como producto principal queda contextualizada
por [ADR-0008](decisions/0008-document-memory-framework.md). Se conservan sus límites
y contratos técnicos. Repo Context está deshabilitado para Codex por decisión de
Mark del 2026-10-11; esta revisión no lo activa ni lo usa para indexar los documentos.

## De qué se compone el repositorio

| Ruta | Responsabilidad |
|---|---|
| `backend/atenex_nova/presentation/` | Contratos y rutas HTTP |
| `backend/atenex_nova/application/` | Ingesta, recuperación, planificación, generación y verificación |
| `backend/atenex_nova/domain/` | Entidades y puertos del dominio documental |
| `backend/atenex_nova/infrastructure/` | Persistencia, parsers, embeddings, índices y adapters LLM |
| `backend/atenex_nova/workers/` | Jobs de parseo, segmentación y enriquecimiento |
| `backend/atenex_nova/evaluation/` | Datasets y scorers existentes; no equivalen al benchmark jurídico propuesto |
| `backend/atenex_nova/repo_context/` | Motor separado de contexto de código |
| `frontend/` | Workspace documental React/Vite: consultas, documentos, evidencia y citas |
| `backend/tests/`, `frontend/src/` | Pruebas y código; consultar los comandos del runbook |
| `docs/`, `design-system/` | Contratos, arquitectura, investigación, historial y diseño vigente |
| `scripts/` | Auditoría reproducible del corpus y comprobación de evidencia de investigación |

El backend es un monolito modular con límites hexagonales. SQLite/PostgreSQL
conservan entidades y procedencia; Qdrant participa en recuperación; los workers
construyen memorias derivadas. Los originales siguen siendo la autoridad. Los
resúmenes y proposiciones no adquieren autoridad jurídica por estar indexados.

```mermaid
flowchart LR
  S[Fuentes y versiones] --> I[Parseo y segmentación]
  I --> M[Memorias e índices]
  Q[Pregunta y contexto] --> R[Plan de recuperación]
  M --> R
  R --> E[Evidencia con procedencia]
  E --> L[Adapter del LLM]
  L --> V[Verificación de afirmaciones y citas]
  E --> V
  V --> A[Respuesta y límites de evidencia]
```

El diagrama resume la arquitectura; no certifica que cada etapa alcance calidad
jurídica. Para el detalle implementado, consultar [backend](architecture-backend.md),
[jobs](jobs-and-workers.md), [API](api-endpoints.md) y [ledger](auditoria-completa.md).

## Qué cambia con el caso de uso peruano

El corpus jurídico permite medir respuestas exactas y cadenas justificadas: una
disposición remite a otra, una excepción restringe la regla, un TUO renumera un
artículo, una sentencia condiciona una interpretación y una reforma cambia la
versión aplicable. El reto no se resuelve elevando el número de chunks.

La prioridad de investigación es derecho penal y procesal penal peruano, con casos
transversales constitucionales y otras materias como controles. La
[guía técnica](research/derecho/guia-tecnica.md) propone primero fuentes fiables y
benchmark, después recuperación híbrida/reranking medidos, resolución temporal y
expansión de referencias. El grafo conceptual y la síntesis global se evalúan como
extensiones, sin asumir que toda pregunta necesita un grafo.

La calidad se demostrará con comparación pareada frente a baselines, evidencias
exactas, revisión jurídica y análisis de errores. La [tesis](research/revision-tesis-2026-10-18.md)
aporta la hipótesis y el diseño experimental; sus tablas no sustituyen los
artefactos de una ejecución reproducida en este checkout.
