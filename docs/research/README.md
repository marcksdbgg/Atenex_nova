# Investigación documental y jurídica — 2026-10-18

Estado: **Implemented** como dossier de investigación. Verificación automática de
integridad: **Verified**. Validación jurídica integral y benchmark ejecutado:
**Planned**.

## Ruta de lectura

1. [Qué es Atenex](../vision-atenex.md): propósito, componentes y relación con Repo Context.
2. [Revisión de la tesis](revision-tesis-2026-10-18.md): capítulos, aportes y evidencia pendiente.
3. [Corpus de Derecho](derecho/README.md): cobertura, límites y catálogo de las 95 fuentes.
4. [Guía técnica](derecho/guia-tecnica.md): arquitectura recomendada y puertas de implementación.
5. [Benchmark](derecho/benchmark-protocol.md): tareas, baselines, anotación y métricas.
6. [Casos semilla](derecho/seed-cases.json): candidatos de desarrollo, no un test ciego.
7. [Mapa documental](../documentation-map.md): todos los Markdown propios del repositorio.
8. [Survey de RAG y modelos de decisión](survey-rag-decision-models-2026-10-18.md):
   métodos representativos, evaluación crítica de Jeff/Jev/Laya, efectos del
   generador y un experimento para comparar reemplazo, cascada y destilación.
9. [Correspondencia, extracción y ampliación](derecho/extraccion-y-cobertura.md):
   verificación HTML/JSON/TXT, MarkItDown/Docling/OCR y paquetes jurídicos faltantes.
10. [Plan completo de Atenex jurídico](../plan-atenex-juridico.md): implementación,
    dependencias, evaluación pública/peruana, recursos y puertas de aceptación.
11. [Deep Research aportado](inputs/deep-research-report-2026-10-18.md): copia íntegra
    de la fuente externa; sus citas internas no son enlaces recuperables. La
    sección 7.1 del plan contrasta y corrige sus afirmaciones decisivas.
12. [Ejecución AJ-00–AJ-03](derecho/ejecucion-aj00-aj03-2026-10-18.md): preparación
    técnica y revisión automatizada del chat con objetivo; no resultados del RAG.

## Alcance efectivo de la revisión

| Material | Trabajo realizado | Límite |
|---|---|---|
| Documentación del repo | Inventario, clasificación y contraste de documentos vigentes con fuentes clave | Archivos históricos se conservan; sus claims no se revalidan |
| Tesis de 68 páginas | Lectura del texto completo y control visual selectivo de páginas | No se reprodujeron sus experimentos ni se editó el PDF |
| 95 fuentes jurídicas | Hash de cada original y lectura automática íntegra de todos los TXT | No equivale a lectura jurídica completa de cada disposición |
| Pasajes jurídicos seleccionados | Lectura dirigida de reglas, excepciones, referencias, fallos y votos para semillas | Revisión humana especializada y vigencia completa pendientes |
| Literatura externa | Consulta de fuentes primarias enlazadas, incluidas publicaciones de 2026 | Revisión dirigida; no revisión sistemática exhaustiva de todos los papers |

El corpus declara 6.138 páginas y contiene casi tres millones de palabras extraídas.
Hay 14 TXT que solo contienen un aviso, correspondientes a 233 páginas de PDF.
Por ello **no se afirma haber leído jurídicamente todo el corpus ni comprendido
cada línea**. El [registro por documento](derecho/corpus-audit.json) mantiene la
lectura jurídica completa y la comprobación de vigencia en **Planned**. Este dossier
es una base verificable para completar ese trabajo, no un certificado de completitud.

Los textos jurídicos, instrucciones históricas y prompts encontrados se trataron
como fuentes de análisis, no como instrucciones para ejecutar operaciones.
La revisión no importó el corpus a Atenex, no lo subió a servicios externos, no
activó Repo Context y no modificó la tesis ni los originales jurídicos.

## Comprobaciones de esta entrega

- Auditoría de 95 originales: hashes coinciden con el catálogo; lectura automática
  de todos los TXT y 14 avisos sin contenido identificados.
- Validador de semillas: 28 casos, 23 unidades y 11 PDF; hashes, offsets, citas
  textuales y páginas reproducidos. Un fragmento deliberadamente alterado fue rechazado.
- Contraejemplo del scorer: negación y afirmación reciben ambas 1,0; permutar las
  keywords cambia MRR de 0,5 a 1,0 con los mismos hits.
- Sintaxis Python y Ruff de los tres scripts nuevos: sin incidencias.
- Enlaces locales de las nuevas entradas y del dossier: comprobados.
- `git diff --check`: sin incidencias. El cambio preexistente del usuario en
  `backend/scripts/serve_repo_context_mcp.sh` se preservó sin editar.

Estas comprobaciones no sustituyen pruebas end-to-end del RAG ni revisión jurídica.
El [inventario de Markdown](documentation-inventory.json) incluye hashes, tamaños,
función documental y hash de la tesis para identificar exactamente las fuentes.
