# Conjunto reservado: Atenex final frente a los modelos solos (2026-12-15)

Estado: `Verified`. Respuestas congeladas antes de leer las claves; las cifras salen de `tabla-holdout.json`.

## Qué se midió

- **Conjunto:** `exams-holdout-v1`, 1 035 ítems de 2024 (297 notariales y 738 JNJ) que nunca se usaron para diseñar
  nada. Se deduplicaron frente a los ítems de prueba y de desarrollo, y la clave estuvo sellada (modo 400, sha256
  verificado) hasta congelar todas las respuestas.
- **Puntuables:** 1 031, según el preregistro:
  - 1 030 tienen clave única;
  - en 1 la NOTA oficial acepta A o B;
  - se excluyen 2 anulados y 2 sin clave determinable.
  - El README del conjunto habla de 1 030 puntuables porque cuenta el ítem con NOTA entre los de clave nula. El
    preregistro manda contarlo.
- **Condiciones:** fijadas en `conditions.json` (sha256 `3beb516e…`) antes de enviar nada.

| Condición | Qué es |
|---|---|
| S | Sonnet 5.5 `high`, libro cerrado |
| O | Opus 5.5 `medium`, libro cerrado |
| BX | Atenex E3-BX sobre el corpus ampliado. Usa Sonnet `xhigh` con dos fuentes de evidencia: los artículos oficiales citados en la pregunta y en S, resueltos con el índice estructural v2, y 12k tokens de pasajes (BM25 + denso 768-d, RRF, reordenados con BGE-FT). Aplica el contrato v3. |
| V | Voto S + O + BX; si los tres discrepan, gana O |
| ATX | **Atenex final**: V, salvo en los ítems inciertos, donde decide la ruta profunda. Un ítem es incierto si S, O y BX no coinciden o si BX pensó 700 tokens o más. La ruta profunda es un agente Sonnet `xhigh` con las herramientas `buscar` y `articulo` sobre el corpus ampliado y un máximo de 5 llamadas. |

## Resultados (1 031 ítems pareados)

| Condición | Aciertos | Exactitud | Frente a S | Frente a O |
|---|---|---|---|---|
| S Sonnet cerrado | 811 | 78,66 % | — | −3,69 pp (p = 0,0009) |
| O Opus cerrado | 849 | 82,35 % | +3,69 pp | — |
| BX Atenex con evidencia | 843 | 81,77 % | **+3,10 pp**, IC [1,1; 5,1], 75/43, p = 0,0041 | −0,58 pp, p = 0,64 |
| V voto | 843 | 81,77 % | +3,10 pp, 50/18, p = 0,00013 | −0,58 pp, p = 0,51 |
| **ATX Atenex final** | **862** | **83,61 %** | **+4,95 pp**, IC [3,0; 7,0], 79/28, p = 8,4·10⁻⁷ | +1,26 pp, IC [−0,5; 2,9], 47/34, p = 0,18 |

- **Contraste primario** (ATX frente a S): positivo y significativo.
- **Secundarios con corrección de Holm:**
  - BX frente a S es significativo (p ajustada 0,008).
  - ATX frente a O no lo es.
- **Sensibilidad por conglomerado de caso JNJ** (683 conglomerados, 346 con más de un ítem):
  - ATX frente a S: IC [2,9; 7,0].
  - BX frente a S: IC [1,0; 5,3].
  - ATX frente a O: IC [−0,5; 3,0].
  - Las conclusiones no cambian.
- **Ruta profunda:** de los 1 031 ítems, se disparó en 319.
  - Sobre ellos subió de 194 a 213 aciertos (34 ganados, 15 perdidos).
  - Por eso ATX supera a V en 1,8 pp.
  - En el conjunto de prueba (424 ítems) la ganancia fue +3/−2. Aquí la ruta aporta claramente.

### Por familia

| Familia | n | S | O | BX | ATX |
|---|---|---|---|---|---|
| Notarial | 297 | 85,5 % | 90,2 % | 88,6 % | **93,3 %** |
| JNJ | 734 | 75,9 % | 79,2 % | 79,0 % | **79,7 %** |

- **Notarial:** ATX supera a Sonnet en 7,7 pp y a Opus en 3,0 pp, y gana en los cinco exámenes.
- **JNJ:** la ventaja sobre Opus es de 0,5 pp. En la convocatoria 001 (184 ítems), ATX acierta 150 y S, 152.
  - JNJ pide más jurisprudencia y criterio judicial, que el corpus cubre peor; se excluyeron TC y SPIJ, y el filtro
    anticontaminación descartó plenos casatorios.

## Lectura

- **Este conjunto es mucho más difícil que el de prueba.** Sonnet cerrado baja del 91,7 % al 78,7 %. Las cifras de
  ambos conjuntos no son comparables entre sí; lo comparable es la diferencia pareada.
- **Atenex final supera al modelo que usa por dentro.** La ventaja sobre Sonnet solo es de +4,95 pp (≈ 23 % menos
  errores: de 220 a 169), con p < 10⁻⁶ y sin claves vistas. Con evidencia sola (BX) sube +3,1 pp; la ruta profunda
  añade el resto.
- **Contra Opus solo, la ventaja no es demostrable.** Es +1,26 pp, no significativa. Atenex usa Opus dentro del voto,
  así que la comparación justa de producto es con el modelo más caro: ahí está a la par o algo por encima.
- **Costo:** todo el sistema cuesta USD 0,056 por pregunta a precio de lote (0,11 en tiempo real), frente a
  0,006 de Sonnet solo y 0,012 de Opus solo.
- **Latencia:** esta corrida no la mide (todo fue por lotes).
- **Lo que falta para separarse más:** sobre todo cobertura del corpus en JNJ. Faltan precedentes del TC,
  decretos de SPIJ y los plenos casatorios descartados por el filtro estricto. Le sigue la calibración de cuándo
  confiar en la ruta profunda.

## Desviaciones y límites

- **La ruta profunda corrió por lotes**, a mitad de precio: un lote por turno de conversación, con estado en disco.
  - El modelo, el esfuerzo, el sistema, las herramientas y el máximo de 5 llamadas son los preregistrados.
  - Ningún ítem necesitó el turno de cierre sin herramientas que estaba previsto por presupuesto.
  - Con eso, la latencia de la ruta no se mide.
- **El presupuesto se amplió de 50 a 60 USD** con autorización del usuario («Yes, cap 60»). Se gastaron 57,63.
- **La lectura de la clave se corrigió después de congelar.** El primer `score` falló porque `keys()` esperaba el
  campo `qid` en los ambiguos. Se corrigió según el preregistro (`official_note`) sin tocar ninguna respuesta; el
  hash de congelación se verifica en cada puntuación.
- **Una ejecución, sin repeticiones.** Entre dos ejecuciones cerradas cambia la letra en un ~4,5 % de los ítems (ver
  E3). Las pruebas pareadas recogen esa variación en el error, pero no la eliminan.
- **El disparador de la ruta profunda y el umbral de 700 tokens se eligieron en el conjunto de prueba.** Aquí se
  aplicaron sin cambios.

## Gasto (`ledger.json`)

| Partida | USD |
|---|---|
| S, lote de 1 035 | 6,5676 |
| O, lote de 1 035 | 12,5114 |
| Reformulaciones legal-pe (Sonnet `low`) | 2,4304 |
| BX, lote de 1 035 | 20,1000 |
| Ruta profunda: 320 ítems, 5 turnos | 16,0192 |
| **Total** | **57,6287** (tope 60) |

## Reproducción

```text
python3 holdout.py closed S submit|collect      # y O
python3 holdout.py rewrite submit|collect
LD_LIBRARY_PATH=… backend/.venv-context/bin/python retrieve.py --corpus …/corpus-v2.pkl --bm25 …/bm25-v2.pkl --emb …/emb-v2.npy
python3 hx.py bx build|submit|collect
python3 hx.py deep select
python3 hx.py deep batch      # reanudable: runs/DEEP/state, runs/DEEP/pending.json
python3 hx.py freeze          # freeze-answers.json + .sha256 (bc463747…)
python3 hx.py score           # tabla-holdout.json
python3 sens.py               # conglomerados, por examen y efecto de la ruta profunda
```
