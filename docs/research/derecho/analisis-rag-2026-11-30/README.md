# Análisis del RAG tras el benchmark de exámenes (2026-11-30 → 2026-12-15)

**Estado.** Completo (`Verified` en las mediciones; `Implemented` en el producto). El siguiente paso está en
[`plan-corpus-privados.md`](plan-corpus-privados.md) (`Planned`).

## Resultado en una línea

Hay un conjunto reservado de 1 031 ítems nunca vistos, con la clave sellada hasta congelar las respuestas. En él,
Atenex final acierta el **83,6 %**, frente al **78,7 %** de Sonnet solo (+4,95 pp, p < 10⁻⁶) y al **82,4 %** de Opus
solo (+1,3 pp, no demostrado). Ficha de catálogo: [`../resultados/41-atenex-final-razonamiento-y-holdout.md`](../resultados/41-atenex-final-razonamiento-y-holdout.md).

## Mapa de la carpeta, en orden de lectura

| Qué | Dónde | Estado |
|---|---|---|
| Diagnóstico causal y plan (con actualizaciones) | [`diagnostico-y-plan.md`](diagnostico-y-plan.md) | Verified / Planned |
| Forense de los 58 errores del benchmark | [`forense/informe-forense.md`](forense/informe-forense.md) | Verified |
| Arquitectura y tiempos del pipeline | [`pipeline/informe-arquitectura.md`](pipeline/informe-arquitectura.md) | Verified |
| Estado del arte (informe y revisión de sus 43 afirmaciones) | [`sota/informe-sota.md`](sota/informe-sota.md), [`sota/revision-fuentes.md`](sota/revision-fuentes.md) | Verified |
| Estado del arte actualizado (2026-12) | [`sota/actualizacion-2026-12.md`](sota/actualizacion-2026-12.md) | Verified |
| Fase 1: E1, E2, E4 (razonamiento y juez de citas) | [`experimentos/README.md`](experimentos/README.md) | Verified |
| E3 sobre los 424 ítems (RAG + razonamiento + contrato v3, voto y ruta profunda) | [`experimentos/e3/README.md`](experimentos/e3/README.md) | Verified (desarrollo) |
| Auditoría del producto y cambios P0/P1 en `backend/` | [`producto/auditoria-producto.md`](producto/auditoria-producto.md) | Implemented |
| Ampliación del corpus (585 documentos oficiales, 14 124 pasajes) | [`corpus-ext/README.md`](corpus-ext/README.md) | Implemented |
| **Medición final en el conjunto reservado** | [`experimentos/holdout/README.md`](experimentos/holdout/README.md) | **Verified** |
| Cómo seguir: Atenex como capa para cualquier LLM sobre corpus privados | [`plan-corpus-privados.md`](plan-corpus-privados.md) | Planned |

## Lo que cambió en el producto (P0/P1, `backend/`)

Lo verificado:
- 696 pruebas unitarias pasan.
- `ruff` está limpio.
- `mypy` solo da los 2 errores previos de `colpali_adapter.py`.

Lo que no se ha verificado:
- Ningún servicio vivo.
- Las cifras de exactitud salen del arnés, no del endpoint.

Cambios:

- **LLM:** esfuerzo y `max_output_tokens` por llamada. Por defecto: `xhigh` para responder, `high` para el borrador y
  `low` para reformular.
  - Riesgo operativo: el timeout del cliente es de 120 s, y con `max_tokens` de 32k puede cortar respuestas.
- **Contrato v3:** evidencia primero y conocimiento propio marcado, que queda exento del modo estricto. El contrato v2
  sigue siendo el predeterminado.
- **Índice estructural:** segmentación por artículo, extracción y resolución de citas (norma, número), catálogo de
  normas, puerto e implementación en SQLite, más `scripts/build_structural_index.py`. Incluye el flujo borrador → artículos.
- **Recuperación por perfil:**
  - el router manda las preguntas jurídicas a `factual_local`;
  - fusión RRF con pesos iguales y facetas apagadas en legal-pe;
  - BM25 en castellano con `Modifier.IDF`;
  - denso de 768-d;
  - reranker por perfil con ventanas;
  - chunking que no parte artículos.

## Gasto en la API

- **Fase 1:** USD 4,30.
- **E3:** 23,06.
- **Conjunto reservado:** 57,63.
- **Total del proyecto:** 161,54 de un tope acumulado de 170 (`../execution-progress-v2.json`).

Las secciones siguientes son el traspaso original y se conservan como registro (`Historical`); sus «hallazgos parciales» quedan superados por esos informes.

**Estado original.** Incompleto. El trabajo se detuvo a mitad por pedido del usuario: se había lanzado por error desde una sesión del repo de A&B.

## 1. El encargo

Texto del usuario (2026-11-30):

> Analiza al completo el post mortem: cómo es posible que Atenex con Sonnet resulte en 80 % mientras que Sonnet solo, sin archivos, tenga más puntaje. Despliega un agente especializado (nivel PhD en CS) que analice al completo la estructura del RAG y sus componentes, el estado del arte actual de cada componente, mida tiempos, compare resultados y cree el plan real y completo para que Atenex llegue al 100 % en el menor tiempo posible, demostrando 100x de mejora contra modelos regulares solos y, sobre todo, en tiempo.

Corrección de la cifra: el resultado es **86,3 %** (366/424), no 80 %. El 80,9 % es solo la familia JNJ 2024. Sonnet solo sacó 87,7 % en la mitad sorteada (212 ítems), y la diferencia pareada es +0,5 pp a favor de Atenex, no demostrada (16 ítems gana Atenex, 15 gana Sonnet solo). Fuente: [`../resultados/40-examenes-oficiales.md`](../resultados/40-examenes-oficiales.md).

## 2. Qué hay en esta carpeta

| Ruta | Qué es | Estado |
|---|---|---|
| [`sota/informe-sota.md`](sota/informe-sota.md) | Revisión del estado del arte por componente (10 componentes, 74 fuentes), presupuesto de latencia objetivo y respuesta a «100 %» y «100x» | Borrador completo de un agente. **Sin revisar**: nadie ha abierto las fuentes para contrastar las cifras. El informe marca cada cifra como [V], [S], [NV] o [E] |
| `forense/01`–`10_*.py` | Scripts de solo lectura sobre los datos del benchmark: tabla maestra por ítem, volcado de errores, reproducción de la primera etapa, rangos del pasaje base, forma de la consulta | Scripts completos. **El informe forense no llegó a escribirse** |
| `forense/gold_ranks.json` | Para 15 errores cuya base normativa sí está en el corpus: rango del pasaje base en cada lista, en la fusión, en el reranker y en el paquete | Salida parcial de un agente, sin revisar |
| `forense/retrieval_stats.json`, `ranks_items.json`, `06.log` | Estadísticas de recuperación por ítem y registro de la reproducción de los pools | Ídem |
| `pipeline/bench_cpu.py`, `bench_cpu.log` | Microbenchmark de CPU de la primera etapa del arnés de investigación | Medido (n = 20). **El informe de arquitectura no llegó a escribirse** |

Los scripts usan su propia carpeta para las cachés (`corpus.pkl`, `bm25.pkl`, `emb.npy`, `ranks.npy`, más de 1 GB) y los volcados (`dump-*.txt`, `master.json`). No se versionan (`.gitignore` local) y hay que regenerarlos: `03_corpus_cache.py`, luego `06_first_stage.py` (unos 2 minutos en CPU), luego `01`, `02`, `04`, `05`, `09`, `10`. Los originales estaban en `/tmp` y se pierden al reiniciar.

## 3. Hallazgos parciales

Ninguno está verificado por una segunda lectura. Sirven para orientar, no para citar.

- **La reproducción es fiel.** Los pools de 100 candidatos se reprodujeron idénticos en 424 de 424 ítems (`forense/06.log`). El arnés del benchmark es determinista y se puede experimentar con la primera etapa sin gastar API.
- **Indicio fuerte de fallo en la primera etapa.** En los 15 errores analizados en `gold_ranks.json` (30 pasajes base que sí existen en el corpus):
  - solo 14 de 30 entraron en el pool de 100, y solo 7 llegaron al paquete de 24 000 tokens;
  - en 6 de los 15 ítems ningún pasaje base entró en el pool;
  - la consulta con la pregunta tal cual es mucho peor que la reformulada: rango mediano del pasaje base 1 300 (BM25) y 1 323 (denso) con la pregunta, frente a 136 y 215 con la reformulación.
  - Los 15 ítems fueron elegidos por el agente (errores donde el modelo dijo no tener la base). No son una muestra aleatoria de los 58 errores.
- **La primera etapa del arnés gasta 1,5 s en Python puro.** p50 de 1 532 ms: BM25 de la pregunta 602 ms, BM25 de la reformulación 347 ms, ordenación 325 ms, RRF 182 ms. La versión equivalente con numpy da 85 ms y devuelve el mismo pool en 20 de 20 casos (`pipeline/bench_cpu.log`). Falta comprobar si la ruta de producto (`retrieval_orchestrator.py`) tiene el mismo coste o usa otra implementación.
- **Lectura estadística del informe de estado del arte** (estimaciones, sección 0 del informe):
  - el cubo que más puntos cuesta es el de soporte parcial (unos 184 ítems, hasta 7 pp), no el de soporte nulo (unos 2 pp);
  - el 95,8 % con soporte completo no es un techo causal, porque esos ítems pueden ser los más fáciles. Hay que medir la exactitud a libro cerrado por cubo sobre los mismos ítems.
- **Sobre «100 %» y «100x»** (sección 11 del informe):
  - en exactitud de letra, 100x es imposible: la línea base está en 94,3 %, y entre los tres sistemas solo se aciertan 414 de 424 ítems;
  - contra un modelo solo, un RAG es más lento por diseño; el objetivo realista de latencia es pasar de 16,7 s a 5–7 s;
  - formulaciones que sí serían defendibles, cada una con su medición pendiente: citas inexistentes o mal fundamentadas, acierto en normas posteriores al corte de los modelos, y tiempo y coste frente a un profesional que busca y cita la norma.

## 4. Lo que falta

1. **Informe forense.** Clasificar los 58 errores en categorías excluyentes (abstención, hueco de corpus, fuera del pool, cortado por el reranker o el techo, en el paquete pero mal leído, clave discutible). Leer los 15 ítems que Sonnet solo acierta y Atenex falla para probar o refutar que el contrato suprime el conocimiento propio. Revisar los 10 ítems que fallan los tres sistemas para fijar el techo real. Explicar por qué JNJ 2024 es la peor familia.
2. **Informe de arquitectura y tiempos.** Mapa del pipeline con archivo y línea, de la ingesta a la respuesta. Explicar los 2,7 s de empaquetado. Leer el prompt real del contrato v2: qué dice sobre usar conocimiento propio y cuándo manda abstenerse. Listar qué etapas son secuenciales pudiendo ser paralelas.
3. **Revisar el informe de estado del arte** contra sus fuentes antes de usar sus cifras.
4. **Síntesis.** Diagnóstico causal y plan por fases, con la ganancia esperada de cada palanca y cómo se mide.

## 5. Reglas que se aplicaron y conviene mantener

- Solo lectura sobre `Atenex-juridico/experiments/exams-benchmark-v1/`; los `freeze*.json` y `sealed-keys/` no se tocan.
- Sin llamadas facturadas a la API: el saldo es de USD 8,45 y gastar requiere autorización.
- No arrancar la API contra `backend/atenex_nova.db` (migra la base viva) ni correr integración o e2e (dejan colecciones en el Qdrant vivo).
- Las claves del examen ya están abiertas. Cualquier mejora ajustada sobre estos 424 ítems necesita un conjunto nuevo y reservado para demostrarse.
