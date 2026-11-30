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
