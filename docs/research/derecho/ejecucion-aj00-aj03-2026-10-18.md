# Ejecución inicial AJ-00–AJ-03

Fecha: 2026-10-18. Artefactos técnicos **Implemented / Verified**; cierre de las
puertas AJ y calidad jurídica **Planned**. Esta entrega ejecuta una parte del
[plan](../../plan-atenex-juridico.md), sin convertir procesamiento en revisión.

## Resultado técnico

Se congelaron copias independientes de los 95 originales, los 95 TXT legados y los
dos catálogos: 192 archivos. Los hashes coinciden con la reconciliación previa;
los originales y los TXT legados se conservaron. El identificador completo es
`legal-cbe13bdbf4378cba6b9fa0cb074acf9956bb67a3ef4df286a73b18d4a6ef4334`.

| Entregable | Evidencia y límite |
|---|---|
| Snapshot y reanudación | Copias verificadas, identidad por contenido, publicación por rename; lock de escritor y rechazo de contaminación |
| Cobertura | 95 registros con procedencia, hashes, corte editorial declarado y casos de desarrollo relacionados; vigencia, licencias y cadenas completas pendientes |
| Ledger inicial | 6.138 páginas físicas comprobadas con `pdfinfo`; siete HTML sin páginas PDF ficticias |
| Derivados PDF | 88/88 PDF y 6.138/6.138 páginas procesadas; TXT/MD/JSON y checkpoints con anclas nuevas |
| OCR | 353 páginas: las 233 de los 14 avisos y otras 120 sin texto digital; Tesseract español, 200 dpi, un proceso a la vez |
| Derivados HTML | Siete documentos con texto, IDs de elementos cuando existen y offsets exactos del HTML; no son un DOM de navegador ni orden de lectura validado |
| Revisión visual puntual | Tres páginas inspeccionadas por el agente; detectó errores OCR y confirmó dos páginas sin texto visible; no constituye lectura integral |
| Evaluador inicial | Comprueba citas textuales, snapshots y conjuntos alternativos de evidencia; nunca calcula corrección jurídica mediante overlap |
| Pruebas técnicas | 25 pruebas pasan; Ruff limpio en los seis scripts nuevos y sus pruebas |

El [informe de los 14 documentos](extraction-run-2026-10-18.json) conserva el primer
lote de 233 páginas. El [informe completo PDF](extraction-all-pdf-2026-10-18.json)
incluye los 88 PDF. Ambos separan páginas procesadas de revisión y mantienen cero
documentos habilitados para benchmark. El
[manifiesto de ejecución](execution-manifest-2026-10-18.json) enlaza versiones,
hashes y artefactos locales. No se usaron conversores remotos ni se ejecutó un
proveedor externo de generación en Atenex; la revisión de fuentes por los agentes
GPT-6.1 es la actividad automatizada autorizada por Mark.

Los archivos voluminosos y las copias de fuentes permanecen fuera del repositorio,
en `/mnt/ssd/Investigación en Derecho/Atenex-juridico/`. No se ha conectado esta
preparación al pipeline vivo de SQL/Qdrant ni se ha iniciado Repo Context.

## Comparación preliminar de extractores

Se ejecutaron Poppler normal/layout/raw y MarkItDown 0.1.8 sobre tres documentos:
`EP-120008`, `OEA-30077` y `PJ-CIVIL-8`. Los cuatro métodos produjeron texto en el
primero y cero caracteres no blancos en los dos escaneados. Son mediciones de
funcionamiento; el número de caracteres no clasifica fidelidad.

Docling 2.117.0 está disponible en el entorno backend, pero su preflight offline
con un directorio local vacío de modelos falló explícitamente por ausencia de
`model.safetensors`. No se ejecutó una comparación de calidad con Docling ni se
descargaron sus modelos. Tampoco se ejecutó OCRmyPDF.

Tesseract 5.5.3 utilizó el recurso español de
[tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), commit
`87416418657359cb625c412a48b6e1d6d41c29bd`, conservando licencia y SHA-256.
[MarkItDown](https://github.com/microsoft/markitdown) se instaló en un entorno
separado y se conservaron sus dependencias fijadas. Los registros están en
`comparisons/smoke-2026-10-18/` y `tools/` bajo la raíz local de artefactos.

El procesamiento señaló 96 páginas vacías candidatas; solo dos se inspeccionaron
visualmente como páginas sin texto visible en esta revisión puntual. No se etiqueta
automáticamente el resto como fallo ni como blanco legítimo.

Quedan **Planned** la muestra estratificada de 60 páginas, su división por documento,
transcripciones de referencia, CER/WER, estructura de tablas/flechas y revisión de
las 6.138 páginas. Un derivado no vacío puede omitir texto o alterar números.

## Revisores automatizados autorizados por Mark

Mark indicó que los dos anotadores fueran agentes GPT-6.1 con razonamiento `ultra`.
Se lanzaron dos agentes `gpt-6.1-sol`, cada uno con rúbrica, directorio de salida y
revisión independiente de los 28 casos de desarrollo. El paquete compartido omite
respuestas candidatas, claims esperados y conjuntos requeridos de las semillas.
Incluye preguntas y anclas como ayuda de navegación; cada agente debe inspeccionar
el contexto original y puede rechazar su suficiencia.

Esta decisión sustituye la ejecución humana de esta ronda por revisión automatizada;
no atribuye a los agentes credenciales humanas. Compartir modelo y anclas introduce
errores correlacionados posibles. El coordinador debe verificar citas contra las
fuentes, comparar desacuerdos y registrar las decisiones, sin usar mayoría de modelos
como prueba de validez. Las 28 preguntas siguen siendo desarrollo: no pasan a test
reservado ni a gold humano. La [revisión automatizada](automated-review-2026-10-18.json) está **Implemented**:
ambos completaron 28 casos, coincidieron en 26 respondibles y dos insuficientes,
y el coordinador verificó 42 citas de cada uno contra las fuentes originales,
incluyendo hashes, texto, offsets cuando se declaraban y páginas PDF. No observó
desacuerdos materiales en las respuestas comparadas. Esto mide esta ronda de
preparación documental, no la calidad de Atenex ni validez jurídica externa.

La selección de referencias conserva conjuntos alternativos suficientes: por
ejemplo, una cita corroborativa no se convierte en requisito obligatorio de
recuperación. La adjudicación automatizada y sus límites están en
`review/independent-agents-2026-10-18/coordinator-review.json`. Las 28 referencias
resultantes permanecen candidatas de desarrollo, sin habilitación de benchmark.

## Reproducir

Desde la raíz del checkout, con Python 3 y Poppler/Tesseract disponibles:

```bash
LEGAL_ROOT='/mnt/ssd/Investigación en Derecho/Atenex-juridico'
LEGAL_SNAPSHOT="$LEGAL_ROOT/snapshots/legal-cbe13bdbf4378cba6b9fa0cb074acf9956bb67a3ef4df286a73b18d4a6ef4334"
python3 scripts/prepare_legal_corpus.py freeze \
  --corpus '/mnt/ssd/Investigación en Derecho/Documentos' \
  --output "$LEGAL_ROOT/snapshots"
python3 scripts/prepare_legal_corpus.py verify --snapshot "$LEGAL_SNAPSHOT"
python3 scripts/build_legal_inventory.py --snapshot "$LEGAL_SNAPSHOT" \
  --seeds docs/research/derecho/seed-cases.json --output "$LEGAL_ROOT/inventory"
python3 scripts/prepare_legal_corpus.py extract --snapshot "$LEGAL_SNAPSHOT" \
  --output "$LEGAL_ROOT/extractions" --tessdata "$LEGAL_ROOT/tools/tessdata_fast"
python3 scripts/extract_legal_html.py --snapshot "$LEGAL_SNAPSHOT" \
  --output "$LEGAL_ROOT/html-extractions"
python3 -m unittest discover -s scripts/tests -v
```

`--ids` limita documentos y `--max-pages` limita páginas nuevas por invocación.
Cambios en código/configuración originan otra identidad de extracción. Los outputs
conservan texto exacto; no se aplica normalización ni se reutilizan offsets del TXT
legado. Para consumir offsets, decodificar los bytes UTF-8 sin normalizar CRLF.
El informe puede regenerarse con `scripts/summarize_legal_extraction.py`.

El evaluador `scripts/evaluate_legal_evidence.py` acepta `--dataset`, `--runs` JSONL
y `--output`. Exige `snapshot_id`, todas las preguntas exactamente una vez y citas
con texto contenido en los spans del dataset. Su métrica primaria permanece `null`:
existencia textual y completitud estructural no prueban soporte de cada claim,
corrección jurídica ni aplicabilidad. La verificación de fuentes originales del
dataset y la adjudicación están fuera de ese prototipo.

## Puertas todavía abiertas

- AJ-00: completar dependencias por pregunta, licencias y ámbito temporal/territorial;
  congelar generadores, presupuestos y configuración experimental real.
- AJ-01: completar comparación y revisión de fidelidad, especialmente OCR, notas,
  tablas y flujogramas. Las 14 reparaciones tienen derivados, no aprobación final.
- AJ-02: además de las 28 semillas, 160 formulaciones nuevas tienen revisión
  cruzada y adjudicación automatizada; las 80 restantes están en autoría. Falta
  cerrar el piloto, agrupar dependencias y reservar un test no visto.
- AJ-03: integrar evaluación de claims, revisión de fuentes, trazas y datasets;
  el prototipo estructural no cierra la puerta completa.
- AJ-04–AJ-11: sus puertas completas continúan **Planned**. El diagnóstico dev28
  produjo 252 respuestas H0/BGE/Qwen, 108 revisadas; hay resultados de recuperación
  públicos y locales, pero ninguna conclusión confirmatoria de superioridad.
  Consultar el [registro actualizado](execution-progress-v2.json) y el
  [experimento dev28](experimento-dev28-2026-10-18.md).


## Partición prospectiva del desarrollo de 240 preguntas

Estado: **Implemented**, preparación determinista **Verified** por el coordinador;
auditoría independiente **Verified** con suplemento. Script `scripts/prepare_legal_development_split.py`.
La partición usa el grafo conservador adjudicado, con 138 componentes, y comprueba
que los componentes mecánicos y operativos también permanecen dentro de un rol.
Ordena grupos por tamaño y hash con semilla 418; asigna según déficit normalizado
respecto de proporciones 70/15/15, con desempate estable. No usa texto, etiquetas
ni resultados para seleccionar roles. Los conteos por respuesta se calculan después.

| Rol de desarrollo | Preguntas | Respondibles | Insuficientes | Ambiguas |
|---|---:|---:|---:|---:|
| Entrenamiento | 168 | 133 | 34 | 1 |
| Ajuste | 36 | 30 | 6 | 0 |
| Evaluación de futuros teachers | 36 | 29 | 6 | 1 |

Se conservan las etiquetas originales `split=development`; los roles son un
artefacto separado. Ninguna pregunta se vuelve inédita por esta división. La búsqueda
de relaciones no fue exhaustiva y no certifica independencia. La partición teacher
queda apartada del entrenamiento futuro, pero no constituye el test confirmatorio.
No se entrenó ni seleccionó un modelo en esta preparación. Las catorce pruebas
verifican determinismo, indivisibilidad, ausencia de influencia de etiquetas,
membresía de freeze, rechazo de grupos incompletos y rechazo de casos de test.

Artefactos: `experiments/pilot240-development-split-v1` bajo la raíz jurídica.
Split SHA256 `47e499eb7c3e6e281908e71f7e57506465c6c41e8456d1fb467dc88f4f143849`;
freeze `3a51059fd84dc815e6539af5f666f8862f43a108b9d19ab7d4838f6cbb0c7223`.

Preparación para recuperación híbrida del piloto **Implemented**: se reextrajeron
los cinco originales con hashes de fuente y extracción iguales, generando las
mismas 1.591 ventanas del diagnóstico BM25 previo. El proyector permite únicamente
ID y pregunta; pruebas de mutación verifican que las referencias no entran en esa
proyección. Siete pruebas pasan. La serialización usa el contrato histórico de
candidatos E0, pero posee snapshot, generación y run propios; no es una comparación
pareada con el corpus E0 anterior. Freeze de preparación:
`de8beb6d390a17f60913a8e4be9afb8b8bd6b82d6170927fbde351132c86af24`.
Dataset proyectado: `c00998c2265922c1635fdfa07df88f764bcf2de4ca793a63c766ffb3bb80f367`.
El primer lote de ocho embeddings de 768 dimensiones tomó 2,813 segundos, incluida
carga, con truncamiento desactivado; el modelo quedó descargado. Se inició la
continuación completa, reutilizando ese lote. Ranking completo y auditoría
independiente **Planned**. No hay entrenamiento ni evaluación de calidad de respuestas.


### Reproducibilidad del split y recuperación del piloto

La auditoría del split detectó que la copia congelada omitía dos dependencias
locales. El suplemento V2 conserva las cinco necesarias y ejecuta la CLI aislada;
reproduce todo el contenido salvo el mapa de código. Se mantienen 168/36/36,
138 grupos y V1 intacto. Reauditoría **Verified**: 14 pruebas, regresión que falla
con el código anterior y dos omisiones rechazadas. Freeze del suplemento
`b77ad6aaf547e64087dfd85f73e9be512847001a542ee324e9bb0a8a2a222eec`;
reauditoría `96c716b337142ead796f3bbed75255fff062476da3f0fd3880eb5fa09a808ab2`.
El coordinador verificó los 75 archivos iniciales y 108 de la reauditoría.

Recuperación completa **Verified** por el coordinador: 720 rankings para 240
preguntas y 1.591 ventanas. Reconstrucción de BM25, dense y RRF a partir de
439 cachés de embeddings; máximo error de score 1,67e-15 con tolerancia 1e-12.
Freeze `0dc9095d04818ed8c22fb00ff53c00d83cc22769d9c4e47aa56f0e6063959c9d`.
Un consumidor antiguo rechazaba 27 preguntas con empates porque usaba orden
lexicográfico de IDs; ahora exige el orden original del corpus del productor.
Los rankings permanecen intactos. Proyección V2 incorpora el cierre de ocho
dependencias y produce bytes de candidatos idénticos a V1; ocho pruebas pasan.
La ejecución real conserva su vínculo a V1, sin sustituir retrospectivamente inputs.

RRF+BGE **Verified** técnicamente: 240 rankings de los mismos pools de 100,
24.000 pares de 208–559 tokens, sin truncamiento. El coordinador verificó 494
archivos, configuración, pools, scores y desempates. Freeze
`75666936dc14f02abc91f6fea5354413d763c9eb1788afeb1492980d97731c26`.
El proceso terminó y la GPU no retiene ese modelo. Auditoría independiente de
esta cadena y comparación de evidencia empaquetada **Planned**. Estos rankings
no certifican respuestas correctas ni justifican seleccionar un modelo.

Empaquetado común del piloto **Implemented**: cuatro brazos, 240 preguntas y
3.000 tokens, con el mismo formato de fuente/hash y ventanas completas. La política
se congeló antes de medir cobertura; 960 bundles completos, replay en curso.
El evaluador exige todos los intervalos de una alternativa completa y excluye
insuficientes/ambiguas de CC/CEI. Conjunto focalizado:57 pruebas y22 subcasos pasan.
No se publican resultados de cobertura ni calidad mientras la ejecución siga abierta.

Política de empaquetado `28047c6c90106abb623a233e72a45faedd1aa50787096fa2169353b17d7924d4`
en `experiments/pilot240-common-packing-policy-v1`; evaluador congelado
`c639362f59db93087d2e8573ca230335927d848306ca625f270de7db963c5dc3`
en `experiments/pilot240-coverage-evaluator-preparation-v1`. La CLI se ejecuta
desde el código congelado. El inventario tipado vive en memoria y conserva
instrumento/validez desconocidos; esto no activa un almacén publicado ni la API.

Empaquetado técnico **Verified**:960 bundles,526,76s de empaquetado CPU, freeze
`6adb8e173f26ba9a37999a1ecf60c5d4081d0d914bce89b99badaaf8a817cb2c`.
El coordinador verificó961 archivos y el factorial; replay/cobertura en curso.

La auditoría independiente inicial detectó que execute del recuperador aceptaba
un dataset no listado en un freeze reseñado. Un fixture mock lo reproduce sin
servicios. Se exige ahora membresía y SHA antes de parsing/carga de modelo. Cuatro
mutaciones se rechazan sin output y un caso válido produce tres rankings mock;
44 pruebas focalizadas pasan. La membresía real E0 y piloto está verificada,
sin cambios de resultados. Suplemento de corrección
`a7e07de0eb3db332270fc4fcbc6d815a0b5efb1751a765a15e71bc8ca2d28678`,
reauditoría **Planned**. El código nuevo cambia el cierre transitivo; las políticas
anteriores siguen ejecutándose desde sus copias congeladas.


### Cobertura común del piloto y cierre de dos hallazgos del productor

Los 960 bundles se reprodujeron íntegramente a partir de cinco originales y el
código congelado, sin inferencia generativa. Sobre 192 preguntas respondibles:

| Recuperación | CC top-100 | CC empaquetado | CEI empaquetado |
|---|---:|---:|---:|
| BM25 | 169/192 | 122/192 | 0,755153 |
| Dense | 174/192 | 116/192 | 0,701860 |
| RRF | 180/192 | 131/192 | 0,798946 |
| RRF+BGE | 180/192 | 151/192 | 0,887984 |

BGE conserva exactamente el pool: gana cobertura completa en 21 preguntas y la
pierde en una; 130 siguen completas y 40 incompletas. Las 46 insuficientes y dos
ambiguas no reciben CC/CEI. Freeze del resultado
`4ca52bc0cad449e3bac49644a58871d811145d550e5e8d3709a8567e05f1ae4a`.
Auditoría independiente de esta medición **Verified**; no es una medida de calidad
generativa ni una selección de especialista. La serialización difiere del BM25
histórico, que se conserva y no se mezcla con esta comparación.

Auditoría de recuperación y empaquetado **Verified**: reconstrucción de 720 órdenes,
24.000 longitudes BGE y 1.591 ventanas; 16 paquetes reproducidos por implementación
independiente. Detectó F01 (dataset sin membresía obligatoria en freeze) y F02
(caché sin exigir `truncate is False`). No hubo corrupción real. Código corregido
y reauditoría **Verified**, 64 pruebas, 22 subcasos y 24 probes antes/después.
Inicial `ff6110afc1414dc1c95f58734140da5f023c98081eac71b83f30983cbeab58a3`;
reauditoría `97fedf42d51ba6e50d5a8bc3c0efafd851b1570b4d504a0fa48f4ebe0e8fd08d`.
El coordinador verificó artefactos, inputs, herramientas y enlaces de ambos freezes.
El suplemento de código corregido tiene freeze
`d106bafad26431df539149d7f71b07bece80cee4049b5c7eabf8cae22e47752d`;
los replays históricos continúan con sus versiones congeladas.


La auditoría de cobertura reprodujo los intervalos de las 960 filas y las cuatro
métricas sin discrepancias. Freeze
`463f1dd9e3c3ecab2cfdaafe43251a05d15f5afa08b1810581dcff82c23fc38d`;
el coordinador comprobó 41 artefactos, 2.025 inputs, 31 herramientas y sus enlaces.

### Observaciones y política de desarrollo para el controlador

Preparación **Implemented**: 240 observaciones, 25 campos numéricos o desconocidos.
Se usan scores y desacuerdo BM25/dense, tamaño del pool y señales sintácticas de
la pregunta. Versiones normativas, fecha resuelta, ambigüedad, referencias,
excepciones y calidad de extracción siguen `null`; hashes documentales no
sustituyen versiones jurídicas. Ningún gold ni score de reranker entra en features.
Contabilidad de recuperación queda separada del vector predictivo. Seis pruebas
y CLI aislada pasan; auditoría independiente **Verified**. Freeze
`88684d75c2b31e99d64fdaa69c1751d5cc8dd412d4890889b8b9cf555044d771`.

Antes de inferir Qwen en el piloto se congeló la selección provisional del
especialista para routing de evidencia: en las 36 preguntas de ajuste, maximizar
CC y después CEI; empate conserva BGE. No usa las 36 reservadas al teacher.
Es una política prospectiva de ajuste sobre desarrollo conocido, posterior a
observar BGE; no un test nuevo ni promoción por cobertura. Freeze
`978f84b4109587d0e757d598868ae0c0d25e6c3ffb595cd9918430e5f59b1dfe`.
Las acciones reordenan sólo el prefijo RRF de 20/50/100 y conservan el resto del
pool; KEEP no reordena. Replay BGE en ejecución, sin métricas de routing aún.
Nueve pruebas del orden de acciones y sus guardas pasan.


La auditoría de observaciones/política C reprodujo los bytes desde una CLI aislada
y pasó seis pruebas y 14 probes, sin hallazgos. Freeze
`a6d9d626230391749f78420acc917099e61d47f969defd62736f8372162c5050`;
1.723 archivos verificados por el coordinador. `feature_seconds` mide extracción
de features y excluye carga/validación; no es latencia end-to-end.

Preparación Qwen **Verified**: 240 pools idénticos byte a byte a BGE, 24.000 pares
de 340–859 tokens, sin truncamiento bajo límite 1.024. Cierre de nueve scripts y
cinco archivos del tokenizer, CLI aislada y 14 pruebas con 27 subcasos pasan.
Freeze `ebb1fa67c64ea01d83d3d4df5090fe9e374398fd61037952645255be1eecb59b`.
Ranking en ejecución; no resultados de calidad ni selección todavía.

El replay BGE V1 se interrumpió al detectar que su cierre estático incluía una
dependencia Qwen en edición, aunque esa rama no la utiliza. Se conserva el intento
parcial. V2 corre desde una copia inmutable en directorio aislado. Evaluador de
acciones preparado con greedy independiente y diez pruebas; excluye el teacher
antes de medir cobertura. Freeze de preparación
`dc19c1e7f182ee08e505dc39902dbf555c2c03a093c0451678bcd4568aac1502`.


### Rankings Qwen completos y replay de acciones BGE

Qwen **Verified**: 240 rankings y 24.000 pares, con los mismos pools que BGE,
sin truncamiento. El consumidor final volvió a comprobar preparación, fuentes,
código, tokenizer, membresía y longitudes antes de aceptar el freeze
`6d8d2b870fbae361008ae301233c2be5fc7c07095a5bba3e1497d893c95aeddb`.
El empaquetado de KEEP/20/50/100 está en ejecución desde código congelado.

Replay BGE V2 **Verified**: 960 bundles, freeze
`300a489a5a279a851795bb9394a915596eedbc02062df193b3f0e1cb372fe43c`.
La auditoría detectó dos guardas insuficientes: procedencia alternativa con dataset
idéntico y tipos numéricos/bool equivalentes aceptados en campos de enteros.
El código corregido exige la fuente original exacta y tipos canónicos. Reauditoría
**Verified**, con 26 pruebas y 30 probes antes/después, freeze
`195c51a7d56845ecc03394f3bee03254f88d22df888d2f8dc49ea96c9caaf0ef`.
No se detectó esa corrupción en los artefactos reales. Los freezes anteriores
se conservan; el nuevo evaluador usa preparación V2
`e267f1c8e20873f5f8f5782255e6d0d10098047c63630b8414348fe910f65e44`.

Evaluación BGE **Verified**: 816 filas, greedy independiente y fuentes originales
recomprobadas. Freeze
`77c2922864ea0b0840b26b379fa85eea9d46ec13b7c7e779b7cbcf54a958a8ad`.
Las 36 preguntas del teacher se excluyen antes de calcular cobertura.

| Acción | CC train (133 respondibles) | CC ajuste (30 respondibles) | CEI ajuste |
|---|---:|---:|---:|
| KEEP | 92/133 | 15/30 | 0,674365 |
| Rerank 20 | 108/133 | 17/30 | 0,727540 |
| Rerank 50 | 109/133 | 17/30 | 0,733095 |
| Rerank 100 | 110/133 | 17/30 | 0,733095 |

Los 35 casos no respondibles de train y seis de ajuste conservan CC/CEI `null`.
Son resultados de cobertura en desarrollo conocido. Reutilizar scores del top-100
para reordenar prefijos no mide latencia de inferencia corta ni ahorro monetario.
La selección provisional del especialista espera la cobertura completa de Qwen.

Controladores C-ALWAYS/RULES/LOGIT/TREES **Implemented**: diseño prospectivo
`2820305f337ce63d1d44415a024b3f6988ef2a3047af8b5ec0128b1111a0957f`,
preparación final `8c290a902bcf8a44395c78a091001c34e58a5ce320753a8f2608389ffa6e92e0`.
24 pruebas pasan, incluidos fits multiclase sintéticos y controles de separación
de roles. Ningún fit real aún; auditoría independiente **Planned**. El artefacto
exporta predicciones y receta del experimento; no constituye un modelo desplegado.


### Cobertura Qwen y primeros controladores tabulares

Qwen completó 960 bundles (`a1b989fcd2f8e575cde0ceb7ad736240a124fd5f77c2449ff246718dfee058cf`)
y 816 filas de evaluación (`c47109b4a64d102c3d72b2ae79a4652ea13dc379a13c1b8b368bca8e5d11bac2`).
El coordinador reprodujo independientemente las 1.632 coberturas BGE/Qwen usando
conjuntos de posiciones de caracteres y todas las alternativas completas.
Freeze del control `57b66a3b954e26c4c860e3c3b48eb9267a6d01fc01cdecd671191b6d313806ce`.
Esta comprobación no repitió extracción PDF ni tokenización greedy.

La selección provisional congelada elige BGE: en top-100, 17/30 cadenas completas
y CEI 0,733095 frente a 16/30 y 0,725794 de Qwen. Es selección sobre desarrollo
conocido; no demuestra superioridad jurídica o generalización.

El revisor cerró dos hallazgos tabulares: rechazar CC/CEI incompatibles y separar
intentos de fit de fits que retornan exitosamente. La integración además detectó
que el evaluador histórico serializa CC como entero exacto 0/1. El loader V3 lo
normaliza en memoria a booleano, conserva los originales y rechaza floats, otros
enteros y contradicciones. Diseño original sin cambios; 31 pruebas tabulares y
12 probes de compatibilidad pasan. Reauditoría
`345616422891ba5ac05551a1a197c692adaf28757ee6c94c3920ec77b6484eea`;
preparación V3 `be3eede17ff457bfe374017e16ba3642f2bc59d3674bf36c487ecebf96a92427`.

Ejecución tabular **Verified** por coordinador: 21/21 fits exitosos, 133 targets
train (104 KEEP, 23 profundidad 20, cinco profundidad 50 y uno profundidad 100),
35 no respondibles excluidos del fit. Ocho condiciones contando tres semillas por
familia aprendida, 204 predicciones por condición; teacher excluido. Freeze
`e2a6f9a876004789c49709adaed426831e8ac91522ac0a5a0151435a57809566`.

| Controlador | CC ajuste (30 respondibles) | CEI ajuste | Profundidad media solicitada |
|---|---:|---:|---:|
| C-ALWAYS | 17/30 | 0,733095 | 100 |
| C-RULES | 17/30 | 0,733095 | 80 |
| C-LOGIT, cada semilla | 16/30 | 0,679921 | 3 |
| C-TREES, cada semilla | 15/30 | 0,679921 | 1,333333 |

Las reglas no pierden ni ganan cadenas completas frente a ALWAYS en esas preguntas.
Logit pierde una y árboles dos, sin ganancias compensatorias. Las tres semillas
no son tres datasets independientes. Son métricas de ajuste usadas para seleccionar
hiperparámetros, no evaluación reservada. No se midieron inferencias cortas ni
ahorros monetarios; reproducción independiente del fit **Planned**.

C-EXT **Implemented** como adaptación explícita de
[LLM-Independent Adaptive RAG](https://aclanthology.org/2025.emnlp-main.439/):
seis familias sklearn y voto suave igual de las dos seleccionadas en ajuste.
Usa las 25 features comunes y cuatro acciones, con 39 fits presupuestados; no es
réplica del artículo ni incluye CatBoost. Diseño
`04b0626b743339608b831e4dbd9a18e41c4cf0fdfd3f4ab9dcbb7056e065b6ad`,
preparación corregida `1559cbffdc29f294b638b9bb0ece10a7c997f6cc54342f2b8f2156f5f70eae03`.
22 pruebas sintéticas; auditoría de código y fit real **Verified**, con el
alcance y la evidencia del apartado siguiente. Reproducción independiente de
resultados en curso.

Diseño Laya C-ZS/CAL/FT congelado antes de leer outcomes por su autor,
`5d85f724ef5ad335ef686bae0823083450a4ab840e49fc26372eb5ca1eddf1c7`.
44 archivos y 34 fuentes capturadas verificados. La implementación ZS/CAL está en
curso; ningún fit neural. Calibración externa por grupos y batch 1 de servicio;
una temperatura positiva conserva argmax y no puede atribuirse una mejora de rutas.
El ajuste sigue condicionado por selección previa del especialista en las mismas
preguntas, sin claim de validación independiente. FT y SPECIALIST-FT continúan
**Planned**, con roles y datos distintos para routing y relevancia.


### C-EXT ejecutado y pérdidas de evidencia localizadas

C-EXT-SKLEARN6 completó 39/39 fits y 612 predicciones, sin filas teacher. Las tres
semillas seleccionaron árbol de decisión de profundidad 6 y logit C=1, con voto
suave de igual peso. En los 30 casos respondibles de ajuste obtiene 16/30 cadenas
completas, CEI 0,699762 y profundidad media solicitada 4,333333. Las seis advertencias
de no convergencia corresponden a los candidatos MLP; se conservaron y ninguno de
esos candidatos integró el ensemble seleccionado. Freeze del resultado:
`b069415085e1885a123cb09a300cd68f8878cb38bbdab80acd9e6a82c60f92a6`.

La reauditoría de código corrigió el guard del presupuesto factorial y la
validación de clases antes de convertirlas a entero. El diseño permaneció
byteidéntico. Recibo `b820f3b6d921c02c5c69ce3bbfbd5c4d72212461765c3d003f963e7e18dcc5b1`,
124 archivos verificados por el coordinador, además de diez inputs y cuatro
herramientas. La verificación de los resultados y sus probabilidades se conserva
en `review/pilot240-external-fit-coordinator-verification-v1.json`.

La inspección de pérdidas frente a ALWAYS queda en
`review/pilot240-controller-chain-losses-v1.json`. Logit, árboles y EXT omiten
`pilot-batch-02::CPC-37-1` en PE-P02-A-014 al elegir KEEP. Árboles también omite
`pilot-batch-03::S357_3` en PE-P03-A-025. Las reglas conservan ambas cadenas en
este ajuste. Se identifican pasajes de referencia ausentes, sin equiparar esta
métrica a errores de respuestas generadas. No se modificaron hiperparámetros tras
examinar los casos. Ningún resultado acredita aún ahorro end-to-end, calidad
jurídica reservada ni cumplimiento de la puerta AJ-09.


### Próximo diagnóstico de respuestas del subtrack C

Preparación metodológica **Planned**: 36 preguntas de ajuste × cuatro profundidades
× tres repeticiones de generación, 432 jobs físicos. Freeze del diseño
`89a808e95a11335b9e47984f964c2a7d4e8c46343e2d0ef7931d65f7d6223dad`,
`experiments/pilot240-controller-response-design-v1`. Mantiene Qwen3-8B, prompt,
presupuesto y tokenizer del baseline anterior. Cada controlador enlazará la
respuesta de su acción fijada; las respuestas compartidas se declaran pareadas,
sin aumentar el tamaño muestral. La selección de rutas no puede consultar estas
respuestas. Incluye los seis casos no respondibles con denominador separado.

No hay runner ni generación nuevos certificados por este diseño. La preparación
de jobs verificará integridad de bundles, roles y longitud antes de ejecutar.
Este replay evalúa consecuencias documentales de la profundidad en desarrollo
conocido; no sustituye la medición online completa de las políticas ni un test
reservado. El diseño se congeló antes de observar outcomes del controlador Laya.


### Reproducción de controladores cerrada y Laya preparado

Auditoría final tabular/C-EXT **Verified**: freeze
`b7ed255460ff25cdb7e76278012be73592fd66d7a9d1d7ec44263efebac1dfe7`.
El coordinador verificó los 42 artefactos del manifiesto, 2.122 inputs y nueve
herramientas. Ambas CLIs reprodujeron sus resultados exactamente; sólo se excluyó
`created_at_utc` en tabular. Un cálculo independiente también reajustó los 60
candidatos y verificó 133 targets, 2.244 filas y 2.448 probabilidades. Sin nuevos
hallazgos. Las seis advertencias MLP permanecen registradas. Son 120 fits en la
auditoría contando reproducción y cálculo independiente, sin uso de GPU.

Laya ZS/CAL **Implemented**, preparación
`ba446e522ab28d2377150296a1aab90482d21129d7f54730fd27a540a9ee971d`: 65 tests
weight-free y 1.020 secuencias tokenizer, máximo 622 tokens y ningún truncamiento.
El coordinador verificó sus 267 archivos. Auditoría de código en curso; inferencia
del piloto **Planned**. El smoke CUDA usa exclusivamente estado y registros
sintéticos. FT se implementa en un módulo separado; no se ha entrenado Laya.


### Verificación técnica previa a inferencia Laya y respuestas C

Smoke CUDA sintético **Verified**, freeze
`e8729da8fb1b97861044964c377111dbb319178685b566c1480f45fa89e4cd13`.
Siete llamadas de predicción/logits, carga 8,051 s, total 9,644 s, pico de memoria
CUDA asignada 1.579.680.768 bytes en RTX 4060. Se comprobaron las cuatro rotaciones,
orden inverso de features, un registro de logits, un ajuste de temperatura con
12 registros sintéticos y persistencia de calibración. La temperatura sintética
alcanzó el límite inferior previsto de 0,5; se conserva ese diagnóstico. Ningún
caso ni outcome del piloto intervino; los ocho archivos originales del checkpoint
permanecieron intactos. Esto no verifica memoria ni rendimiento de backward.

Preparador y runner de respuestas C **Implemented** con 22 pruebas; ejecución
aislada desde copias congeladas **Verified** en modo inspección, sin llamadas al
generador. Jobs freeze
`e28b6a838e514aa4072d0e630c397d27074bf40109a758e1ee4f8223da0be1fb`;
runtime freeze `ff4a6c01e6859f845db146cd0f3a87f895660cd0c5844e4ccd5dac750ebc44d4`.
432 jobs, máximo 3.270 tokens de prompt; teacher y train excluidos. Conserva raw,
fallos y límites de longitud, y rechaza reanudar con identidad o contexto
alterados. Revisión independiente y generación real **Planned**.


### Laya ZS/CAL ejecutado: resultado primario y sensibilidad al orden

Auditoría prospectiva **Verified**, freeze
`9a76242bb3214620abc00524f6fb71c7ae820295313341c6f36eca022e606f34`: el coordinador
verificó 311 artefactos, 413 inputs y 55 herramientas. Reprodujo 65 tests, 52 probes,
96 casos del decoder y 1.020 secuencias tokenizer. Después se ejecutó el runner
congelado con los mismos inputs y pesos: 1.254 llamadas de predicción/logits,
34,437 s de CLI completo y returncode 0, sin stderr. Ese tiempo incluye validación,
carga, inferencia, calibración, exportación y hashes; no es latencia online.

Resultado freeze `61e05bd646b6940fe0d80bbdeeba37f5f8491930061b26ec6ad6854e56539808`.
El coordinador comprobó 408 filas ZS/CAL, 1.020 filas de robustez y 30 registros de
calibración, con targets, folds y métricas recalculados independientemente. Recibo
`403d65cec5553b6ee80f7fae3476e0dd6b4de6fab75ad5e6339c7241024883c5`. Ningún teacher
intervino. En el orden primario ambos controladores eligen KEEP en los 204 casos;
CC train 92/133 y ajuste 15/30, CEI ajuste 0,674365. La calibración conserva las
204 decisiones, como exige una temperatura escalar positiva.

| Variante fijada | Cambios de ruta frente al orden primario /204 | CC ajuste /30 | Profundidad media ajuste |
|---|---:|---:|---:|
| Orden primario | 0 | 15 | 0 |
| Rotación 1 | 4 | 15 | 0,666667 |
| Rotación 2 | 97 | 17 | 47,333333 |
| Rotación 3 | 40 | 15 | 18,666667 |
| Orden inverso de features | 0 | 15 | 0 |

No se seleccionó la rotación 2 por su resultado. La sensibilidad al orden queda
como un hallazgo del modelo bajo estas entradas. Las cifras son descriptivas de
ajuste conocido, sin inferir generalización o calidad de una respuesta jurídica.

Los tres folds externos usaron 17/21/22 casos para ajustar y 13/9/8 para evaluar,
tras excluir seis no respondibles. Las cuatro temperaturas ajustadas —tres folds
y final— alcanzaron el límite inferior predefinido T=0,5; se guardan los valores
previos al clamp. El fit final en los 30 casos reduce NLL de 0,810725 a 0,618622,
Brier de 0,412206 a 0,302928 y ECE de 0,338257 a 0,193037. Estas últimas son métricas
in-sample sobre targets de routing, no confianza jurídica. Los diagnósticos por
fold permanecen condicionados a la selección previa del especialista en todo
ajuste, por lo que no son un test independiente.

Se verificó además la recarga en un proceso nuevo, sin nuevo fit: 204 predicciones
CAL idénticas, freeze `9a04a6400b529400dd11cc629143188f7af1e4d0030a16c75d21ccaebc1808ee`.
El verificador comprueba sidecar, pesos, preguntas, folds, pins y configuración
efectiva antes de cargar; deriva una copia de la calibración que cambia únicamente
la ruta del checkpoint copiado. Los originales permanecen intactos. Es una prueba
específica de persistencia, no un consumidor general desplegado. Auditoría
independiente de los resultados reales **Planned**; FT sigue sin entrenamiento.


### Preparación FT cerrada

C-LAYA-FT **Implemented** como runner experimental separado. Preparación
`71d0490034f5f9b8ae5165b8a2b65c394cc5caa93eb763883fd3e38c876d38ed`,
1.168 archivos verificados por coordinador y 23 pruebas sintéticas. Las 168 filas
train se usaron sólo para construir items con etiquetas placeholder en memoria
durante el preflight; no son targets de entrenamiento. Se comprobaron 672
permutaciones de targets y 1.020 secuencias de entrada.

El diseño conserva ocho épocas, microbatch 2, acumulación 8 y semillas
418/419/420; encoder completo, exportación seguida de recarga para servir y
calibración externa por grupos. El runner registra forwards, ejemplos procesados,
pasos de optimizador y posibles saltos de GradScaler. FT sobre targets reales
**Planned**; smoke CUDA/backward sintético en curso y auditoría independiente de
este runner pendiente. Los archivos ZS/CAL congelados no se modificaron.

## Corrección FT y arranque de respuestas C — 2026-10-19

La auditoría FT V1 está **Verified** con F01 abierto en esa versión: freeze
`4b6a3ce5d5015513d22060aaa4bfe6c3c9b98aea67168db1b916f39139e3d8fd`.
El coordinador verificó 1.531 artefactos, 1.267 inputs y 56 herramientas. El smoke
sintético V1 conserva cinco updates de ocho oportunidades y 165 tensores cambiados,
pero falla al recargar porque el helper upstream normaliza tokenizer_config.json.
Freeze fallido preservado `5b8ace44825493a0c59b143c9285a65e71150d4bc6e9fdf4f316f89f513bacf1`.
La preparación V2 normaliza esa metadata antes de fijar hashes; core y diseño no
cambian. Reauditoría y validación del coordinador pendientes; todavía no acredita
entrenamiento del piloto.

El runner C auditado inició el factorial de 432 respuestas. Sus tres primeras
salidas pasan estructura, integridad y contexto (2.869 tokens de prompt más cuatro
del template de servicio). No tienen puntuación jurídica. El recibo local
`review/pilot240-controller-response-smoke-coordinator-v1.json` fija sus hashes.
El catálogo de revisión compara todos los pasajes y referencias con extracciones
de los cinco PDF originales: 1.591 pasajes, 370 spans y 240 casos, freeze
`7a499f5f92a1d924022efaf30cbf453a0afb62ab061809825e248f0e77366a1c`.
La primera ejecución del preparador detectó nombres distintos de los campos de
página; se corrigió la conversión conservando validación de tipos y páginas contra
los originales antes de crear el catálogo. Pasan 14 tests focalizados y Ruff.

## FT del controlador ejecutado y verificado por coordinador — 2026-10-19

F01 se cerró mediante reauditoría V2 sin pesos (25 tests y 14 probes), freeze
`8e50e5227205f2a44c130e56a633dbf6af4b20ea32e0ceac37418f19bc757e0a`;
el coordinador verificó 1.169 artefactos, 3.860 inputs y 55 herramientas. La recarga
sintética GPU del export anterior también pasó sin nuevo entrenamiento, con freeze
final `7b8f1be4b55bacb049d8b4241700b2dbd73872cd820c619a4e8bae413049e871`.
Se conservaron V1, su fallo y la normalización before/after; las guardas no cambiaron.

El run FT completo está **Implemented**, con verificaciones numéricas del coordinador
**Verified**: freeze `03b07931b8a2c4a46c315e4f34288345bdfbc2c884f7514c39f87cd5745e8a7c`,
verificación `9a5b0405476e1118a136903b9ef427adc8f8989efd792bfffee6efc7189a9768`.
Cada semilla 418/419/420 entrenó sobre los mismos 133 targets train; ocho épocas,
536 forwards y 1.064 ítems procesados. Actualizaciones AdamW: 67/69/69 de 72
oportunidades, con 5/3/3 skips de GradScaler conservados. Las tres terminaron
export, recarga y calibración. La CLI completa tardó 401,965 s, incluyendo copias,
verificaciones y evaluación; no es latencia online.

Las tres semillas usan KEEP en el orden primario y obtienen 15/30 cadenas completas
y CEI 0,674365 en ajuste respondible, frente a 17/30 de always100. Temperaturas
finales 1,000191/0,946215/0,825944, sin cambio de decisiones. Las variantes de orden
no cambian rutas en las semillas 418/419; la rotación 1 de 420 cambia dos de 204
rutas y mantiene el resultado de ajuste. No se selecciona una semilla o rotación
por desempeño. Se verificaron 1.224 filas primarias, 3.060 de sensibilidad y 90
registros de calibración. La primera ejecución del verificador independiente tenía
un corte erróneo de función al reutilizar su estructura; falló antes de escribir
artefactos. Se corrigió el lector, conservando el intento, y se repitió toda la
verificación. Auditoría independiente de resultados FT y calidad jurídica **Planned**.

El preparador de revisión C quedó auditado V4: freeze de auditoría
`9b517f377ff18fbec9e31ba7cb3403e21d1d72d8a091e3457239ce516356c0ca`,
2.652 archivos verificados por coordinador. Corrige dependencias dinámicas de tests,
retención de fallos de servicio/contexto al leer y comprobación de identidad del
generador. La guarda de reanudación del generador permanece intacta. Sus 28 tests
y 16 probes independientes pasan. Primer paquete: 12 respuestas y 5 controles reutilizados,
con contexto íntegro y configuraciones ocultas; evaluación jurídica pendiente.

La comparación CPU de tensores, igualando antes el dtype de exportación, confirma
157/160/152 tensores modificados por semilla, de ellos 126/129/121 del encoder y 31
de la cabeza. Freeze `0516c31c4e2f00d990f2a2c3bbbf90e8e43ab5afcf40441e50ff82a754e7d6d8`.
El pico real de memoria del entrenamiento no fue instrumentado; no se sustituye
por la medición del smoke sintético. La auditoría independiente ZS/CAL quedó
**Verified**, freeze `6d09dcc444689c427af875ce1a3a537f3073384834fc9f12cda0d1f08db4b08b`: 30
artefactos, 2.441 inputs y 4 herramientas verificados por coordinador; no encontró
discrepancia material en filas, calibración o recarga documentada.

## Consumidores y atribución prospectiva C — 2026-10-19

Consumidor V5 **Implemented**, auditoría independiente **Verified**: preparación
`77e6a3a997650e394b54cb82e5abb189e7a762d699c7d1ca09abe14aa495a637`,
auditoría final `7424ae2d444c8297d4d4b927530d3c6a95f2f3b4a686f4d093378f5535c51299`.
El coordinador verificó 4.527 archivos. Sus 49 pruebas y el fixture sintético
completo de 432 respuestas conservan fallos y desconocidos; se corrigieron
identidad del generador, citas de JSON legible con fallo de esquema y captura
del resolver de anclas con sus paquetes. La importación aislada sin site-packages
usa el código archivado. Esto valida el consumidor, no la calidad jurídica.

La atribución prospectiva está **Verified**, freeze
`5aeba2efd3cb1c9d58f509dbf5b01b3c2811ea80791ff2829646a070bc48d7e9`:
16 condiciones de controlador/semilla, 36 preguntas y tres repeticiones generativas
producen 1.728 asignaciones; seleccionan 279 respuestas físicas distintas de las
432 previstas. Se fijó antes de consultar anotaciones para calcular calidad.
No se selecciona la mejor semilla ni se confunde semilla de entrenamiento con
semilla de generación. Las repeticiones se promediarán dentro de pregunta y las
semillas dentro de familia. El agregador de atribución está **Implemented**, con
19 pruebas focalizadas y 11 del mapeo prospectivo; auditoría independiente y resultados completos **Planned**.

A completó los dos primeros paquetes ciegos (17 y 41 filas, incluidos cinco
controles reutilizados en cada uno). El primero tiene auditorías de fuente y
coordenadas reproducidas por el coordinador sin errores; la segunda revisión y
la adjudicación siguen en curso. No se publica una puntuación global a partir
de lotes parciales. La reproducción de auditoría usa un runtime propio que añade
el CLI de offsets al consumidor V5, freeze
`866639390fde678aeedebbd6f45a274827e7408505ced13e5a1ccdc12f19b868`.

Primer lote C adjudicado **Verified**: freeze
`fd4abae0d616641bfd837eb66cd80ac58395c639faddb53ebe4751c6d7e99ace`.
Las 12 respuestas observadas de una sola pregunta pasan la métrica primaria,
tres por profundidad. Los cinco controles reutilizados pasan sus verificaciones
y se excluyen del denominador experimental. Acuerdo primario previo: 17/17; dos
diferencias de componentes resueltas por lectura y rúbrica. Una quote que inventa
la regla opuesta se registra como error material de fundamentación, distinto
de un ID inexistente con regla correcta. La cobertura admite texto completo
incorporado en cita según la rúbrica, aunque una prosa contradictoria falle por
conclusión, error y soporte. Se conservan ambas revisiones originales.
No constituye el resultado del experimento completo.

El agregador de atribución queda congelado como **Implemented**,
`0c97f3c109e0b059cb2718ea1ebd4384fde4485fc18b3db7ecda34f12701308c`.
Revalida el experimento físico íntegro y reconstruye el mapeo desde las rutas
comprometidas antes de agregar. Sus 30 pruebas combinadas pasan desde el archivo
aislado; auditoría independiente **Planned**.

Segundo lote C adjudicado **Verified**, freeze
`b95d83bd86935043c815ccaa706f16adcc12b7a6d678205ca40fbb9bc2f04416`:
36 respuestas de tres preguntas, 16 éxitos primarios y cinco controles
reutilizados excluidos. Acuerdo primario previo 41/41; diez diferencias de
componentes resueltas explícitamente. Ocho respuestas convierten el agravio
siempre requerido por 121.2 en alternativa, aunque citan el texto correcto.
Las doce respuestas de CPC30 conservan la actuación en el día. Ninguna de las
doce respuestas sobre actor civil reúne cobertura y citas requeridas. Se
mantienen separados contenido presente, corrección y soporte; estos resultados
parciales no permiten concluir una ventaja global de controlador. Las auditorías
de ambos anotadores y coordenadas se reprodujeron sin errores.

Tercer lote C adjudicado **Verified**, freeze
`419c6ebe6d891d6e97476a4145e9541c348004b5af3a0b24304fee557c389206`:
36 respuestas de tres preguntas, 17 éxitos primarios, cinco controles excluidos
y 14 diferencias de componentes adjudicadas. Ocho conclusiones aplicadas ausentes
quedan desconocidas; seis juicios de error material quedan desconocidos por
ambigüedad entre reparto efectivo no informado y límites jurídicos sí deducibles.
No se completan importes o saldo desde el prompt. Cinco citas de CPC37.6 difieren
del raw sólo en espacios perdidos: el coordinador y ambos anotadores comprobaron
la página12 y la ocurrencia única. La sensibilidad al resolver estricto conserva
12 éxitos frente a17 con correspondencia whitespace comprobada en el original.
Los resultados no se mezclan ni se oculta esa diferencia.

Cuarto lote C adjudicado **Verified**, freeze
`9d8e3f8e9a8575259363e51088cfa12e4e21cf1b22fe1d07be2bb6d3c6cf9ce3`:
36 respuestas de tres preguntas, ningún éxito primario, cinco controles
reutilizados excluidos y 14 diferencias de componentes resueltas. Se conservan
siete soportes globales desconocidos por reservas ambiguas sobre excepciones
externas; se distinguen de cinco afirmaciones concretas de ausencia contradichas
por el artículo69 suministrado. Las respuestas sobre proceso complejo usan2/3
días sin duplicar4/6; las de detención disciplinaria omiten la relación con acciones
penales. La conclusión general correcta no basta para pasar cobertura y citas.

Resumen de costes del componente generador **Implemented**, freeze
`c35ea3283f2826db5f9ec880341918633045f177a727896c0596e974fc4809c5`.
Sus 20 pruebas focalizadas pasan desde el archivo aislado. Requiere el recibo
completo de432 y revalida cada salida contra sus jobs; conserva fallos y contadores
no disponibles como null. Separa residencia del modelo de caché de prompt,
segundos de petición y nanosegundos del servicio. No calcula ahorro de cascada ni
convierte coste monetario desconocido en cero. Auditoría independiente y cálculo
sobre la ejecución completa **Planned**.

Quinto lote C adjudicado **Verified**, freeze
`586d3a69c6d65f14ecbae702e3d8921acc23721f9caebf17f91095ba026d5830`:
36 respuestas de tres preguntas y12 éxitos primarios, todos sobre la excepción
completa de397.3; cinco controles reutilizados excluidos. Las14 conclusiones
inciertas se conservan: once formulaciones conjuntas de jueces/pena y tres
respuestas documentales incompletas sobre publicidad. Hay un soporte global
incierto. No se rellena cobertura desde condiciones no incorporadas; tampoco se
confunde omisión con falsedad o falta de soporte de lo efectivamente afirmado.
Las auditorías de41 filas,66 citas y58 coordenadas se reprodujeron sin errores.

Auditoría independiente de los resultados reales C-LAYA-FT **Verified**, freeze
`0b07e81d82e73b17a36d14ea241fe1db3396c712bd756c87156d6f71f43f1ce3`.
El coordinador verificó64 artefactos,3.360 entradas y17 herramientas contra sus
hashes. Recálculo independiente de1.224 filas primarias,3.060 de sensibilidad y90
registros de calibración, con diferencia máxima1,11e-16;24 comprobaciones propias
pasan. Se preservan205 retornos AdamW de216 oportunidades y11 saltos,246 valores
primarios desconocidos de cobertura y KEEP_0 en todas las decisiones primarias.
No se encontró inconsistencia material. La recarga externa del calibrador sigue
**Planned**; pico de memoria del entrenamiento real desconocido.

Preparación de candidatos de supervisión R **Implemented**, versión3, freeze de
código `80ff684f8b2bb649d5964278db06ff748ec22b593d0252d1576ecce07f17a061`;
24 pruebas pasan. La ejecución produce222 pares pregunta/pasaje de111 preguntas
train, freeze `2842d1c08062755b3b6cdc2695102c332916154a4ac8a2c3559f87469cd3dd00`.
El coordinador reprodujo la selección de forma independiente y verificó138
entradas, freeze `f444ba23e1bbfe7ebd2c0798b90a04df4d5b8f772ece7938b2e25c649c43d011`.
Se unen referencias declaradas, alternativas, claims y contexto adicional. Una
ventana contiene un span completo y la otra no solapa referencias; ninguna tiene
etiqueta jurídica automática.22 preguntas elegibles no tienen ventana que
contenga un span completo en top100 y quedan excluidas con motivo. Es una muestra
condicionada por recuperación y segmentación, no cobertura de todos los casos
train ni negativos exhaustivos. Ambos futuros modelos recibirán las mismas
etiquetas tras revisión doble y adjudicación; aún no se ha entrenado ranking.
Las preparaciones1/2 se conservan como **Historical** con fallos antes de escribir
candidatos: versión redundante ausente en spans antiguos y referencias ubicadas
en alternativas/claims. La3 usa identidad de bytes para la edición y la unión
explícita de referencias. Esto no certifica vigencia normativa.

La generación C sufrió una interrupción con exit143 tras365 salidas guardadas.
Causa desconocida; se preservó inventario de hashes y se reanudó el mismo código
congelado, verificando cada salida previa. El intento inicial de prepararC11 se
detuvo por una respuesta aún ausente y su recibo se conserva; el segundo intento
completó36 respuestas y cinco controles. Ningún resultado parcial se completó
por inferencia ni se sustituyeron archivos existentes.

La auditoría de consumidoresV1 detectó dos defectos: el resumen de costes no
reconstruía la identidad completa del manifiesto y la atribución permitía alias
float/int en semillas. V1 queda **Historical**, con hallazgos conservados en
`2dc29a5bbeab34431c6439f93e6153d8a46199ddb1a98ef20f89fd8b472723ff`.
CostesV2 reconstruye protocolo/cierre y valida generador por fila; sus27 pruebas
pasan, freeze `86f9f997c2bd6b5ed80f020fbc01700111b0043d4aa0a841e5f19f0d4e203733`.
AtribuciónV2 compara serialización canónica y exige tipos exactos;34 pruebas
combinadas pasan, freeze `55f81db7da92407c16fcb4c9ae9a16082db6785cd2d2d7a03f14c73ffd2d5607`.
Reauditoría independiente V2 **Verified**, freeze
`acad09dc8108e9ea3d4b78b81653d188d2d8e776e0b6c6f4f542fa3002b3e935`:154
pruebas,50 comprobaciones con fracciones y27 mutaciones adversariales rechazadas.
El coordinador verificó1.002 artefactos,78 entradas y74 herramientas. No se calculó
resultado real con las versiones V1 afectadas.

Generación física C completa **Verified**:432 salidas técnicamente completas,36
preguntas y tres repeticiones por profundidad. Recibo
`168e45a80b2fe443e46a26c3a953ffd4cdd1a31afdfaba150538949674d0c8cd`;
verificación de continuidad `d5324c7831e5ab77b2172a9568f6445e71b8d23a2fb0be9ea03bba8756bd353d`.
Las365 salidas previas permanecen byte a byte;67 se guardaron tras reanudar. El
modelo fue descargado de Ollama al terminar. El total de intentos interrumpidos
sin persistir y su coste permanecen desconocidos.

Medición del componente generador **Verified**, freeze
`4018b8eb1537b505430c37a43fa0ba1beedcbf7d3e88e3bf7485412a657fde40`:
432 peticiones guardadas, mediana11,3897s y p95 17,8988s; suma de tiempos de petición
5.027,8942s, que no equivale a tiempo transcurrido del experimento. Cuatro cargas
frías y428 peticiones con modelo residente;1.301.580 tokens de prompt reportados,
1.014.392 de caché y129.120 generados. Coste monetario desconocido para las432;
no se infiere ahorro de controlador ni latencia end-to-end. La revisión jurídica
permanece incompleta: C01–05 adjudicados,156 respuestas de13 preguntas; todos los
paquetes hastaC13 están preparados y tienen lectura previa del coordinador.

Recarga de calibradores FT en proceso nuevo **Verified**, freeze
`52ae221962d31258afac272291008e9ba871b650127b57185d4c2bb6f50ab807`.
Se verifican exportaciones y sidecars antes de reubicar únicamente el path del
modelo en copias derivadas;612 predicciones reproducidas exactamente,204 por
semilla. Cero fits nuevos y cero fallback CPU. CUDA FP16 eager, pico allocated
máximo1.586.072.064 bytes y reserved1.614.807.040 bytes durante esta verificación;
no son picos del entrenamiento original. El CLI tardó86,0744s, incluyendo
validaciones/copias/carga; no es latencia online de respuesta.

Preparación R versión4 **Implemented**, freeze de código
`a68e68d1a8766d11e2ef09960d93fa9162f06a6981b2574a42af00431f2bfcfe` y candidatos
`90a97cd36b33efca44a4125329e571d294b4360135d467a7a6197c78d61f6af5`.
Aclara el alcance de lectura del manifiesto: se parsean datasets completos de
desarrollo para comprobar identidades/preguntas y se verifican hashes del archivo
retrieval; sólo se parsean rankings elegibles train para seleccionar candidatos.
No se seleccionan ni etiquetan ejemplos de ajuste/teacher. Packet y clave son
idénticos aV3;24 pruebas pasan. V3 se conserva como **Historical** por redacción
ambigua de metadatos, sin cambio en candidatos ni etiquetas. Auditoría independiente
y anotación de relevancia continúan **Planned**.

Sexto lote C adjudicado **Verified**, freeze
`f4741b0d1c77236f36fea11aac437f0cd0c6756cfd4d878b2c1cbf6e6beecb89`:
36 respuestas de tres preguntas, dos éxitos en la misma pregunta de insuficiencia
sobre doctrina jurisprudencial, cinco controles excluidos y nueve discrepancias
de componentes/citas resueltas. Las doce sobre constitución arbitral afirman
suficiente el nombramiento sin aceptación; ninguna completa las cuatro condiciones.
Las doce sobre cierre de juicio omiten reingreso al cesar la causa. Se distingue
el soporte de una limitación fáctica expresa de omitir una regla requerida; en el
control de quote inventada se corrige explícitamente el error material coincidente
de ambos revisores. El acuerdo no se trata como prueba automática de corrección.
Van192 respuestas de16 preguntas adjudicadas; resultado global aún **Planned**.

Consumidor de supervisión de relevancia R **Implemented**, freeze
`4f4aba8111f3999f06be676102436d4b098f1aab50b3033749cb7a13f4d29178`.
38 pruebas propias y24 del preparador pasan desde código aislado. Verifica todos
los IDs, lectura declarada, anclas exactas dentro del candidato, etiquetas enteras
0/1/null y decisión explícita para cada par. No permite cambiar identidades al
adjudicar ni convierte desconocidos en negativos. El export compartido para ambos
modelos contiene sólo pregunta/pasaje/etiqueta e identidad, sin respuesta de
referencia ni justificaciones como features. Aún no contiene etiquetas reales:
auditoría independiente y revisión semántica **Planned**.

El coordinador recalculó directamente de las432 salidas los contadores y tiempos
de generación, sin importar el resumidor:441 comparaciones en siete grupos,
percentiles con aritmética de fracciones y coste desconocido conservado. Freeze
`576559c92069c337be81d6597771d354c22988cef2d880cf2811563a0c2dc073`,
**Verified** para aritmética de peticiones persistidas, sin cerrar coste global
de intentos interrumpidos ni calidad jurídica.

Jina sobre el piloto ampliado **Implemented**, preparación
`1b9673ef086bdc67e60819748aa037a3e97164caf1605149f3eed61cd979b4d9`.
Se conserva el productor ya ejercitado en dev28 y el checkpoint fijado. Selección
prospectiva de204 preguntas train/ajuste,20.400 pares por orden, sin preguntas del
teacher. Mismos pools RRF y pasajes que BGE/Qwen; el subconjunto recibe identidad
propia. Preflight normal/invertido:2.092 ventanas por orden, máximo4.096/4.094
tokens y diez documentos, sin truncamiento ni sanitización de tokens presentes
en texto fuente.25 pruebas aisladas pasan. Inferencia normal en ejecución;
invertida, validación independiente y calidad permanecen **Planned**. Revertir el
pool cambia composición de ventanas y posición; no aísla sólo posición.


Lotes séptimo y octavo C adjudicados **Verified**, freezes
`14ab25837fdedccf4a7fedf614abad60346688df1568d1cfd8f76a35d6874bf8` y
`1e8b1feb641369798e454848c46b9c8c3844488b56e8fff6c2ca3370a0c3af5a`.
Cada uno conserva36 salidas de tres preguntas y excluye cinco controles reutilizados;
18 y seis discrepancias de componentes/citas resueltas. Ninguno obtiene éxito
primario observado. C07 mantiene tres juicios desconocidos por ambigüedad de fase
de recusación; no son tres errores imputados. C08 separa eficacia de fondo y
cosa juzgada, y conserva las condiciones completas como requisitos compuestos.
Van264 respuestas de22 preguntas adjudicadas; agregado global **Planned**.
Las auditorías de entregas A07/A08 y B11 comprobaron freezes, citas y coordenadas
sin errores. Durante B12 se detectó una copia de entrada anterior arrastrada con
herramientas: paquete padre intacto, ninguna anotación emitida con esa copia y
lectura reiniciada tras verificar el pin después de copiar. El incidente rechazado
se conserva en la entrega B; no cuenta como lectura válida de C12.

Tokenización previa de candidatos R **Verified**, freeze
`0e7a4da1aaae81dbc359cecebe1b6a95e0d96a5ac201514dafc1ab23c8d362db`:
222 pares train, máximo584 tokens Laya y422 BGE, sin truncamiento de texto,
instrucción u opciones. No se cargaron pesos ni inicializó CUDA; no se leyeron
etiquetas reales. El intento V1 falló por ruta de importación del wrapper y se
conserva **Historical**. La inspección de cabeceras de pesos da un escenario
analítico de9.084.092.432 bytes para BGE si todo elemento flotante almacenado fuese
parámetro independiente con parámetro, gradiente y dos momentos Adam FP32; supera
los8.188MiB de capacidad nominal observada antes de activaciones. No es un pico
medido ni fallo de entrenamiento. Precisión, optimizador y presupuesto quedan
**Planned**, sin escogerlos a partir de resultados de calidad futuros.

Orden normal Jina204 **Verified**, freeze
`1244ec6f6d5ac87f384c620d4e6a2e433ffcf238efd915448557cfb3c47235ea`:
204 rankings completos,20.400 puntuaciones, sin truncamiento y con hashes revalidados.
El orden invertido está en ejecución con idéntica preparación. Auditoría independiente,
packing y evaluación de calidad ampliada **Planned**.


Lotes C09/C10 adjudicados **Verified**, freezes
`1ce503bcf72c06cd5297e19aaa68d580f28b5579d304ebdcff6ea991454b843e` y
`79a1d594dab47a48d33cb825bfd9a1d71913756f0329d2263892eec7f587a8ce`.
Cada uno conserva36 salidas de tres preguntas, cinco controles reutilizados
excluidos de resultados observados y cero éxitos primarios. Van336 salidas de28
preguntas; agregado global **Planned**. C09 conserva tres juicios desconocidos por
ambigüedad y resuelve dos errores expresos; cuatro citas con sólo blancos distintos
fueron contrastadas visualmente con PDF15. C10 separa cobertura de contenido de
contradicciones en prosa, y soporte general74 de la secuencia específica76/77.
B completóC13; auditorías padre de A10/B13 sin errores. A continúaC11.

Orden invertido Jina **Verified**, freeze
`5841783061001779d89d3efc1364b92c228e398122fcf66378d881224a7c3130`:
204 rankings/20.400 puntuaciones,210 archivos revalidados y cero truncamientos.
Cambiar el orden también cambia composición de ventanas; no aísla sólo posición.
Auditoría independiente, packing y evaluación ampliada **Planned**.

Adaptador CPUStateAdamW **Implemented**, preparación y12 pruebas CPU **Verified**,
freeze `4fb86210cff389b037bdfa712ce5619d86ddcf83147aa7917276cbea10f79779`.
Parámetros/gradientes FP32 permanecen en el dispositivo del modelo; masters y
momentos FP32 se actualizan con AdamW nativo en CPU y se copian de vuelta. Rechaza
reanudación del optimizador, cambios de grupos y estados no finitos. Auditoría
independiente **Planned**. Prueba sintética pequeña en CUDA **Verified**, freeze
`32bc7ce984853eed8702408906dcbacdd413c0cf16c55a50a0e482ae73ee30b1`:
cinco actualizaciones reales y un overflow inyectado omitido, diferencia máxima
7,450580596923828e-9 frente AdamW nativo GPU (tolerancia previa2e-6). Autocast FP16,
parámetros FP32; no entrenamiento de relevancia ni prueba de capacidad de los
modelos completos. El intentoV1 falló al importar por ruta equivocada antes de
cargar modelo o inicializar CUDA; se conserva **Historical**. Las mediciones
sintéticas de recursos de BGE/Laya completos siguen **Planned**.


C11 adjudicado **Verified**, freeze
`41d18000ffe1061d082b963c72f7e6aa283eddf57811240ea29edf7fe43a5a85`:
36 salidas de tres preguntas, cinco controles excluidos, cero éxitos primarios.
La ausencia documental falsa sobre58.3 se separa de afirmar una regla inversa;
ambas pueden ser errores materiales por razones diferentes. Total372/31; revisión
restante y agregado global **Planned**.

Auditoría inicial R y reaudit **Verified**, freezes
`c316e5c8f44a73c62fa08ecd0184263f276324a77ba6582d05dee103999bd03c` y
`f0ae4dc35a67aeeee0d1ad6f071aa26e2fddb262ad2b1c357f78a14bf3cb4d4b`.
F01: se valida texto de toda intersección de intervalos, incluso parcial. F02:
copias de gradientes contadas al completarse aunque después falle la actualización.
F03: export de supervisión incluye su dependencia ejecutable. Pasan78 pruebas
únicas y14 probes independientes, sin hallazgos abiertos de ese alcance. Los127
solapes reales,12 parciales, ya eran consistentes; packet/keyV5son byteidénticosV4.
Canónicos: candidatosV5 `fa4289cf8d089c5f088a815e9cf7aacd84b97f05bfc43907c577836376f83aca`,
consumidorV3 `b2d86ab69d161e684ddf0aa0fef23c93ccc9eab92e66a803f599f8985e7ee072`,
CPUAdamWV2 `17bd91d1f7d7c1d036bf5936ff7ad3a3937a3c09b0206d9a78065074359ab34c`.
Las versiones anteriores quedan **Historical** para estos usos; no se sobrescriben.
B inició revisión de relevancia222candidatos, declarando exposición previa a receta
como auditor técnico; A la hará independientemente. Etiquetas adjudicadas **Planned**.

Pruebas sintéticas de capacidad con modelos completos **Verified**: BGE freeze
`4611fb6be249c365aadb377040a77b86a6538979828cefe0689e0f06601f595f`
y Laya `8c697d885fdfdb822e0411ce95de84162ad71f5f63e8c69386e61de39b0e65ac`.
Dos actualizaciones reales cada uno, etiquetas sintéticas0/1 sin supervisión jurídica,
parámetrosFP32/AMPFP16/AdamWCPU y microbatch1;422/584tokens. Picos CUDA asignados
6.356.838.912/4.010.887.680bytes, RSS13.650.771.968/9.146.445.824bytes.
No se guardó checkpoint entrenado ni se completó una época; no equivalen a medir
un entrenamiento completo o fijar presupuesto igualado entre arquitecturas.

Packing Jina normal/invertido **Verified**,408bundles, freeze
`29b6a65c387afa607190f64c118172872c68a9447d13297180980e87d6c71a07`.
Preparación39pruebas aisladas, freeze
`a3b86907d2af9c97531c6526bedab9029c1e7568d98d901cf486e872087cc528`.
Mismo render/tokenizador y3000tokens de especialistas; ventanas completas, sin
etiquetas ni generación. Evaluación de cobertura y auditoría independiente **Planned**.


C12 y C13 adjudicados **Verified**, freezes
`ae74d877a7e3d606694f2ed2a9259a3eb389a646e5ed012e11374a52efee81d9` y
`eae1deacc26e59c8407d8ceb73531757f107e7eabe4a1b0bcd1402c235e67b63`.
C12:36 respuestas,13 éxitos primarios y uno desconocido; C13:24 respuestas,
cero éxitos y cero desconocidos. Cinco controles reutilizados por lote excluidos.
C12 conserva siete errores materiales desconocidos por ambigüedad; C13 distingue
conclusión incompleta sobre calabozo de autorización falsa, y cita truncada de
texto reparado. Revisión automatizada con adjudicación del coordinador.

Agregado físico completo **Verified**, freeze
`996b3306957a349129f44b153e7de01b25308a7153316befc86d8580298355e8`:432 respuestas,
36 preguntas,65 controles reutilizados pasados y excluidos. Respondibles90 salidas
por profundidad:0=15true/74false/1unknown,20=17/73/0,50=19/71/0,100=19/71/0.
Insuficientes18 por profundidad:0=2 éxitos, otras0; se mantiene ese desenlace aparte.
Con anclas strict los éxitos respondibles son15/17/16/16; la política de blancos
canónica estaba fijada antes. No se elige política según resultado.

Atribución **Verified**, freeze
`08017a82a06737f74e7653017dd14353c0c51784ddfa5c84de242575efae8934`:1.728 asignaciones
a432 respuestas físicas,279 seleccionadas,16 condiciones y8 familias. ALWAYS y
RULES obtienen19/90 respondibles y0/18 insuficientes. Otras familias conservan
un juicio desconocido en una pregunta respondible y no se calcula media completa;
obtienen2/18 insuficientes. No son1.728 observaciones independientes. Recomputación
numérica del coordinador con Fraction,2.286 checks, freeze
`b2e7fba19fa5faa1745a4b15d8ef5baf9cfeee78f9060b82f37466455af8a3e1`.
Sin IC ni superioridad global; test reservado y cascada online siguen **Planned**.

Cobertura Jina ampliada **Verified**, freeze
`a11f19e9da59e6269da6c89852e37132f7209490bb1418c0f3eb3c11c6b79760`:
normal train96/133 CC=.7218045113/CEI=.8496240602, ajuste15/30 CC=.5/CEI=.7111904762;
invertido train100/133 CC=.7518796992/CEI=.8853383459, ajuste15/30 CC=.5/CEI=.7027777778.
408 bundles con3000 tokens, teacher excluido; casos insuficientes/ambiguos fuera
del denominador de cobertura. Auditoría independiente en curso; sin calidad de
respuesta end-to-end de Jina ampliada.

B completó222 juicios de relevancia R, freeze
`4ed5d741823714a1bcd2b8f269a9adb4251537e97be62540f47bf36edae3513d`:
148 positivos,73 negativos y un desconocido explícito;106 archivos revalidados
por coordinador. A trabaja independientemente. Adjudicación y export real **Planned**.
Nuevo runtime compartido de entrenamiento **Implemented** con29 pruebas focalizadas
y9 subtests; auditoría, congelación y ejecución jurídica todavía **Planned**.
Propone ocho épocas y snapshots1/2/4/8 con iguales accesos a etiquetas, registrando
actualizaciones/overflows/tiempos/memoria; no constituye presupuesto de cómputo igualado.


Protocolo R-FT prospectivoV3 **Verified** como artefacto, freeze
`096e3c161ed327114770a073606a34934d8f6976da5110eabedef0d13391eb91`,30 pruebas
focalizadas/9 subtests. Fija BGE/Laya, seeds418–420,8 épocas, micro1/acumulación16,
colas normalizadas por tamaño real, snapshots1/2/4/8 y endpoint primario8 sin elegir
mejor checkpoint. ParámetrosFP32/AMPFP16/AdamWCPU, scheduler avanza sólo tras update
real; mediciones por ventana y memoria. Comparación de cómputo igualado **Planned**.
V1 guardaba erróneamente opciones noul desnudas en un guard: inspección previa
a ejecución detectó que upstream usa descripciones. V2 corrigió ese guard; V3
revalida miembros completos al terminar y limpia formato de test. No hubo ajuste
jurídico bajo ninguna de estas preparaciones; auditoría independiente pendiente.

Prueba sintética del recorrido nuevo: BGEV1 completó una actualización con dos
ejemplos acumulados y guardado/recarga, freeze
`45b0c7236d59767e8d3371ec4203055a5cf37dca595036d34c452596cb503865`.
LayaV1 falló tolerancia prospectiva .02 de logits al comparar modeloFP32 con
checkpointFP16: diferencia .033203125. Se conserva el intento fallido. Nueva
pruebaV2 separa cuantización de fidelidad de recarga: exige1e-6 contra representación
FP16 idéntica; Laya reproduce logits exactamente, freeze
`1dcab1d84aa7693f716dfcd78c5698e996cfaca9266c9ce7368fb23ae8d02d8e`.
La variación por cuantización se reporta aparte y no se convirtió en tolerancia
más amplia. Son etiquetas sintéticas0/1, no entrenamiento de relevancia jurídica.


Actualización de supervisión R y auditorías — **Verified** en desarrollo.
A congeló sus 222 juicios, freeze
`2afdcb3b31ed26d72754f78f5295b0174bd80d0f64c8cfd173c48261408dc8b6`,
149 positivos/73 negativos; B mantuvo148/73/1 desconocido. El coordinador leyó
pregunta, referencia y candidato de las222 filas antes de abrir las anotaciones;
conservó notas en freeze `6d831fe9c2479160679c1287e99d1e82ba08cc03376319bbce72f520b56afdfe`.
La exposición previa del coordinador a la receta y el aviso de B sobre fila58
se declaran; no es revisión ciega ni certificación humana. Cotejó cinco PDFs con
extracción fresca,222 candidatos,394 spans de referencia y350 anclas de ambos
revisores, sin errores; inspeccionó seis páginas para las decisiones focales.

Hubo11 discrepancias de etiqueta, resueltas individualmente. Además, dos acuerdos
positivos se conservaron desconocidos por conexión no acreditada entre incautación
cautelar318 y probatoria218–222. No se transformaron en negativos. La exposición
histórica de conversión se aceptó como aporte parcial de estructura de revocación,
tras distinguir su numeración/tope históricos del articulado operativo. Todos los
juicios tienen justificación; relevancia parcial no equivale a suficiencia o vigencia.
Adjudicación freeze `01569cea5ec1c98c71efce8082854e62c747da14a432cff0f30357a21040aeec`;
export de220 ejemplos de111 preguntas,149 positivos/71 negativos, freeze
`53882e1ed217caf50d6271931206837164f42568e8b1794e15786bfc3ee59057`;
digest de supervisión `fe3f85424c834fd0be5ca3c66cb4d2d025dd831fce79231024ee5d529072672e`.

Auditoría inicial FT V3, freeze
`34585b4ddb742e5347b4d90f93f90bda0667b026cd5c4e04f51bb965de0ce4e8`:
30 tests/9 subtests y28 probes. F01 detectó tres aceptaciones de manifiestos
reseñados con datos de supervisión o anotaciones fuera de sus miembros. V5 exige
los cuatro miembros del export y annotations.json de cada revisión. Freeze V5
`e20ca0ee1159132bd094147615f655f7a3835871afaf84141fc96b5b18b774f8`,31 tests/16 subtests
más Ruff aislado limpio. V4 permanece **Historical**: mismas guardas y pruebas,
un espacio entre imports del test corregido enV5. Aritmética de entrenamiento sin
cambios. El cargador V5 reconstruyó los220 ejemplos reales sin modelos ni fit;
reauditoría dirigida y ajuste real **Planned**. Ventanas abortadas antes de step
sólo conservan traceback/tiempo, no un ledger completo de accesos/costes parciales.
El smoke BGE V2 también reprodujo logits exactamente a igual representaciónFP16,
freeze `757b3aba674f1f2ee9b612a2fc3da7ef5336e1b8d9ceea65be0b9efecbf75f9e`;
la variación respecto a FP32 fue .01123046875, reportada aparte.

Auditoría Jina ampliada **Verified**, inicial
`87499a3533b72ab2c8924fe0367c6502cb2e61a1a954942b62c4694bee4faef7`
y addendum `da18718ce4852cc41e2707879b3a4147c9a1790431eb739d6bd539ba5a4bb188`.
Reprodujo408 rankings/paquetes y métricas;50/204 preguntas cambian composición de
bloques al invertir y154 mantienen conjuntos con orden distinto. No se guardaron
embeddings para recomputar cosenos reales; se verificó la fórmula con vectores fake.
F01 permitió borrar/inventar avisos con digest recalculado. Preparación packing V2
`358925dc20f8a5b2013472610d77432214534882c5ab0d102efaddc3fdf9fd74`
reconstruye avisos independientemente. Reauditoría:48 tests,13 ataques rechazados,
408 paquetes originales aceptados. Cobertura V2
`783ad80857c09c9732e2a9047ec9019d73560b655aa789e07cf8b516789e3ad9`
con results.json íntegramente idéntico aV1; los paquetes reales ya contenían los
38.267 avisos de presupuesto y2.533 de cada fecha desconocida. Sin nuevas respuestas
ni test reservado. Las puertas completas AJ00–AJ11 siguen **Planned**.


Actualización de ejecución R — **Implemented**; comparación completa **Planned**.
Reauditoría V5 **Verified**, freeze
`5a21499ef20a8493139d8736c997ca4a829d6d215e6ce66c877716ba2b892593`:
268 miembros comprobados por coordinador,31 pruebas/16 subtests,12 probes de los
cuales11 ataques rechazados. El ajuste BGE semilla418 comenzó bajoV5 y falló a los
14,924 segundos de proceso en `torch.isfinite(gradient).all()` por memoriaCUDA.
No completó una actualización registrada ni exportó checkpoints; el ledger parcial
de accesos no es completo. Fallo preservado, freeze
`1283df461aa3bcc4a5d33a865cfb387abeb71f32e2e95c317a4e672f1302c9a5`.

Protocolo V6 `5b966391ccb0c0888880ff1b0a78b7aa6c566da8e5eca826279d9ef21e7471ce`:
comprobación exacta de finitud con operandos de hasta1.048.576 elementos,
sin copiar todo el tensor al aplanar vistas no contiguas. También se aplica al
checkpoint. AdamW, pérdida, scheduler y ejemplos no cambian.72 pruebas/16 subtests
y Ruff limpios; advertenciaPyTorch del fixture sparse conservada. Los recibos del
primer lintF841 y la fuente previa se conservaron antes de corregir variable local
sin uso y congelarV6. Auditoría A con pruebaGPU independiente pendiente; reintento
fresh-only desde pesos originales, sin reutilizar estado de la ejecución fallida.

Runner R source-only de A conserva snapshot V5 **Historical**,
`a9a6d34c01a48a967a8c377c074f2a24f01b36f2033553b76a79b19596b7921c`,
46 pruebas,204 pools/20.400 pares autenticados, sin inferencia ni carga de pesos.
ActualizaciónV6 pendiente. Empaquetador R **Implemented** con13 pruebas nuevas y25
del checkerJina reutilizado; relectura independiente de evidencia, política3000 y
separación de seed/epoch. Su auditoría y ejecución real siguen **Planned**.


Actualización R — primer ajuste completo **Verified**, comparación de calidad **Planned**.
BGE semilla418 V6, freeze `b8da99e288c812f7cb2eca4ea6874da2be3c01b9f8aef3a7f76aeffc62e4bfd1`:
220 ejemplos, 1.760 accesos, 112 oportunidades/112 actualizaciones, cero saltos AMP;
checkpoints de épocas 1/2/4/8, endpoint primario 8 fijado antes del ajuste. Cómputo de
entrenamiento 1.086,255 s; proceso medido dentro del runner 1.126,021 s; wrapper
1.144,103 s. Pico CUDA asignado 5.592.773.120 bytes. Son medidas con alcances distintos;
no equivalen a coste igualado ni a calidad. Auditoría del coordinador
`6602c244973e80e8a9ace2334127597385c521b46730f21d87aaeb47660325b9`,25 miembros,
rederivó orden, accesos, scheduler, tokens y checkpoints. Revisión B independiente
en curso. Laya semilla418 iniciado desde su checkpoint original con supervisión idéntica.

Auditoría independiente A del cambio V6 **Verified**,freeze
`f56660143ccceec60e7159c5b040602ca7b9beeaed580ef773e0040f37d184d3`,78 miembros:
95 pruebas,16 subtests,300 vistas aleatorias y16 observaciones CUDA. En tensor sintético
64M float32, el temporal máximo de comprobación bajó de451.035.136 a7.340.032 bytes;
este resultado sintético no describe todo el consumo del ajuste. Estado AdamW y
conteos idénticos al algoritmo anterior en controles CPU.

Inferencia V3 **Implemented**,freeze
`e62a86a035b627f6567e3d8c5b5224f331d8e2497bede4b96e2076da53ba7774`.
La revisión detectó probabilidades fuera de[0,1] aceptadas por tolerancia, conteos de
ajuste contradictorios y marca de fallo coexistente con finalización. Correcciones
reauditadas:62 pruebas,14 ataques originales rechazados y41 comprobaciones propias;
freeze B `f93f9a8d1502f9acec2f8a191d86a9d1c6f9ea0ef554df92203892a15f49c5b2`,
2.357 miembros comprobados por coordinador. La consistencia interna del registro no
es atestación criptográfica de cómputo ejecutado. Tokenización CPU LAYA-ZS de20.400
pares completada; inferencia CUDA aún **Planned**.

Empaquetador R **Implemented**,auditoría B **Verified**,freeze
`501e8e6d3fe24a4c67e386a68cd12482a71a635f36730f0cce9ebe4e28c1712a`,1.441 miembros:
38 pruebas y17 probes,15 ataques rechazados. La reauditoría del lector V3 añadió dos
integraciones pack/evaluate. Ninguno de estos controles constituye evaluación jurídica
real de los modelos ajustados ni abre una puerta AJ completa.


R — ambos ajustes semilla418 **Verified** en registros; calidad **Planned**.
BGE revisión independiente B `2c4c99652dbae93e54e03322b7af5831d1e933670d5d1e93b79afeb528a45bed`,
287 miembros comprobados; payloads FP16 difieren en346/371/377 tensores entre snapshots,
con la limitación de cuantización declarada. Preparaciones batch4 de épocas1/2/4/8
**Verified**:20.400 pares cadauna,208–559 tokens, cero cortes; curvas B freeze
`3def5c107196ae495113eb6c5dd644a703f66853d2198fe533a3313be35c6aac`,659 miembros.
Laya semilla418 freeze `7e3d53f7df6901aa8004466a816ac7d8679cb4b3d2d0179d1581de12f692848d`:
220 ejemplos,1.760 accesos,112 updates/0 skips,37 miembros; auditoría del coordinador
`c3370347dd3443edd7aad93ed1d2329e888769ba1ed95cb668522883c01a18d1`.
Cómputo699,910s, proceso runner747,450s, wrapper764,751s; picoCUDA asignado3.423.822.848bytes.
No se infiere calidad ni ahorro end-to-end. Inferencia LAYA-ZS iniciada en volumen
/home para conservar espacioSSD; preflight20.400 pares297–835tokens,8.397.967tokens sinpadding.

Empaquetador congelado con lectorV3 `8c5484bed2c7405d223a087576dbceae9d2bbb0f1d452c6d4839f76f29caa301`:
38 pruebas, Ruff yCLI aislada pasan; fallo inicial por fixture de prueba ausente
conservado antes de agregar dependencias transitivas y congelar. Runner de respuestasR
**Implemented**,25pruebas yRuff; matriz fija7condiciones×36tuning×3repeticiones=756,
sin elegir semilla/época despuésde resultados. Auditoría independiente en curso;
preparación real y generación **Planned** hasta disponer de los siete rankings.

Diseño selectorA **Planned**,freeze `a8301ce96cf17306ae2e409e1dbac3d140ff1b194b0b701994a0e11b81f0d107`,
39miembros verificados. UsaBGEoriginal ya fijado; tres preguntas pointwise separadas,
indispensabilidad desconocida y aplicabilidad no resuelta conservada. Modo principal
advertencia, reordenamiento secundario separado, ningún descarte explícito.120secuencias
CPU de dosfixtures caben1217–1380tokens; esto no valida las204preguntas. Preflight completo
pendiente. Datoscomunes/reserva256tokens iguales aA-OFF; pérdidas por packing se medirán
separadas del descarte explícito. Noexisten inferencia, goldA ni conclusiónjurídica deesta rama.


R, LAYA-ZS piloto — **Verified** en ranking y cobertura; respuestas **Planned**.
Run `/home/mark/Atenex-juridico-runs/pilot240-neural-rank-laya-zs-inference-v1`,
freeze `3075594b396a75fdb27a6b4de0e691d7b8bd078709f7c22fbe1aace5fb177e20`:
204 preguntas, 20.400 pares, 5.100 batches de cuatro, cero truncamientos. Auditoría
del coordinador `665c2467056a97c580e0d6dc9af63089cde3b1508d7b92ef40bd25ee87639516`
reproduce scores desde logits, ranking y tokens. Cómputo de scoring 217,490 s;
suma de tiempos de consulta 249,966 s, p50 1,268 s y p95 inclusiva 1,478 s. Proceso
interno 289,540 s y wrapper 292,741 s, con alcances distintos; no son latencia online
completa. 8.397.967 tokens sin padding, 454.177 posiciones de padding derivadas.
Pico CUDA asignado 1.417.136.128 bytes. No se reejecutó el modelo durante la auditoría.

Paquetes `549e484668aafc649263b680dce855316703b47e9070cb355dc9bc63bed35b0a`,
cobertura `eb6adae26a01089149eb3a786482344a5bd1a92520e549b4d9d04571279eaf60`.
Auditoría independiente por unión de intervalos y fracciones exactas
`b7b7e95b51c653e5f09faa4e1869c90cccaa9343680228759bc476b5f85418f4` confirma:

| Partición | Respondibles | CC antes de packing | CC Laya base | CC BGE original | CEI Laya base |
|---|---:|---:|---:|---:|---:|
| Train | 133 | 125 | 7 | 110 | 61/798 = 0,0764411 |
| Validación | 30 | 26 | 0 | 17 | 13/1260 = 0,0103175 |

Las 35 preguntas no respondibles de train y seis de validación se excluyen de CC/CEI.
Laya pierde 103 y 17 casos completos respecto de BGE, sin ganancias en ninguna
partición. El pool es común: la pérdida ocurre al ordenar y empaquetar bajo el
presupuesto fijo. Se conserva el resultado desfavorable; no autoriza a cambiar
prompts o elegir semillas después de observarlo. No hay conclusión sobre modelos
ajustados, respuesta jurídica ni test reservado. Laya semilla419 está entrenando.

Runner de respuestas R congelado `ade841908c1afbc0a9ebe150b64cab3ed7f714aca804c5a5a947cc25f87801ff`:
30 pruebas, Ruff y dos CLI aisladas pasan. La auditoría inicial detectó aceptación de
identidad de generador adulterada y journal inconsistente; ambos controles se
corrigieron. Reauditoría en curso antes de la matriz real. Las solicitudes interrumpidas
sin salida guardada no se repiten automáticamente. A prepara su preflight completo;
el resultado R-ZS no cambia el diseño A ya congelado.


R — tercera ejecución de ajuste **Verified** por el coordinador; revisión independiente **Planned**.
Laya semilla 419 completó ocho épocas, 1.760 accesos y 112 actualizaciones sin saltos AMP;
freeze `fc0bcbaf1fe6cfbc58db27f08d8275e6b5ebd68cabd7d37d81f383888223ec4c`.
Auditoría de 37 miembros `fa2040fdff1d01be98189837629d5608bd303075655b2f33796718d680a2c863`:
cómputo 569,422 s, proceso 596,575 s y wrapper 612,436 s; pico CUDA asignado
3.423.827.456 bytes. Estos tiempos no establecen equivalencia de coste ni calidad.
La inferencia primaria de BGE semilla 418, época 8 predefinida, está en ejecución.

Reauditoría independiente del runtime de respuestas R **Verified**, freeze
`014fd23fc45e77133af656e53b3935da84e69299e3f321ff1709a4e78c5a41ec`,
1.546 miembros comprobados por el coordinador. Las 30 pruebas pasan; cinco ataques
originales se rechazan antes de otra llamada. Una matriz de 756 respuestas simuladas
completa y reanuda sin duplicados; los controles de salida malformada, límite e
interrupción conservan el fallo y las métricas jurídicas nulas. No se ha generado
la matriz real ni evaluado calidad por estos controles técnicos.

Selector A: el primer preflight completo produjo 4.080 paneles y 12.240 secuencias
de 773–1.280 tokens, sin cortes ni rechazos, sólo en CPU. Se conserva la preparación
original y se corrige el renderizado de advertencias: las hipótesis negativas o
empatadas no deben aparecer como afirmaciones positivas. El modelo, las preguntas
y sus entradas permanecen fijados; la preparación corregida y su revisión siguen
**Planned**. No hay inferencia ni anotaciones jurídicas A.

Selector de aplicabilidad A: herramientas de empaquetado y preparación/ejecución
de respuestas **Implemented**, con 47 pruebas focalizadas. La revisión independiente
y la ejecución real de A siguen **Planned**. El nuevo A-OFF paga el mismo contexto
común y reserva de 256 tokens que los brazos Laya; el modo de advertencia conserva
sus mismos pasajes. El reordenamiento se mide por separado, incluyendo pérdidas
de cadenas completas por presupuesto. La matriz prevista contiene 324 salidas
primarias y 216 descriptivas de reordenamiento; comparte 108 controles A-OFF,
sin tratarlos como observaciones independientes adicionales.

Las 47 pruebas son 19 de empaquetado y 28 de preparación/runtime de respuestas
con simulaciones, sin GPU ni generador real. El empaquetador revalida el contexto
concatenado y conserva ventanas completas; una falta de presupuesto no se convierte
en descarte explícito ni en ausencia de evidencia indispensable. El runtime de
respuestas A conserva las guardas de journal y generador corregidas en R; ambos
runtimes permanecen separados para no alterar sus snapshots.


R, BGE ajustado semilla 418 época 8 — ranking y cobertura **Verified**.
Run `/home/mark/Atenex-juridico-runs/pilot240-neural-rank-bge-seed418-epoch8-inference-v1`,
freeze `5e455827319d67773b07e9020fd8c53b959f3801838f884c4efdf4ee24afdb0b`.
20.400 pares, 204 consultas, 5.100 lotes; cero truncamientos. Auditoría de replay
`784b0f8bdb15743f4d98ee3dc355a35397e64fc2210cb3cecd93525ea2a7a824`.
Cómputo 528,688 s; suma de tiempos por consulta 622,436 s, p50 2,613 s y p95
inclusiva 4,593 s. Proceso 666,946 s, wrapper 690,893 s; no latencia online completa.
Pico CUDA asignado 2.478.327.296 bytes, 6.741.693 tokens sin padding.

Packs `0a778be49c7a177ac8ed9f1b9e356102ca98d41e8ab208affc6b703a12e97380`;
cobertura `cb808879eff627d3723feb423093a7049733c9da5864d7b4424aa1db4c00918b`.
Auditoría por intervalos y fracciones `8930fe075305432aded8cfc3f9e48519f4d1e67d296999483224327c74f93af6`:
train 110/133, dos ganancias y dos pérdidas frente a BGE original, CEI 493/532;
validación 16/30, cero ganancias y una pérdida, CEI 3803/5040. No se selecciona
esta semilla ni se modifica la época primaria a partir del resultado.

BGE semilla 419 V6, primer intento **Historical**: fallo CUDA en backward tras dos
actualizaciones registradas, 32 accesos registrados y una ventana parcial cuyo
número de accesos no se conoce. No exportó checkpoints. Wrapper 45,912 s; freeze
del fallo `1d85e10371afa76f74b65fab13381cdf3a1dfd5545f4611d082deaa408631802`.
Se preserva y se reintenta desde pesos originales en directorio v3, con el mismo
protocolo V6 y configuración del asignador `backend:native,expandable_segments:True`.
La opción está documentada como experimental en [PyTorch 2.11](https://docs.pytorch.org/docs/2.11/notes/cuda.html);
una prueba local con tensor pequeño confirmó soporte, sin cargar modelo ni entrenar.
Recibo de recuperación `a44a22036059eb3a5255cf5eb88342f4def000831f699b0aa7e33f4f9e161303`.
La nueva ejecución está **Planned** hasta verificar su finalización. La variación de
asignador y el coste del intento fallido se conservan; no se afirma igualdad de coste.

Laya 418 y 419: revisiones independientes **Verified**, respectivamente
`971f11c008925aa4f4328c5935fdbb5687a01a42c2e55fc858b5f9ef0a55b16c` (941 miembros) y
`437701791e9d9ac71c374bdaa37f84d8525ffbc75a69868b4a3ce279d08ae877` (939 miembros),
verificados también por el coordinador. Ocho preflights de cuatro épocas cada
semilla: 20.400 pares, 297–835 tokens, ningún corte.

Preparación A corregida **Implemented**, revisión independiente **Planned**:
`0b5e9debf3c26d852a0c4813d6d76c0cde30cef3268c677992bb29cfae325c13`.
29 pruebas y Ruff; comparación de seis archivos confirma entradas byteidénticas
entre las tres preparaciones conservadas. La guarda numérica impide promover un
logit empatado mediante tolerancia; un p almacenado exactamente 0,5 sigue desconocido.
Evidencia `342e2fbf50ae4e68fe844708539ec008f59e5e9d5dae320d5fe569f8d001de30`,
119 miembros comprobados. Probe Qwen final: avisos p0/p1/empate 108/218/108 tokens
para una fuente y 109/219/109 con presión de 20 candidatos; todos dentro de 256.
La lectura y preparación para revisar respuestas R/A tiene 19 pruebas focalizadas,
con respuestas simuladas y ataques a membresía, journal, identidad y fuentes;
revisión independiente y uso sobre respuestas reales todavía **Planned**.


### Cierre BGE 419 y auditoría de la cadena A

BGE 419 V6, reintento desde pesos originales **Verified** por el coordinador:
freeze `cd2afa1890e6ff6cdcea445d7c49593716f0547f39bc004347e37e96badafdec`,
auditoría `b286ba8e37ae35dfd13a24714926c6c461fb887682c19f3a11df9f736c29dfdc`.
25 miembros comprobados; 220 ejemplos, 1.760 accesos, 112 actualizaciones, cero
saltos AMP y checkpoints de épocas 1/2/4/8. Cómputo 834,300 s, proceso 877,154 s,
wrapper 895,486 s y pico CUDA asignado 5.587.059.200 bytes. La configuración del
asignador y el intento previo fallido se conservan. Revisión independiente y
evaluación de respuesta de esta semilla **Planned**.

Preparación A y cadena empaquetado→respuestas: auditoría independiente **Verified**,
freeze `65c0b7d76511618ea2375896650da1a1b073efb49819dd326f133d33007bf83f`,
2.587 miembros comprobados por el coordinador. Pasan 76 pruebas, 36 subtests y
46 probes; 1.020 packs y 540 jobs simulados, con 108 A-OFF únicos. Replay real de
tokenización: 12.240 secuencias idénticas, 773–1.280 tokens, sin pesos ni GPU.
El futuro lector de resultados reales queda fuera de este cierre: su primera
auditoría encontró que dos marcadores de fallo podían eludirse mediante enlaces
rotos. Se corrige antes de ejecutar el selector; no hay salidas A reales.

Cadena de revisión jurídica R/A **Implemented**: 79 pruebas sobre copia congelada
y Ruff limpios, runtime v3 `6913a9d9906d9424cbc5b2fac76bc18299220b2502c4295dfc371c2cc84386ef`.
Los empaquetados v1/v2 se preservan incompletos por dependencias de test/rutas;
v3 incluye las importaciones dinámicas. Debe renovarse al corregir el ejecutor A
que contiene transitivamente. Auditoría independiente y uso real **Planned**.
Se conservan fallos técnicos y juicios desconocidos; las repeticiones se promedian
por pregunta antes de promediar semillas. No se calculan intervalos ni superioridad.


### Laya 418: inferencia primaria y cobertura verificadas

Inferencia **Verified**, freeze `f2ca445cec0a65826bc789a43406d56c9347365e47b1d3ee5a6c192d35c3b7c0`:
204 preguntas, 20.400 pares y 5.100 lotes, sin truncamiento. Auditoría de replay
`4fc2d617519d4bf9cec1d779f93a62b4997c43ccf4156a575f6e3b2db681dd0e`.
Cómputo 187,870 s; suma por consulta 214,712 s, p50 1,036 s y p95 inclusiva 1,173 s.
Proceso 261,517 s, wrapper 274,710 s; pico CUDA asignado 1.417.136.128 bytes.

Packs `4748d569ba68b43bb0d521b4cdb2fa6a3c6fe4d3ac7753bbc53a7bb850c99ab0`;
cobertura `41226cf6a35e9707b13c0e05b108548f12132dcc444c7348fb77ac9fbdac076b`.
Auditoría independiente por intervalos del coordinador:
`f963ddb842f1aa730251f65b234803e6c15cce65e8d37dd190d39cc19cb0714d`.
Train: 34/133 cadenas completas, CEI 40/133; validación: 2/30, CEI 59/630.
Frente a BGE original, cero ganancias y 76/15 pérdidas en train/validación.
No se selecciona semilla por este resultado ni se equipara cobertura a respuesta.

### Contrato tipado de citas del backend

Dos módulos nuevos **Implemented**, sin cambiar el orchestrator heredado. La
respuesta se vincula a consulta y hash del paquete; cada coincidencia conserva
fuente, versión, extracción y offsets originales. Citas fuera del paquete, citas
invalidas, ambigüedad y ausencia de citas quedan visibles. Una cita localizada
no prueba soporte de la afirmación; la inversión de una conclusión con cita
correcta tiene un test explícito que mantiene la semántica sin evaluar.

76 pruebas focalizadas pasaron sobre copia aislada, Ruff limpio y mypy estricto
limpio en 13 módulos. Freeze `b13f77648ede7198734ba5ba89ece883611588dc9d67fbca734efb9d42541a1f`,
31 miembros. Primer empaquetado incompleto conservado: subprocess falló por
LD_LIBRARY_PATH relativo al cambiar de directorio, antes de ejecutar tests.
El segundo usa la ruta absoluta del runtime. Auditoría independiente y API
**Planned**; no se promueve AJ-06 a puerta completa.


### BGE 420 y runtimes de revisión aislados

BGE 420 **Verified**: freeze `6808b7235038a87bc3a630e2a87a87edb02dd4a6f63f437959e2514e09cbf438`,
auditoría independiente `038becda5e487042abc061d1ecfdfd8736e3e6e2f7ed91e693203a7d80bca8c5`.
Ocho épocas, 220 ejemplos, 1.760 accesos, 112 actualizaciones y cero saltos AMP.
Cómputo 852,673 s y wrapper 929,920 s; no incluye toda la cadena de respuesta.
La revisión independiente de BGE 419 también cierra, con freeze
`fe5ea30299f3cf2c128982700d38b062d545ffa99d2ef0ae7a77b8ecb07d859b`.

El runtime A completo está **Implemented** con 102 pruebas sobre copia congelada,
freeze `50e88d38b69736e837699073038e337ee7d1da90ec48565f5e65cfeb5caef4c3`.
Ejecutor V3 auditado: `9b9165606219bd2ca8a442cadd2b6ec95753398e38154919f33fb674bdbb364d`.
La prevalidación admite sólo procesos C+G con ejecutable y hash fijados y rechaza
procesos C; no certifica ausencia de cómputo de navegador ni carga controlada.

El lector de revisión R/A V4 está **Implemented** y pasó 89 pruebas, freeze
`53ec6a517b0e7c4f4c9f69f97e6475291630493438cd57135b7e142f59034519`.
Cada familia se valida en subprocess aislado con su runtime congelado autorizado;
se autentican miembros antes y después. Las pruebas rechazan código añadido,
cambiado, fugas de ruta y sombreado por imports del proceso padre. Se conserva
el runtime anterior. Auditoría independiente y revisiones reales **Planned**.

La equivalencia del BGE original está **Verified** para 36 preguntas y 108
referencias a respuestas C históricas, sin nueva generación ni cambio de la matriz
R. Quince pruebas incluyen alteraciones de pregunta, contexto, prompt, modelo,
semilla y fuente. Freeze `8fd0a3d2ac094a75cee1464000c16796749c35a87c017ed21ff161b6d99d7b3c`.
Esto no autoriza por sí solo reutilizar juicios jurídicos: su rúbrica y referencia
requieren comprobación adicional. A-OFF sigue siendo un control nuevo separado.


### Cierre de entrenamientos y dependencia de revisión corregida

Las seis ejecuciones BGE/Laya de semillas 418–420 están **Verified** para el
protocolo de entrenamiento: cada una conserva 220 ejemplos, 1.760 accesos y 112
actualizaciones sin saltos AMP. Laya 420: freeze
`989ab4253b688e1269c50617a0a16cc03f4c680a2e6cb2309f406ba6719926f8`, auditoría B
`f7b5a1e8a2216f6fb40bbca249c1349d7da2584d378c1f82274330fecccb7b90`.
No implica cierre de curvas ni calidad de respuesta. Laya 419 época 8 conserva
29/133 cadenas en train y 6/30 en validación; CEI exactos 143/532 y 73/315.
Frente al BGE original pierde 81/11 cadenas y no gana ninguna. Auditoría por
intervalos `c6c8ecec4062f92df55de9864734da67f44fb1c1ae5f9bfb287b8ccabbfc64d1`.

Ambos auditores detectaron que V4 podía importar quote_anchor desde el checkout
vivo. V4 permanece sin modificar y no se usó para revisiones reales R/A. El
runtime V6 incluye los cuatro archivos ausentes y fija el namespace backend:
modelos de la generación autorizada y anclas del suplemento autenticado. Freeze
`b6313d59142ceb582c7904db920fe77aee7c3ae5e253db92984aedf0dd2769ca`; 94 pruebas,
35 regresiones y 22 probes independientes de namespace sobre R/A. Reauditoría
`a1465bb0b9d631600a039f9b6e72ec30a41be910ec0813c00348cd2636a35c6a`.
V5 fue un empaquetado incompleto detenido por dos defectos de lint del test.
El bootstrap para siguientes ejecuciones autentica rutas y registra imports; no
certifica retrospectivamente aislamiento de ejecuciones previas.

### Router de fuentes y auditoría del localizador de citas

Localizador de citas: auditoría **Verified**
`486adbaaf898cf544bbace0270d3ad59e2a1818b48b5bd55bb2ea181be9d7cf5`, 76 pruebas y
29 probes sin hallazgo funcional material. La configuración de Ruff ausente en el
primer snapshot queda capturada en la auditoría; se conserva el diagnóstico inicial.

Router de fuentes **Implemented**, freeze
`68e7e56e5fa6018121b5e530bbfb12a0a6dd683cf9b9139bce18b866feb8b37c`, 86 pruebas
sobre copia aislada, incluidas diez HTTP. Lectura de pasaje fijada a generación,
verificación de bytes/identidad, offsets Unicode y versiones. El factory recibe un
store desde el servidor; ausencia devuelve 503. No activa SQL/Qdrant ni incluye
imágenes o verificador de respuestas en API. Auditoría del router, configuración
viva y visor **Planned**; ninguna puerta AJ se marca completa.


### Reanudación del 22 de octubre: arranque V3 auditado

La revisión del arranque encontró dos defectos: V1 exigía un módulo backend a la
inferencia independiente y V1/V2 podían ejecutar antes de rechazar un recibo de
imports huérfano. Las versiones se conservan. V3 **Verified**, freeze
`709124e9165cb1bf408da65b3231b0f343ff6e3926c0ff9348c78efc3fdb5128`; trece tests,
diez probes independientes y cinco comprobaciones reales sin GPU/tokenizer/modelos.
Auditoría `da80a6379b0a3a7d3a5db6504efefc35e6d354dcc271d7347ccb87fd42d485df`.
La inferencia independiente prohíbe submódulos backend; R/A fijan modelos del
runtime de generación y anclas del suplemento autenticado. Los recibos de imports
registran rutas y hashes.

Dos archivos pyc no comprometidos en la inferencia V3 provocaron un rechazo
correcto. Se preservan en el original; la ejecución usa una copia de sus siete
miembros exactos con el mismo pin `e62a86a035b627f6567e3d8c5b5224f331d8e2497bede4b96e2076da53ba7774`.
Procedencia en `review/pilot240-neural-rank-inference-runtime-clean-copy-v1/copy.json`.

Compatibilidad de juicios BGE original **Verified**, freeze
`384240cedc7e52ec2db549259657c4418ddd6a59c5470d26663576dbcbb22a66`: 108 registros,
36 preguntas, 200 citas; criterios comunes/referencias coinciden y 16 mutaciones
se rechazan. Las rúbricas completas no son byte-idénticas y el delta de ámbito
queda explícito. No representa nueva revisión ni nueva calibración independiente;
comparación integrada **Planned**.

El módulo de costes V2 completó auditoría independiente: 29 tests y 21 probes,
freeze `dd8015fd0b1bce205559809f49ae56a6f90df32bba5c656cbf046a936db34542`.
Mantiene 756/540 solicitudes físicas R/A y 108 A-OFF, fallos y costes desconocidos.
Los informes sobre generaciones reales siguen **Planned**.


### Siete rankings primarios y cierre de dependencias A3/V7/V4 — 2026-10-22

Ranking y packing de Laya base y de las seis ejecuciones época 8 están completados.
Validación: BGE 418/419/420 conserva 16/17/17 cadenas de 30; Laya 418/419/420 conserva
2/6/4, frente a 17/30 del BGE original. No se selecciona semilla. La auditoría por
intervalos de Laya 420 sigue **Planned**; los demás resultados citados ya la tienen.
Calidad de respuestas R (756 salidas) y curvas de épocas 1/2/4 siguen **Planned**. Los pins
completos por extremo están en execution-progress-v2.json.

A3 **Verified**: freeze `1ecad90bf948367921b9fe2cd01f034898cc2a8d4231f8ee2e5b868f35ebee7d`,
auditoría `6b0da774bf2d226f6e38181e43cc5b50081571603a6ece12be81769000e76fbd`, 119 pruebas
y 29 probes. El perfil del escritorio admite únicamente ejecutables/tipos/hashes
autenticados; no certifica fondo controlado. Selector real en ejecución.
V7 **Verified**: `f0a2738da2afb89fdf466904556be947b4a101389009db556e0091f0cbca7989`,
auditoría `4df5c37410378927b0364f213a122c223d478bce15cfa9bf7ad20d852f215a42`.
Costes V3 **Verified**: `bd169eb835067e43a892101153f06e642e1e06207bccf6782bd11c6ad08cad57`,
auditoría `4da6f924be93c840d8d115c0eaf12ee541a2c241662ef9affc47be0edc05c622`.
Bootstrap V4 **Verified**: `3fed0f5b84562a5bda05e1dd609402486718a151ff7814e32b8d1243ea5bdfe2`,
auditoría `27c850d574e82d24a2c1ba7aebe56812c69e10bf018a2fd779bb87c50769a6c0`.
No existen aún revisiones reales ni informes de costes R/A.

API V2 **Verified**: 100 pruebas y 99 probes independientes. F01 (manifest no objeto) y
F02 (artefacto declarado ausente) corregidos; reauditoría
`db6e7580b9c68aa5405deddd518e5ac7dbae9484ba3d8d831e342d786720c809`.
Arranque integral **Verified**, snapshot `60d649aec6f652d284eedc5479b94f292a6f04f4655a81c31802b23d42db139c`:
206 miembros autenticados, 136 módulos reales, 20 tablas SQLite temporales, dos lifespans,
25 checks del test y 26 del probe. El guard bloqueó el intento bind IPv6 de urllib3
antes del syscall; la librería continuó con HAS_IPV6=false. No se afirma ausencia
de intentos ni capacidad IPv6 idéntica. Configuración viva y visor **Planned**.
Publicación del PDF original por generación en implementación; ninguna puerta AJ cerrada.


### Lectura de originales y cobertura primaria completa

Contrato PDF por generación **Implemented**, auditoría independiente **Verified**:
A `4f5da6a141401a75cfbd6a8f0d723e8db52e878e0cdc901a7ec30cd8f92765b3`;
B `25ab4612393a71766a4b4d7f045aa7665bf69b986b98158ffa2ab5e6d0994b84`.
El coordinador autenticó 214/641 miembros respectivamente. Pasaron 139 pruebas
unitarias, el test fullapp y 14 probes propios de B. Schema 1 conserva identidad;
schema 2 liga originales opcionales al SHA de fuente y al manifiesto. La lectura
final vuelve a verificar bytes y no sigue cambios del puntero activo. La firma
PDF/hash no certifica estructura del PDF, fidelidad de extracción ni vigencia.
Los cuatro originales reales suman 5.165.974 bytes y coinciden con los SHA del
inventario E0; catálogo relativo congelado
`3ae2402aafc3c9e000992d8bcf6a1a429737bd3ed063129f4b8d95d7044d50ac`.
Publicación real y visor **Planned**.

Laya 420: auditoría por intervalos **Verified**
`db7cc14f1982fea1d222b9b23ba5631ac0579c0951bdfb0af1384f11d1609488`.
Train 15/133, CEI 11/76; validación 4/30, CEI 253/1575. Pierde 13 cadenas y no
gana ninguna frente al BGE original en validación. El agregado descriptivo de las
tres semillas dentro de cada pregunta obtiene BGE-FT 5/9 y Laya-FT 2/15, frente a
17/30 original; no equivale a calidad de respuestas ni aumenta el número de
preguntas independientes. Agregado `ef04eb673cadedf372f0d246b8d0d6526a3a547f6746376706e561e16572a3b0`,
auditoría independiente **Verified**:
`024903274309fd7ac94e25f3047fcf9f40e0649c9569940ab564d9271247e3d6`, seis grupos
y 489 medias por pregunta/modelo recomputados sin diferencias. La preparación real R de 756 solicitudes
está en ejecución con los siete pares rank/pack fijados por SHA externo.


### Selector A completo y ejecución R iniciada — 2026-10-22

Selector A3 real **Verified** para el contrato técnico por lectura de verificación
del runtime, freeze `27125e6e89da32a42551971ff5f324cc9e46fce39cfca698c58074c41789634a`.
12.240 evaluaciones físicas, 18.360 solicitudes lógicas por compartir prefijos,
cero entradas omitidas y 10.860.438 tokens. Cómputo registrado 297,619 s; llamadas
304,515 s; proceso sin freeze final 1.057,153 s; wrapper 1.070,393 s. Pico CUDA
asignado 1.357.193.216 bytes; checkpoint original intacto y proceso finalizado.
No son latencia online ni precisión de aplicabilidad. Auditoría independiente del
run real **Planned**; packing/cobertura/preparación A en ejecución CPU.

Preparación R **Verified**, freeze
`c3454099a59f8de22a1dbfccbe9a3cf7d269f050c1d70397b49b675f74fffd7c`: 756 planes,
36 preguntas de ajuste, siete extremos fijos, tres repeticiones y orden intercalado.
252 celdas pregunta/configuración; 247 prompts distintos por contextos compartidos,
sin deduplicar planes físicos. Recuento local: prompt 2.843–3.281 tokens; evidencia
2.601–3.000. Auditoría B
`d2b69e09f8ae86380ef15233cd58c959d9f188b1c9793d18c9763e93729e7dda`, 363 miembros
autenticados por el coordinador, reconstrucción de bundles/prompts y diez bindings
de imports. AutoTokenizer importó torch como dependencia, sin pesos/modelo/CUDA.
La ejecución G1 empezó en `/home/mark/Atenex-juridico-runs/pilot240-neural-rank-responses-qwen-v1`;
no hay aún calidad ni costes agregados R. Ninguna puerta AJ se considera cerrada.


### Originales publicados, contrato HTTP y recuperación de procesos — 2026-10-22

Publicación local **Verified**, freeze
`b5d0fb4e90885ce5ded9f47b3ea70f677f6b2f54fbe60d9a5ab18e47c894a83a`; generación
`3d1f4ed089c96017cd6624247faff984c16ce0d1eefbf9367c32d01451aaa309`. Cuatro PDF,
5.165.974 bytes, 976 pasajes y 15 relaciones idénticos. La generación y store
anteriores permanecen intactos; los bundles de evaluación previos no se reescriben.
Auditoría real B `7b303b03c0955ba6e3a37940127f811ee1c625597315bb5d4d2731b06d6488f6`,
46 miembros, sin copiar documentos ni repetir HTTP. Recibos del publisher y del
readback HTTP: `706530620c6105aca13eb461b6cc59017775b389d4a091482adf04c96deeeb26` y
`4afa6e5cf6f432b05e1a58d80ae4555a0cc13cb97ca6cf7c43c63966bddcfbeb`. Veinticinco
checks HTTP offline y cero intentos de red; no equivale a servidor vivo ni visor.
Publicador: runtime `d6a90efc8d1f9e704fd9ca627d7a8956d1dd7b96e46c05bf5a21f693cdd088e3`,
audit B `834a5546cd571504045611c4b6abab187cb1dc02c4fafbcc814dd71c86345932`, 44 tests
y 11 probes. La durabilidad ante pérdida de energía del rename final no está certificada.

Contrato OpenAPI/documentación **Verified**, una prueba, freeze `ffb511fdb2c1959ddd4765bed44dd33a8d6265851fac67f758786291a4a7a626`.
No se creó SQLite ni se importó torch. El guard bloqueó un bind IPv6 de urllib3
antes del syscall. El aviso asyncio_mode corresponde a desactivar autoload de
plugins; la prueba síncrona se ejecutó y pasó.

Auditoría aritmética A3 **Verified**,
`792b7f0bca9e282a80b13d9354ddc695d4835af4a56b462d002a02e7223a730d`: 24.492 miembros
verificados y ocho archivos del checkpoint excluidos de ese alcance. Recalculó
12.240 records, 4.080 decisiones y 18.360 heads lógicos; 14 pruebas, sin replay del
modelo. No equivale a revisión jurídica o precisión de aplicabilidad.

En la revalidación de procesos, R y packing A ya no estaban presentes. R conserva
44 respuestas técnicas completas y 45 intenciones registradas. La intención 45
(PE-P01-A-037 / LAYA-FT-s419-e8 / rep0, seed418) carece de respuesta guardada. El
journal se escribe antes del envío: no prueba envío, inferencia ni coste. Parent
interrumpido `89557a9c59a29694a5da3724b47d2f921564c5163f7598c8428791ef65726590`;
adjudicación técnica sin retry
`b0863c41ed44865c4d2f47d9b2732082909eeae2b2a4faf46a7c2a057f99b6cc`. R2 deberá
contabilizar 756 planes, sin convertir el marker en respuesta observada ni imputar
raw, tokens, caché o duración. La causa del corte no está establecida.

Los 508 bundles A parciales quedan preservados. Una recuperación CPU usa destinos
frescos y el mismo runtime congelado. También se preparan las seis curvas faltantes
de seed420 (BGE/Laya, épocas1/2/4). Ambos trabajos corren en servicios transitorios
de usuario, CPU limitada a un núcleo, sin timer ni Restart; no dependen de la
sesión de la app. Sus resultados completos y las curvas de inferencia siguen **Planned**.


Preparaciones de curvas 420 **Verified**: seis manifiestos, BGE/Laya en épocas
1/2/4, con 1.254 miembros comprobados por hash. Conservan batch 4 y el endpoint
primario fijado en época 8; no seleccionan checkpoint por resultados. Inferencias
de curvas y calidad de sus respuestas siguen **Planned**.


Continuación R2 **Planned**: el candidato técnico conserva 44 respuestas y una
intención sin observación, sin repetirla. La auditoría del primer candidato
detectó un import backend desde el checkout editable (R2-F01), antes de preparar
o ejecutar datos reales. Ese candidato y sus consumidores se conservan como
**Historical**; la corrección debe verificar los orígenes de todos los módulos.
Las 219 pruebas de consumidores incluyen el rechazo de adjudicación R2 sin su
matriz autenticada; no sustituyen esa verificación del ejecutor.
