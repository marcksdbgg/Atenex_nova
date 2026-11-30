# Archivo documental

El [README anterior a ADR-0008](README-repo-context-2026-10-18.md) conserva la
presentación centrada en Repo Context y sus verificaciones históricas. Está
**Historical**: sus comandos de registro Codex no sustituyen la política de
desactivación del 2026-10-11. La presentación actual está en el README raíz.

Estado: **Historical**.

El [plan jurídico previo a Deep Research](plan-atenex-juridico-pre-deep-research-2026-10-18.md)
conserva el alcance anterior; lo sustituye [AJ-plan-v2](../plan-atenex-juridico.md).
Sus rutas relativas se ajustaron para permitir navegación desde este archivo.

Este directorio conserva contratos, auditorías y planes reemplazados. Ningún archivo
de aquí describe por sí solo el estado vivo de Atenex Nova. Para el contrato actual,
volver a [baseline.md](../baseline.md); para el estado claim→implementación, consultar
[auditoria-completa.md](../auditoria-completa.md).

## Colecciones archivadas

| Directorio | Fecha de corte | Sustituto vigente | Motivo de conservación |
|---|---:|---|---|
| [rag-v0/](rag-v0/) | 2026-06-16 | [auditoría RAG 2026-08-02](../auditoria-rag-respuestas-sota-2026-08-02.md) y [plan de síntesis](../plan-rag-sintesis-corpus.md) | Evidencia del RAG/VecQuant anterior al pivote y decisiones que explican el diseño heredado. |

Los enlaces relativos internos de los snapshots pueden apuntar a su antigua ubicación
en el root de `docs/`. Se conservan como evidencia histórica y no se reescriben como
si fueran documentación vigente.

## Política

- Archivar un documento solo cuando exista un sustituto explícito.
- Conservar fecha, estado y contexto del snapshot.
- No usar resultados históricos como verificación viva.
- No guardar boilerplate upstream, artefactos de build ni redirects sin contenido.

Snapshots `legal-progress-before-r-supervision-adjudication/` y
`legal-progress-before-r-first-fit/`: **Historical**, anteriores a adjudicación R
y al primer intento de ajuste; el ledger vigente conserva fallos y reintentos.

`legal-progress-before-r-first-completion/`: **Historical**, anterior al primer ajuste BGE completo y a las reauditorías V6/V3.

`legal-progress-before-r-laya-zs/`: **Historical**, anterior al resultado piloto de Laya sin ajuste y su auditoría de cobertura.

- `legal-progress-before-a-selector-chain/`: snapshot previo a la preparación de empaquetado y respuestas del selector A.

- `legal-progress-before-r-second-seed-completion/`: **Historical**, estado anterior al cierre de BGE 419 y auditoría del empaquetado A.

- `legal-progress-before-response-citation-contract/`: **Historical**, anterior al contrato tipado de verificación de citas y cobertura Laya 418.

- `legal-progress-before-review-runtime-isolation/`: **Historical**, anterior a BGE 420 y al aislamiento de validadores R/A.

- `legal-progress-before-pinned-source-api/`: **Historical**, anterior al router de fuentes, Laya 420 y revisión V6.

- `legal-progress-before-bootstrap-v3-recovery/`: **Historical**, anterior a la reanudación del 22 de octubre y auditoría del arranque V3.

- `legal-progress-before-primary-ranks-and-a3/`: **Historical**, anterior al cierre de siete rankings primarios, auditorías A3/V7/V4 y arranque integral de la API.

- `legal-progress-before-originals-readback/`: **Historical**, anterior a la auditoría de PDF originales, cobertura final de Laya 420 y preparación real R.

- `legal-progress-before-selector-complete-and-r-generation/`: **Historical**, anterior al selector A real completo y preparación R auditada.

- `legal-progress-before-originals-local-publication/`: **Historical**, anterior a documentar la generación con cuatro PDF originales y la interrupción de R/packing A.

- `legal-progress-before-r-continuation-runtime/`: **Historical**, estado anterior al cierre de las seis preparaciones de curvas 420 y a la continuación R2.

- `legal-progress-before-a4-completion-recovery/`: **Historical**, anterior a verificar el cierre A4 tras el fallo de compactación del chat.

- `legal-progress-before-a4-costs-and-r5-first-cycle/`: **Historical**, anterior a los costes A4, su auditoría completa y el primer ciclo R5.

- `legal-progress-before-a4-batch01-adjudication/`: **Historical**, anterior a la primera adjudicación parcial A4 y a los componentes auditados de evaluación y agregación de extracción.

- `api-endpoints-legal-sources-2026-11-14.md`: **Historical**, sección `/legal-sources` de la API retirada de la app de producto; las rutas viven en la extensión `legal_evidence.live_app`.

- `architecture-backend-evidence-pipeline-2026-11-13.md`: **Historical**, sección del pipeline de evidencia anterior a su integración en la ruta de chat (2026-11-14).
