# Catálogo de resultados de Atenex (evaluación sobre el corpus jurídico peruano)

Este catálogo reúne todo lo que el paper necesita: qué se comparó, con qué datos, con qué métricas, cómo se revisó y qué salió. No incluye la historia del desarrollo ni el proceso de las puertas AJ; cada archivo las menciona solo en su sección **Procedencia**.

Cada archivo `NN-*.md` tiene la misma estructura: Pregunta, Diseño, Sistemas y configuraciones, Métricas, Revisión, Resultados con IC 95 %, Lectura, Límites y Procedencia (rutas de las carpetas congeladas y sus sha256). Su gemelo `data/NN-*.json` guarda las mismas tablas en formato legible por máquina, con la ruta del archivo fuente de cada cifra.

**Regla del catálogo:** toda cifra sale de un archivo de resultados que se abrió. Si el paper y el archivo no coinciden, gana el archivo, y la diferencia queda anotada en la sección *Discrepancias* del archivo correspondiente.

## Índice

| Archivo | Qué se comparó o midió | Estado |
|---|---|---|
| [00](00-metricas-y-revision.md) | Definición de cada métrica y protocolo de revisión ciega doble, adjudicación, auditoría y bootstrap | Verified |
| **Componentes del pipeline (piloto de 5 normas, validación de ajuste, generador `qwen3:8b`)** | | |
| [10](10-reranker-etapa-R.md) | Reranker general (Laya, sin y con ajuste) frente a especialista BGE ajustado | Verified |
| [11](11-aplicabilidad-etapa-A.md) | Selector de aplicabilidad: advertir o reordenar frente a no usar selector | Verified |
| [12](12-controladores-etapa-C.md) | Controladores de profundidad de reranking (reglas, tabulares, Laya, Jev) | Verified |
| [13](13-destilacion-etapa-D-y-jev.md) | Destilación a un reranker compacto; Jev como reranker, maestro y selector | Verified |
| [14](14-contrato-de-respuesta-v2.md) | Contrato de respuesta v2 (citas por id de oración copiadas por el sistema) frente a v1 | Verified |
| [15](15-matrices-finales-R-C-A-D.md) | Mediciones de cierre: reranker de dos etapas, maestro local, robustez, calibración | Verified |
| **Sistema completo frente a preguntas reales y frente a chats comerciales** | | |
| [20](20-recuperacion-preguntas-llanas.md) | Recuperación con preguntas llanas sobre el corpus completo; reformulación + prioridad por rol (Q5) | Implemented |
| [21](21-chats-comerciales-desarrollo.md) | Atenex frente a ChatGPT y Claude.ai, con y sin archivos, en 12 preguntas de desarrollo | Verified |
| [22](22-presupuesto-de-evidencia-por-ventana.md) | Presupuesto de evidencia según la ventana del LLM frente al paquete fijo | Verified |
| [23](23-prueba-reservada-vs-chats.md) | **Prueba reservada sellada (30 preguntas): Atenex 29/30 frente a los chats** | Verified |
| [24](24-suites-publicas.md) | Suites públicas en inglés (Legal RAG Bench, LegalBench-RAG, ContractNLI) | Implemented |
| [25](25-integracion-en-producto.md) | Equivalencia entre el pipeline experimental y los módulos genéricos del producto | Verified |
| **Datos, extracción, verificación y operación** | | |
| [30](30-corpus-y-conjuntos-de-preguntas.md) | Corpus (95 normas; 483 documentos de AJ-08) y todos los conjuntos de preguntas | Verified |
| [31](31-extraccion-de-texto.md) | Cuatro extractores de texto (error de caracteres en 60 páginas) y anclaje de la evidencia dorada | Implemented |
| [32](32-baselines-e0-y-dev28.md) | Líneas base tempranas (dev28, E0) | Historical |
| [33](33-temporalidad-y-relaciones.md) | Filtro temporal y resolución de relaciones entre normas | Implemented |
| [34](34-verificacion-y-abstencion.md) | Verificación de respuestas y abstención | Implemented |
| [35](35-operacion-y-reproducibilidad.md) | Publicación atómica, caídas, reconstrucción limpia, rollback | Verified |
| **Exámenes oficiales peruanos** | | |
| [40](40-examenes-oficiales.md) | **Examen notarial, JNJ y fiscal supremo (424 preguntas + 6 ensayos): Atenex + Sonnet 86,3 % frente a ChatGPT 94,3 % y Claude.ai 92,7 % sin archivos; frente a postulantes** | Verified |
| [41](41-atenex-final-razonamiento-y-holdout.md) | **Causa del 86,3 % (Sonnet sin razonar), E3 y conjunto reservado de 1 031 ítems: Atenex final 83,6 % frente a Sonnet solo 78,7 % (+4,95 pp, demostrado) y Opus solo 82,4 % (+1,3 pp, no demostrado)** | Verified |

## Resultado principal

En la prueba reservada sellada, Atenex con Opus 5.5 alcanzó 29/30 respuestas correctas y respaldadas, con 220/220 citas literales verificadas. Los chats con el documento exacto lograron 27/30 (Claude.ai) y 26/30 (ChatGPT); sin archivos, 17/30 y 11/30. Frente a los chats con el documento la diferencia no se demuestra; frente a los chats sin archivos, Atenex es mejor por +40 y +60 pp. Detalle en [23](23-prueba-reservada-vs-chats.md).

En exámenes oficiales peruanos (notarial y JNJ, 424 preguntas de opción múltiple, claves selladas), el resultado se invierte.
- Atenex con Sonnet 5.5 acierta el 86,3 %, frente a 94,3 % de ChatGPT y 92,7 % de Claude.ai sin archivos. La diferencia de −8,0 y −6,4 pp en contra de Atenex está demostrada.
- Sonnet sin recuperación rinde igual (+0,5 pp, no demostrado).
- Con la base de la respuesta en su evidencia, Atenex acierta el 95,8 %, pero solo la mitad de las preguntas la tiene dentro del techo de 24 000 tokens.
- Los tres sistemas aprobarían los nueve cuadernillos. Toda respuesta de Atenex trae citas literales verificadas (99,96 %).

Detalle en [40](40-examenes-oficiales.md).

Después del 40 (detalle en [41](41-atenex-final-razonamiento-y-holdout.md)):
- **La causa principal fue que Sonnet respondió sin razonar.** Con `effort: high`, el mismo modelo sin evidencia pasa del 87,7 % al 94,8 % (+7,1 pp).
- **Atenex se rediseñó** con razonamiento, artículos oficiales resueltos con un índice estructural, contrato v3, voto con Opus y una ruta profunda con agente.
- **En un conjunto reservado de 1 031 ítems nunca vistos, con la clave sellada:**
  - Atenex final acierta el 83,6 %, frente al 78,7 % de Sonnet solo (+4,95 pp, IC [3,0; 7,0], p < 10⁻⁶).
  - Frente al 82,4 % de Opus solo, la diferencia es de +1,3 pp y no está demostrada.
  - En notarial llega al 93,3 %.

Análisis del trabajo completo (cambios de código, pruebas, incidentes y pendientes): [post mortem 2026-11](../post-mortem-2026-11/README.md).

## Sistemas y configuraciones

| Id | Modelo | Papel | Dónde |
|---|---|---|---|
| `H0` | RRF (k 60) de BM25 (k1 1,5, b 0,75) + denso `embeddinggemma` 768 d, top 100 | primera etapa | 10, 20 |
| `BGE-ZS` / `BGE-FT` | `BAAI/bge-reranker-v2-m3` rev `953dc6f6`, sin ajuste / ajustado con 220 pares, 8 épocas, semillas 418–420 | reranker especialista; `BGE-FT` s419 es el maestro y el reranker del sistema final | 10, 13, 15, 23 |
| `LAYA-ZS` / `LAYA-FT` | `convaiinnovations/laya-multilingual` rev `1720e3e3` | reranker general, selector, controlador | 10–12 |
| `QWEN-R`, `JINA`, `JEFF` | `Qwen3-Reranker-0.6B`; `jina-reranker-v3.5` (solo investigación, CC BY-NC); `jeff-base` | rerankers adicionales | 32 |
| `JEV` | servicio `jev-1.14.0` | reranker, maestro, selector, controlador | 11–13, 15 |
| `S-*` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` con etiquetas duras o blandas | estudiantes destilados | 13 |
| `TWO-STAGE-30` | `S-Jev` ordena 100 y `BGE-FT` reordena los 30 primeros | reranker de dos etapas (adoptado a nivel de evidencia) | 15 |
| `C-*` | regla, regresión logística, gradient boosting, ensamble | controladores de profundidad | 12 |
| `Q1–Q5` | reformulación con `qwen3:8b` + quasi-duplicados (Jaccard ≥ 0,9) + prioridad por rol de fuente | política de recuperación | 20 |
| Generador local | `qwen3:8b` (digest `500a1f06`), `num_ctx` 8 192, 768 tokens de salida, temperatura 0,2 | todas las respuestas de los componentes | 10–14 |
| `gemma4:12b-it-qat` | `num_ctx` 16 384 | generador alternativo | 32 |
| `ATX-OPUS` / `ATX-OPUS-W` | Atenex + `claude-opus-5-5`; contrato v2; paquete fijo de 3 000 tokens / presupuesto según ventana (1M) sobre 100 pasajes | sistema completo | 21–23 |
| `ATX-SONNET` | Atenex + `claude-sonnet-5-5` (configuración final de producto, Q5 + `BGE-FT` + ventana con techo de 24 000 tokens + contrato v2) sobre 733 documentos / 85 662 pasajes | exámenes oficiales | 40 |
| `SONNET-0`, `CHAT-GPT-0` (GPT-6 Thinking), `CHAT-CL-0` (Opus 5.5) | sin recuperación / chats con sus herramientas, sin archivos | exámenes oficiales | 40 |
| `ATX-QWEN(-W)` | Atenex + `qwen3:8b` (`num_ctx` 16 384 en W) | sistema completo local | 21, 22 |
| `CHAT-GPT-0/F` | ChatGPT Plus, razonamiento alto; F = documento(s) oficial(es) adjunto(s) | línea base comercial | 21, 23 |
| `CHAT-CL-0/F` | Claude.ai, Opus 5.5, esfuerzo medio | línea base comercial | 21, 23 |
| Revisores | `claude-sonnet-5-5` (a) y `claude-haiku-5-5` (b); `gpt-6.1-sol` en los primeros lotes; `claude-opus-5-5` como auditor | revisión ciega | 00 |
| Extractores | Poppler 26.10.0, Tesseract 5.5.4 (spa), MarkItDown 0.1.8, Docling 2.117.0 | extracción de texto | 31 |
| Hardware | Ryzen 5 5500, 31 GiB, RTX 4060 8 GB | todas las corridas locales | 35 |

## Correcciones al paper pendientes

Los archivos anotan estas diferencias con el texto actual del paper. Hay que corregirlas al reescribirlo:

- **Suite de aceptación.** El paper dice 56 aprobadas y 7 fallos esperados; la cifra final es 73/5. No existe ningún archivo con 56/7. Ver [34](34-verificacion-y-abstencion.md).
- **Latencia.** Los 14,1 s y 16,3 s miden solo la solicitud de generación. La latencia de extremo a extremo no se midió. Ver [35](35-operacion-y-reproducibilidad.md).
- **Tamaño del paquete de Opus.** No son "unos 60 000 tokens": la evidencia ocupa entre 33 666 y 35 777 tokens. Los ~61 000 son la entrada facturada por solicitud. Ver [22](22-presupuesto-de-evidencia-por-ventana.md).
- **Salto de 7–9/12 a 29/30.** El paper lo atribuye al presupuesto, al contrato y a la menor dificultad de las preguntas, pero ninguna ablación lo probó. Hay que presentarlo como hipótesis. Ver [23](23-prueba-reservada-vs-chats.md).
- **Controladores.** No todos cayeron por falta de ahorro: los aprendidos cayeron por la pérdida de calidad. `A-JEV` sí se ejecutó a nivel de evidencia. Ver [11](11-aplicabilidad-etapa-A.md) y [12](12-controladores-etapa-C.md).
- **Puerta de maestro de Jev.** Pasa por la regla a (+3,9 pp), no por "recall 1.000". Ver [13](13-destilacion-etapa-D-y-jev.md).
- **AJ-08.** Sí existe una versión evaluada del corpus (`aj08-corpus-v1`), aunque solo con prueba de humo. Ver [30](30-corpus-y-conjuntos-de-preguntas.md).
- **Tamaño del corpus.** legal-v3 lista 96 entradas porque incluye una fe de erratas; las mediciones usan 95 normas.
- **Intervalos calculados para el catálogo.** Algunos IC no estaban en las fuentes: los de Wilson por condición (21–23) y los de bootstrap de [24](24-suites-publicas.md). Están marcados como calculados en cada archivo.
