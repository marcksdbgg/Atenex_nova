# Diagnóstico causal del benchmark de exámenes y plan para Atenex (2026-11-30)

**Estado.** Verified en el diagnóstico (cifras reproducidas desde los archivos crudos; marcadas [M] con su script). El plan es `Planned`: sus ganancias son estimaciones [E] hasta medirlas en un conjunto reservado.
**Fuentes.** Tres informes de esta carpeta, contrastados por el coordinador:
- [`forense/informe-forense.md`](forense/informe-forense.md): los 58 errores, la supresión del conocimiento propio y las ablaciones de recuperación. La clasificación `12_classify.py` se reprodujo idéntica.
- [`pipeline/informe-arquitectura.md`](pipeline/informe-arquitectura.md): mapa arnés/producto, contrato v2 citado y tiempos medidos en CPU/GPU locales.
- [`sota/revision-fuentes.md`](sota/revision-fuentes.md): 43 afirmaciones del [informe de estado del arte](sota/informe-sota.md) contrastadas con sus fuentes primarias; 3 incorrectas.

El diagnóstico (2026-11-30) se hizo sin llamadas facturadas.

## Actualización 2026-12-15 (3): conjunto reservado de 1 031 ítems (medición final)

Detalle en [`experimentos/holdout/README.md`](experimentos/holdout/README.md); corpus ampliado en [`corpus-ext/README.md`](corpus-ext/README.md). Gasto: USD 57,63 (tope 60 autorizado); total del proyecto: 161,54.

Atenex final (ATX) es voto S + O + BX más la ruta profunda en los ítems inciertos. Se midió con el corpus ampliado sobre ítems nunca vistos, con la clave sellada hasta congelar.

| condición (1 031) | exactitud | frente a Sonnet cerrado | frente a Opus cerrado |
|---|---|---|---|
| Sonnet 5.5 `high` cerrado | 78,66 % | — | −3,69 pp |
| Opus 5.5 `medium` cerrado | 82,35 % | +3,69 pp | — |
| BX (evidencia, una llamada) | 81,77 % | +3,10 pp, p = 0,004 | −0,58 pp, n. s. |
| **ATX Atenex final** | **83,61 %** | **+4,95 pp, IC [3,0; 7,0], p = 8·10⁻⁷** | +1,26 pp, p = 0,18 |

- El contraste primario preregistrado se cumple, también con bootstrap por conglomerado de caso. Atenex comete un 23 % menos de errores que su propio modelo solo.
- En notarial llega al 93,3 % (+7,7 pp sobre Sonnet, +3,0 sobre Opus); en JNJ, al 79,7 % (+3,8 y +0,5).
- La ruta profunda sí aporta aquí: +34/−15 en los 319 ítems disparados.
- Lo que no se demuestra es superar a Opus solo. Para separarse en JNJ hace falta cobertura de jurisprudencia: precedentes del TC, decretos de SPIJ y los plenos casatorios que excluyó el filtro anticontaminación estricto.

## Actualización 2026-12-15 (2): E3 sobre los 424 ítems

Detalle en [`experimentos/e3/README.md`](experimentos/e3/README.md). El estado del arte actualizado, que fijó el diseño, está en [`sota/actualizacion-2026-12.md`](sota/actualizacion-2026-12.md). Gasto de E3: USD 23,06 con la ruta profunda; total del proyecto: 103,91.

**Diseño de E3-BX:** Sonnet 5.5 con `xhigh`, en una sola llamada, con tres piezas:
- artículos oficiales `(norma, número)` citados en la pregunta y en un borrador cerrado, resueltos con el índice estructural de E4;
- 12k tokens del paquete BGE-FT;
- contrato v3: evidencia primero, conocimiento propio marcado, sin abstención y con el texto oficial por encima del recuerdo.

| condición (424) | exactitud | frente a Sonnet `high` cerrado |
|---|---|---|
| ATX del benchmark | 86,3 % | −5,4 pp (p = 0,0018) |
| Sonnet `high` / `xhigh` cerrado | 91,7 % / 91,5 % | — |
| Opus `medium` cerrado; Claude.ai | 92,7 % | +0,9 pp, no significativo |
| **E3-BX** | **94,1 %** | **+2,4 pp (p = 0,052); +2,6 pp frente a `xhigh` cerrado (p = 0,043)** |
| ChatGPT con web | 94,3 % | +2,6 pp (p = 0,090) |
| **Voto E1X + Opus + E3-BX** | **94,6 %** | **+2,8 pp, 13/1 (p = 0,0018); +1,9 pp frente a Claude.ai (p = 0,039)** |

**Lectura:**
- Con el artículo exacto y permiso para usar lo que sabe, **el RAG sí suma a un modelo que razona**.
- La ganancia se concentra en JNJ 2024: +11 ítems frente a Sonnet cerrado.
- Atenex pasa del 86,3 % al 94,1–94,6 %, al nivel de ChatGPT con web, sin superarlo de forma demostrable.
- La letra cambia en un 4,5 % de los ítems entre dos ejecuciones cerradas. Las diferencias de 1–3 ítems son ruido.

**E3 v2: ruta profunda** (detalle en la sección «E3 v2» del README de E3).
- En los 72 ítems inciertos, elegidos sin usar la clave, un agente con herramientas de búsqueda sobre el corpus deja el total en **402/424 (94,8 %)**.
- Arregla 3 ítems y rompe 2: no es una mejora demostrable.
- De los 22 errores que quedan:
  - 9 no los acierta ningún sistema;
  - 5 tienen la clave discutible;
  - 9 los acierta solo ChatGPT con web, porque la fuente (ejecutoria, pleno o norma modificatoria) no está en el corpus.
- **La barrera que queda es de cobertura del corpus, no de arquitectura.**

**Esto es el arnés, no el producto.** La auditoría ([`producto/auditoria-producto.md`](producto/auditoria-producto.md)) muestra que la ruta de producto queda muy lejos de lo medido:
- **Router:** envía el 100 % de las preguntas de examen a rutas no factuales; «según» se lee como postura del autor (`query_routing_policy.py:100`).
- **Fusión:** dominada por el solapamiento léxico.
- **Canal disperso:** SPLADE en inglés, sin IDF.
- **Troceado:** parte artículos.
- **Reranker:** el base, sin afinar.
- **Resultado:** el pool del producto contiene la base completa en 29 de 60 aciertos de control, frente a 60 de 60 en el arnés.
- Las pruebas unitarias pasan (584/584 sin `.env`; con `.env` fallan 4 por `ATENEX_STRICT_MODE`).

**Pendiente:**
- Llevar al producto, como P0:
  - `effort`, `thinking` y `max_tokens` por llamada (`anthropic_adapter.py:46-60`);
  - el contrato v3;
  - el índice estructural norma + artículo;
  - el borrador que propone artículos.
- Después, como P1: router y facetas desactivados en el perfil jurídico, RRF de pesos iguales, `Modifier.IDF`, 768-d y BGE-FT.
- Confirmarlo en el conjunto reservado: notarial 2024 (60) y JNJ 2024 sin extraer (88).
- Juzgar las citas de E3-BX con la métrica de E4.

## Actualización 2026-12-15: resultados de la fase 1 (E1, E2, E4)

Detalle en [`experimentos/README.md`](experimentos/README.md). Gasto: USD 4,30, autorizado; saldo del tope del proyecto: unos USD 4,15.

- **E1 confirma la causa principal (§1.1).** Sonnet 5.5 solo, sin evidencia, con `effort: high`, pasa del 87,7 % al **94,8 %** (201/212): +7,1 pp, IC [3,8; 10,8], p = 0,00027.
  - No se distingue de ChatGPT (−1,9 pp) ni de Claude.ai (−0,9 pp).
  - El hueco del benchmark era falta de razonamiento, no falta de RAG ni de corpus.
- **E2.** Opus 5.5 solo con `effort: medium` saca **96,2 %** (204/212), igual que Claude.ai (+0,5 pp) y ChatGPT (−0,5 pp).
  - Sonnet `high` y Opus coinciden en 202 ítems, con 98,0 % de acierto cuando coinciden.
- **E4.** Error de citas de norma y artículo con la misma métrica y el mismo juez Haiku:
  - Atenex 6,0 %, ChatGPT 10,9 %, Claude.ai 24,3 %. Es decir, **1,8x y 4,1x menos error en Atenex**, no 100x.
  - Citas a artículos inexistentes: 1 y 3 en los chats, 0 en Atenex.
- **Consecuencias para el plan:**
  1. La primera palanca, ahora demostrada, es **activar el razonamiento en el generador de Atenex**: `effort` y pensamiento configurables en `anthropic_adapter.py`. Es un cambio de configuración.
  2. El listón que Atenex tiene que superar sube a **94,8 %** (Sonnet `high` sin evidencia). El RAG solo se justifica en exactitud si E3 (RAG + razonamiento + contrato v3) lo supera. Si no lo supera, su valor demostrable es la fundamentación de las citas (E4) y las normas posteriores al corte, no la letra.
  3. Una cascada sin recuperación ya rinde 98,0 % cuando Sonnet `high` y Opus coinciden (95 % de los ítems). Hay que compararla con la cascada con RAG de la fase 2.
  4. El razonamiento cuesta tiempo: entre 5 y 11 s por respuesta en los pilotos (n = 5). El presupuesto de latencia de §3 hay que recalcularlo con E3.
- **E3 queda pendiente de presupuesto:**
  - unos USD 8–9 sobre los 212 ítems con el techo de 24 000 tokens, o unos USD 4 sobre 100 ítems;
  - el saldo del tope es de unos USD 4,15.

---

## 1. Respuesta directa: ¿cómo puede Sonnet solo sacar más que Atenex con Sonnet?

**No saca más.** Las dos cifras del post mortem se calcularon sobre ítems distintos:
- Atenex: 86,3 % sobre los 424 ítems.
- Sonnet solo: 87,7 % sobre la mitad sorteada de 212.

Sobre **los mismos 212 ítems**, Atenex acierta **187 (88,2 %)** y Sonnet solo **186 (87,7 %)** [M `05_strata.log`]. La mitad sorteada salió más fácil para todos: Atenex saca 84,4 % en la otra mitad y ChatGPT, 96,7 % frente a 92,0 %. El 80 % que circula es solo la familia JNJ 2024 (80,9 %).

El problema real es otro: **el RAG no aporta nada neto**.
- Da la misma letra que Sonnet solo en 178 de 212 ítems.
- En los 34 restantes, arregla 16 y rompe 15.

Hay cuatro causas, por orden de peso.

### 1.1 El generador respondió sin razonar, y los chats sí razonaban (hallazgo nuevo)

- Las 636 respuestas de Sonnet del benchmark (424 de Atenex y 212 de Sonnet solo) registran `thinking_tokens: 0` [M, `usage` en `responses/*/`].
- `build_request` (`backend/atenex_nova/infrastructure/llm/anthropic_adapter.py:46-60`) solo fija `output_config.effort = medium`. Con ese esfuerzo, el pensamiento adaptativo decidió no pensar en ningún ítem.
- Los chats sí razonaban: GPT-6 Thinking con razonamiento «Alta» y Opus 5.5.
- En la misma mitad, **Sonnet solo está a −9,0 pp de ChatGPT y a −8,0 pp de Claude.ai**. Es más del 100 % del hueco que tiene Atenex (−8,5 y −7,5 pp) [M `12_classify.py`].
- Conclusión: el hueco con los chats es del generador, no de la recuperación. Que la causa sea la falta de razonamiento, más que el tamaño del modelo, es una hipótesis: se mide con el experimento E1 (§4).

### 1.2 El contrato prohíbe usar lo que el modelo sabe y obliga a escribir la letra antes que la evidencia

- El prompt real de Atenex dice «Responde en español exclusivamente según los pasajes del snapshot proporcionado» (`legal_pe.py`, `INSTRUCTION_V2`). Verificado en `jobs-test-cap24k.json`.
- El esquema JSON pone `answer` antes que `claims`. La instrucción «antes de responder, recoge en claims…» no se puede cumplir: la letra sale primero y la evidencia después.
- De los 15 ítems que Sonnet solo acierta y Atenex falla, **13 se explican por el contrato o por la evidencia** [M + lectura, informe forense §2]:
  - 3 abstenciones;
  - 6 por literalismo: descarta una opción porque el pasaje no la dice tal cual;
  - 4 donde la evidencia arrastra a otra letra.
- El marcador de literalismo aparece en el 73 % de esas 15 respuestas, frente al 36 % de los aciertos.
- **Veredicto: la supresión está probada como mecanismo y es marginal en el neto (+1 ítem).** La misma evidencia corrige a Sonnet en 16 ítems de recuerdo exacto: plazos, grados de parentesco, incisos.

### 1.3 La recuperación pierde la base en 18 de los 58 errores, y el reranker es quien la expulsa

| causa del error | n | Sonnet solo lo acierta (mitad) |
|---|---|---|
| generador (base en el paquete y citada; criterio; formato) | 24 | 11/14 |
| recuperación: base fuera del pool de 100 (11) o cortada después (7) | 18 | 3/7 |
| corpus: la norma no está | 9 | 1/2 |
| clave oficial discutible o ítem defectuoso | 7 | 0/2 |

Fuente: [M `12_classify.py`]. Los errores del generador son los que Sonnet sí sabe; los de recuperación y corpus son los que tampoco sabe.

- **El reranker `BGE-FT` expulsa del paquete de 24 000 tokens las 7 bases que el RRF tenía en su top 52.**
  - Puntúa contra el prompt tecleado entero: la plantilla «Elige una sola alternativa…» y relatos de hasta 450 palabras.
  - Quitar el techo de 24 000 las recupera todas (7/7) sin perder nada en la muestra de aciertos (60/60) [M `18_ablation_items.py`].
- **Las 11 bases fuera del pool** están en rangos RRF de 114 a 3 604.
  - Ninguna variante probada mete más de 1: consulta por alternativa, sin reformulación, pool 200/300, resegmentación.
  - La reformulación tiene prohibido proponer artículos o leyes (regla 1 de `REWRITE_PROMPT`). Los chats que aciertan esos ítems citan casi siempre el artículo exacto (CC 927, CP 386, CP 20.2…).
- **El 12,4 % de los pasajes tiene palabras pegadas** por la extracción (la Constitución 2025, el 53,8 %). Corregirlo mejora los rangos de BM25 pero mueve poco la letra.

### 1.4 El post mortem se equivocó en su lectura causal

El post mortem dice: «Con la base completa en el paquete Atenex acierta el 95,8 %… el límite está en la recuperación… no en el generador». **No se sostiene**:

| cubo de soporte (mitad, n) | Atenex | Sonnet solo, sin evidencia | ChatGPT | Claude.ai |
|---|---|---|---|---|
| completo (108) | 102 | 100 | 105 | 105 |
| parcial (92) | 76 | 76 | 88 | 86 |
| nulo (12) | 9 | 10 | 12 | 12 |

Fuente: [M, `master.json`].
- Sonnet sin ninguna evidencia también acierta el 92,6 % del cubo «completo» y cae al 82,6 % en el «parcial».
- Los cubos miden sobre todo la **dificultad** de la pregunta, no lo que aporta la evidencia.

### 1.5 Además, el benchmark no midió el producto

El arnés `run_atenex_exams.py` es una reimplementación de investigación. Con el producto (`RetrievalOrchestrator` / `AnswerOrchestrator`) comparte solo el dominio puro.

| pieza | arnés (lo medido) | producto (lo desplegado) |
|---|---|---|
| canal léxico | BM25 con IDF | SPLADE inglés o hash TF sin IDF |
| embeddings | 768-d | 384-d |
| reranker | `BGE-FT` | `bge-reranker-v2-m3` base |
| perfil | `legal-pe` | `generic-es` |
| evidencia | techo de 24 000 tokens | sin techo |

Fuente: informe de arquitectura §1.2; el pool de 100 coincide solo en un 85 %.

El 86,3 % no dice nada medido sobre el producto.

---

## 2. Techo real y lo que significan «100 %» y «100x»

**100 % con la clave oficial no existe.**
- 7 ítems tienen la clave discutible o son defectuosos. Ningún sistema fuerte elige la clave, y el texto de la norma la contradice o deja dos opciones igual de sostenibles. Ejemplo: notarial-2026-11-08-Q26, donde la LGS da oposición en la escisión y no en la transformación.
- El máximo alcanzable es **417/424 = 98,3 %** (o 415, si un revisor añade dos dudosos).
- La lista es la lectura de un solo analista: necesita una revisión jurídica humana.
- Objetivo honesto: **acertar todo lo que no es defectuoso y demostrar paridad o superioridad pareada con los chats en un conjunto reservado**.

**«100x» en exactitud de letra es imposible de alcanzar y de medir.**
- ChatGPT falla 24 de 424.
- Fallar 100 veces menos supone 0,24 errores: hacen falta unos 3 000 ítems sin fallo para afirmar 99,9 %.

**«100x más rápido que un modelo solo» es imposible por construcción**: Atenex incluye una llamada al mismo modelo.
- Lo alcanzable frente a sí mismo: de 16,7 s a unos 6 s, ≈3x.
- Frente a ChatGPT Thinking (27,6 s p50): ≈4–5x.

**Dónde sí hay dos órdenes de magnitud, y cómo medirlos:**

| afirmación | línea base | Atenex | razón | qué falta |
|---|---|---|---|---|
| citas literales que no existen en la fuente | en los chats, por medir: se citan «norma y artículo» en las 848 respuestas ya capturadas | 1/2 295 inválidas (0,04 %) [M, resultados/40] | potencialmente >100x | E4: juez sobre las citas de los chats (< USD 1); la métrica debe ser la misma para ambos, incluida la mal fundamentación |
| tiempo frente a un profesional que busca y cita la norma | ~1 400 s por pregunta (Vals AI, EE. UU.) [S, revisado] | 6–9 s objetivo | ≈150–230x [E] | replicar con 30–50 preguntas y abogados peruanos |
| acierto en normas posteriores al corte del modelo (junio de 2026) | derecho alemán: modelo solo 24–40 %, RAG 83–87 % [V] | sin medir | 2–3x en acierto; 5–14x en aplicar la versión vigente | conjunto de normas de El Peruano del segundo semestre de 2026 |

**Titular defendible**, cada cláusula con su medición: «Paridad o mejor con los chats de frontera en exámenes oficiales, con el 100 % de las citas verificadas literalmente, 2–3x más acierto en normas posteriores al corte y más de 100x más rápido que un profesional que busca y cita la norma».

---

## 3. Latencia: dónde se van los 16,7 s

Medido en la estación local (n = 20) [M, informe de arquitectura §3]:

| etapa | hoy | causa | cambio | después | ¿cambia el resultado? |
|---|---|---|---|---|---|
| empaquetado | 2,43–2,67 s | re-tokeniza 1,83 M tokens por pregunta para meter 24 000 (O(n²)) | empaquetador incremental | 0,058 s | no (20/20) |
| primera etapa (BM25 + RRF) | 1,05–1,5 s | Python puro | numpy | 0,086 s | no (bit a bit, 20/20) |
| reranker BGE-FT (RTX 4060) | 3,5–3,9 s | atención eager, lotes de 4 sin ordenar; la pregunta se recodifica 100 veces | SDPA, lotes de 32 ordenados por longitud; puntuación especulativa del pool H0 durante la reformulación | 1,84 s completo; ≈0,7 s en el camino crítico [E] | casi: 19/20 paquetes iguales, Jaccard 0,998 |
| reformulación (API) | 2,4 s | 227 tokens de salida | ocultarla en paralelo con H0 | 2,4 s (suelo) | no |
| generación (API) | 5,5 s | 767 tokens de salida a 1,26 s + 5,5 ms/token (r = 0,97); cabeceras sha256 = 15 % del prompt | salida de ~300 tokens, cabeceras con el título; streaming | ~3 s; letra a ~1,4 s [E] | sí (otro prompt) |

- **Paso 1, mismo resultado:** de 16,7 s a **≈8,8 s** [E sobre componentes M].
- **Paso 2, contrato y salida nuevos:** ≈6,1 s; ≈4,5 s hasta la letra con streaming.
- **Advertencia:** activar el razonamiento (§1.1) sube la latencia de la generación. Artificial Analysis da a Sonnet 5.5 un primer token de 2,97 s en `low` y de 10,16 s en `high` [revisión de fuentes].
  - Para no pagarlo en todas las preguntas: pensamiento solo en el canal que lo necesita, o solo cuando hay desacuerdo (cascada, §4).
  - Sonnet 5.5 rechaza `thinking: disabled` (devuelve un error 400); su mínimo es `between_tools` (verificado en la documentación oficial).

---

## 4. Plan

Una regla atraviesa todo el plan: **nada se ajusta sobre los 424 ítems**, porque sus claves ya están abiertas.
- **Desarrollo:** los 119 ítems notariales de 2023, con la clave abierta y casi sin responder (como máximo 10 por condición).
- **Prueba reservada:** el notarial 01-12-2024 (60 ítems, ya extraído con su clave y no usado según el preregistro) más cuadernillos JNJ 2024 no extraídos (88 descargados). Las claves las extrae y sella otro agente, como en el benchmark.

### Fase 0: sin gasto de API (1–2 días) [E]

1. **Latencia exacta** (cambios 1–6 del informe de arquitectura):
   - empaquetador incremental;
   - numpy en la primera etapa;
   - reranker con SDPA y lotes ordenados;
   - reformulación en paralelo con H0 y el reranker especulativo;
   - streaming.
   - Resultado: 16,7 → ≈8,8 s, con la misma salida.
2. **Higiene del corpus:**
   - resegmentar las palabras pegadas y volver a calcular los embeddings en la GPU local;
   - comprobar los pasajes truncados por el troceado (p. ej. el art. 3 de la Ley 28518);
   - añadir las fuentes que faltan si se pueden obtener por vía oficial abierta (Ley 30466, D. Leg. 822, AP 04-2023, Cas. 458-2020, doctrina penal). Sin evadir CAPTCHA.
3. **Índice estructural norma + artículo:** un mapa `(norma, número de artículo) → pasaje`, para que una referencia como «CC 927» llegue directa al artículo. Es la única vía plausible para las 11 bases que están a miles de puestos.
4. **Preparar el conjunto de desarrollo y el reservado**, y redactar el preregistro del experimento final.

### Fase 1: experimentos que deciden el diseño (≈1 día más la espera del lote; requiere autorizar gasto)

Todos sobre los 119 ítems de desarrollo, en Message Batches.

| exp. | pregunta que responde | coste estimado [E] |
|---|---|---|
| **E1** Sonnet solo con razonamiento (esfuerzo `high`; comprobar que `thinking_tokens > 0`) | ¿El −9 pp frente a los chats es falta de razonamiento? Si E1 llega al ~95 %, la palanca principal es un parámetro | ~USD 1,9 |
| **E2** Opus 5.5 solo (esfuerzo `medium`) | ¿Cuánto da un generador más fuerte a libro cerrado? | ~USD 1,9 |
| **E3** Atenex con contrato v3, Sonnet con razonamiento: `claims` (o `reasoning`) antes de `answer`; conocimiento propio permitido y marcado (`basis: pasajes \| conocimiento_propio`); nunca abstenerse de la letra; reformulación que propone artículos candidatos; sin techo, o reranker fusionado con el RRF | ¿El RAG aporta por encima de E1 cuando no castiga lo que el modelo sabe? | ~USD 5–7 |
| **E4** juez Haiku sobre las citas de norma y artículo de las 848 respuestas de los chats ya capturadas | Línea base de citas erróneas o mal fundamentadas para la afirmación de «100x» | < USD 1 |

- **Total: unos USD 10–12.** Supera el saldo de USD 8,45.
- Sin recarga caben E1 + E2 + E4 (~USD 4,8), y E3 sobre una submuestra.

### Fase 2: arquitectura ganadora (2–4 días) [E]

La forma depende de E1–E3. La hipótesis principal es una **cascada de dos canales**:
1. En t = 0, en paralelo: el canal cerrado (Sonnet con razonamiento) y el canal fundamentado (Atenex v3).
2. **Si coinciden** (84 % de los ítems en el benchmark: 178/212, con 96,1 % de acierto): se responde con las citas del canal fundamentado.
3. **Si discrepan** (16 %): un árbitro Opus 5.5 recibe la evidencia y las dos justificaciones. En esos 34 ítems los chats aciertan 31 y 30.

Estimación de exactitud: si el árbitro rinde como Claude.ai en los desacuerdos, **≈201/212 = 94,8 %** [E]. El oráculo de los dos canales es 202/212.

Para llegar al techo de 98,3 %, además:
- segunda pasada de recuperación dirigida a las alternativas en disputa, usando el índice estructural;
- cubrir los 9 errores de corpus.

Latencia: el camino común es el del canal fundamentado (≈6–9 s según el razonamiento); en desacuerdo se suman unos 5–8 s por el árbitro.

Implementación en el producto: un orquestador nuevo junto a `AnswerOrchestrator`; contrato v3 en `legal_pe.py` y en el esquema de `sentence_citation.py`; `effort` y pensamiento configurables en `anthropic_adapter.py`.

### Fase 3: que el producto sea lo que se mide (2–4 días) [E]

- Llevar al producto lo que se midió, o medir el producto tal cual:
  - BM25 real en español (Qdrant con `Modifier.IDF` o un índice propio);
  - embeddings de 768-d;
  - perfil `legal-pe` y `BGE-FT` para el corpus jurídico;
  - `effort` de la reformulación en `low`.
- Antes, aislar las pruebas: Qdrant de prueba y migración automática desactivable (pendientes del post mortem).
- Hasta que esto esté hecho, ninguna cifra de exactitud puede atribuirse al producto.

### Fase 4: demostración (2–3 días más la captura de los chats) [E]

- Preregistro, claves selladas por otro agente y prueba reservada.
- Atenex final frente a Sonnet solo, Opus solo, ChatGPT y Claude.ai, con McNemar pareado.
- Además:
  - E4 sobre la misma prueba;
  - latencia de extremo a extremo con n ≥ 50 por la ruta de producto;
  - 30–50 preguntas cronometradas a abogados peruanos (comparación de tiempo con un profesional).

**Calendario total estimado: unas 2 semanas de trabajo** [E], de las que la fase 0 no gasta nada y puede empezar ya.

### Ganancia esperada por palanca (pp sobre 424, [E] salvo indicación)

| palanca | cota superior | realista | fuente |
|---|---|---|---|
| generador con razonamiento o más fuerte | +5,7 (24 errores del generador); los chats están +8 pp sobre Sonnet solo [M] | +4 a +6 | forense §6.3; E1/E2 lo medirán |
| contrato v3 (conocimiento propio marcado, sin literalismo ni abstención) | +7,1 (oráculo ATX ∨ S0) [M] | +1,5 a +2,5 | selector exploratorio +2,4 [M] |
| sin techo o reranker fusionado | +1,7 (7 bases) [M] | +1,0 | 7/7 recuperadas sin pérdida [M] |
| índice estructural norma + artículo | +2,6 (11 bases fuera del pool) | sin estimar | sin medir; ninguna palanca probada pasa de 1/11 |
| corpus | +2,1 | +0,5 | forense §6.3 |
| resegmentación | +0,5 | +0,3 | [M] +2/−1 en las ablaciones |

**Con Sonnet sin razonamiento**, el techo realista es de 88–90 %. **Con razonamiento u Opus y la cascada**, 93–95 %. El resto, hasta el 98,3 %, exige corpus, el índice estructural y la segunda pasada.

---

## 5. Correcciones que hay que llevar al catálogo y al paper

1. «Sonnet solo tiene más puntaje»: falso sobre los mismos ítems (88,2 % frente a 87,7 %). Comparar siempre en la mitad.
2. «El límite está en la recuperación, no en el generador» (resultados/40, lectura 3; post mortem §1 y §9.2): refutado por la tabla de §1.4. 24 de los 58 errores son del generador.
3. Añadir que ninguna respuesta de Sonnet usó razonamiento (0/636). Es un factor de confusión de la comparación con los chats.
4. El 86,3 % es del arnés de investigación, no del producto (§1.5).
5. Informe de estado del arte: aplicar las 3 correcciones de [`sota/revision-fuentes.md`](sota/revision-fuentes.md):
   - ClashEval: el «más del 60 %» es solo GPT-4o con contexto falseado; Claude es el modelo menos arrastrado.
   - Primer token de Sonnet 5.5: 2,97 s en `low`, no 1,05 s.
   - Recuperación por alternativa: +0,7 a +4,8 pp, no «dos a tres veces».
   - Y la corrección conceptual de Bar Exam QA: con el pasaje base, +13 a +17 pp. La ganancia está acotada por la recuperación.

## 6. Límites de este análisis

- La base de cada error y la lista de claves discutibles son la lectura jurídica de un solo analista (un agente). Necesitan una revisión humana antes de citarlas.
- Todo lo ajustado aquí (selector, marcador de literalismo, combinación «resegmentación + sin techo», cascada) se eligió con las claves abiertas: es exploratorio.
- Los tiempos del reranker marcados † en el informe de arquitectura se midieron con la GPU compartida con otro proceso; son cotas superiores. El A/B limpio (`pipeline/bench_rerank_ab.py`) está preparado, pero sin ejecutar.
- Los costes de la fase 1 son estimaciones con un supuesto de tokens de pensamiento. Hay que medirlos en 5 ítems antes de lanzar cada lote.
