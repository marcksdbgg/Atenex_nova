# Estado de las puertas AJ-00 – AJ-11 (2026-11-14)

Este documento reemplaza el inventario de [gate-gap-analysis-2026-11-11.md](gate-gap-analysis-2026-11-11.md), que
queda como **Historical**.

Las doce puertas de AJ-plan-v2 están cerradas **con limitaciones**. Cerrar una puerta significó cumplir la regla del
ledger: cada rama abierta termina con una corrida medida (con resultado positivo o negativo) o con un impedimento
documentado. Ninguna puerta se cerró sin limitaciones.

Cada cierre tiene:
- una carpeta congelada con preregistro, `freeze.json` y `gate-decision-*.json`;
- todos los hashes vueltos a calcular por el coordinador, sin discrepancias;
- un addendum con el reporte cuando el agente no pudo escribir `report.md`.

Siglas de rutas:
- `ROOT` = `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments`
- ledger = [`execution-progress-v2.json`](execution-progress-v2.json), entrada `phases.AJ-xx.closure_2026_11_13`

| Puerta | Decisión | Evidencia principal | Limitación principal | Carpeta |
|---|---|---|---|---|
| AJ-00 | cerrada con limitaciones | snapshot `legal-v3`, manifiestos, preregistro v3 | preregistro reconstruido después | `aj00-closure-v1` |
| AJ-01 | cerrada con limitaciones | 6 158 páginas fuente ancladas con modalidad; evidencia dorada 129/129 páginas, 445/445 segmentos; CER: Tesseract 0,073, Docling 0,090, MarkItDown 0,361, Poppler 0,434 | sin revisión humana ni jurídica; 330 páginas OCR solo con revisión automática | `aj01-closure-v2` |
| AJ-02 | cerrada con limitaciones | prueba reservada HO-PE-v1 sellada (151 preguntas) más HO-PE-x1 (239); 630 preguntas con doble revisión | revisores de la familia Claude; sin réplica humana | `aj02-closure-v2` |
| AJ-03 | cerrada con limitaciones | suite de aceptación con 73 aprobadas y 5 fallos esperados; G1/G2 cerradas | contradicciones sin número ni marcador no se rechazan solas | `aj03-aj07-closure-v2` |
| AJ-04 | cerrada con limitaciones | publicación conjunta SQL + Qdrant, prueba de caída | sin prueba de corte de energía | `aj04-closure-v1` |
| AJ-05 | cerrada con limitaciones | v2 a nivel de respuesta (0/20 frente a 0/20); impedimento temporal medido | sin vigencias revisadas, no hay filtro temporal real | `aj03-aj07-closure-v2` |
| AJ-06 | cerrada con limitaciones | verificación genérica: falsas abstenciones 0/36 y 0/30 | no detecta insuficiencia por sí sola (21/40) | `aj03-aj07-closure-v2` |
| AJ-07 | cerrada con limitaciones | sonda HTTP 27/27; segundo adaptador y G-REPLAY en las comparaciones con chats | integración en la UI pendiente (Planned) | `aj03-aj07-closure-v2` |
| AJ-08 | cerrada con limitaciones | corpus `aj08-corpus-v1` (483 documentos de 4 dominios), cobertura declarada, índice propio | sin validación de juristas: no se afirma calidad por dominio | `aj08-closure-v1` |
| AJ-09 | cerrada con limitaciones | toda rama R/C/A/D con decisión; adoptados el reranker de dos etapas y el maestro local | solo datos de desarrollo, a nivel de evidencia | `aj09-closure-v1` |
| AJ-10 | cerrada con limitaciones | prueba reservada contra ChatGPT y Claude.ai (detalle abajo) | 30 preguntas; control dorado mal construido | `aj10-closure-v4` |
| AJ-11 | cerrada con limitaciones | reproducción limpia byte a byte; rollback sin estados parciales; regresión ante fuente nueva | sin versión etiquetada | `aj11-closure-v1` |

## AJ-10 v4: la prueba decisiva

Diseño:
- 30 preguntas llanas, nunca vistas, de la prueba reservada HO-PE-v1.
- Atenex con Opus 5.5 vía API, con su pipeline genérico:
  - reformulación Q5;
  - reranker BGE-FT;
  - presupuesto de evidencia según la ventana del modelo;
  - contrato de oraciones citadas.
- Lo compara con ChatGPT y Claude.ai, sin archivos y con el documento oficial que contiene la respuesta.

| Sistema | Correctas y respaldadas | Citas erróneas o inventadas | Citas literales verificadas |
|---|---|---|---|
| **Atenex + Opus 5.5** | **29/30** | **0 %** | **220/220** |
| Claude.ai con el documento | 27/30 | 0 % | 327/328 |
| ChatGPT con el documento | 26/30 | 3 % | 182/185 |
| ChatGPT sin archivos | 17/30 | 30 % | 238/254 |
| Claude.ai sin archivos | 11/30 | 33 % | 235/248 |

Lectura:
- **Frente a los chats con el documento**, no se demuestra diferencia: +6,7 y +10 pp, con intervalos que incluyen
  cero. Además, los chats recibieron el documento exacto y Atenex buscó en 95.
- **Frente a los chats sin archivos**, Atenex es claramente mejor: +40 y +60 pp.
- **Revisores individuales:** con cada uno por separado, sin adjudicación, el orden se mantiene.
- **Costo:** USD 5,42 de API.

## Qué cambió en el producto Atenex

Todo vive en módulos comunes, sin endpoint jurídico; ver
[architecture-backend.md](../../architecture-backend.md) y el
[diagrama](../../architecture/atenex-modulos.svg).

| Módulo | Qué hace | Estado | Nota |
|---|---|---|---|
| Presupuesto de evidencia según la ventana del LLM | `context_budget`, `WindowSizedPacker`, `model_limits`; Ollama recibe `num_ctx` | **Implemented**; recomendado para modelos de ventana grande | |
| Contrato v2 de oraciones citadas | el modelo cita oraciones y Atenex copia la cita literal | **Implemented** | |
| Recuperación Q5 | reformulación más prior por rol de fuente | **Implemented** | el metadato de rol en la ingesta sigue **Planned** |
| Verificación genérica | anclaje de citas, guardia numérica, discrepancias y política de abstención | **Implemented** | desactivada por defecto |
| Reranker enchufable | incluye la variante de dos etapas | **Implemented** | desactivado por defecto |

## Pendiente, todo **Planned**

- **Revisión humana o jurídica.** Del corpus, de la prueba reservada y de los dominios nuevos.
- **Datos que faltan:**
  - un registro temporal revisado, con vigencias, que habilitaría el filtro temporal;
  - las fuentes que faltan para 3 relaciones y para los dominios de AJ-08.
- **Producto:**
  - recuperación por faceta para preguntas que exigen varias disposiciones;
  - el metadato de rol de fuente en la ingesta;
  - la integración de la verificación en la UI.
- **Suites públicas** con un generador fuerte: FiscalQA necesita un perfil francés y COLIEE un firmante.
- **Versión etiquetada** del repositorio. Hay unos 106 cambios sin commit del usuario.
