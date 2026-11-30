# Presupuesto de evidencia según la ventana de contexto del modelo frente al paquete fijo de 3.000 tokens

**Pregunta.** Si el paquete de evidencia de Atenex se dimensiona según la ventana de contexto del modelo que responde (primero la evidencia), en lugar del paquete fijo de 3.000 tokens del piloto, ¿entra más evidencia de referencia en el paquete y mejoran las respuestas correctas y respaldadas? ¿Vale lo mismo para un modelo grande (`claude-opus-5-5`) que para uno local pequeño (`qwen3:8b`)?
**Estado.** Verified (preregistrado, congelado; datos de desarrollo, no prueba reservada).
**Fecha.** 2026-11-13.

## Diseño

- **Datos.** Las mismas 12 preguntas llanas de `chat-vs-atenex-v1` (10 con respuesta, 2 insuficientes; rol `tuning_validation`; ver `21-chats-comerciales-desarrollo.md`). 33 unidades de evidencia de referencia en total.
- **Listas recuperadas fijas.** Las listas finales registradas `Q5|BGE-FT`, nivel 2, de `retrieval-lay-v1/rankings/final-lists.json` (100 candidatos por pregunta). Solo cambia el empaquetado.
- **Dos partes.**
  1. *Cobertura por ventana* (sin llamar a ningún modelo; `code/coverage_by_window.py`): cuántas preguntas tienen toda su evidencia de referencia dentro del paquete con cada presupuesto. Se calculó antes del preregistro de v2 y el preregistro la declara como conocida.
  2. *Respuestas nuevas* (v2): `ATX-OPUS-W` y `ATX-QWEN-W`, revisadas a ciegas con la misma rúbrica que v1, y comparadas con `ATX-OPUS` y `ATX-QWEN` de v1.
- **Preregistro.** `chat-vs-atenex-v2/preregistration-v2.md`, sha256 `21c5a28f56b45f1ef43cceb2e5be59fe2bdc29198bea521cbd0258d283db7b71`, sellado 2026-11-13T20:57:10Z, antes de generar cualquier respuesta v2.
- **Regla de decisión preregistrada.** El presupuesto por ventana pasa a ser el recomendado del camino genérico de respuesta si `ATX-OPUS-W` ≥ `ATX-OPUS` en correcta y respaldada **y** su tasa de error material no sube en más de 1 pregunta; si no, queda como opción. No se afirma superioridad salvo que el IC excluya 0.

## Fórmula del presupuesto

```
evidencia = (ventana − salida reservada − prompt sin evidencia) × 0,85
```

- *Ventana*: de la configuración, del proveedor o de una tabla fechada de modelos; en Ollama es `num_ctx`.
- *Salida reservada*: la respuesta del modelo más su razonamiento.
- *Prompt sin evidencia*: instrucción del contrato + pregunta, medidos con el tokenizador de empaquetado.
- *0,85* (`safety_ratio`): absorbe la diferencia entre el tokenizador de empaquetado (Qwen3-Reranker-0.6B, revisión `e61197ed45024b0ed8a2d74b80b4d909f1255473`) y el del modelo.
- Tope opcional (`max_evidence_tokens`) solo como límite de costo; no hay tope por defecto. Mínimo 512 tokens de evidencia; por debajo, error `ContextWindowTooSmallError`.
- Implementación de producto: `backend/atenex_nova/domain/services/context_budget.py` (`evidence_token_budget`, `ContextLimits`, `EvidenceBudgetPolicy`), `backend/atenex_nova/application/evidence_answer.py` (`window_sized_packer`, `WindowSizedPacker`), `backend/atenex_nova/infrastructure/llm/model_limits.py` (tabla de ventanas; `claude-opus-5-5` = 1.000.000).

Comprobación hecha en este catálogo: los presupuestos registrados cumplen la fórmula con un prompt sin evidencia de unos 365–454 tokens en todas las ventanas (p. ej. Opus: (1.000.000 − 16.000 − 454) × 0,85 ≈ 836.014; `qwen3:8b` 16k: (16.384 − 2.048 − 365) × 0,85 ≈ 11.875).

## Sistemas y configuraciones comparadas

| id | modelo y versión | ventana / salida reservada | presupuesto de evidencia | pasajes empaquetados | otros parámetros |
|---|---|---|---|---|---|
| `FIXED-3000` (`ATX-OPUS`, `ATX-QWEN` de v1) | `claude-opus-5-5` / `qwen3:8b` | — | 3.000 tokens fijos (`GreedyTokenPacker`, 100 candidatos) | 6–7 (2.096–2.394 tokens de evidencia) | contrato v2, perfil legal |
| `qwen3:8b` 8k (solo cobertura) | — | 8.192 / 768 | 5.925–6.000 | 13–14 (4.407–4.601 tokens) | — |
| `ATX-QWEN-W` | `qwen3:8b` (digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`, Ollama) | 16.384 / 2.048 | 11.800–11.875 | 25–27 (8.686–9.167 tokens) | `num_ctx` 16.384, `num_predict` 2.048, semilla 418; prompt completo 11.892–12.246 tokens |
| `qwen3:8b` 32k (solo cobertura) | — | 32.768 / 2.048 | 25.726–25.801 | 55–58 (19.234–19.926 tokens) | no ejecutable en la GPU de 8 GB (ver Límites) |
| `ATX-OPUS-W` | `claude-opus-5-5`, esfuerzo medium, Message Batches | 1.000.000 / 16.000 (tabla de modelos 2026-11-13) | 836.014–836.089 | 99–100: todo el pool (33.666–35.777 tokens) | prompt completo 44.536–47.122 tokens (tokenizador de empaquetado); uso facturado 732.513 tokens de entrada y 17.473 de salida para las 12 peticiones |

Tokens medidos con el tokenizador de empaquetado salvo el uso facturado. Fuentes: `chat-vs-atenex-v2/analysis/coverage-by-window.json`, `inputs/atenex-jobs-v2.json`, `responses/ATX-OPUS-W/batch.json`, `responses/ATX-QWEN-W/*.json`.

## Métricas

- **Cobertura completa del paquete.** Pregunta cuyas unidades de evidencia de referencia están todas en el paquete; aproximación mecánica: los primeros 120 caracteres normalizados de cada cita de referencia se buscan en el texto normalizado del paquete (una cita partida entre ventanas cuenta como ausente).
- **Unidades en el paquete.** Unidades de evidencia de referencia encontradas, de 33.
- **Correcta y respaldada** (primaria de las respuestas), **error material**, **nombra el artículo**, **cita errónea o inventada**, **citas literales encontradas**: definiciones de `21-chats-comerciales-desarrollo.md`.

## Revisión y calificación

Revisión ciega doble como en v1: a = `claude-sonnet-5-5`, b = `claude-haiku-5-5` (esfuerzo high). 38 filas (12 `ATX-OPUS-W`, 12 `ATX-QWEN-W`, 12 re-revisiones de `ATX-OPUS` de v1, 2 controles). Controles superados. Acuerdo en la primaria 0,8421. El coordinador adjudicó 10 filas con las reglas R1–R4 de v1 sin abrir la clave de condiciones. Control de deriva: 0 de 12 etiquetas primarias de `ATX-OPUS` cambiaron (umbral preregistrado: más de 2), así que la comparación con v1 no depende del revisor. La cobertura por ventana es mecánica, sin revisión.

## Resultados

### 1. Cobertura de la evidencia de referencia según el presupuesto (n = 12; listas Q5 fijas)

| Presupuesto | preguntas con evidencia completa | unidades en el paquete (de 33) |
|---|---|---|
| fijo 3.000 tokens | 7/12 | 19 |
| `qwen3:8b`, ventana 8.192 | 8/12 | 22 |
| `qwen3:8b`, ventana 16.384 | 8/12 | 26 |
| `qwen3:8b`, ventana 32.768 | 9/12 | 28 |
| `claude-opus-5-5`, ventana 1M (todo el pool de 100) | 10/12 | 31 |

Las dos preguntas sin evidencia completa con la ventana de 1M son fallos de recuperación (la evidencia no está en los 100 candidatos). Sin IC: recuento descriptivo. Fuente: `chat-vs-atenex-v2/analysis/coverage-by-window.json`.

### 2. Respuestas con presupuesto por ventana frente a 3.000 tokens (n = 12)

| Condición | correcta y respaldada | IC 95 % (Wilson, calculado aquí) | conclusión correcta | error material | todas las requeridas | nombra el artículo | cita errónea o inventada | citas encontradas |
|---|---|---|---|---|---|---|---|---|
| `ATX-OPUS-W` (ventana 1M) | 9/12 | [0,468; 0,911] | 1,00 | 0,00 (0/12) | 0,83 | 1,00 | 0,00 | 101/101 |
| `ATX-OPUS` (3.000, v1) | 7/12 | [0,320; 0,807] | 0,67 | 0,33 (4/12) | 0,58 | 0,50 | 0,08 | 85/85 |
| `ATX-QWEN-W` (ventana 16k) | 2/12 | [0,047; 0,448] | 0,50 | 0,75 | 0,25 | 0,58 | 0,67 | 77/78 |
| `ATX-QWEN` (3.000, v1) | 3/12 | [0,089; 0,532] | 0,58 | 0,58 | 0,25 | 0,25 | 0,67 | 54/55 |

| Contraste (bootstrap pareado por pregunta, 10.000, semilla 20261113) | estimación | IC 95 % | A>B / A<B |
|---|---|---|---|
| `ATX-OPUS-W` − `ATX-OPUS`, correcta y respaldada | +0,167 | [−0,167; +0,500] | 3/1 |
| `ATX-OPUS-W` − `ATX-OPUS`, error material | −0,333 | [−0,583; −0,083] | 0/4 |
| `ATX-OPUS-W` − `ATX-OPUS`, nombra el artículo | +0,500 | [+0,250; +0,750] | 6/0 |
| `ATX-OPUS-W` − `ATX-OPUS`, cita errónea o inventada | −0,083 | [−0,250; 0,000] | 0/1 |
| `ATX-QWEN-W` − `ATX-QWEN`, correcta y respaldada | −0,083 | [−0,333; +0,167] | 1/2 |
| `ATX-QWEN-W` − `ATX-QWEN`, error material | +0,167 | [0,000; +0,417] | 2/0 |
| `ATX-QWEN-W` − `ATX-QWEN`, nombra el artículo | +0,333 | [+0,083; +0,583] | 4/0 |
| `ATX-QWEN-W` − `ATX-QWEN`, cita errónea o inventada | 0,000 | [−0,333; +0,333] | 2/2 |

Fuente: `chat-vs-atenex-v2/analysis/results.json` (`rates`, `contrasts`, `material_errors`), `analysis/tables.md`.

### 3. Respuesta según cobertura (`claude-opus-5-5`)

| Condición | evidencia completa en el paquete | evidencia incompleta |
|---|---|---|
| `ATX-OPUS` (3.000) | 7/7 | 0/5 |
| `ATX-OPUS-W` (1M) | 9/10 | 0/2 |

Por pregunta (`per_question_supported_correct`): `ATX-OPUS-W` gana `PE-P01-A-037`, `PE-P02-B-020` y `PE-P03-B-003` respecto de v1 y pierde `PE-P03-A-025` (evidencia completa; la respuesta omitió un elemento requerido según `report.md`). Las dos de evidencia incompleta son `PE-P03-B-005` y `PE-P03-B-009`.

Fuente: `chat-vs-atenex-v1/analysis/results.json` (`diagnostic_evidence_in_pack`), `chat-vs-atenex-v2/analysis/results.json` (`atx_opus_w_by_coverage`, `per_question_supported_correct`).

### 4. Decisión preregistrada

`ATX-OPUS-W` (9/12) ≥ `ATX-OPUS` (7/12) y error material 0/12 frente a 4/12: **WINDOW recommended** (`preregistered_product_decision`) para modelos de ventana grande. Para `qwen3:8b` a 16k no se observó ganancia; la recomendación registrada es mantener el presupuesto configurable y medir por modelo.

## Lectura

- Agrandar el paquete según la ventana sube la cobertura de evidencia de referencia de 7/12 preguntas (3.000 tokens) a 10/12 (todo el pool con la ventana de 1M); lo que falta son fallos de recuperación.
- Con `claude-opus-5-5`, los errores materiales bajan de 4/12 a 0/12 (−33,3 pp [−58,3; −8,3]) y todas las respuestas nombran el artículo (+50 pp [+25; +75]); la mejora en correcta y respaldada (+16,7 pp, 7/12 → 9/12) tiene un IC que incluye 0 ([−16,7; +50,0]).
- Con `qwen3:8b`, más evidencia (16k, ≈26 pasajes) no mejora la primaria (2/12 frente a 3/12; −8,3 pp [−33,3; +16,7]) y el error material tiende a subir (+16,7 pp [0; +41,7]): el presupuesto útil depende también de la capacidad del modelo, no solo de su ventana.
- Con la evidencia completa, Opus acierta casi siempre (7/7 y 9/10); sin ella, nunca (0/5 y 0/2).

## Límites

- 12 preguntas de desarrollo, una corrida por condición; ventaja de selección de Q5 sobre estas preguntas y tirada favorable de la reformulación.
- La cobertura del paquete es una aproximación por prefijo de 120 caracteres.
- `qwen3:8b` a `num_ctx` 32.768 no cabe en la GPU de 8 GB (RTX 4060): 46 % descargado a CPU, 2 tokens/s (sondeo declarado en el preregistro y en el registro); por eso la condición local usa 16.384. La cobertura a 32k se midió, pero no hay respuestas a 32k (no medido).
- El paquete de Opus es todo el pool: no se probó un tope de costo intermedio ni el efecto de la posición de la evidencia (no medido).
- La ventana de Opus sale de una tabla fechada (2026-11-13), no de una consulta al proveedor.
- Revisores y coordinador son modelos Claude, de la misma familia que `ATX-OPUS*`.

## Discrepancias

- El paper (`Cap_6_chats_metodo.tex`, §«Presupuesto de evidencia según la ventana») escribe la fórmula como 0,85 × (ventana − respuesta reservada − prompt sin evidencia), igual que el código; sin discrepancia. Cita «unos 60 000 tokens de Claude» para el pool completo: los archivos dan 33.666–35.777 tokens de evidencia y 44.536–47.122 de prompt con el tokenizador de empaquetado, y 732.513 tokens facturados para 12 peticiones (≈61.000 por petición). La cifra del paper es coherente con el uso facturado, no con el recuento de evidencia.
- El paper resume la cobertura como 7/12, 8/12 (8k) y 10/12 (1M) y omite 16k (8/12) y 32k (9/12); no es contradicción.

## Procedencia

- `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/chat-vs-atenex-v2/` — `freeze.json` sha256 `b749cdce238c02002d9cee0f85481d3ddd4d48b280dab4146c78bf32c2056ac8`; `preregistration-v2.md`; `report.md`; `analysis/coverage-by-window.json`; `analysis/results.json`; `analysis/tables.md`; `inputs/atenex-jobs-v2.json`; `code/coverage_by_window.py`, `code/prepare_atenex_v2.py`, `code/run_atenex_v2.py`.
- Referencia v1: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/chat-vs-atenex-v1/` (freeze sha256 `22bed08687e037ff30b17fcbb8925392883e42bfa9774bf7d9aa051df226cccd`).
- Costo: USD 1,949 en la API de Claude (generación 1,640; revisor a 0,276; revisor b 0,034); la cobertura por ventana no tuvo costo de API.
- Registro: `execution-progress-v2.json`, clave `chat_vs_atenex_v2` (Verified; `product_decision`: WINDOW recommended para modelos de ventana grande; `hardware_note`).
- Datos legibles por máquina: `data/22-presupuesto-de-evidencia-por-ventana.json`.
- Id AJ: ninguno asignado en el registro.
