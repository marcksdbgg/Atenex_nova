# Informe forense del benchmark de exámenes: por qué Atenex + Sonnet acierta el 86,3 %

**Estado.** Implemented (análisis offline completo). **Sin revisión por un segundo lector**: las clasificaciones jurídicas de §1 y §3 son de un solo analista y deben contrastarse antes de citarse fuera del equipo.
**Fecha.** 2026-11-30. **Coste.** Ninguna llamada facturada a ninguna API. Solo lectura sobre `Atenex-juridico/experiments/exams-benchmark-v1/`. GPU local (BGE-FT) y `embeddinggemma` local en Ollama.
**Datos de partida.** [`../README.md`](../README.md) y [`../../resultados/40-examenes-oficiales.md`](../../resultados/40-examenes-oficiales.md).

**Convención.** Cada cifra lleva su fuente: **[M nn]** = medida por el script `nn_*.py` de esta carpeta (su `.log` contiene la salida), **[E]** = estimación, con la fórmula a la vista. Las claves del examen ya están abiertas: **toda mejora ajustada o elegida mirando estos 424 ítems es exploratoria** y solo se demuestra en un conjunto nuevo y reservado. Lo digo donde aplica.

---

## 0. Resumen

| pregunta | respuesta corta |
|---|---|
| ¿Dónde están los 58 errores? | 24 en el generador (19 con la base en el paquete, citada; 4 de criterio; 1 abstención con la base delante), 18 en la recuperación (11 base fuera del pool, 7 cortada por el reranker), 9 en el corpus, 7 en la clave oficial [M 12] |
| ¿El contrato suprime el conocimiento de Sonnet? | **Sí, como mecanismo; marginal en el neto.** 13 de los 15 ítems que Sonnet solo acierta y Atenex falla se explican por el contrato (abstención, literalismo, exigir un pasaje para afirmar) o por evidencia que arrastra. Pero la evidencia corrige a Sonnet en otros 16. Neto: +1 ítem para el RAG [M 12] |
| Techo | 417/424 = **98,3 %** con la clave oficial (7 ítems con clave discutible o defectuosa); el techo empírico de los tres sistemas juntos es 414 (97,6 %) [M 01, M 12] |
| JNJ 2024 | Casos largos (enunciado p50 151 palabras frente a 22 en notarial) y penales: el 60 % de sus errores (18/30) son de recuperación o corpus (frente al 25 % en notarial), y Sonnet solo también cae en los casos largos [M 12, M 17] |
| Ablaciones | Ninguna palanca de primera etapa mete más de 2 de las 11 bases que faltan en el pool. El reranker expulsa del paquete las 7 bases que el RRF dejaba en su top-52. Quitar el techo las recupera todas (7/7) sin perder nada en la muestra de aciertos; quitar el reranker también (7/7), pero pierde la base de 13/60 aciertos; fusionarlo con el RRF recupera 4/7 [M 13-18] |
| El −8 pp frente a ChatGPT | En la mitad con Sonnet solo, **Sonnet sin RAG está a −9,0 pp de ChatGPT y Atenex a −8,5 pp**: el hueco es del generador y del producto (GPT-6 Thinking con web), no de la falta de RAG. El RAG neto aporta +0,5 pp [M 12] |

---

## 1. Clasificación de los 58 errores

### 1.1 Cómo se fijó la base de cada error

Para cada error leí la pregunta, la clave, la respuesta de Atenex y las justificaciones de los chats que aciertan (`responses/chats/`). Con eso fijé la norma o la jurisprudencia que sostiene la clave y la busqué en los 85 662 pasajes por número de artículo y por frase clave. La búsqueda tolera palabras pegadas: quita los espacios del texto y del patrón. `11_gold_ranks_58.py` extiende `09_gold_ranks.py` de 15 a los 58 errores.

- La base se escribe como **grupos requeridos**. Un grupo es una lista de patrones (documento, regex) y se cumple con cualquier pasaje que case. Ejemplo: en M1-Q14 hacen falta el art. 384 y el art. 426 del Código Penal; son dos grupos.
- **Etapa de un ítem** = la peor etapa de sus grupos: paquete de 24k, pool cortado, en el corpus pero fuera del pool, o ausente. Es decir, la base completa tiene que llegar.
- Resultado [M 11]: 47 errores tienen una base normativa definida. De ellos, 20 tienen toda la base en el paquete, 7 la tienen en el pool pero cortada, 11 la tienen fuera del pool y 9 no la tienen en el corpus. Además hay 7 ítems con clave discutible y 4 de aplicación sin una fuente que decida.
- A nivel de pasaje: de 70 pasajes base, 41 están en el pool y 27 en el paquete de 24k [M 11]. La muestra de 15 de `gold_ranks.json` (14/30 en el pool, 7/30 en el paquete) era peor que el conjunto, como cabía esperar: se eligieron errores donde el modelo decía no tener la base.

### 1.2 Regla de decisión (excluyente; gana la primera que se cumple)

| cat. | definición operativa |
|---|---|
| **C1 clave discutible o ítem defectuoso** | Ninguno de los sistemas fuertes (GPT, Claude.ai y Sonnet solo, si respondió) elige la clave, **y** el texto de la norma la contradice o deja dos opciones igual de sostenibles. Por construcción, C1 ⊆ «fallan los tres» |
| **C2 abstención** | El extractor preregistrado no saca letra, o la letra que saca está negada en la propia respuesta (M18-Q29: «Respuesta: B no es correcta; ninguna…») |
| **C3 hueco de corpus** | La base no está en el corpus |
| **C4 fuera del pool** | La base existe, pero algún grupo requerido no tiene ningún pasaje en el pool de 100 |
| **C5 cortado** | Toda la base está en el pool, pero algún grupo queda fuera del paquete de 24k |
| **C6 en el paquete, mal leído o razonado** | Toda la base está en el paquete y la letra es otra. En 19 de 19, el modelo cita o parafrasea el pasaje base (`citation_traces`) |
| **C7 criterio del modelo pese a la evidencia** | Ítem de aplicación sin una fuente que decida. Los artículos generales están en el paquete; lo que falla es el criterio jurídico |

### 1.3 Resultado [M 12]

| cat. | n | notarial / JNJ25 / JNJ24 | GPT acierta | Claude.ai acierta | S0 acierta (en la mitad) |
|---|---|---|---|---|---|
| C1 clave discutible | 7 | 5 / 0 / 2 | 0 | 0 | 0/2 |
| C2 abstención | 7 | 2 / 1 / 4 | 7 | 6 | 3/3 |
| C3 hueco de corpus | 5 | 1 / 0 / 4 | 5 | 4 | 0/1 |
| C4 fuera del pool | 10 | 2 / 2 / 6 | 9 | 4 | 0/3 |
| C5 cortado (reranker/techo) | 6 | 2 / 0 / 4 | 5 | 4 | 1/2 |
| C6 en el paquete, mal leído | 19 | 12 / 0 / 7 | 14 | 15 | **10/12** |
| C7 criterio | 4 | 0 / 1 / 3 | 2 | 2 | 1/2 |
| **total** | **58** | 24 / 4 / 30 | 42 | 35 | 15/25 |

**Ítems por categoría** (clave → letra de Atenex; base).

- **C1** (razón en `12_classify.py`):
  - notarial-2026-11-08-Q26 (A→B): el art. 383 de la LGS sí da oposición en la escisión; es la transformación la que no la tiene.
  - notarial-2026-11-08-Q44 (B→C): B y C son ambas incorrectas (LGS 265 y 270).
  - notarial-2025-11-16-Q10 (C→E): las tres opciones describen el consorcio.
  - notarial-2025-11-16-Q34 (D→E): «todas» es imposible, porque el art. 187 hace removible al gerente en cualquier momento.
  - notarial-2025-11-16-Q56 (B→A): el art. 162 de la Constitución cubre A y B.
  - jnj-2024-conv001-P1-Q06 (D→abstención): el art. 21 de la NLPT admite prueba extemporánea.
  - jnj-2024-conv001-P1-Q22 (B→D): es error de prohibición, no de tipo (CP 14).
- **C2**:
  - notarial-2026-09-13-Q16: Ley 26662 art. 6, fuera del pool.
  - notarial-2025-11-16-Q50: art. 46, **en el paquete, p7, citado**.
  - jnj-2025-M01-Q42: Ley 30466, ausente.
  - jnj-2024-conv002-M1-Q12: negociación incompatible como delito de peligro abstracto, ausente.
  - jnj-2024-conv005-P10-Q09: D. Leg. 822, ausente.
  - jnj-2024-conv005-P10-Q12: CC 1680/1682, cortado.
  - jnj-2024-conv006-M18-Q29: Cas. 458-2020, ausente.
- **C3**:
  - notarial-2025-11-16-Q40: el delito culposo como tipo abierto.
  - jnj-2024-conv001-P1-Q33: Reglamento del Código de Ética Parlamentaria.
  - jnj-2024-conv002-M1-Q15: imputación a la víctima.
  - jnj-2024-conv002-M1-Q34: AP 04-2023/CIJ-112.
  - jnj-2024-conv006-M18-Q14: prohibición de regreso.
  - Cuatro de los cinco son doctrina o jurisprudencia penal.
- **C4**:
  - notarial-2026-11-08-Q19: CC 167/155, RRF 260–918.
  - notarial-2025-11-16-Q27: Ley 26662 art. 1 inc. 11, RRF 2 260.
  - jnj-2025-P01-Q21: DL 1106 art. 3 fuera del pool, RRF 311; la 6.ª DCTF de la Ley 28306 quedó cortada en el rango 66.
  - jnj-2025-P01-Q36: CP 386, RRF 320.
  - jnj-2024-conv001-P1-Q15: CC 927, RRF 2 255.
  - jnj-2024-conv001-P1-Q19: Código de Protección y Defensa del Consumidor, art. 50; base parcial.
  - jnj-2024-conv002-M1-Q14: el art. 384 está en el paquete y el 426 fuera del pool, RRF 1 356.
  - jnj-2024-conv002-M1-Q17: CP 20.2, RRF 427.
  - jnj-2024-conv005-P10-Q23: CP 444, RRF 114.
  - jnj-2024-conv006-M18-Q27: CPP 159, RRF 428.
- **C5** (en los seis, el rango RRF dentro del pool es ≤ 52; lo que los saca del paquete es el reranker):
  - notarial-2026-09-13-Q19: CC 1972, RRF 36 → reranker 61.
  - notarial-2025-11-16-Q22: Const. 206, versión de la Ley 31988, RRF 54 → reranker 96. La versión antigua (RRF 4) acabó en el rango 77, y el paquete solo tenía un fragmento truncado del encabezado.
  - jnj-2024-conv001-P1-Q18: CC 2014, RRF 21 → reranker 92.
  - jnj-2024-conv002-M1-Q35: AP 06-2019, «tendencia interna trascendente», RRF 21 → reranker 76.
  - jnj-2024-conv006-M18-Q13: CP 151, RRF 41 → reranker 68.
  - jnj-2024-conv006-M18-Q18: Cas. 383-2012, RRF 18 → reranker 66.
  - Nota: la abstención P10-Q12 también es de este tipo (RRF 52 → reranker 74).
- **C6**:
  - notarial-2026-11-08: Q03, Q07, Q50, Q55.
  - notarial-2026-09-13: Q11, Q12.
  - notarial-2025-11-16: Q05, Q20, Q26, Q45, Q47, Q60.
  - jnj-2024-conv001-P1-Q27; jnj-2024-conv002-M1-Q26.
  - jnj-2024-conv005-P10: Q04, Q06, Q16.
  - jnj-2024-conv006-M18: Q23, Q24.
  - Detalle de base y rango en `11_gold_ranks_58.log`.
- **C7**:
  - jnj-2025-P01-Q17: ponderación frente a mínima intervención.
  - jnj-2024-conv001-P1-Q20: *aliud pro alio*.
  - jnj-2024-conv006-M18-Q17: aplicación temporal del CPP 339.1.
  - jnj-2024-conv006-M18-Q32: reparto de roles en el peculado.

**Notas de sensibilidad** (no cambian la clasificación, pero un revisor debe verlas):

- **La evidencia contradice la clave pero algún chat acierta.**
  - notarial-2025-11-16-Q47: el paquete trae el precedente del Tribunal Registral (Res. 993-B-2008-SUNARP-TR-L). Según él, la ampliación del asiento del testamento «podrá extenderse en mérito al testimonio». Atenex lo cita y elige A. La clave, y los tres sistemas, dicen E.
  - jnj-2024-conv005-P10-Q23: según el AP 4-2011/CJ-116, que estaba en el paquete, la cuantía del art. 444 no rige para el hurto agravado por concurso de dos o más personas. Atenex razona así; solo Claude.ai elige la clave A («falta»).
  - Si un revisor pasa estos dos ítems a C1, el techo baja a 415.
- **Artefacto de salida (dentro de C6).** En notarial-2025-11-16-Q60, Atenex escribió «Respuesta: A) no; la alternativa que corresponde es D». La clave es D. El extractor preregistrado se queda con A. Es un error del generador por formato, no de conocimiento.
- **El extractor también favorece a Atenex** (`07_parser_audit.py`). Cuenta como acierto, por ejemplo, notarial-2025-11-16-Q28 («Respuesta: C no queda sustentada…») y dos respuestas que dicen no poder escribir «Respuesta: X». No se corrigen: el extractor es el preregistrado.

---

## 2. ¿Suprime el contrato el conocimiento de Sonnet? (15 + 16 ítems discordantes)

El contrato v2 (`backend/atenex_nova/application/policies/corpus_profiles/legal_pe.py`, `INSTRUCTION_V2`) pide responder «exclusivamente según los pasajes del snapshot proporcionado» y «no afirmes vigencia actual ni hechos que no se aportan». Admite `insufficiency` cuando ningún pasaje enuncia la regla. Leí la respuesta completa de Atenex, la de Sonnet solo y los pasajes citados (`citation_traces` → `owner_passage_id`) de los 31 discordantes.

### 2.1 Los 15 que Sonnet solo acierta y Atenex falla [M 12; lectura]

| ítem | cat. | mecanismo | fragmento de Atenex |
|---|---|---|---|
| notarial-2026-09-13-Q16 | C2 | **abstención por contrato** (y base fuera del pool) | «no puedo elegir con certeza una alternativa» |
| jnj-2025-M01-Q42 | C2 | **abstención por contrato** (Ley 30466 ausente del corpus; S0, GPT y CL aciertan) | «no es posible elegir una alternativa con sustento en ellos» |
| jnj-2024-conv005-P10-Q12 | C2 | **abstención por contrato** (base cortada por el reranker) | «no se puede elegir con certeza entre B y C» |
| notarial-2025-11-16-Q05 | C6 | **exige un pasaje para afirmar una ausencia**: no puede afirmar «el CP no define documento» sin texto | «los pasajes no incluyen el texto del Código Penal que permita afirmar A» |
| notarial-2026-11-08-Q07 | C6 | **literalismo**: usa la excepción de la junta especial (art. 153) para descartar la clave | «no se elige solo por la Junta General» |
| notarial-2025-11-16-Q20 | C6 | **literalismo**: descarta la responsabilidad objetiva porque el pasaje no la nombra | «C no sustentada» |
| notarial-2025-11-16-Q26 | C6 | **literalismo** con el CPC 33 delante | «Ninguna alternativa lo recoge exactamente» |
| jnj-2024-conv005-P10-Q16 | C6 | **literalismo + pasaje truncado** (art. 3 de la Ley 28518 cortado por el troceado) | «el pasaje no dice literalmente» |
| notarial-2025-11-16-Q45 | C6 | **literalismo** aplicado a la opción equivocada (CC 1343 frente a 1346) | «es incompleta e inexacta» |
| notarial-2025-11-16-Q47 | C6 | **evidencia que arrastra**: precedente registral que admite el testimonio (ver §1.3) | «el criterio registral admite que el asiento…» |
| jnj-2024-conv005-P10-Q06 | C6 | **evidencia que arrastra**: la letra del CC 481, «obligaciones a que se halle sujeto el deudor», lleva a C | «el juez puede considerar sus deudas» |
| jnj-2024-conv006-M18-Q18 | C5 | **evidencia parcial que arrastra**: el AP 02B-2023 sobre la consumación del delito ambiental lleva a «instantáneo»; la Cas. 383-2012 («permanente») quedó en el rango 66 | «Solo permiten una inferencia» |
| jnj-2025-P01-Q17 | C7 | **evidencia que arrastra**: el paquete está lleno de doctrina de última ratio (AP 07-2019) | «Los pasajes lo vinculan con el Derecho penal como último recurso» |
| notarial-2026-09-13-Q12 | C6 | razonamiento (CPC 93 cubre activo y pasivo; elige activo) | — |
| notarial-2025-11-16-Q60 | C6 | formato: la letra correcta está en el texto | «A) no; la alternativa que corresponde es D» |

### 2.2 Los 16 que Atenex acierta y Sonnet solo falla

Son, casi todos, ítems de **recuerdo exacto de una norma** que Sonnet confunde y el pasaje corrige:

- plazo de tres días del CPC 744, frente al «quinto día» que dice S0 (notarial-2026-09-13-Q33);
- Ley 26662 art. 16 inc. 4 (notarial-2026-11-08-Q10) y art. 8 (notarial-2026-11-08-Q14);
- D. Leg. 1049 art. 17, «primo hermano = cuarto grado» (notarial-2025-11-16-Q33);
- D. Leg. 1049 art. 55 y 145 (notarial-2025-11-16-Q02);
- CC 1625 sobre la donación de inmuebles (notarial-2025-11-16-Q46);
- NLPT 43 inc. 3 (jnj-2024-conv001-P1-Q07);
- TUO del D. Leg. 728, arts. 58 y 77 (notarial-2026-09-13-Q44);
- CC 950 (jnj-2024-conv001-P1-Q40);
- Sentencia Plenaria 1-2005 (jnj-2024-conv006-M18-Q26);
- CPP 201.2 (jnj-2025-P01-Q37).

Solo 2 de los 16 llevan aviso de insuficiencia, y el juez de contexto los reparte así: 6 completos, 9 parciales, 1 nulo [M 12].

### 2.3 Medida transversal del literalismo [M 12]

El script marca una respuesta de Atenex cuando contiene alguno de estos patrones: «los pasajes no enuncian / dicen / sustentan / aportan / incluyen…», «literalmente», «por descarte», «tentativa», «se infiere».

| subconjunto | respuestas con el marcador |
|---|---|
| Atenex acierta (366) | 36 % |
| Atenex falla (58) | 60 % |
| **S0 acierta y Atenex falla (15)** | **73 %** |
| Atenex acierta y S0 falla (16) | 38 % |
| mitad, ambos aciertan (171) | 37 % |

En la mitad, con el marcador Atenex acierta 69/87 y Sonnet solo 74/87. Sin el marcador, Atenex acierta 118/125 y Sonnet solo 112/125. El marcador separa justo los ítems donde la regla de «solo los pasajes» le cuesta la letra a Atenex.

### 2.4 Veredicto

**La supresión del conocimiento paramétrico está probada como mecanismo y es marginal en el neto.**

- **Probada.** 13 de los 15 ítems perdidos tienen un mecanismo atribuible al contrato o a la evidencia:
  - 3 abstenciones, que S0 y los dos chats aciertan;
  - 6 de literalismo o de exigir un pasaje para afirmar;
  - 4 de evidencia que arrastra.
  - Los otros 2 son de razonamiento y de formato.
  - Además, las 7 abstenciones de Atenex llevan todas aviso de insuficiencia, y GPT acierta las 7 [M 12].
- **Marginal en el neto.** Atenex pierde 15 ítems de 212 (7,1 pp) y gana 16 (7,5 pp). El RAG cambia *qué* ítems acierta Sonnet, no *cuántos*: +0,5 pp, IC [−4,7; +5,7] según `40-examenes-oficiales.md`.
- **Lo que sí suma, exploratorio** (reglas fijadas después de abrir las claves): un selector que use la respuesta de Atenex y caiga a Sonnet solo cuando Atenex se abstiene o muestra el marcador.
  - Con el marcador, sube de 187 a **192/212** (+2,4 pp); con la abstención, a 190/212 [M 12].
  - El oráculo ATX ∨ S0 es 202/212 (+7,1 pp).
  - El contrato «evidencia + conocimiento propio declarado» tiene, por tanto, una ganancia máxima de 7 pp en la mitad y una realista de 1,5–2,5 pp [E: entre el selector simple y la mitad del oráculo]. Hay que medirlo en un conjunto reservado.

---

## 3. Los 10 que fallan los tres sistemas [M 01, M 12]

| ítem | clave | ATX / GPT / CL (S0) | cat. | lectura |
|---|---|---|---|---|
| notarial-2026-11-08-Q26 | A | B / B / B | C1 | La LGS 383 da oposición en la escisión; la LGS no la da en la transformación. La clave parece errada |
| notarial-2026-11-08-Q44 | B | C / C / C (C) | C1 | Dos afirmaciones incorrectas (B y C). Ítem defectuoso |
| notarial-2025-11-16-Q10 | C | E / E / E | C1 | Las opciones hablan de «consorciados» en la asociación en participación |
| notarial-2025-11-16-Q34 | D | E / A / A | C1 | «Todas» es imposible: C es falsa por el art. 187 |
| notarial-2025-11-16-Q56 | B | A / A / A | C1 | El art. 162 sostiene A y B. Ambiguo |
| jnj-2024-conv001-P1-Q06 | D | — / B / C | C1 | La clave contradice el art. 21 de la NLPT |
| jnj-2024-conv001-P1-Q22 | B | D / D / D (D) | C1 | La creencia de licitud es error de prohibición |
| notarial-2026-11-08-Q03 | D | A / A / A | C6 | **Clave defendible**: CPC 190 (hechos y costumbre) + CC 2052 (prueba de la ley extranjera). Atenex tenía los dos artículos en el paquete y descartó B porque «los pasajes no mencionan el Derecho consuetudinario». Conocimiento difícil más literalismo |
| jnj-2024-conv001-P1-Q20 | D | C / C / C | C7 | **Clave defendible**: el bien entregado es otro (*aliud pro alio*), así que no procede el saneamiento por vicios ocultos. Conocimiento difícil |
| jnj-2024-conv002-M1-Q26 | B | A / A / A | C6 | **Clave defendible**: el CPP 469 exceptúa el caso en que «la acumulación resulta indispensable». El pasaje estaba en el paquete (p41) y Atenex lo citó. Razonamiento difícil |

En 8 de los 10, los tres sistemas eligen la misma letra errónea [M 12].

**Techo.**

- Con la clave oficial, el máximo alcanzable es **417/424 = 98,3 %** (se restan los 7 C1). Si un revisor añade notarial-2025-11-16-Q47 y jnj-2024-conv005-P10-Q23 (§1.3), baja a 415 (97,9 %).
- El techo empírico de «algún sistema acierta» es 414 (97,6 %).
- Un objetivo de 100 % en exactitud de letra no es alcanzable con estas claves.
- El techo realista de un Atenex con Sonnet como generador es otra cosa y se estima en §6.

---

## 4. Por qué JNJ 2024 es la peor familia (80,9 % frente a 93,6 % de GPT)

1. **Son casos largos.** El enunciado (contexto + pregunta) tiene una mediana de 151 palabras, frente a 22 en notarial y 42 en JNJ 2025. 131 de los 141 ítems del tercil más largo son de JNJ 2024 [M 17].
   - En ese tercil, Atenex acierta el 79,4 %, GPT el 92,2 % y Claude.ai el 85,8 % [M 17].
   - Dentro de JNJ 2024, los 28 ítems cortos los acierta Atenex casi todos (26/28) [M 12].
   - **Sonnet solo también cae en los casos largos**: 52/64 en la mitad, frente a 54/64 de Atenex [M 17]. Parte del déficit es de razonamiento sobre casos, no del RAG.
2. **La recuperación sufre con los relatos.**
   - El prompt de JNJ 2024 tiene una mediana de 253 palabras, frente a una reformulación de 91 [M 17].
   - La pregunta cruda recupera muy mal: en los ítems con soporte completo, el rango mediano en BM25 de la pregunta es 17, frente a 9 con la reformulación, y el 12 % de los pasajes queda por encima del rango 1 000 [M 10].
   - El soporte completo baja al 45 % (59 % en notarial) y el mejor rango del pasaje de soporte sube a 7 (4 en notarial) [M 17].
3. **El corpus tiene un hueco en la doctrina y la jurisprudencia penal.** JNJ 2024 tiene 61 ítems penales [M 17]:
   - Atenex acierta 49/61, GPT 59/61 y Claude.ai 51/61.
   - De los 9 errores por corpus (C3 + abstenciones sin base), 7 son de JNJ 2024 y casi todos penales: imputación a la víctima, prohibición de regreso, AP 04-2023, Cas. 458-2020, negociación incompatible [M 12].
4. **Composición causal.** De los 30 errores de JNJ 2024 [M 12]:
   - recuperación 11, corpus 7, generador 10, clave 2;
   - es decir, **18/30 (60 %) son recuperación o corpus**, frente a 6/24 (25 %) en notarial, donde dominan el generador (13) y las claves (5).
   - Los cuadernillos más débiles son M18 (31/40) y M1 (31/38), los dos con más preguntas penales (28 y 21).
5. **ChatGPT busca en la web en el 81 % de las preguntas de JNJ 2024** (127 de 157; `05_strata.log`) y acierta el 94,5 % de ellas. Para la doctrina y la jurisprudencia que faltan en el corpus, la web es justo lo que cierra el hueco.

---

## 5. Ablaciones offline de recuperación (sin API)

### 5.1 Montaje y controles

**Conjuntos** (fijados antes de mirar resultados; `13_ablation_first_stage.py`):

- **E** = los 38 errores con base localizada en el corpus. Se excluyen C1, C3, C7 y las abstenciones sin base. La base son los grupos requeridos de §1.
- **S** = 60 aciertos con soporte `full` del juez, sorteados con la semilla 20261130. La base son los pasajes de soporte del juez (182).
- **Sesgos opuestos:**
  - E se eligió *porque* producción falló, así que infla la ganancia de cualquier alternativa.
  - S toma su base de pasajes que el juez solo pudo ver en el paquete de producción, así que producción saca 60/60 por construcción y cualquier alternativa solo puede perder.
  - Una variante es buena si **gana en E sin perder en S**.

**Controles:**

| control | resultado |
|---|---|
| Primera etapa reproducida (variante `base` frente a `pools-test.json`) | 98/98 [M 13] |
| Orden final emulado con el código de producto (`evidence_ranking.order_by_scores` + `post_process`) frente a `ordered_top100` | 98/98 [M 14] |
| BGE-FT recalculado en la RTX 4060 (cargado como `run_atenex_exams.py`, con el mismo orden de lotes) | 5/5 ítems con max\|Δ\| = 0,0000 y orden y paquete idénticos [M 16] |
| Pares nuevos de 14, puntuados en otro orden de lote | \|Δ\| ≤ 0,05 sobre una escala de ±12 [M 14] |
| `embeddinggemma` local en Ollama frente a la caché | vectores bit a bit idénticos en 3/3 [M 13] (y 6/6 en una prueba previa) |
| Reformulaciones | solo las cacheadas |

**Aproximación del paquete.**

- El paquete de 24k se emula con los primeros N pasajes del orden final, con N = el tamaño real del paquete de ese ítem (mediana 52). Los pasajes miden como mucho 1 200 caracteres; el empaquetador real cuenta tokens.
- El paquete de 46k (sin techo) se emula con los primeros N_full pasajes (~100), es decir, todo el orden final.

### 5.2 Resultados: ítems con TODA su base presente [M 13, M 14, M 15, M 18]

| condición | E pool@100 | E paquete@24k | E paquete@46k | S paquete@24k | S paquete@46k |
|---|---|---|---|---|---|
| **producción** (4 listas, RRF, pool 100, BGE-FT, techo) | 27/38 | **20/38** | 27/38 | 60/60 | 60/60 |
| (b) sin reformulación (bm25 + denso de la pregunta) | 18 | 16 | 18 | 38 | 38 |
| (b) solo la reformulación | 29 | 23 | **29** | 56 | 57 |
| pregunta limpia (sin la plantilla) + reformulación | 27 | 20 | 27 | 54 | 57 |
| (a) por alternativa, 2 listas por opción | 18 | — | — | — | — |
| (a) por alternativa, una lista fusionada | 27 | 20 | 27 | 55 | 56 |
| (a) solo reformulación + por alternativa | 29 | 21 | 29 | 55 | 57 |
| (c) pool 200 + BGE-FT | 29 (@200) | 19 | 23 | 37 | 60 |
| (c) pool 300 + BGE-FT | 30 (@300) | 19 | 22 | 34 | 54 |
| (d) **sin reranker** (orden RRF, pool 100) | 27 | **27** | 27 | **47** | 60 |
| (d) fusión RRF(orden RRF, orden BGE-FT) | 27 | 24 | 27 | 55 | 60 |
| (d) BGE-FT con la reformulación como consulta | 27 | 26 | 27 | 46 | 60 |
| (d) BGE-FT con la pregunta limpia como consulta | 27 | 22 | 27 | 47 | 60 |
| (e) **sin techo** (producción a 46k) | 27 | — | **27** | — | **60** |
| (f) resegmentación de palabras pegadas (BM25 nuevo) + BGE-FT | 28 | 22 | **28** | 59 | **60** |

Detalle por ítem en `18_ablation_items.log`. Lectura:

1. **Primera etapa (a, b, c, f): las bases que faltan están demasiado hondo.** De los 11 errores con la base fuera del pool, ninguna variante recupera más de 1: solo «solo la reformulación» mete el CP 444 de P10-Q23 [M 18].
   - Los rangos RRF de esas bases van de 114 a 3 604 [M 11]. Las palancas probadas mueven decenas de puestos, no miles.
   - Ampliar el pool a 300 solo añade 3 ítems al pool. Esos 3 los vuelve a perder el reranker, que con más candidatos **empeora** el paquete en E (19) y en S (34).
   - **La pregunta cruda es la lista que más estorba** (b): quitarla gana 2 en E y pierde 3–4 en S. Quitar la reformulación es mucho peor: −9 en E y −22 en S.
   - **La consulta por alternativa (a) no ayuda.** Con dos listas por opción diluye el RRF (de 27 a 18 en E). Fusionada en una sola lista queda neutra.
   - **La resegmentación (f) funciona como corrección de datos, pero mueve poco.**
     - Deja en 0,0 % los pasajes con ≥3 tokens pegados (antes, 12,4 %). El rango mediano en BM25, con la reformulación, de los pasajes base de E baja de 53 a 38, y en los pasajes base pegados, de 124 a 77 [M 15].
     - Mete en el pool la Ley 26662 art. 6 de notarial-2026-09-13-Q16 (BM25 de la reformulación: de 75 a 7).
     - Gana 1–2 ítems en E y pierde 1 en S a 24k (ninguno a 46k).
     - No se re-embebió el corpus: el denso sigue con el texto pegado.
2. **El reranker (d) es el componente que expulsa las bases que el RRF ya tenía.**
   - Con el orden RRF, las 7 bases cortadas de E entran en el paquete de 24k: 7 de 7, sin perder ninguna que producción tuviera [M 18].
   - Pero en S el RRF pierde la base completa de 13/60 ítems. El BGE-FT sí aporta precisión en los aciertos.
   - La fusión RRF(RRF, BGE-FT) es un término medio: +4 en E y −5 en S.
   - Recuérdese que el BGE-FT puntúa con el **prompt tecleado entero**: plantilla, «Elige una sola alternativa…» y relatos de hasta 450 palabras, con el pasaje truncado a 1 024 tokens. Reordenar con la reformulación como consulta recupera 6 de 7, pero pierde 14 en S.
3. **El techo (e) es la palanca limpia.** Sin techo, las 7 bases cortadas entran en el paquete (27/38 en E) y S no pierde nada (60/60). Las 7 que el reranker manda más allá del puesto 52 siguen dentro de los ~100 del paquete completo.
   - Coste [E]: la entrada facturada pasa de ~32,8k a ~55k tokens por pregunta. Es decir, de USD 0,037 a ~0,059 por pregunta en batch (+60 %).
   - No se puede medir offline si 100 pasajes distraen al generador más que 52. El paquete completo tiene una mediana de 46 000 tokens, dentro de la ventana.
4. **La mejor combinación medida** es resegmentación + sin techo: +8 en E (20 → 28) y 60/60 en S. Es exploratoria: se eligió con las claves abiertas.
5. **Lo que no se pudo medir sin API.**
   - Una reformulación que *sí* proponga artículos o leyes candidatas. La plantilla `REWRITE_PROMPT` lo prohíbe en su regla 1, y los chats que aciertan los errores C4 citan casi siempre el artículo exacto (CC 927, CP 386, CP 20.2, CPP 159).
   - El efecto en la *letra* de cualquiera de estas variantes.

---

## 6. Conclusión causal cuantificada

### 6.1 Atribución de los 58 errores [M 12]

| causa | n | de qué se compone | ¿algún chat lo acierta? | S0 lo acierta (mitad) |
|---|---|---|---|---|
| **generador** (lectura/razonamiento/criterio/formato) | **24** | 19 C6 + 4 C7 + 1 abstención con la base en el paquete | 21 | 11/14 |
| **recuperación** | **18** | 10 C4 + 6 C5 + 2 abstenciones (fuera del pool / cortada) | 18 | 3/7 |
| **corpus** | **9** | 5 C3 + 4 abstenciones sin base | 9 | 1/2 |
| **clave oficial** | **7** | C1 | 0 | 0/2 |

Los errores de recuperación y de corpus son justo los que Sonnet solo tampoco sabe (4/9 en la mitad). Los del generador son los que Sonnet solo sí sabe (11/14): **son los que el RAG rompe**.

### 6.2 Qué fracción del −8 pp con los chats es del generador y qué fracción del RAG

En la mitad sorteada (n = 212), con los mismos ítems para los cuatro sistemas [M 12]:

| | aciertos | frente a ChatGPT | frente a Claude.ai |
|---|---|---|---|
| ChatGPT | 205 | — | — |
| Claude.ai | 203 | — | — |
| Atenex (Sonnet + RAG) | 187 | −8,5 pp | −7,5 pp |
| Sonnet solo | 186 | **−9,0 pp** | **−8,0 pp** |

- **Generador y producto** (Sonnet frente a GPT-6 Thinking con web, o frente a Opus 5.5): explican −9,0 pp y −8,0 pp. Es más del 100 % del hueco.
- **RAG**: +0,5 pp neto, no demostrado. Compensa un poco; no es la causa del hueco.
- En los 424 ítems, de los 42 errores de Atenex que ChatGPT acierta, 17 son del generador, 16 de recuperación y 9 de corpus [M 12]. Es decir, el RAG *podría* cerrar hasta 25 de los 34 ítems netos del hueco si recuperara y tuviera todo. Hoy no lo hace porque, en esos mismos ítems, Sonnet a libro cerrado tampoco sabe la respuesta.

### 6.3 Palancas: cota superior y estimación realista (pp sobre 424)

Supuesto de conversión **[E]**: cuando una palanca pone delante la base que faltaba, Sonnet acierta en **0,62** de los casos. Es la fracción de ítems que Sonnet solo no sabe y Atenex rescata con su evidencia: 16 de 26 en la mitad [M 01, M 12]. Para los ítems difíciles es optimista: hay 20 errores en los que la base ya estaba en el paquete y no bastó.

| palanca | errores a los que apunta | cota superior (todos se convierten) | realista | base de la estimación realista |
|---|---|---|---|---|
| **Generador más fuerte** (Opus/GPT-6 en lugar de Sonnet) | 24 del generador (+ los que el modelo sabe sin evidencia) | +5,7 pp (24/424) sobre esos errores. Medido: Claude.ai sin archivos supera a Sonnet solo en +8,0 pp en la mitad | **+4 a +6 pp** [E] | Claude.ai acierta 18/24 errores del generador [M 12]; CL − ATX = +6,4 pp en los 424 [M 01]; se supone que el RAG con Opus queda neutro, como con Sonnet |
| **Contrato «evidencia + conocimiento propio»**: no abstenerse, sin literalismo, caer al conocimiento propio cuando no hay pasaje | 15 ítems que el RAG rompe en la mitad (7 abstenciones en los 424) | +7,1 pp (oráculo ATX ∨ S0, 202/212) | **+1,5 a +2,5 pp** [E] | Selector exploratorio medido: +2,4 pp con el marcador [M 12]; necesita un conjunto reservado |
| **Quitar el techo de 24k** (o reranker fusionado con RRF) | 7 bases cortadas (6 C5 + 1 abstención) | +1,7 pp (7/424) | **+1,0 pp** [E] | 7/7 recuperadas sin pérdida en S [M 18] × 0,62 = 4,3 ítems |
| **Resegmentación del texto pegado** | errores de BM25 en textos pegados | +0,5 pp (2 bases nuevas en el paquete de 24k: notarial-2026-09-13-Q16 y jnj-2024-conv002-M1-Q35) | +0,3 pp [E] | +2 en E y −1 en S a 24k [M 18]; 2 × 0,62. Vale más como higiene de datos y de citas que como exactitud |
| **Primera etapa** (consulta sin la pregunta cruda, por alternativa, pool 200/300) | 11 bases fuera del pool (10 C4 + 1 abstención) | +2,6 pp (11/424) | **+0,1 a +0,3 pp** [E] | La mejor variante recupera 1/11 [M 18]; hace falta otra técnica (artículo candidato, búsqueda por número), no medida |
| **Corpus**: añadir Ley 30466, D. Leg. 822, Reglamento del Código de Ética, AP 04-2023, Cas. 458-2020 + doctrina penal | 9 de corpus | +2,1 pp (9/424) | **+0,5 pp** [E] | 5 fuentes identificables × 0,62 × ~0,7 de probabilidad de recuperarlas (27/38 de las bases existentes entran en el pool [M 13]) |
| **Claves** | 7 C1 | 0 (no es una palanca; fija el techo en 98,3 %) | 0 | — |

**Lectura.**

- **Con Sonnet como generador**, la suma realista de las palancas RAG es de **+2 a +4 pp**: de 86,3 % a 88–90 % [E]. No alcanza a los chats (92,7–94,3 %).
- Casi todo el hueco restante es del generador: con un modelo de la clase de Opus 5.5 o GPT-6 Thinking, el techo realista sube a **92–95 %** [E].
- Por encima de eso, lo único que queda son las 7 claves discutibles y los 3 ítems de conocimiento difícil que fallan los tres sistemas.
- Todo lo ajustado aquí (marcador, selector, combinación «resegmentación + sin techo») se eligió viendo las claves. Demostrarlo exige un conjunto nuevo y reservado. Para las ablaciones de recuperación sirve un conjunto sin claves, con la base anotada de antemano.

---

## 7. Reproducibilidad

| script | qué hace | salida |
|---|---|---|
| `11_gold_ranks_58.py` | base de los 58 errores (grupos requeridos) y su rango en cada lista y etapa | `gold58.json`, `11_gold_ranks_58.log` |
| `12_classify.py` | regla C1–C7, atribución causal, discordancias ATX/S0, marcador de literalismo, selectores, mitad frente a los chats | `classification58.json`, `12_classify.log` |
| `13_ablation_first_stage.py` | variantes de primera etapa (sin reformulación, solo reformulación, pregunta limpia, por alternativa); recall@100/200/300; embeddings locales | `ablation_pools.json`, `query-vectors-ablation.json`, `13_ablation_first_stage.log` |
| `14_rerank_ablation.py` | BGE-FT en GPU: con y sin reranker, fusión, pool 200/300, consulta del reranker, paquete 24k/46k | `rerank_ablation.json`, `rerank-ablation-scores.json`, `14_rerank_ablation.log` (~28 min en la RTX 4060) |
| `15_glue_resegment.py` | resegmentación tipo wordninja y BM25 nuevo | `15_glue_resegment.log` |
| `16_rerank_repro.py` | reproducción exacta del reranker de producción | `16_rerank_repro.log` |
| `17_family.py` | JNJ 2024: longitud, materia penal, soporte | `17_family.log` |
| `18_ablation_items.py` | qué errores recupera cada condición | `18_ablation_items.log` |

**Orden de ejecución.**

1. Cachés: `03`, `06`, `01`, `04`, `10`.
2. `11` → `12` → `13` (necesita Ollama con `embeddinggemma:bf16-stock`) → `15` → `14` y `16`, con este entorno, montado sin red desde la caché local de uv: `uv run --offline --no-project --python 3.12 --with torch --with transformers --with numpy python …`. Para que BGE-FT quepa junto a los demás procesos de la GPU, primero se descargó el modelo de Ollama.
3. `17` → `18`.

Las cachés grandes nuevas están en el `.gitignore` de la carpeta padre.

**Límites.**

- La base de cada error y la lista C1 son lectura jurídica de un solo analista.
- Los conjuntos E y S tienen sesgos opuestos (§5.1).
- El paquete se emula por número de pasajes, no por tokens.
- El denso no se recalculó tras la resegmentación.
- Ninguna ablación mide la letra, porque eso requiere el generador.
- La tasa de conversión de 0,62 es una estimación.
