# Atenex final: razonamiento, evidencia estructural y conjunto reservado de 1 031 ítems

**Pregunta.** El 40 mostró que Atenex + Sonnet (86,3 %) quedaba por debajo de los chats sin archivos.
- ¿Por qué ocurrió?
- Una vez corregida la causa, ¿mejora Atenex a los modelos solos en preguntas nuevas, nunca usadas para diseñar?

**Estado.** Verified.
- Las tres mediciones se preregistraron o se fijaron antes de abrir las claves.
- Las claves del conjunto reservado se abrieron solo después de congelar todas las respuestas con hash.

**Fecha.** 2026-12-15.

## Diseño

Tres mediciones encadenadas, todas con la API de Claude y Message Batches.

1. **Fase 1 (E1, E2, E4)** en la mitad sorteada de 212 ítems del 40, sin evidencia.
   - E1: Sonnet 5.5 con `effort: high`.
   - E2: Opus 5.5 con `effort: medium`.
   - E4: juez de citas normativas.
   - Mide cuánto del 86,3 % se debía a que el generador no razonaba.
2. **E3** en los 424 ítems del 40. Las claves ya estaban abiertas, así que esta medición es de desarrollo y no
   confirmatoria.
   - Atenex E3-BX: Sonnet `xhigh` con artículos oficiales (norma, número) citados en la pregunta y en un borrador
     cerrado, resueltos con un índice estructural, más 12k tokens de pasajes y el contrato v3.
   - Se probaron votos y una ruta profunda con agente.
3. **Conjunto reservado `exams-holdout-v1`.** Es la medición confirmatoria.
   - 1 035 ítems de 2024: 297 notariales y 738 JNJ.
   - Se deduplicaron frente a test y dev.
   - Clave sellada (modo 400, sha256).
   - Se usa el corpus ampliado con 585 documentos oficiales y 14 124 pasajes: jurisprudencia del PJ y normas
     modificatorias.
   - Las condiciones se congelaron (`conditions.json`) antes de enviar nada.

## Sistemas y configuraciones

| id | qué es |
|---|---|
| S | `claude-sonnet-5-5`, `effort: high`, libro cerrado |
| O | `claude-opus-5-5`, `effort: medium`, libro cerrado (el esfuerzo de Claude.ai en el 40) |
| BX | Atenex con evidencia, en una llamada. Sonnet `xhigh`; TEXTOS = artículos [aN] resueltos con el índice estructural a partir de las citas de la pregunta y de S (máx. 12) + pasajes [pN] BGE-FT hasta 12 000 tokens (BM25 + denso 768-d sobre pregunta y reformulación, RRF k = 60, pool 100). Contrato v3: evidencia primero, pregunta al final, conocimiento propio marcado, sin abstención. |
| V | voto S + O + BX; si los tres discrepan, O |
| ATX | **Atenex final**: V, salvo en los ítems inciertos (S, O y BX discrepan, o BX pensó ≥ 700 tokens). En esos decide la ruta profunda: un agente Sonnet `xhigh` con las herramientas `buscar` (corpus) y `articulo` (índice), máx. 5 llamadas, que recibe los análisis de S, O y BX. El disparador no usa la clave. |

## Métricas

- **Medida:** exactitud por ítem. «Sin respuesta» o una respuesta sin letra cuenta como error.
  - El extractor de la letra es el R1/R2 de `exams-benchmark-v1`.
- **Contrastes:** pareados, con McNemar exacto bilateral y bootstrap pareado de 10 000 remuestreos (semilla
  20261114).
- **Conjunto reservado:**
  - contraste primario ATX − S;
  - secundarios con Holm: BX − S y ATX − O;
  - sensibilidad con bootstrap por conglomerado de caso JNJ.

## Revisión

- **Claves selladas:** el sha256 del archivo de claves se verificó antes de abrirlo.
- **Congelación:** `freeze-answers.json` guarda el sha256 de las 3 425 respuestas, y `score` lo verifica en cada
  ejecución.
- **Gasto:** cada cifra de gasto sale del `usage` que devuelve la API (`ledger.json` de cada experimento).

## Resultados

### Fase 1: la causa del 86,3 % (212 ítems)

| condición | exactitud | frente a SONNET-0 del 40 |
|---|---|---|
| SONNET-0 (40, `effort: medium`, 0/212 con pensamiento) | 87,7 % | — |
| ATX-SONNET (40) | 88,2 % | — |
| **E1** Sonnet `high` | **94,8 %** | **+7,1 pp** [3,8; 10,8], p = 0,00027 |
| **E2** Opus `medium` | **96,2 %** | **+8,5 pp** [4,2; 13,2], p = 0,00053 |

Ninguna respuesta de Sonnet en el 40 usó razonamiento, porque `effort: medium` no lo activa en estas preguntas. Esa fue
la causa principal. A eso se sumaban un contrato que suprimía el conocimiento propio y una recuperación que expulsaba
la base en 18 de 58 errores.

### E3 (424 ítems, claves abiertas: desarrollo)

| condición | exactitud | frente a E1 (Sonnet `high`, cerrado) |
|---|---|---|
| ATX-SONNET (40) | 86,3 % | −5,4 pp, p = 0,0018 |
| E1 Sonnet `high` cerrado | 91,7 % | — |
| E2 Opus `medium` cerrado | 92,7 % | +0,9 pp, n. s. |
| E3-BX | 94,1 % | +2,4 pp [0,2; 4,5], p = 0,052 |
| V2 voto | 94,6 % | +2,8 pp [1,2; 4,7], p = 0,0018 |
| V2 + ruta profunda | 94,8 % | +3,1 pp, p = 0,0023 |
| CHAT-GPT-0 (40) | 94,3 % | +2,6 pp, p = 0,090 |

### Conjunto reservado (1 031 ítems puntuables, confirmatorio)

| condición | aciertos | exactitud | frente a S | frente a O |
|---|---|---|---|---|
| S Sonnet `high` cerrado | 811 | 78,66 % | — | −3,69 pp [−5,8; −1,6], p = 0,0009 |
| O Opus `medium` cerrado | 849 | 82,35 % | +3,69 pp | — |
| BX | 843 | 81,77 % | **+3,10 pp** [1,1; 5,1], 75/43, p = 0,0041 | −0,58 pp, p = 0,64 |
| V | 843 | 81,77 % | +3,10 pp [1,6; 4,7], p = 0,00013 | −0,58 pp, p = 0,51 |
| **ATX** | **862** | **83,61 %** | **+4,95 pp** [3,0; 7,0], 79/28, p = 8,4·10⁻⁷ | +1,26 pp [−0,5; 2,9], 47/34, p = 0,18 |

- **Holm:**
  - BX − S es significativo (p ajustada 0,008).
  - ATX − O no lo es.
- **Conglomerados** (683, de los que 346 tienen más de un ítem):
  - ATX − S [2,9; 7,0];
  - BX − S [1,0; 5,3];
  - ATX − O [−0,5; 3,0].
- **Ruta profunda:** se disparó en 319 ítems. Pasó de 194 aciertos con el voto a 213 (+34/−15).

| familia | n | S | O | BX | ATX |
|---|---|---|---|---|---|
| notarial | 297 | 85,5 % | 90,2 % | 88,6 % | **93,3 %** |
| JNJ | 734 | 75,9 % | 79,2 % | 79,0 % | **79,7 %** |

ATX gana a S y a O en los cinco exámenes notariales. En la convocatoria JNJ 001 (184 ítems) queda en 150, frente a 152
de S.

### Costo

| | USD por ítem, a precio de lote |
|---|---|
| S | 0,006 |
| O | 0,012 |
| BX, sin borrador | 0,019 |
| ATX completo | 0,056 |

ATX completo incluye S, O, la reformulación, BX y la ruta profunda en el 31 % de los ítems. En tiempo real, el costo
es el doble.

## Lectura

- **En ítems nunca vistos, Atenex mejora de forma demostrada al modelo que usa por dentro.**
  - ATX supera a Sonnet solo en +4,95 pp (23 % menos errores).
  - Solo la evidencia, en una llamada (BX), aporta +3,1 pp.
- **Frente a Opus solo, la ventaja (+1,26 pp) no es demostrable.**
  - En notarial la ventaja es clara: 93,3 % frente a 90,2 %.
  - En JNJ es casi nula: 79,7 % frente a 79,2 %.
- **El techo lo pone sobre todo la cobertura del corpus, no la arquitectura.** Faltan los precedentes del TC y los
  decretos de SPIJ, y quedaron fuera los plenos casatorios que excluyó el filtro anticontaminación estricto.
- **Este dominio es desfavorable para un RAG:** derecho público que los modelos ya conocen bien. Por eso la ganancia
  es de unos pocos puntos y no de decenas. Sobre corpus privados, que el modelo no ha visto, el aporte esperado es de
  otro orden. Está por medir (ver el plan en `analisis-rag-2026-11-30/plan-corpus-privados.md`).

## Límites

- Una sola ejecución por condición. Entre dos ejecuciones cerradas, la letra cambia en un 4,5 % de los ítems.
- El disparador de la ruta profunda y el umbral de 700 tokens se eligieron sobre E3. En el conjunto reservado se
  aplicaron sin cambios.
- La ruta profunda del conjunto reservado corrió por lotes, un lote por turno. Su latencia no se mide.
- **Latencia en E3** (pilotos, API estándar, n = 10):
  - BX: mediana de 4,8 s;
  - ruta BX completa: unos 10–20 s.
- **Producto:** P0/P1 están en `backend/`, pero estas cifras salen del arnés de investigación, no del endpoint del
  producto. Medir de extremo a extremo por la ruta de producto queda pendiente.
- Sin comparación con chats en el conjunto reservado.

## Procedencia

| artefacto | ruta | sha256 |
|---|---|---|
| Fase 1 | `docs/research/derecho/analisis-rag-2026-11-30/experimentos/README.md`, `contrastes-closed-book.json` | — |
| E3 | `…/experimentos/e3/README.md`, `tabla-BX-full.json`, `tabla-deep-full.json` | — |
| Condiciones del conjunto reservado | `…/experimentos/holdout/conditions.json` | `3beb516e0371fb5646d786f8a9406f37a6d089e9d1686c449c8a5c83b439cb41` |
| Respuestas congeladas | `…/experimentos/holdout/freeze-answers.json` | `bc463747787bed0ed68541465cfa7cab0947f2fe326ca41f7d71e9daef847fda` |
| Clave sellada | `Atenex-juridico/experiments/exams-holdout-v1/sealed-keys/holdout.key.json` | `a113d9a84cd84c14cb70bc2d3b3d62ca6db2d96ba752bc59d6aa9b6fa726aedc` |
| Preregistro del conjunto | `Atenex-juridico/experiments/exams-holdout-v1/preregistration-holdout.md` | `c1cd4f63fd91d8964f447d64b9582b7cea970254418957773415e54693998b84` |
| Tabla final | `…/experimentos/holdout/tabla-holdout.json` (gemelo: `data/41-atenex-final-razonamiento-y-holdout.json`) | — |
| Corpus ampliado | `…/corpus-ext/README.md` (datos en `Atenex-juridico/experiments/corpus-ext-2026-12/`) | — |

**Gasto en la API:**

| Medición | USD |
|---|---|
| Fase 1 | 4,30 |
| E3 | 23,06 |
| Conjunto reservado | 57,63 |
| **Total del proyecto** | **161,54** |
