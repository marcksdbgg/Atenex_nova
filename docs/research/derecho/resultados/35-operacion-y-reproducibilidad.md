# Publicación conjunta SQL + Qdrant, caída, reconstrucción limpia, rollback y regresión ante una fuente nueva

**Pregunta.** ¿Se puede publicar una versión del corpus (pasajes en SQLite y vectores en Qdrant) de forma que ningún
lector vea un estado mezclado, reanudar tras una caída, reconstruir el corpus desde cero con bytes idénticos, volver a
la versión anterior y añadir una fuente nueva sin alterar lo existente? ¿Cuánto tarda y cuánto cuesta lo medido?
**Estado.** Verified (publicación conjunta, caída y reanudación, reconstrucción limpia, rollback, regresión; el
coordinador volvió a calcular los hashes de las carpetas congeladas sin discrepancias). Latencia de extremo a extremo
en línea: no medida.
**Fecha.** 2026-11-11 (publicación conjunta y caída) y 2026-11-13 (reconstrucción, rollback, regresión).

Tablas en formato máquina: [`data/35-operacion-y-reproducibilidad.json`](data/35-operacion-y-reproducibilidad.json).

## Diseño / datos

- **Generación publicada.** Instantánea E0 (`e0-3a395340…`): 976 pasajes, 15 relaciones entre normas (6 con destino
  sin resolver), 976 vectores de dimensión 768. Generación anterior `9fb669de…`, generación objetivo `3d1f4ed0…`.
- **Prueba de caída.** Secuencia fija de seis pasos sobre una base SQLite nueva y colecciones Qdrant nuevas:
  A publicar la generación anterior; B publicar la objetivo y matar el proceso con SIGKILL a mitad de la proyección;
  C reanudar y salir abruptamente (código 86) tras subir un lote a Qdrant pero antes de registrarlo; D reanudar y
  fallar después de verificar pero antes de activar; E reanudar hasta completar; F repetir (idempotencia). Se compara
  con una publicación ininterrumpida de referencia.
- **Reconstrucción limpia.** Se vuelve a construir el corpus completo de 95 documentos (`natural-questions-v2`,
  19 575 pasajes) desde su manifiesto en un directorio vacío.
- **Rollback.** CLI de publicación sin cambios, base y colecciones nuevas: S1 publicar G1; S2 preparar G2 sin
  activar; S3 activar G2; S4 volver a G1; S5 reactivar G1 (idempotencia). Un lector independiente consulta la
  generación activa en bucle durante toda la secuencia.
- **Fuente nueva.** Corpus de preparación = 95 documentos + `AJ08-ARB-01` (DU 020-2020; 2 páginas PDF, 12 823
  caracteres, 13 pasajes). Consultas: las 72 preguntas BM25 del piloto (59 elegibles para recall).

## Sistemas, herramientas y configuraciones

| id | Herramienta o modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `JointPublisher` | `backend/atenex_nova/legal_evidence/infrastructure/joint_publication.py`; CLI `scripts/publish_legal_joint_generation.py` | filas SQL en una transacción `staging`; vectores en lotes de 8, `upsert wait=true`, registro en SQLite con sha256 de los bytes float32; verificación completa antes de activar; un solo punto de commit (SQLite) | CPU; Qdrant local `127.0.0.1:6333` |
| Embeddings de la proyección | `embeddinggemma:bf16-stock` vía Ollama (digest `2c98a358…`) | 768 dimensiones, normalización L2, distancia Dot, prefijo `title: none \| text: ` | GPU local |
| API de fuentes | `atenex_nova.legal_evidence.live_app:create_live_app` (uvicorn) | tres rutas: activa, pasaje, original; sin configuración responde 503 | loopback, servidores efímeros |
| Constructor del corpus | build de `natural-questions-v2/full-corpus` | `pdftotext`/OCR según el libro de páginas | CPU |
| Recuperación en la regresión | BM25 del piloto (`BM25 original` congelado) | top-10 y top-100 | CPU |
| Configuración finalista (prueba de humo) | `ATENEX_RETRIEVAL_POLICY=q5`, `ATENEX_ANSWER_CONTRACT=v2`, `ATENEX_EVIDENCE_BUDGET=window`, `pool_size 100` | por defecto sin variables: `h0`, `v1`, `fixed` | — |
| Generador de las trazas de latencia | `qwen3:8b` (Ollama local) | `think=false`, `format=json`, `num_ctx 8192`, `num_predict 768`, modelo residente en GPU | RTX 4060 |

## Métricas

- **Lector consistente.** El lector ve siempre una generación completa: puntero SQL activo y marcador Qdrant
  `complete` con el mismo id de generación, digest de vectores, dimensión y número exacto de puntos.
- **Identidad byte a byte.** sha256 de filas, relaciones, ids de punto, payloads, diario y bytes de vectores
  almacenados, entre la corrida interrumpida y la ininterrumpida (o entre reconstrucción y original).
- **Estados parciales observados.** Observaciones del lector sin generación activa completa.
- **Preservación / solo adiciones.** Pasajes antiguos con id, texto y registro idénticos; pasajes eliminados.
- **Recall@k BM25.** Media sobre preguntas elegibles de la fracción de evidencia de referencia en el top-k.
- **Estabilidad de orden top-10.** Preguntas cuyo top-10 antiguo conserva el orden exacto (regla preregistrada).
- **Latencia de generación.** Tiempo de pared de la petición al generador (`/api/generate`), p50 y p95 por
  interpolación lineal.

## Verificación

- Publicación conjunta: 48/48 comprobaciones del agente; el coordinador repitió freeze 30/30, 976 puntos de
  dimensión 768, conteos SQL, base heredada intacta y 12 pruebas unitarias nuevas; 152 pruebas legales pasan juntas;
  `ruff` y `mypy --strict` limpios.
- Seguridad: Qdrant pasó de 1 110 a 1 113 colecciones (exactamente las 3 esperadas), 0 llamadas de borrado.
- AJ-11: comprobaciones 1–2 repetidas por el agente de cierre; preregistro fijado por hash
  (`preregistration.md` sha256 `e1ccf862…`) antes de ejecutar.
- Sin revisión humana. `runbook.md` y `corpus-update-procedure.md` están escritos por un agente y ningún operador
  humano los ha seguido.

## Resultados

### Caída y reanudación de la publicación conjunta (976 pasajes)

| Paso | Código de salida | Tiempo de pared (s) | Generación que ve el lector | Estado SQL de la objetivo | Puntos en Qdrant / vectores registrados |
|---|---:|---:|---|---|---|
| A publicar anterior | 0 | 15,598 | anterior | — | — |
| B SIGKILL a mitad | −9 | 8,628 | anterior | `staging` | 240 / 240 |
| C salida tras subir, antes de registrar | 86 | 6,613 | anterior | `staging` | 648 / 640 |
| D fallo tras verificar, antes de activar | 1 | 6,526 | anterior | `verified` | 976 / 976 |
| E reanudar hasta completar | 0 | 0,537 | objetivo | `active` | 976 / 976 |
| F repetir | 0 | 0,579 | objetivo (sin cambios) | `active` | 976 / 976 |
| Referencia ininterrumpida | 0 | 16,191 | objetivo | `active` | 976 / 976 |

Resultado: la publicación reanudada es idéntica byte a byte a la ininterrumpida (976 filas, 15 relaciones, ids,
payloads, diario y bytes de vectores; sha256 de bytes almacenados `84a06f87…` en ambas). Fuente:
`aj04-closure-v1/evidence/02-crash-resume.json`, `03-identity-comparison.json`, `status.json`.

### API de fuentes sobre la generación publicada

| Comprobación | n | Resultado |
|---|---:|---|
| Comprobaciones HTTP | 24 | 24 aprobadas, 0 fallidas |
| Pasajes iguales en la API, el almacén tipado y SQL | 20 | 20/20 |
| Localizadores de citas reales de `qwen3:8b` resueltos a su span original | 10 | 10/10 |
| Cita encontrada en la capa de texto del PDF de su página (informativo) | 10 | 9/10 |
| Servidor sin configurar | 3 rutas | 503 en las 3 |

Fuente: `aj04-closure-v1/evidence/04-api-probe.json`.

### Reconstrucción limpia del corpus de 95 documentos

| Artefacto | n | Resultado |
|---|---:|---|
| `passages.json` | 1 | idéntico byte a byte (sha256 `544287985d64…`) |
| `pilot-reproduction.json` | 1 | idéntico byte a byte |
| Hash de extracción por documento | 95 | 95/95 iguales |
| Registros de pasaje | 19 575 | 19 575/19 575 iguales |
| `build.json` | 1 | difiere solo en `wall_seconds` (15,60 s original; 28,71 s reconstrucción) |

Fuente: `aj11-closure-v1/evidence/check1-repro-comparison.json`.

### Rollback G1 → G2 → G1

| Comprobación | n | Resultado |
|---|---:|---|
| Pasos consistentes entre lector, SQL y Qdrant | 5 | 5/5 |
| Observaciones del lector independiente | 1 857 | 0 estados parciales, 0 errores |
| Secuencia observada | — | G1 (1 401) → G2 (134) → G1 (322); G2 solo entre S3 y S4 |
| Ventana S2 (G2 preparada sin activar) | 1 110 | solo G1 |

Fuente: `aj11-closure-v1/evidence/check2-assessment.json`, `rollback/reader-observations.jsonl`.

### Regresión ante una fuente nueva (95 + 1 documentos)

| Comprobación | n | Resultado | Regla |
|---|---:|---|---|
| Pasajes antiguos preservados | 19 575 | 19 575/19 575 | pasa |
| Solo adiciones | 19 588 | +13, −0 (todos del documento nuevo) | pasa |
| BM25 recall@10, antes → después | 59 | 0,7761 → 0,7761 | sin cambio |
| BM25 recall@100, antes → después | 59 | 0,8981 → 0,8981 | sin cambio |
| Top-10 con orden antiguo estable | 72 | 66/72 | **falla** la regla estricta preregistrada |
| Top-10 idéntico | 72 | 64/72 | — |
| Preguntas con el documento nuevo en su top-10 | 72 | 2 | — |
| Cambio relativo máximo de puntuación BM25 de pasajes antiguos | — | 0,0576 | — |
| Invalidación por hash de entrada | — | marca exactamente los 11 artefactos que dependen del corpus | pasa |

Los 6 órdenes inestables son intercambios de pasajes adyacentes casi empatados, causados por el cambio de idf al
crecer el corpus. Fuente: `aj11-closure-v1/evidence/check3-regression.json`, `check3-diagnostic.json`,
`check3-invalidation.json`.

### Latencia de generación (no de extremo a extremo)

| Etapa | n salidas | p50 (s) | p95 (s) | Notas |
|---|---:|---:|---:|---|
| Generación, configuraciones R (7) | 756 | 14,14 | 21,87 | 2 sin tiempo medido |
| Generación, configuraciones A (5) | 540 | 16,31 | 27,04 | — |
| Reranker por consulta, BGE-FT (3 semillas) | 204 × 3 | 1,76–2,61 | 2,07–4,59 | 100 candidatos por consulta, GPU |
| Reranker por consulta, LAYA (FT y ZS) | 204 × 4 | 1,04–1,31 | 1,17–1,71 | ídem |

Generación con `qwen3:8b` local sobre las 36 preguntas de validación del piloto 240. Recuperación, reranking y
generación corrieron como etapas por lotes separadas; los percentiles no se suman. Fuente:
`aj03-closure-v1/traces/summary.md`, `summary.json`.

### Costos de API registrados

| Concepto | Costo (USD) | Fuente |
|---|---:|---|
| Generación local `qwen3:8b` (trazas R/A) | 0 (energía y hardware no medidos) | `aj03-closure-v1/traces/summary.md` |
| Prueba reservada con Atenex + Opus 5.5: reformulaciones | 0,186 | `aj10-closure-v4/report.md` |
| — generación (1 827 605 tokens de entrada / 37 141 de salida, por lotes) | 4,027 | ídem |
| — revisor a / revisor b | 1,064 / 0,147 | ídem |
| — total de esa corrida | 5,42 | ídem |
| Publicación conjunta, rollback, reconstrucción, regresión | 0 (sin llamadas remotas) | `aj04-closure-v1/status.json`, `aj11-closure-v1/` |

## Lectura

- Ninguna de las tres interrupciones provocadas dejó al lector ver una generación incompleta, y la publicación
  reanudada resultó idéntica byte a byte a la ininterrumpida.
- La reconstrucción desde cero reproduce el corpus de 95 documentos con bytes idénticos; solo cambia el tiempo de
  pared registrado.
- El rollback no mostró estados parciales en 1 857 observaciones.
- Añadir una fuente conserva todo lo existente y no cambia el recall BM25, pero la regla de orden exacto del top-10
  falla en 6 de 72 preguntas por casi empates; la regla, no el sistema, es la que no tolera el cambio de idf.
- Con `qwen3:8b` local, la petición de generación sola tarda unos 14–16 s en mediana; la latencia de una consulta
  completa en línea no se midió.

## Límites

- No es una transacción distribuida: un punto de commit en SQLite más una comprobación de preparación en Qdrant. Solo
  se mató el proceso publicador; no hubo prueba de corte de energía ni fallo inyectado dentro de Qdrant.
- Todo en un solo equipo. La proyección vive en destinos locales del cierre; la base de la aplicación y la ruta de
  recuperación aún no la consumen (sin despliegue persistente ni autenticación).
- El marcador de la colección Qdrant queda `verified` tras activar; la fila SQL es la autoridad.
- Equivalencia de `embeddinggemma:bf16-stock` con la configuración densa de E0 no confirmada; calidad de recuperación
  de esa proyección no medida. Regresión densa ante la fuente nueva no medida.
- Respuesta de extremo a extremo con la configuración finalista sobre el corpus de preparación: no ejecutada.
- La regla de estabilidad revisada (con tolerancia) está propuesta, no medida.
- Sin versión etiquetada del código: unos 106 cambios sin commit en `Atenex_nova`.
- QA visual de la vista de resultados (mismo cierre): desbordamiento de texto en 19/72 estados a 1 366 px y 27/72 a
  375 px en `capture-04`; 8/72 a 375 px en `capture-05`. Sin corregir en ese cierre.

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/`.

- `aj04-closure-v1/` — `freeze.json` sha256 `be6a75fdcdea874dcd2cb713401c8cdad15777260517465af28174ed9776997a`;
  `status.json`; `evidence/00-preflight.json` a `06-postcheck.json`; `logs/B-sigkill.stderr.log`,
  `logs/pytest-legal.log`, `logs/ruff-mypy.log`. Decisión: `aj04-gate-decision.json` (junto a las carpetas).
- `aj11-closure-v1/` — `freeze.json` sha256 `68597593112f20e636a9d61d1caba28e86494d972e39cbaeb8edefa714d27e89`;
  `gate-decision-AJ-11.json` (sha256 `ddf4a276…`); `evidence/check1-repro-comparison.json`,
  `check2-rollback.json`, `check2-assessment.json`, `check3-regression.json`, `check3-diagnostic.json`,
  `check3-invalidation.json`, `smoke-runbook.json`; `runbook.md`, `corpus-update-procedure.md`.
- `aj03-closure-v1/traces/summary.md` y `summary.json` (latencias); `freeze.json` sha256
  `2c6da357a9aa9b48ce5c94de6670f41adb14262ee62a0f3157ea567e23ccc7bd`.
- `aj10-closure-v4/report.md` (costo de API de la prueba reservada).
- Ledger: `execution-progress-v2.json`, `phases.AJ-11.closure_2026_11_13`; addendum
  `aj02-aj10-aj11-closure-report-addendum.md`.
- Ids de plan: AJ-04, AJ-11 (latencias: AJ-03; costo: AJ-10).

**Discrepancias.**
- `Cap_6.tex` (§ingeniería, AJ-03) llama «latencia de extremo a extremo medida en trazas» a R 14,1 s (p95 21,9 s) y
  A 16,3 s (p95 27,0 s). Las cifras coinciden con `aj03-closure-v1/traces/summary.md`, pero ese archivo dice que son
  solo la petición de generación y que la latencia de extremo a extremo **no se midió**. Prevalece el archivo.
- `Cap_6.tex` da para AJ-03 «56 pruebas pasan y 7 fallos esperados»; `aj03-closure-v1/status.json` registra 45/9 y
  el cierre final `aj03-aj07-closure-v2` 73/5 (ver `34-verificacion-y-abstencion.md`).
