# Post mortem: versión final de Atenex y benchmark de exámenes oficiales (2026-11-14 / 15)

**Estado.** Verified. Las cifras salen de archivos abiertos; las pruebas se volvieron a correr el 2026-11-30.
**Alcance.** El encargo del 2026-11-14, en cinco partes:
1. ordenar todos los resultados para el paper;
2. dejar la versión final limpia y modular de Atenex funcionando con el frontend;
3. ampliar el corpus jurídico;
4. resolver a ciegas los exámenes notarial, JNJ y fiscal supremo, comparando con ChatGPT, Claude.ai y los postulantes;
5. medir, automatizar y documentar.

**Evidencia.** Está en [`evidencia/`](evidencia/): pruebas, estado de git, parche de código y hashes del código del benchmark.

---

## 1. Resumen

- **Producto: Verified.** La configuración validada en la prueba reservada (29/30) está ahora en la ruta de chat que usa el frontend y es el valor por defecto (`pipeline_preset=recommended`).
  - Incluye recuperación Q5, reranker enchufable sobre pasajes completos, evidencia según la ventana, contrato v2 con esquema JSON, citas literales y verificación hasta la UI, y rol de fuente en la ingesta.
  - El código jurídico quedó fuera de la composición genérica.
  - 584 pruebas unitarias, ruff limpio, frontend build/lint/7 pruebas en verde (2026-11-30). Prueba en vivo con la UI y Sonnet por API el 2026-11-14.
- **Benchmark de exámenes: Verified, resultado negativo.** En 424 preguntas de opción múltiple (notarial y JNJ, claves selladas), Atenex + Sonnet 5.5 acierta el 86,3 %, frente a ChatGPT (GPT-6 Thinking) 94,3 % y Claude.ai (Opus 5.5) 92,7 %, ambos sin archivos.
  - La diferencia en contra de Atenex está demostrada: −8,0 y −6,4 pp.
  - Sonnet sin recuperación rinde igual (+0,5 pp, no demostrado).
  - Con la base de la respuesta dentro de su evidencia, Atenex acierta el 95,8 %, pero eso pasa solo en el 50,8 % de las preguntas.
  - Los tres sistemas aprobarían los 9 cuadernillos.
- **Causa principal del resultado.** El límite es la cobertura de la evidencia: recuperación más el techo de 24 000 tokens impuesto por el presupuesto. No es el generador. A eso se suma que los chats usan modelos más fuertes (Opus 5.5, GPT-6 Thinking con web) que conocen el derecho peruano que se pregunta.
- **Incidentes con efecto en los datos.** Todos quedaron registrados y nunca se sobrescribió un resultado:
  - techo de evidencia por presupuesto;
  - ensayos de Claude.ai capturados vacíos y recuperados después del congelado;
  - juez de contexto truncado y repetido;
  - imposibilidad de ver las URL de ChatGPT.
- **Reglas que se rompieron.**
  - La API, al arrancar, aplicó migraciones aditivas sobre la base viva `backend/atenex_nova.db`. Solo añadió columnas anulables; el historial no cambió.
  - Las pruebas de integración y e2e dejan colecciones `collection_*` en el Qdrant vivo: hoy hay 165.

## 2. Pedido frente a entrega

| # | Pedido | Entregado | Estado | Dónde |
|---|---|---|---|---|
| 1 | Resultados ordenados para reescribir el paper, sin la narrativa AJ; conservar la figura de módulos | Catálogo de 20 archivos (00–35, 40), cada uno con su gemelo `data/*.json`; índice con tabla de sistemas y lista de correcciones al paper | Verified | [`../resultados/`](../resultados/README.md) |
| 2 | Versión final limpia, modular, ingesta → respuesta, con frontend, optimizaciones genéricas | Pasos 0–9 del [plan](../../../plan-version-final-2026-11-14.md); preset `recommended` por defecto; frontera jurídica; limpieza | Implemented / Verified | §4, §6 |
| 3 | Más contexto legal | `exams-corpus-v1`: 156 documentos oficiales nuevos (27 303 pasajes), elegidos solo desde el temario; unión de 733 documentos y 85 662 pasajes | Verified (con huecos, §7) | `Atenex-juridico/experiments/exams-corpus-v1/` |
| 4 | Exámenes a ciegas contra ChatGPT y Claude.ai sin archivos y contra humanos | 9 cuadernillos (424 ítems) y 6 ensayos; 4 condiciones más la referencia humana | Verified | [`../resultados/40-examenes-oficiales.md`](../resultados/40-examenes-oficiales.md) |
| 5 | Exactitud, velocidad, métricas RAG, pocos tokens, automatización, registro | Pipeline por lotes, driver de chats, jueces automáticos, análisis reproducible, capítulo 9 del paper, ledger | Verified | §5, §8 |

## 3. Cronología (UTC)

| Momento | Hecho |
|---|---|
| 2026-11-14, mañana | Cierre de las 12 puertas AJ; catálogo de resultados (agentes en Opus 5.5 por pedido del usuario) |
| 2026-11-14 | Análisis de solo lectura del checkout y plan de 9 pasos. Hallazgo: la app no arrancaba (`backend/.env` con `gemini` y 8 claves rechazadas) |
| 2026-11-14 | Decisiones del usuario: Anthropic en `.env`; limpieza de backups, huérfanas de Qdrant y basura; no mover los chats; +USD 15 de API |
| 2026-11-14 | Implementación de los pasos 2–7 (agente), luego paso 8 (cambio del valor por defecto) y paso 9 (docs) |
| 2026-11-14 | Corpus de exámenes adquirido y congelado (`freeze.json` 17:58:25Z); preregistro sellado; claves selladas por otro agente |
| 17:47Z | Driver de chats corregido (vistas ocultas de ChatGPT, borradores restaurados) antes de cualquier respuesta de prueba |
| 18:33Z → 21:44Z | Límite de uso de Claude.ai: los chats de Claude se detienen; el driver pasa a esperar y el servidor deja de contar esos intentos |
| 21:58Z | Corrección del analizador (`re.I`) en desarrollo; aplicación de las paradas presupuestarias preregistradas |
| 22:15Z | Ensayos guardados en carpetas `-dev` por un sufijo erróneo; movidos sin cambios |
| 2026-11-15 03:29Z | Todas las condiciones completas; extracción y congelado (`freeze-answers.json`); apertura de las claves y puntuación |
| 2026-11-15 | Jueces: fidelidad; contexto (reintento de 225 respuestas); ensayos. Recuperación de los ensayos de Claude.ai; documentación y paper |
| 2026-11-30 | Este post mortem; pruebas repetidas |

## 4. Cambios de código (Atenex_nova)

El checkout tenía 107 rutas sin commit antes del 2026-11-14 y 164 el 2026-11-30. Ese día todas pasaron a `main` en commits por área (§16). Los cambios de este trabajo se identifican por la fecha de modificación (`evidencia/archivos-cambiados-desde-2026-11-14.txt`, 138 rutas, documentación incluida). Backend y frontend suman 77 archivos (+5 452 / −680 líneas en [`evidencia/codigo-backend-frontend.patch`](evidencia/codigo-backend-frontend.patch)). En los archivos sin seguimiento de git el parche incluye el archivo entero, así que la cifra sobreestima lo escrito ese día.

| Área | Qué cambió | Archivos principales |
|---|---|---|
| Configuración | Una sola fuente. `pipeline_preset` (`legacy` / `recommended`, por defecto `recommended`) rellena solo lo no fijado explícitamente. Campos `passage_reranker*`, `retrieval_pool_size=100`, `evidence_token_counter`. El modo ventana falla al arrancar si no puede dimensionar el presupuesto | `shared/config/settings.py` |
| Recuperación | Pool de 100 candidatos validados y sin duplicar; reranker enchufable sobre el texto completo contra la pregunta escrita, sin mezcla heurística; truncado contado en la auditoría; caché de scorer por proceso; prior de rol desde el perfil | `application/orchestrators/retrieval_orchestrator.py`, `application/passage_rerankers.py`, `infrastructure/rerankers/cross_encoder.py` |
| Empaquetado | Modo `window`: pasajes completos en orden de ranking hasta llenar la ventana, sin topes por tipo ni por documento; el historial del chat se descuenta; contador de tokens configurable | `application/policies/context_packing_policy.py`, `domain/entities/evidence_item.py`, `infrastructure/llm/token_counters.py`, `model_limits.py` |
| Contrato v2 | Pasajes completos con título; esquema JSON donde el proveedor lo admite (Anthropic, OpenAI-compatible, Ollama); historial del chat; una sola llamada en modo ventana | `answer_orchestrator.py`, `domain/services/sentence_citation.py`, `infrastructure/llm/*_adapter.py`, `llm_gateway.py` |
| API y verificación | Citas con `quote`, `claim_index`, `sentence_ids`, `anchor` y `source_id`; `AnswerResponse` con `claims` y `verification`; la decisión de verificación se refleja en `verdict`; un solo mapper para `queries` y `answers` | `presentation/api/mappers/answer_mapper.py`, `dto/schemas.py`, `routers/queries.py`, `routers/answers.py` |
| Datos | Columnas anulables nuevas en `citations` y `documents.source_role`, con migraciones aditivas para SQLite y Postgres | `infrastructure/db/models/tables.py`, `session.py`, `repositories/sql_*` |
| Rol de fuente | En subida, importación local, carpetas (reglas o manifiesto `atenex-sources.json`) y `PATCH /documents/{id}`; se propaga a la evidencia al validar los hits, sin reindexar | `application/policies/source_role_policy.py`, `routers/collections.py`, `routers/documents.py`, `document_service.py`, `import_session_service.py` |
| Frontera jurídica | `main.py` genérico; el router jurídico pasa a `legal_evidence/presentation/` (con shim) y se compone en `live_app.py`; perfil `legal-pe` en `corpus_profiles/`; prueba de frontera | `main.py`, `legal_evidence/*`, `application/policies/corpus_profiles/legal_pe.py` |
| Salud | Sondas `anthropic` (sin llamada facturada) y `openai_compatible`; despacho por nombre en el momento de la llamada; sonda del reranker de pasajes | `routers/health.py` |
| Frontend | Citas literales como cita en bloque con ancla, agrupadas por afirmación; marcadores clicables; etiquetas «Con salvedades» y «Abstención»; chip de rol en las tarjetas de evidencia y `source_role` / `source_roles` en el cliente de API (no hay campo de rol en los diálogos de subida: Planned); texto de carga genérico («Atenex está generando…») | `CitationSidebar.tsx`, `ChatMessage.tsx`, `chatMessageText.ts`, `answerTrust.ts`, `EvidenceCard.tsx`, `DocumentTree.tsx`, `Pages.tsx`, `types/api.ts`, `services/api.ts` |
| Pruebas nuevas | 15 archivos (+2 001 líneas): preset, reranker en el orquestador, ventana, contrato v2 en producción, API de citas, roles, frontera, roundtrip de citas y app jurídica completa | `backend/tests/unit/test_*`, `backend/tests/integration/test_*`, `backend/tests/conftest.py` |
| Eliminados | 7 scripts sueltos (`git rm`, recuperables) | `backend/test_*.py`, `update_*.py`, `test_out.json`, `test_sample.md` |

**Configuración local.**
- `backend/.env` pasa a `ATENEX_LLM_BACKEND=anthropic` y `claude-sonnet-5-5`; la clave viene del entorno, no del archivo.
- Las 8 claves que solo existen en `stash@{0}` quedaron comentadas. Copia de seguridad en `~/.config/atenex/` (modo 600).
- `stash@{0}` no se tocó.

## 5. Pruebas

| Suite | Resultado | Fecha | Salida |
|---|---|---|---|
| Unitarias backend | **584 passed** (532 antes del trabajo) | 2026-11-30 | [`evidencia/pruebas/backend-unit-2026-11-30.txt`](evidencia/pruebas/backend-unit-2026-11-30.txt) |
| ruff sobre los 108 `.py` cambiados | All checks passed | 2026-11-30 | `ruff-archivos-cambiados-2026-11-30.txt` |
| mypy (settings, health, answer_mapper) | sin errores | 2026-11-30 | — |
| Frontend build / lint / test | OK / OK / 7 de 7 | 2026-11-30 | `frontend-*-2026-11-30.txt` |
| Integración backend | 41 passed | 2026-11-14 | no repetida, ver abajo |
| e2e backend | 9 passed | 2026-11-14 | no repetida, ver abajo |
| Prueba en vivo (API + worker + frontend, Sonnet, copia de la base) | Consulta en la UI con veredicto verificado, 10/10 afirmaciones ancladas, 15 citas literales. Subida con `source_role=norma` lista en ~10 s; respuesta en 6 s con 3/3 ancladas | 2026-11-14 | `README.md` y `docs/baseline.md` |

- **Por qué no se repitieron integración y e2e.** Escriben colecciones `collection_*` en el Qdrant vivo y no las borran. Se repetirán cuando usen un Qdrant aislado (§10).
- **Sin medir en vivo.** Ni la memoria GPU ni la calidad en una colección no jurídica.

## 6. Limpieza (aprobada por el usuario)

Detalle en [`docs/archive/limpieza-2026-11-14/`](../../../archive/limpieza-2026-11-14/README.md).
- **Borrado.**
  - 2 backups SQLite (5,4 GB).
  - `tmp-audit-debug/`, `storage/` de la raíz y `backend/scratch/`.
  - 654 colecciones Qdrant huérfanas (1 356 puntos; lista guardada).
  - 7 archivos sueltos con `git rm`.
- **Conservado.**
  - La colección viva de SQLite (hoy 2 021 documentos, 67 consultas, 43 respuestas, 239 citas).
  - `atenex_legal_aj04_*`, `atenex_repo_*` y `pages_visual`.
  - El historial de SQLite.
- **No hecho.** Mover `scripts/` con un enlace simbólico: el disco ntfs3 no admite symlinks y unos 60 experimentos congelados lo ponen en `sys.path`.

## 7. Datos: corpus y exámenes

- **Corpus `exams-corpus-v1`.** Se construyó sin abrir los exámenes, solo desde el temario oficial.
  - Notarial: D.S. 006-2022-JUS y R.M. 0468-2018-JUS.
  - JNJ: Res. 146-2025-JNJ, art. 28.
  - 156 documentos nuevos: precedentes del TC, plenos casatorios, compilaciones del MINJUSDH, Constitución 2025, entre otros.
  - Congelado antes de la primera respuesta.
- **Huecos del corpus.**
  - Normas de El Peruano detrás de CAPTCHA, que no se evadió: Ley 26300, LOE, LOP, LOJNE y TUO de transparencia, entre otras.
  - El balotario base notarial (R.M. 0311-2008-JUS) no se halló en un host oficial abierto.
  - Detalle en `acquisitions/exams-corpus-v1/gap-analysis.md`.
- **Exámenes.**
  - 14 claves selladas (modo 400, `SHA256SUMS`).
  - 440 preguntas de cuadernillo, de las que salen 424 ítems distintos.
  - 6 temas de ensayo con su rúbrica.
  - Líneas base humanas solo de fuentes oficiales con recibo: `human-baselines/`.

## 8. Resultados

Detalle completo en [resultados/40](../resultados/40-examenes-oficiales.md) y en el capítulo 9 del paper (`paper/atenex-juridico-r-a-pilot/chapters/Cap_8_examenes.tex`).

| Métrica | Atenex + Sonnet | Sonnet solo | ChatGPT | Claude.ai |
|---|---|---|---|---|
| Exactitud (424) | 86,3 % | 87,7 % (212) | **94,3 %** | 92,7 % |
| Notarial / JNJ 2025 / JNJ 2024 | 86,7 / 95,4 / 80,9 % | 88,0 / 91,7 / 84,7 % | 93,9 / 96,6 / **93,6** % | **95,0 / 97,7** / 87,3 % |
| Cuadernillos aprobados | 9/9 | — | 9/9 | 9/9 |
| Ensayos (juez Opus, media; corte 66,66) | 51,5 (0/6) | 83,0 (6/6) | 81,0 (6/6) | 89,8 (6/6, recuperados) |
| Latencia p50 | 16,7 s | — | 27,6 s | 11,3 s |
| Costo por pregunta | USD 0,037 | 0,0035 | suscripción | suscripción |

**Métricas RAG de Atenex.**

| Métrica | Valor |
|---|---|
| Citas válidas | 2 294/2 295 |
| Afirmaciones sin respaldo en sus citas (juez Haiku) | 6 de 1 802 |
| Recall de contexto (base completa / parcial / nula) | 50,8 / 43,3 / 5,9 % |
| Exactitud según soporte (completo / parcial / nulo) | 95,8 / 79,2 / 56,0 % |
| Abstenciones | 7 |
| Pasajes empaquetados (mediana) | 52 (24 472 tokens) |

## 9. Análisis: por qué Atenex perdió aquí y ganó en la prueba reservada

1. **La tarea premia lo que el modelo ya sabe.**
   - En opción múltiple basta la letra.
   - Los chats (Opus 5.5, GPT-6 Thinking) y Sonnet solo aciertan casi todo sin evidencia.
   - En la prueba reservada (23) la métrica exigía una respuesta respaldada por la disposición citada, y allí los chats sin archivos fallaban por citas erróneas.
2. **La evidencia no cubre la mitad de las preguntas.**
   - Con soporte completo, Atenex rinde como los chats. 49 de sus 58 errores tienen soporte parcial o nulo.
   - Causas probables:
     - el techo de 24 000 tokens (la mediana del paquete completo era 46 000), que nunca se comparó contra el paquete completo;
     - preguntas de examen con varias normas y excepciones;
     - huecos del corpus.
3. **El contrato puede estar frenando el conocimiento propio del modelo.**
   - Atenex con Sonnet ≈ Sonnet solo, pese a tener evidencia.
   - Hipótesis no medida: con evidencia parcial, el contrato (que pide basarse en los pasajes) lleva al modelo a seguir la evidencia aunque sepa la respuesta.
4. **El generador es más débil.** Sonnet 5.5 frente a Opus 5.5 y GPT-6 Thinking: la comparación no es con el mismo modelo, salvo `SONNET-0`. La prueba reservada usó Opus.
5. **Ensayos.** El contrato v2 produce una respuesta corta con afirmaciones citadas. No es un formato de redacción larga, y los jueces lo castigan por estructura y desarrollo.

## 10. Incidentes, causa raíz y prevención

| # | Incidente | Impacto | Causa raíz | Corrección | Prevención |
|---|---|---|---|---|---|
| 1 | La app no arrancaba | Bloqueaba la prueba de la UI | `backend/.env` apuntaba a un backend (`gemini`) y a claves que solo existen en `stash@{0}` | `.env` pasa a Anthropic, claves comentadas, copia de seguridad | `backend/.env.example` sin secretos (Planned) y una prueba de arranque con `.env` |
| 2 | La API migró la base viva | Columnas anulables añadidas a `atenex_nova.db`; datos intactos | El arranque aplica migraciones aditivas sin preguntar, y la prueba de la UI se lanzó primero contra la base real | Las pruebas siguientes usaron una copia de la base | Opción `ATENEX_DB_AUTO_MIGRATE=false` o confirmación antes de migrar una base existente (Planned) |
| 3 | Qdrant contaminado por las pruebas | 165 colecciones `collection_*` sobrantes | Las pruebas de integración y e2e usan el Qdrant vivo sin limpiar | — (no se borraron sin aprobación) | Qdrant aislado o con prefijo de prueba y limpieza en el teardown (Planned) |
| 4 | Captura de ChatGPT: vistas ocultas, borradores restaurados, cambio del botón «Chat nuevo» | Riesgo de respuestas mal asignadas | El DOM de ChatGPT conserva vistas ocultas | Selectores solo visibles, borrado del borrador, la respuesta debe empezar con el prompt; corregido antes de la prueba | Comprobación de identidad del mensaje (Implemented) |
| 5 | Límite de uso de Claude.ai (18:33–21:44Z) | Horas de espera; intentos contados de más | Cuota de la suscripción | El driver espera 10 min y reintenta; el servidor no cuenta esos fallos | Paralelismo limitado por cuota |
| 6 | 18 envíos fallidos (8 NOT_SENT, 5 SEND_DISABLED, 5 timeouts) | Ninguno: se reintentaron y 848/848 se guardaron | Interfaz de los chats | Reintento en chat nuevo, `failures.jsonl` | — |
| 7 | Analizador sin `re.I` | Una letra mal leída en desarrollo | Regex escrita con mayúscula | Corregido antes de extraer la prueba | Probar el analizador con casos de mayúsculas y minúsculas |
| 8 | Presupuesto insuficiente para el paquete completo | **Techo de 24 000 tokens y `SONNET-0` en la mitad**: limita la conclusión | El lote de Atenex sin techo (paquete de 46 000 tokens, unos USD 27) más el resto superaba el tope de USD 84 | Paradas preregistradas aplicadas en orden antes del envío | Medir el costo en desarrollo con el paquete real antes de fijar el presupuesto |
| 9 | Ensayos guardados en carpetas `-dev` | Ninguno, se movieron sin cambios | Sufijo derivado del conjunto | Sufijo corregido | — |
| 10 | Muestra de latencia de 18 en vez de 20 | Ninguno | 2 por examen no alcanzaba | 3 por examen y luego 20 al azar | — |
| 11 | Prueba de salud con monkeypatch fallida | Ninguno | El dict guardaba referencias a funciones | Despacho por nombre en el momento de la llamada | — |
| 12 | El cambio a `recommended` rompió 12 pruebas | Ninguno | Las pruebas asumían el contrato de marcadores | `conftest.py` fija `legacy`; pruebas nuevas del valor por defecto | — |
| 13 | Juez de contexto truncado | 225/423 respuestas sin JSON en la primera pasada | `max_tokens=800` insuficiente para Haiku | Reintento solo de esas, con 4 000 tokens (USD 0,37) | `max_tokens` amplio y conteo de truncados antes de analizar |
| 14 | **Ensayos de Claude.ai capturados vacíos** | La captura daba 0–14/100 | Claude.ai escribió cada ensayo en un documento de Claude Docs; el driver solo ve el turno del chat | Exportación de los 6 documentos después del congelado (`freeze-essays-recovered.json`), juicio aparte, ambas cifras informadas | En tareas largas, detectar el marcador de documento y exportarlo, o pedir el texto en el chat. Las revisiones 2, 5 y 6 de tres documentos no se pueden verificar |
| 15 | URL de ChatGPT invisibles | No se puede descartar que alguna búsqueda llegara a un solucionario | La interfaz muestra solo el nombre de la fuente | Análisis sin web (92,9 %) y exámenes de 2026 posteriores al corte | Capturar las URL al pasar el cursor, o desactivar la web en una corrida de control |
| 16 | Symlinks no admitidos (ntfs3) | `scripts/` no se movió | Sistema de archivos | Se dejó en su lugar y se registró | — |
| 17 | `pkill -f` mató su propio shell | Comando abortado | El patrón coincidía con la línea de bash | Terminar por pid | Nunca `pkill -f` con el patrón en la misma línea |
| 18 | Agentes cortados por el límite de uso; cambio de modelo | Retrasos | Cuota | Reanudación con SendMessage; agentes en Opus 5.5 por pedido del usuario | — |

## 11. Qué salió bien

- **Ceguera real.**
  - Claves selladas por otro agente.
  - Congelado con hash antes de abrirlas.
  - Cada desvío registrado con hora en `run-log.md`; ningún resultado sobrescrito.
- **Automatización.**
  - 848 respuestas de chat capturadas sin intervención por pregunta.
  - Atenex en Message Batches.
  - Jueces y análisis reproducibles con un comando.
- **Producto.**
  - La configuración ganadora quedó en la ruta real del chat con pruebas, sin romper los 584 casos ni la frontera con el código jurídico.
  - Las citas literales llegan a la UI.
- **Costo contenido.** USD 21,66 todo el benchmark; 0,037 por pregunta de Atenex.
- **Resultado honesto.** El benchmark contradice la narrativa favorable de la prueba reservada y se publicó así.

## 12. Qué salió mal y lecciones

1. **El presupuesto decidió el diseño.** El techo de evidencia y la mitad de `SONNET-0` limitan la conclusión central («¿aporta el RAG?»). Hay que estimar el costo con el paquete real antes de preregistrar.
2. **Un benchmark de letra no mide lo que Atenex promete.** Si el valor es la respuesta respaldada y verificable, el examen debería puntuar también la justificación con su norma. Con la letra sola, los modelos de frontera ganan.
3. **Capturar un producto de chat exige comprobar el contenido, no solo el turno.** Un juez detectó el caso de los ensayos de Claude.ai. Hacía falta un control de longitud o de estructura por tarea antes del congelado.
4. **Los entornos de prueba deben aislarse de los datos vivos.** La migración de la base y Qdrant contaminado son el mismo fallo de aislamiento.
5. **Comprobar truncados en los jueces** (`stop_reason`) antes de analizar.

## 13. Pendientes recomendados (por prioridad)

1. **Ablación sin techo.** Paquete completo y Opus 5.5 como generador sobre los mismos 424 ítems; costo estimado de USD 27 o más.
   - Supera el saldo actual (USD 8,45 de 85), así que requiere autorización.
   - Es la única forma de separar el efecto del techo, el del generador y el del corpus.
2. **Modo híbrido** que deje usar el conocimiento propio del modelo cuando la evidencia no contiene la base, marcándolo como no respaldado. Y **modo de redacción larga** con citas para ensayos.
3. **Aislar las pruebas.**
   - Qdrant de prueba y limpieza de las 165 `collection_*` sobrantes (necesita aprobación).
   - Opción para no migrar automáticamente una base existente.
   - Repetir integración y e2e después.
4. **Guardar el trabajo en git.** Hecho el 2026-11-30: commits por área en `main` (§16). `stash@{0}` sigue intacto. El repositorio de investigación `Atenex-juridico` no está en git.
5. **Revisión humana** de una muestra de los jueces LLM (fidelidad, contexto y ensayos) y un control de exámenes sin web en ChatGPT.
6. **Paper.** Aplicar la lista de «Correcciones al paper pendientes» del índice de resultados y reescribir sin la narrativa AJ.

## 14. Costos

| Partida | USD |
|---|---|
| Gasto previo de la API de Claude | 54,886 |
| Benchmark de exámenes, todo incluido (suma de `cost_usd` de los lotes) | 21,660 |
| — Atenex, prueba (424) + reformulación | 15,58 + 0,94 |
| — `SONNET-0` (212) | 0,74 |
| — Latencia (20, API estándar) | 1,56 |
| — Desarrollo y ensayos | 0,98 |
| — Jueces | 2,0 |
| **Total del proyecto en la API de Claude** | **76,546 de 85** (saldo 8,45) |
| Chats | suscripciones del usuario, sin costo por llamada |

## 15. Procedencia

- **Benchmark:** `Atenex-juridico/experiments/exams-benchmark-v1/`.
  - Preregistro sha256 `fc55dc2c…`; addendum `4074fab6…`.
  - `freeze-answers.json` `be6a7719d4efa1d0c67e088e6f879cb83801b579b524b80a99faeb6359392ce3`; `freeze-essays-recovered.json`.
  - `run-log.md`, `analysis/` y `report.md`.
  - Código con sus hashes en [`evidencia/exams-benchmark-code-sha256.txt`](evidencia/exams-benchmark-code-sha256.txt).
- **Corpus:** `experiments/exams-corpus-v1/freeze.json` (`e0f388d2…`).
- **Catálogo:** `docs/research/derecho/resultados/` (índice, 00–35, 40, `data/`).
- **Plan:** `docs/plan-version-final-2026-11-14.md`.
- **Limpieza:** `docs/archive/limpieza-2026-11-14/`.
- **Ledger:** `docs/research/derecho/execution-progress-v2.json` (`claude_api_spend_total_usd = 76.546`, entrada `exams_benchmark_v1`).
- **Paper:** `Atenex-juridico/paper/atenex-juridico-r-a-pilot/`, capítulo 9 y conclusiones; compilado con la imagen docker `atenex-texlive:2026-11`.
- **Estado de git al 2026-11-30:** `evidencia/git-status-2026-11-30.txt` y `git-diff-stat-2026-11-30.txt`.

## 16. Versionado (2026-11-30)

Por pedido del usuario, todo el trabajo local pasó a `main` de `Atenex_nova`, en commits por área.

| Commit | Contenido |
|---|---|
| `729138a` | `chore(backend)`: borra los 7 scripts sueltos de `backend/` |
| `fe45717` | `feat(backend)`: pipeline validado en la ruta de chat, API, datos, roles, frontera jurídica, salud y pruebas (108 archivos). Incluye los módulos de la línea de investigación que estaban sin commit |
| `9263eb1` | `chore(repo-context)`: el lanzador MCP rechaza a Codex (cambio local previo del usuario) |
| `c9814e5` | `feat(frontend)`: citas literales, verificación y rol de fuente en la UI |
| `bca8b10` | `feat(scripts)`: herramientas de investigación jurídica de `scripts/` (271 archivos, sin cambios) |
| `ef60a2f` | `docs`: contrato de producto, arquitectura, API, figura de módulos y plan |
| `3579e28` | `docs(research)`: catálogo de resultados, benchmark de exámenes, este post mortem y ledger |
| `5af93a6` | `docs(archive)`: registro de limpieza y snapshots superados |

- **Antes de versionar.**
  - Escaneo de secretos sobre los 642 archivos: claves de API, tokens y llaves privadas, sin hallazgos.
  - Ningún archivo pasa de 1 MB.
  - `backend/.env` sigue ignorado por git.
- **Fuera de git.**
  - `stash@{0}`, que no se tocó.
  - La carpeta de investigación `Atenex-juridico`, que no es un repositorio git. Sus resultados quedan protegidos por los `freeze*.json` con sha256.
- **Pendiente.** Hacer push a `origin`: `main` va 8 commits por delante (9 con el que registra estos hashes), y el push requiere confirmación.
