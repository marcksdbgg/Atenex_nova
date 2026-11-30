# Mapa completo de la documentación Markdown

Fecha: 2026-10-18. Inventario: **Verified** sobre los archivos propios visibles del
checkout, incluidos archivos ocultos y cambios locales. Dependencias, builds,
almacenamiento generado y `.git` quedan fuera. El estado de una fila describe su
función, no certifica cada afirmación de su contenido.

## Organización

- Entrada y propósito: README → visión → baseline.
- Funcionamiento: backend, frontend, API, jobs y cuantización.
- Especialización de código: arquitectura Repo Context, indexación, MCP, operación y evaluación.
- Evidencia: auditorías fechadas y ledger; no confundir diagnóstico histórico con fallo actual.
- Investigación: tesis, corpus jurídico, guía, protocolo y candidatos de benchmark.
- Decisiones: ADR con sustituciones explícitas; archivo conserva versiones anteriores.
- Material auxiliar: prompts, diseño, instrucciones y fixture, sin elevarlos a contratos de producto.

El inventario cubre todos los Markdown propios encontrados. Se contrastaron los
documentos vigentes y las fuentes técnicas clave; el archivo histórico se revisó
como contexto y estructura, **no se revalidaron exhaustivamente sus afirmaciones ni
sus enlaces heredados**. La lectura jurídica de todos los documentos externos no
forma parte de este conteo: su cobertura está en el dossier.

## Conflictos tratados y pendientes

| Asunto | Resolución |
|---|---|
| Atenex vs Repo Context como producto | ADR-0008 y nueva visión; README anterior archivado |
| Registro Codex global en documentos activos | Sustituido por política de desactivación de Mark del 2026-10-11 |
| Semántica MCP descrita como opcional | Alineada con ADR-0007 en contrato, arquitectura, operación, plan y ledger |
| Métricas de tesis como resultados del checkout | Separadas de verificación reproducida; corrección del total de 640 preguntas |
| Calidad de scorers para Derecho | Contraejemplos reproducidos; runner jurídico Planned |
| Afirmaciones históricas de ColPali, DRIFT o grafo conceptual | Conservadas como historia; visión y revisión explicitan límites del código |
| Diseño auxiliar con presets genéricos | No modificado; conservar línea actual y usar Stitch para trabajo visual, sin Impeccable |
| Documentos jurídicos externos incompletos | Ledger por fuente; no afirmar lectura integral o vigencia |

## Catálogo

Total: **65 archivos Markdown** al generar este mapa.

| Archivo | Función | Estado del artefacto | Uso / alcance |
|---|---|---|---|
| [.agents/skills/atenex-repo-context/SKILL.md](../.agents/skills/atenex-repo-context/SKILL.md) | Skill local | **Implemented** | Navegación Repo Context; deshabilitada para Codex por política explícita |
| [.claude/skills/atenex-repo-context/SKILL.md](../.claude/skills/atenex-repo-context/SKILL.md) | Skill local | **Implemented** | Navegación Repo Context; deshabilitada para Codex por política explícita |
| [.github/prompts/ui-ux-pro-max/PROMPT.md](../.github/prompts/ui-ux-pro-max/PROMPT.md) | Herramienta de diseño | **Implemented** | Instrucciones auxiliares; no contrato de producto ni aprobación para instalar |
| [.github/skills/ui-ux-pro-max/SKILL.md](../.github/skills/ui-ux-pro-max/SKILL.md) | Herramienta de diseño | **Implemented** | Instrucciones auxiliares; no contrato de producto ni aprobación para instalar |
| [AGENTS.md](../AGENTS.md) | Acuerdos de trabajo | **Implemented** | Instrucciones y remisiones del workspace |
| [CLAUDE.md](../CLAUDE.md) | Acuerdos de trabajo | **Implemented** | Instrucciones y remisiones del workspace |
| [README.md](../README.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [backend/test_sample.md](../backend/test_sample.md) | Fixture | **Implemented** | Documento de prueba, no especificación |
| [design-system/atenex-nova/MASTER.md](../design-system/atenex-nova/MASTER.md) | Diseño | **Implemented** | Referencia visual vigente; no determina semántica del backend |
| [design-system/atenex-nova/pages/collections.md](../design-system/atenex-nova/pages/collections.md) | Diseño | **Implemented** | Referencia visual vigente; no determina semántica del backend |
| [design-system/atenex-nova/pages/query.md](../design-system/atenex-nova/pages/query.md) | Diseño | **Implemented** | Referencia visual vigente; no determina semántica del backend |
| [docs/README.md](README.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/api-endpoints.md](api-endpoints.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/architecture-backend.md](architecture-backend.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/architecture-frontend.md](architecture-frontend.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/architecture-repo-context.md](architecture-repo-context.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/archive/README-repo-context-2026-10-18.md](archive/README-repo-context-2026-10-18.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/README.md](archive/README.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/AGENTS-rag-documental.md](archive/rag-v0/AGENTS-rag-documental.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/README-rag-documental.md](archive/rag-v0/README-rag-documental.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/atenex-rag-audit-diagrams.md](archive/rag-v0/atenex-rag-audit-diagrams.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/auditoria-completa-2026-06-16.md](archive/rag-v0/auditoria-completa-2026-06-16.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/baseline-rag-documental.md](archive/rag-v0/baseline-rag-documental.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/archive/rag-v0/plan-correccion-vecquant-operacional.md](archive/rag-v0/plan-correccion-vecquant-operacional.md) | Archivo | **Historical** | Evidencia de estados anteriores; no instrucciones operativas vigentes |
| [docs/auditoria-completa.md](auditoria-completa.md) | Evidencia fechada | **Verified** | Verificación limitada a fecha/método; no reejecutada íntegramente en octubre |
| [docs/auditoria-rag-respuestas-sota-2026-08-02.md](auditoria-rag-respuestas-sota-2026-08-02.md) | Evidencia fechada | **Verified** | Verificación limitada a fecha/método; no reejecutada íntegramente en octubre |
| [docs/baseline.md](baseline.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/decisions/0001-repository-context-product.md](decisions/0001-repository-context-product.md) | Decisión | **Historical** | Prioridad de producto sustituida por ADR-0008; límites técnicos conservados |
| [docs/decisions/0002-sqlite-core-index.md](decisions/0002-sqlite-core-index.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/decisions/0003-atomic-index-generations.md](decisions/0003-atomic-index-generations.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/decisions/0004-read-only-mcp-surface.md](decisions/0004-read-only-mcp-surface.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/decisions/0005-source-worktree-authority.md](decisions/0005-source-worktree-authority.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/decisions/0006-optional-semantic-retrieval.md](decisions/0006-optional-semantic-retrieval.md) | Decisión | **Historical** | Contrato opcional sustituido por ADR-0007 |
| [docs/decisions/0007-required-semantic-retrieval.md](decisions/0007-required-semantic-retrieval.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/decisions/0008-document-memory-framework.md](decisions/0008-document-memory-framework.md) | Decisión | **Implemented** | Razonamiento y consecuencias del contrato; no prueba de runtime |
| [docs/documentation-map.md](documentation-map.md) | Inventario | **Implemented** | Mapa de lectura, alcance y clasificación |
| [docs/evaluation-repo-context.md](evaluation-repo-context.md) | Evaluación | **Verified** | Protocolo y ejecuciones fechadas de Repo Context |
| [docs/indexing-and-storage.md](indexing-and-storage.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/jobs-and-workers.md](jobs-and-workers.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/mcp-tools.md](mcp-tools.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/operations.md](operations.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/plan-atenex-juridico.md](plan-atenex-juridico.md) | Plan | **Planned** | AJ-plan-v2: matrices R/C/A/D, evidencia temporal, métricas y continuación; experimentos Planned |
| [docs/plan-rag-sintesis-corpus.md](plan-rag-sintesis-corpus.md) | Ledger/plan | **Implemented** | Separa entregas y puertas Planned; no implica cierre de todas las etapas |
| [docs/plan-repo-context-mcp.md](plan-repo-context-mcp.md) | Ledger/plan | **Implemented** | Separa entregas y puertas Planned; no implica cierre de todas las etapas |
| [docs/research/README.md](research/README.md) | Investigación | **Implemented** | Dossier; interpretar estados por claim, gold/resultados Planned |
| [docs/research/derecho/README.md](research/derecho/README.md) | Investigación | **Implemented** | Dossier; interpretar estados por claim, gold/resultados Planned |
| [docs/research/derecho/benchmark-protocol.md](research/derecho/benchmark-protocol.md) | Investigación | **Implemented** | Dossier; interpretar estados por claim, gold/resultados Planned |
| [docs/research/derecho/extraccion-y-cobertura.md](research/derecho/extraccion-y-cobertura.md) | Investigación | **Implemented** | Correspondencia Verified; reparación de TXT y ampliación Planned |
| [docs/research/derecho/guia-tecnica.md](research/derecho/guia-tecnica.md) | Investigación | **Implemented** | Dossier; interpretar estados por claim, gold/resultados Planned |
| [docs/research/revision-tesis-2026-10-18.md](research/revision-tesis-2026-10-18.md) | Investigación | **Implemented** | Dossier; interpretar estados por claim, gold/resultados Planned |
| [docs/research/survey-rag-decision-models-2026-10-18.md](research/survey-rag-decision-models-2026-10-18.md) | Investigación | **Implemented** | Survey dirigido de RAG y modelos de decisión; experimentos Planned |
| [docs/runbook-local.md](runbook-local.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/turboquant-integration.md](turboquant-integration.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [docs/vision-atenex.md](vision-atenex.md) | Contrato/referencia | **Implemented** | Consultar alcance y estados de las capacidades en el documento |
| [frontend/README.md](../frontend/README.md) | Frontend | **Implemented** | Orientación de la UI documental |
| [prompts/ARGUMENT_SYNTHESIS_PROMPT.md](../prompts/ARGUMENT_SYNTHESIS_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/DIRECT_ANSWER_PROMPT.md](../prompts/DIRECT_ANSWER_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/GLOBAL_SYNTHESIS_PROMPT.md](../prompts/GLOBAL_SYNTHESIS_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/HIERARCHICAL_MAP_PROMPT.md](../prompts/HIERARCHICAL_MAP_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/HIERARCHICAL_REDUCE_PROMPT.md](../prompts/HIERARCHICAL_REDUCE_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/VERIFICATION_PROMPT.md](../prompts/VERIFICATION_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [prompts/VISUAL_GROUNDED_PROMPT.md](../prompts/VISUAL_GROUNDED_PROMPT.md) | Prompt | **Implemented** | Plantilla operativa del pipeline, no evidencia científica |
| [docs/archive/plan-atenex-juridico-pre-deep-research-2026-10-18.md](archive/plan-atenex-juridico-pre-deep-research-2026-10-18.md) | Archivo | **Historical** | Plan previo a AJ-plan-v2, conservado como historia |
| [docs/research/derecho/ejecucion-aj00-aj03-2026-10-18.md](research/derecho/ejecucion-aj00-aj03-2026-10-18.md) | Ejecución | **Implemented** | Artefactos técnicos y límites; no prueba mejora del RAG |
| [docs/research/inputs/deep-research-report-2026-10-18.md](research/inputs/deep-research-report-2026-10-18.md) | Fuente aportada | **Implemented** | Copia íntegra externa; citas internas y claims contrastados en AJ-plan-v2 |
