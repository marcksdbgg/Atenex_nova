# Documentación de Atenex Nova

Este índice separa autoridad, referencia técnica, evidencia, planes y archivo. El
código, las pruebas y la configuración actuales prevalecen sobre cualquier resumen.

## Ruta de lectura y revisión de octubre

La orientación principal es Atenex como framework documental; Repo Context es su
especialización para código. Empezar por [visión y componentes](vision-atenex.md),
seguir el contrato y consultar el documento técnico de la capa que corresponda.
El [mapa completo de Markdown](documentation-map.md) incluye también prompts,
instrucciones, diseño, fixtures y archivo; no todos son contratos de producto.

La [revisión de tesis y Derecho](research/README.md) enlaza el análisis de la tesis,
el catálogo de 95 fuentes, los problemas de extracción, la guía técnica y el
protocolo de benchmark. Los ejemplos son candidatos de desarrollo y la validación
jurídica completa sigue **Planned**.

El [plan completo de Atenex jurídico](plan-atenex-juridico.md) integra fases,
dependencias, corpus ampliado, detección de vacíos/discrepancias y demostración
experimental. La [matriz de extracción y cobertura](research/derecho/extraccion-y-cobertura.md)
reconcilia los 95 TXT y compara conversores abiertos para reparar sus límites.

Su revisión **AJ-plan-v2** incorpora Deep Research y matrices de configuración de
ranking/cascada/aplicabilidad/destilación, criterios cuantitativos y continuación
del chat con objetivo. Los experimentos conservan estado **Planned**.
El [registro de ejecución AJ-00–AJ-03](research/derecho/ejecucion-aj00-aj03-2026-10-18.md)
separa los derivados ya procesados, las pruebas técnicas y la revisión automatizada
autorizada de las puertas jurídicas y experimentales todavía pendientes.
El [experimento dev28](research/derecho/experimento-dev28-2026-10-18.md) documenta
el runner y las inferencias locales. El [diagnóstico E0](research/derecho/experimento-e0-2026-10-18.md)
documenta fuentes, temporalidad y expansión; el [avance persistente](research/derecho/execution-progress-v2.json)
mantiene las doce fases y las 34 configuraciones del alcance completo.
El [estado de las puertas al 2026-11-14](research/derecho/estado-gates-2026-11-14.md)
registra el cierre con limitaciones de AJ-00–AJ-11 y el resultado de AJ-10 v4.
El [catálogo de resultados](research/derecho/resultados/README.md) reúne todas las comparaciones para el paper, y el
[post mortem 2026-11](research/derecho/post-mortem-2026-11/README.md) analiza la versión final, el benchmark de exámenes
oficiales, los cambios de código, las pruebas y los incidentes.

## Estados permitidos

| Estado | Significado |
|---|---|
| **Implemented** | El artefacto o comportamiento existe en el checkout actual. |
| **Verified** | Una inspección, prueba o ejecución reproducible respalda el claim. |
| **Planned** | Es un objetivo, diseño o validación todavía no entregado. |
| **Historical** | Registra un estado anterior y no describe el runtime vivo. |

`Planned` nunca prueba implementación y `Implemented` no implica por sí solo que una
capacidad haya sido revalidada.

## Autoridad vigente

| Documento | Rol |
|---|---|
| [README del repositorio](../README.md) | Snapshot operativo, quick start y últimas verificaciones. |
| [vision-atenex.md](vision-atenex.md) | Propósito, componentes y relación Atenex / Repo Context. |
| [baseline.md](baseline.md) | Contrato de producto e invariantes. |
| [auditoria-completa.md](auditoria-completa.md) | Ledger breve de claim → estado → evidencia → gap. |
| [runbook-local.md](runbook-local.md) | Arranque y apagado exactos para esta estación Linux. |

## RAG documental

| Documento | Estado | Alcance |
|---|---|---|
| [architecture-backend.md](architecture-backend.md) | **Implemented** | Límites del backend y flujo documental. |
| [architecture-frontend.md](architecture-frontend.md) | **Implemented** | UI, contrato de confianza y gaps visibles. |
| [api-endpoints.md](api-endpoints.md) | **Implemented** | Contrato HTTP; OpenAPI vivo es la autoridad final. |
| [jobs-and-workers.md](jobs-and-workers.md) | **Implemented** | DAG y ejecución asíncrona. |
| [turboquant-integration.md](turboquant-integration.md) | **Implemented** | Cuantización e índices candidatos; aceleración opcional explícita. |
| [auditoría RAG 2026-08-02](auditoria-rag-respuestas-sota-2026-08-02.md) | **Verified** | Evidencia end-to-end, experimento Jesús G, tesis, EOS y contraste SOTA. |
| [ledger de síntesis de corpus](plan-rag-sintesis-corpus.md) | **Implemented** | Separa entregas verificadas en tests de las puertas G0–G6, que continúan **Planned** hasta validar un rebuild vivo y el benchmark. |

## Repo Context MCP

| Documento | Estado | Alcance |
|---|---|---|
| [architecture-repo-context.md](architecture-repo-context.md) | **Implemented** | Bounded context, puertos y composition root. |
| [indexing-and-storage.md](indexing-and-storage.md) | **Implemented** | Scanner, parsers, SQLite/FTS5 y generaciones atómicas. |
| [mcp-tools.md](mcp-tools.md) | **Implemented** | Contrato de las seis herramientas read-only. |
| [operations.md](operations.md) | **Implemented** | Instalación y operación portable. |
| [evaluation-repo-context.md](evaluation-repo-context.md) | **Verified** | Protocolo y evidencia de evaluación. |
| [plan-repo-context-mcp.md](plan-repo-context-mcp.md) | **Implemented** | Plan original y gates todavía abiertos. |

## Decisiones

Los ADR conservan por qué existen los límites actuales:

- [0001 — Repo Context como producto](decisions/0001-repository-context-product.md)
- [0002 — SQLite para el core](decisions/0002-sqlite-core-index.md)
- [0003 — Generaciones atómicas](decisions/0003-atomic-index-generations.md)
- [0004 — MCP read-only](decisions/0004-read-only-mcp-surface.md)
- [0005 — Autoridad del worktree](decisions/0005-source-worktree-authority.md)
- [0006 — Semántica opcional (Historical)](decisions/0006-optional-semantic-retrieval.md)
- [0007 — Semántica requerida](decisions/0007-required-semantic-retrieval.md)
- [0008 — Atenex como framework documental](decisions/0008-document-memory-framework.md)

ADR-0008 sustituye la prioridad de producto de ADR-0001; ADR-0007 sustituye el
contrato semántico opcional de ADR-0006. Los resultados fechados permanecen ligados
a sus snapshots. Repo Context continúa deshabilitado para Codex desde 2026-10-11.

## Archivo

[archive/README.md](archive/README.md) clasifica snapshots sustituidos. El plan
VecQuant anterior se conserva directamente en
[archive/rag-v0/plan-correccion-vecquant-operacional.md](archive/rag-v0/plan-correccion-vecquant-operacional.md),
sin un redirect adicional en la raíz.

## Precedencia y mantenimiento

1. `baseline.md` define el contrato.
2. `auditoria-completa.md` determina si cada claim está **Implemented**, **Verified**,
   **Planned** o es **Historical**.
3. El `README.md` raíz describe el estado operativo más reciente.
4. OpenAPI manda sobre `api-endpoints.md` para rutas HTTP; `mcp-tools.md` manda sobre
   resúmenes para la superficie MCP.
5. Los documentos especializados describen mecanismos; cifras de un runtime concreto
   pertenecen a una auditoría fechada.
6. Cuando cambie comportamiento, actualizar contrato, ledger, especialización y plan
   en el mismo cambio.
