# E3: RAG + razonamiento + contrato v3, sobre los 424 ítems de prueba (2026-12-15)

**Estado.** Verified. Todos los lotes volvieron completos, sin errores ni truncados:
- libro cerrado E1 212 + E1X 424 + E2 212;
- E3-BX 424;
- árbitro 27.

La puntuación usa el mismo analizador de letra que el benchmark (R1/R2 de `code/analyse.py`) y las claves de `forense/master.json`. No hubo ítems sin letra.

**Autorización.** El usuario dijo el 2026-12-15 «Amplía el presupuesto», sin cifra. El tope de E3 quedó fijado en USD 25, en `e3.py`.

**Gasto.** **USD 23,06** con la ruta profunda (§ E3 v2); **USD 18,44** hasta el árbitro, detallado en [`ledger.json`](ledger.json):

| partida | USD |
|---|---|
| borradores de desarrollo | 0,74 |
| pilotos | 1,06 |
| libro cerrado | 7,67 |
| E3-BX | 7,86 |
| árbitro | 1,11 |

Total del proyecto en la API de Claude: 103,91 (`execution-progress-v2.json`), contando los USD 4,62 de la ruta profunda.

## Diseño

Se fijó antes de ver la prueba. Parte de §4 de [`../../diagnostico-y-plan.md`](../../diagnostico-y-plan.md) y de §4 de [`../../sota/actualizacion-2026-12.md`](../../sota/actualizacion-2026-12.md).

- **Conjunto.** Los 424 ítems de prueba.
  - La configuración no se ajustó con ellos.
  - La regla de la cascada y la del voto se tomaron del informe del estado del arte, que había usado ATX como proxy en la primera mitad.
- **E1 / E1X / E2.** Libro cerrado con el mismo prompt que `SONNET-0`:
  - Sonnet 5.5 con `effort: high` / `xhigh`;
  - Opus 5.5 con `medium`.
  - E1 completa en los 424 la mitad que ya estaba medida.
- **E3-BX.** Sonnet 5.5 `xhigh`, una sola llamada:
  - **Artículos estructurales.** Las citas `(norma, artículo)` de la pregunta y del borrador E1 se extraen y se resuelven con el extractor y el índice de E4: 56 normas y 10 689 artículos. El texto oficial entra como `[aN]`, con 3,05 artículos de media; 37 ítems quedan sin ninguno.
  - **Fragmentos.** Se toman los primeros 12k tokens del paquete BGE-FT del benchmark (`[pN]`).
  - **Contrato v3** (constante `V3`):
    - la evidencia va primero y la pregunta al final;
    - el conocimiento propio está permitido y marcado `[conocimiento propio]`;
    - el texto oficial aplicable prevalece sobre el recuerdo;
    - nunca hay abstención;
    - la primera línea es «Respuesta: X».
  - E3-BX no ve la letra del borrador, solo los artículos que citó.
- **V1, cascada.** E1X ∥ E3-BX.
  - Si coinciden, esa letra.
  - Si no, decide un árbitro Opus 5.5 `high` (27 ítems, 6,4 %), que recibe la evidencia y las dos justificaciones, anónimas, en orden aleatorio y sin letra.
- **V2, voto.** Mayoría entre E1X, E2 y E3-BX; si los tres discrepan, E2.
- **Por qué `xhigh`.** En el piloto de desarrollo (10 ítems), Sonnet con evidencia y `high` pensó en 2 de 10; con `xhigh`, en 8 de 10, por el mismo coste.
  - E1X controla ese cambio: el mismo esfuerzo, sin evidencia.
  - En la prueba, E3-BX pensó en 305 de 424 ítems (p50 de 189 tokens).

## Resultados (424 ítems pareados)

Fuente: [`tabla-BX-full.json`](tabla-BX-full.json). IC 95 % por bootstrap pareado (10 000 remuestreos, semilla 20261114); McNemar exacto bilateral.

| condición | aciertos | exactitud | frente a E1 (Sonnet `high`, cerrado) | gana / pierde | p |
|---|---|---|---|---|---|
| ATX-SONNET (benchmark) | 366 | 86,3 % | −5,4 pp [−8,7; −2,1] | 14 / 37 | 0,0018 |
| E1X Sonnet `xhigh` cerrado | 388 | 91,5 % | −0,2 pp | 8 / 9 | 1,0 |
| **E1** Sonnet `high` cerrado | 389 | 91,7 % | — | — | — |
| E2 Opus `medium` cerrado | 393 | 92,7 % | +0,9 pp [−1,2; 3,1] | 13 / 9 | 0,52 |
| CHAT-CL-0 (Claude.ai) | 393 | 92,7 % | +0,9 pp | 12 / 8 | 0,50 |
| **E3-BX** RAG + razonamiento | **399** | **94,1 %** | **+2,4 pp [0,2; 4,5]** | 16 / 6 | 0,052 |
| **V1** cascada con árbitro | **400** | **94,3 %** | **+2,6 pp [0,7; 4,5]** | 14 / 3 | **0,013** |
| CHAT-GPT-0 (ChatGPT con web) | 400 | 94,3 % | +2,6 pp [0,0; 5,4] | 23 / 12 | 0,090 |
| **V2** voto E1X + E2 + E3-BX | **401** | **94,6 %** | **+2,8 pp [1,2; 4,7]** | 13 / 1 | **0,0018** |

**Otros contrastes:**

| contraste | diferencia | gana / pierde | p |
|---|---|---|---|
| E3-BX frente a E1X (mismo esfuerzo, con y sin evidencia) | +2,6 pp [0,2; 5,0] | 18 / 7 | 0,043 |
| E3-BX frente a ChatGPT | −0,2 pp | 11 / 12 | 1,0 |
| E3-BX frente a Claude.ai | +1,4 pp | 14 / 8 | 0,29 |
| V2 frente a ChatGPT | +0,2 pp | 12 / 11 | 1,0 |
| V2 frente a Claude.ai | +1,9 pp [0,5; 3,5] | 10 / 2 | 0,039 |
| V2 frente a Opus solo | +1,9 pp | 10 / 2 | 0,039 |

**Por familia** (aciertos):

| familia | n | E1 | E2 | E3-BX | V2 | ATX | GPT | CL |
|---|---|---|---|---|---|---|---|---|
| notarial | 180 | 171 | 170 | 170 | 174 | 156 | 169 | 171 |
| JNJ 2025 | 87 | 84 | 85 | 84 | 85 | 83 | 84 | 85 |
| JNJ 2024 | 157 | 134 | 138 | **145** | 142 | 127 | 147 | 137 |

**Dónde gana la evidencia.**
- En los 387 ítems con al menos un artículo estructural, E3-BX acierta 363 y E1 353.
- En los 37 sin artículos, 36 y 36.
- La ganancia se concentra en JNJ 2024 (+11 frente a E1), la familia en que el benchmark perdía más.

**Mitades.**
- Primera mitad sorteada: E1 201, E3-BX 203 y E2 204 de 212. Es la mitad fácil, con poco margen, como anticipaba la potencia calculada en el informe del estado del arte.
- Otra mitad: E1 188 y E3-BX 196 de 212.

**Estabilidad del canal cerrado.** E1 y E1X dan la misma letra en 405 de 424 ítems. Cambia en 19 (4,5 %), con la misma exactitud.
- Es una cota del ruido entre ejecuciones del mismo modelo.
- Explica que V2 varíe según qué ejecución cerrada se use: con E1 en lugar de E1X, el voto da 398, no 401.
- **Por eso la cifra robusta es la de E3-BX solo** (+2,4 / +2,6 pp frente a las dos ejecuciones cerradas). La de V2 es la mejor ejecución.

**Latencia** (pilotos por la API estándar, n = 10, desarrollo):
- E3-BX `xhigh`: entre 2,8 y 15,5 s por respuesta; la mediana, 4,8 s.
- El borrador cerrado, que es un paso previo: entre 4,6 y 11,0 s (n = 5).
- Ruta E3-BX completa: borrador + recuperación + respuesta, unos 10–20 s.
- V2 añade Opus en paralelo, que no alarga el camino crítico si se lanza junto al borrador.
- No hay medición de extremo a extremo por la ruta de producto.

## E3 v2: análisis de errores y ruta profunda (2026-12-15)

**Estado.** Verified para las cifras; **exploratorio** para el disparador, que se eligió mirando estos mismos ítems. Código: [`deep.py`](deep.py). Tabla: [`tabla-deep-full.json`](tabla-deep-full.json). Gasto: USD 4,62 (3 + 69 ítems por la API estándar con caché).

### Por qué E3 no saca más ventaja: los 25 errores de E3-BX

| patrón | ítems | lectura |
|---|---|---|
| mismo error que el borrador | 16 | los artículos se buscan a partir de lo que el modelo ya cree; la evidencia confirma la hipótesis en vez de refutarla |
| la evidencia rompe un acierto del modelo solo | 6 | el voto con los canales cerrados arregla la mayoría |
| otro error | 3 | — |

- **El artículo base estaba en la evidencia en varios de los 16** (CP 444, CP 151, CC 1972, CPP 469, CP 20, D. Leg. 1106 art. 3). El modelo lo lee bien y aun así se aparta de la clave: lo que decide es un criterio jurisprudencial o del examinador, no el texto del artículo.
- **Estructura de los tres canales (E1X, E2, E3-BX):**
  - coinciden en 384 ítems y aciertan 371;
  - discrepan en 40, donde el voto acierta 30 y el oráculo de los tres es 37.
- **De los 13 ítems en que los tres coinciden y fallan**, ChatGPT acierta 7 y Claude.ai ninguno. 3 tienen la clave discutible según el forense.
- **Señal de incertidumbre sin clave.** Entre los 384 unánimes, los 32 en que E3-BX gastó ≥ 700 tokens de pensamiento contienen 8 de los 13 errores.

### Ruta profunda

- **Disparador** (sin clave): los tres canales discrepan (40 ítems) o E3-BX pensó ≥ 700 tokens (32 ítems). Son 72 ítems (17 %), que contienen 18 de los 23 errores del voto.
- **Agente:** Sonnet 5.5 `xhigh` con dos herramientas y hasta 5 llamadas:
  - `buscar`: BM25 + denso 768-d con RRF sobre los 85 662 pasajes;
  - `articulo`: índice estructural.
  - Recibe los artículos ya localizados y los tres análisis previos, y debe verificar el punto decisivo y buscar lo que refute la respuesta más probable.
- **Regla:** en los ítems disparados vale la letra del agente; en el resto, el voto V2.

| condición (424) | aciertos | exactitud | frente a E1 | frente a ChatGPT |
|---|---|---|---|---|
| V2 voto | 401 | 94,6 % | +2,8 pp, 13/1, p = 0,0018 | +0,2 pp, p = 1,0 |
| **V3 voto + ruta profunda** | **402** | **94,8 %** | +3,1 pp [1,2; 5,0], 15/2, p = 0,0023 | +0,5 pp [−1,7; 2,6], 11/9, p = 0,82 |

- **En los 72 disparados:** el voto acertaba 54 y el agente 55. Arregla 3 y rompe 2. **No es una mejora demostrable.**
- **Uso:** 2,97 llamadas de media; latencia p50 de 17 s y p90 de 50 s; ~USD 0,064 por ítem disparado.

### Los 22 errores que quedan

- **9 no los acierta nadie** (ni ChatGPT ni Claude.ai); 5 de los 22 tienen la clave discutible según el forense.
- **9 los acierta ChatGPT con web.** El agente buscó y no encontró la fuente: en varios lo dice expresamente («las fuentes que encontré no la deciden», «no pude contrastar con el texto vigente de la Ley 26662»).
  - Falta la ejecutoria o el pleno concreto.
  - Falta la norma modificatoria: Ley 28306, D. Leg. 1384 y DS 016-2019-MIMP.
- **Conclusión.** La barrera que queda ya no es de arquitectura. Es de **cobertura del corpus** (jurisprudencia y normas modificatorias) y de **claves discutibles**. Con el corpus actual, el techo observado de Atenex en este banco es ~95 %.

## Lectura

1. **El RAG con razonamiento sí suma a un modelo que razona.** Esto contradice lo que anticipaba la literatura para modelos fuertes (DeepSeek-R1 + MedRAG).
   - Con el mismo modelo y el mismo esfuerzo, la evidencia aporta +2,6 pp (p = 0,043).
   - La clave fue traer el **artículo exacto** por número, a partir de lo que el propio modelo cree que aplica, y dejarle usar lo que sabe.
   - Con el contrato v2 y sin razonamiento, el RAG restaba (ATX, −5,4 pp).
2. **Atenex con E3 pasa de 86,3 % a 94,1–94,6 %:** +7,8 a +8,3 pp sobre el benchmark.
   - Iguala a ChatGPT con web.
   - Supera a Claude.ai y a Opus solo con el voto (+1,9 pp, p = 0,039).
3. **No es 100 % ni 100x.**
   - Quedan 23–25 errores.
   - El techo con claves discutibles ronda el 98 %.
   - Ninguna variante supera a ChatGPT de forma demostrable.
4. **Para el producto:**
   - activar el razonamiento (`xhigh` en el canal con evidencia);
   - añadir el índice estructural norma + artículo;
   - usar el contrato v3;
   - generar un borrador cerrado que proponga artículos.
   - El voto con Opus es opcional: cuesta ~USD 0,011 por pregunta y suma ~0,5 pp, dentro del ruido.

## Límites

- **Claves y ajustes.**
  - Las claves de estos 424 ítems estaban abiertas.
  - No se ajustó nada con ellos, pero el diseño (artículos estructurales, 12k, cascada y voto) sale de análisis que sí miraron errores de la primera mitad: forense, y proxy del voto en el informe del estado del arte.
  - Hace falta confirmarlo en el conjunto reservado: notarial 01-12-2024 (60) y JNJ 2024 no extraídos (88).
- **Ruido entre ejecuciones.**
  - Es una sola ejecución por condición, y la letra cambia en ~4,5 % de los ítems entre ejecuciones.
  - Las diferencias de 1–3 ítems entre E3-BX, V1, V2 y ChatGPT no significan nada.
- **Arnés, no producto.**
  - Los fragmentos son los del arnés del benchmark (BGE-FT, legal-pe), no los del producto.
  - El índice estructural es el de E4, no un componente del producto.
  - Ver [`../../producto/auditoria-producto.md`](../../producto/auditoria-producto.md) para la brecha.
- **Las citas de E3-BX aún no se han juzgado con la métrica de E4.** Su contrato permite conocimiento propio: 229 de 424 respuestas marcan alguna afirmación `[conocimiento propio]`. Su tasa de error de cita puede ser distinta del 6,0 % de ATX.

## Reproducción

```bash
cd docs/research/derecho/analisis-rag-2026-11-30/experimentos/e3
python3 e3.py build BX full              # prompts, sin API
python3 e3.py table full BX              # tabla pareada desde responses/
```

Lotes:
- borradores de desarrollo: `msgbatch_01LQJp53cUVpuhFLxhmcb6KT`;
- E1: `msgbatch_01JZ94A6GhUaWZqyxGfsrXsx`;
- E1X: `msgbatch_01QffEKfArGi2WX9nxPm1BfB`;
- E2: `msgbatch_01LHNqPf3aDtMSDtmsv3rNA2`;
- E3-BX: `msgbatch_01LNqT9B7JEHhdgxmzFefP3U`;
- árbitro: `msgbatch_01YVEdFBUpoeMAJEWFZyv6A4`.
