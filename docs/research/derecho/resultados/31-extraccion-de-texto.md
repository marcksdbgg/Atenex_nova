# Fidelidad de cuatro extractores de texto en páginas jurídicas y anclaje de la evidencia de referencia

**Pregunta.** ¿Cuánto se aparta del original el texto que producen Tesseract, Docling, MarkItDown y Poppler en páginas
del corpus, y la evidencia de referencia de los experimentos está realmente en las páginas a las que se ancla?
**Estado.** Implemented (comparación de 60 páginas, anclaje y triaje OCR; sin auditoría independiente ni revisión humana).
**Fecha.** 2026-11-12 (piloto de 3 páginas) y 2026-11-13 (60 páginas, anclaje, triaje OCR).

Tablas en formato máquina: [`data/31-extraccion-de-texto.json`](data/31-extraccion-de-texto.json).

## Diseño / datos

- **Muestra de 60 páginas.** Selección estratificada del corpus de 95 documentos: 15 páginas por estrato
  (`digital_simple`, `columns_or_notes`, `scanned`, `table_or_diagram`), de 33 documentos. Partición por documento:
  30 páginas de ajuste (18 documentos) y 30 reservadas de ingeniería (15 documentos), sin documentos en común. Los
  estratos se asignaron por clasificación visual automatizada, sin mirar la salida de ningún extractor.
- **Entrada común.** Cada página se copia a un PDF de una sola página (pypdf) y los cuatro extractores reciben los
  mismos bytes. Antes de extraer se comprueba que el render de la página original y el de la página copiada son
  idénticos píxel a píxel a 144 y 216 ppp.
- **Celdas.** 60 páginas × 4 extractores = 240 celdas, un intento por celda, sin reintentos. 12 celdas vienen del
  piloto de 3 páginas y 228 de la corrida de 57 páginas.
- **Referencias.** Piloto: transcripción doble automática y reconciliación (familia GPT-6.1). Las otras 57 páginas:
  dos transcripciones de subagentes Claude por página y adjudicación de las diferencias. La página R026 quedó sin
  referencia (el filtro de contenido de la API bloqueó la transcripción en 4 intentos) y la página P003 del piloto no
  tiene referencia de página completa: **58 de 60 páginas puntuadas**.
- **Anclaje de evidencia.** Libro de páginas fuente con 6 158 páginas: las 6 138 páginas PDF del corpus (88 PDF) más
  20 páginas de gaceta usadas en E0. De ellas, 129 páginas contienen evidencia de referencia (445 segmentos de cita).
- **Páginas OCR.** 353 de las 6 138 páginas del corpus se extrajeron con OCR (`tesseract-spa-psm3-oem1`); las otras
  5 785 con `pdftotext -layout`.

## Sistemas, herramientas y configuraciones

| id | Herramienta y versión | Parámetros clave | Hardware |
|---|---|---|---|
| `POPPLER_DIGITAL` | Poppler `pdftotext` 26.10.0 | `-layout -enc UTF-8 -nopgbrk`; nunca OCR | CPU, 1 hilo |
| `TESSERACT_SPA_FULLPAGE` | Tesseract 5.5.4 (leptonica 1.87.0), datos `spa` fijados por hash | raster con `pdftoppm -r 216 -png`; `--psm 3 --oem 3 -l spa`; OCR de página completa también en páginas digitales | CPU, 1 hilo |
| `MARKITDOWN_NATIVE_PDF` | MarkItDown 0.1.8, `PdfConverter` | conversor PDF nativo; sin OCR, sin LLM, sin plugins | CPU, 1 hilo |
| `DOCLING_NATIVE_OCR` | Docling 2.117.0 (docling-core 2.89.0); layout `docling-layout-heron`, tablas TableFormer `accurate` | `StandardPdfPipeline`; OCR Tesseract CLI de página completa, `lang spa`, `scale 3.0`, `psm 3`; `device cpu`, `num_threads 1`; sin servicios remotos | CPU, 1 hilo |
| Adaptador de página | pypdf 6.21.4, Pillow 13.0.0 | una página por PDF virtual; identidad RGB a 144 y 216 ppp | — |
| Proyección Markdown | markdown-it-py 4.2.0 | las salidas Markdown (MarkItDown, Docling) se proyectan a texto con un analizador fijo | — |

Estación: AMD Ryzen 5 5500 (12 hilos), 31,2 GiB de RAM, NVIDIA GeForce RTX 4060 (no usada: GPU oculta, sin red).
Las versiones de Poppler y Tesseract son las instaladas; el protocolo citaba 26.08.0 y 5.5.3 y la diferencia se
declaró antes de medir.

## Métricas

- **CER (content_primary).** Ediciones de caracteres sumadas / caracteres de referencia sumados (micro), tras
  normalizar solo Unicode NFC y espacios; las salidas Markdown se comparan ya proyectadas a texto.
- **WER.** Lo mismo con palabras.
- **CER/WER literal (native_literal).** Igual, pero sobre la serialización tal como la entrega la herramienta (la
  sintaxis Markdown cuenta como error).
- **Unidades críticas exactas.** Números, referencias a artículos y similares detectados por expresión regular en la
  referencia que aparecen literalmente en la salida, sobre las unidades que se pudieron evaluar («conocidas»).
- **Resultado técnico de celda.** `ok` (texto), `ok_empty` (ejecución correcta sin texto), o fallo.
- **Anclaje.** Página aprobada si cada segmento de cita de referencia es visible en la página a la que se ancla.
- **Triaje OCR.** Página marcada si es candidata a vacía, tiene avisos, menos de 200 caracteres, proporción de
  palabras alfabéticas en español < 0,70 o proporción de caracteres extraños > 0,05.

## Verificación

- **Preregistro.** Métricas, denominadores, regla de lectura y regla de triaje se escribieron y fijaron por hash antes
  de generar o leer salidas de extractor para las 57 páginas.
- **Referencias.** 56 páginas con dos transcripciones: 30 pares idénticos byte a byte, 35 idénticos tras normalizar;
  58 fragmentos discrepantes adjudicados (123 palabras de 24 175).
- **Entorno.** Huellas de los ejecutables, sus bibliotecas y los intérpretes registradas antes y después de la corrida:
  sin cambios.
- **Incertidumbre.** Bootstrap por página, 2 000 remuestreos, semilla 20261113; un extractor se declara mejor que otro
  solo si el intervalo pareado de la diferencia excluye 0.
- **Anclaje de evidencia.** Control automático de desplazamientos y página, más lectura de la imagen de la página por
  subagentes Claude (Sonnet 5.5). Control con señuelos (no preregistrado): segmentos verdaderos mezclados con
  segmentos que no están en la página.
- **Revisión humana o jurídica.** Ninguna, en ninguna página.

## Resultados

### 60 páginas: error de caracteres por extractor (58 páginas puntuadas)

| Extractor | Celdas `ok` / `ok_empty` | CER | IC 95 % | WER | CER literal | Unidades críticas exactas / conocidas |
|---|---|---:|---|---:|---:|---|
| Tesseract | 60 / 0 | 0,073 | [0,048; 0,105] | 0,104 | 0,073 | 301/448 |
| Docling | 60 / 0 | 0,090 | [0,058; 0,128] | 0,130 | 0,182 | 270/423 |
| MarkItDown | 45 / 15 | 0,361 | [0,257; 0,478] | 0,386 | 0,408 | 200/542 |
| Poppler | 45 / 15 | 0,434 | [0,327; 0,535] | 0,486 | 0,434 | 238/561 |

Método: micro CER; IC por bootstrap de páginas. Fuente: `aj01-closure-v2/comparison-results.json`.

### CER por estrato (IC 95 %)

| Estrato | n páginas | Tesseract | Docling | MarkItDown | Poppler |
|---|---:|---|---|---|---|
| Columnas o notas | 15 | 0,017 [0,012; 0,026] | 0,019 [0,013; 0,025] | 0,237 [0,095; 0,420] | 0,507 [0,331; 0,641] |
| Digital simple | 14 | 0,026 [0,009; 0,052] | 0,035 [0,014; 0,069] | 0,122 [0,022; 0,325] | 0,026 [0,004; 0,071] |
| Escaneada | 14 | 0,109 [0,058; 0,194] | 0,132 [0,090; 0,196] | 1,000 (sin texto) | 1,000 (sin texto) |
| Tabla o diagrama | 15 | 0,196 [0,120; 0,270] | 0,248 [0,146; 0,360] | 0,299 [0,176; 0,433] | 0,167 [0,119; 0,221] |

### Diferencias pareadas de CER, 58 páginas (primer extractor − segundo)

| Par | Diferencia | IC 95 % | Lectura |
|---|---:|---|---|
| Tesseract − Docling | −0,017 | [−0,046; 0,010] | no se demuestra diferencia |
| Tesseract − MarkItDown | −0,288 | [−0,401; −0,183] | Tesseract menor |
| Poppler − Tesseract | 0,361 | [0,235; 0,470] | Tesseract menor |
| Poppler − Docling | 0,344 | [0,216; 0,461] | Docling menor |
| MarkItDown − Docling | 0,271 | [0,167; 0,386] | Docling menor |
| Poppler − MarkItDown | 0,073 | [−0,040; 0,178] | no se demuestra diferencia |

Por estrato (detalle en el JSON): en `digital_simple`, Tesseract − Docling = −0,010 [−0,020; −0,002] y Poppler −
MarkItDown = −0,095 [−0,241; −0,014]; en `table_or_diagram`, Poppler − MarkItDown = −0,132 [−0,250; −0,024] y Poppler
frente a Tesseract o Docling no muestra diferencia.

### Sensibilidad: familia de referencia y partición

| Corte | n páginas | Tesseract | Docling | MarkItDown | Poppler |
|---|---:|---:|---:|---:|---:|
| Referencias de subagentes Claude (57 páginas nuevas) | 56 | 0,072 | 0,090 | 0,363 | 0,437 |
| Referencias GPT-6.1 (piloto) | 2 | 0,087 | 0,122 | 0,202 | 0,179 |
| Partición de ajuste | 29 | 0,073 | 0,072 | 0,340 | 0,459 |
| Partición reservada de ingeniería | 29 | 0,072 | 0,109 | 0,382 | 0,406 |

### Piloto de 3 páginas (2 con referencia de página completa; sin IC)

| Extractor | Celdas | CER | WER | CER literal | Unidades críticas exactas / conocidas (desconocidas) |
|---|---|---:|---:|---:|---|
| Poppler | ok 2, ok_empty 1 | 0,179 | 0,182 | 0,179 | 27/33 (12) |
| Tesseract | ok 3 | 0,087 | 0,114 | 0,087 | 27/33 (12) |
| MarkItDown | ok 2, ok_empty 1 | 0,202 | 0,158 | 0,202 | 29/33 (12) |
| Docling | ok 3 | 0,122 | 0,164 | 0,542 | 24/33 (12) |

Fuente: `comparisons/extraction-pilot3-comparison-v1/summary.json`. Las dos páginas puntuadas son del mismo documento.

### Anclaje de la evidencia de referencia

| Comprobación | n | Resultado | Método |
|---|---:|---|---|
| Páginas fuente ancladas (hash de fuente, página física, hash de texto) | 6 158 | 6 158 | automático |
| Páginas con evidencia de referencia: control de desplazamiento y página | 129 | 129/129 aprueban | automático |
| Segmentos de cita visibles en su página | 445 | 445/445 «sí» (129/129 páginas) | lectura visual por subagentes |
| Control con señuelos: segmentos verdaderos aceptados | 36 | 36/36 | lectura visual, no preregistrado |
| Control con señuelos: señuelos rechazados | 40 | 40/40 | lectura visual, no preregistrado |
| Páginas con alguna revisión visual de agente | 6 158 | 152 (129 de evidencia + 23 OCR) | — |
| Páginas con revisión humana | 6 158 | 0 | — |
| Pasajes sin página PDF (7 documentos HTML), listados aparte | 694 | no anclados a página | — |

### Triaje de las 353 páginas OCR

| Comprobación | n | Resultado |
|---|---:|---|
| Triaje automático: páginas marcadas | 353 | 147 |
| — candidata a vacía / < 200 caracteres / palabras alfabéticas < 0,70 / con avisos | 353 | 96 / 108 / 100 / 39 (motivos no excluyentes) |
| Triaje visual por agente (3 páginas que entran a un generador + 20 al azar) | 23 | 8 vacías o sin texto, 7 buenas, 7 regulares, 1 mala |
| Páginas no vacías de la muestra al azar con fidelidad regular o mala | 15 | 8 |
| Páginas OCR con revisión solo automática | 353 | 330 |

Las 3 páginas OCR que entran a un generador (MINJUS-CPP-2024, pp. 29–31) son páginas en blanco o portadillas.

## Lectura

- Tesseract y Docling (que usa Tesseract para el OCR) tienen el menor error global, 0,073 y 0,090, y entre ellos no
  se demuestra diferencia.
- Poppler y MarkItDown no producen texto en páginas escaneadas (15 celdas vacías cada uno), lo que explica la mayor
  parte de su error global; en páginas digitales simples Poppler iguala a Tesseract (0,026).
- En páginas con columnas o notas, Poppler `-layout` falla (0,507) mientras Tesseract y Docling quedan cerca de 0,02.
- En tablas y diagramas ningún extractor baja de 0,17.
- El triaje automático de OCR no detecta el daño por sellos de tinta: marcó las 8 páginas vacías, pero solo 2 de las
  8 páginas regulares o malas.

## Límites

- Sin revisión humana ni jurídica de páginas, referencias, texto OCR ni citas de referencia.
- Transcriptores, adjudicador y revisores visuales son de la misma familia de modelos (Claude); 30 de 56 pares de
  transcripción fueron idénticos byte a byte, de modo que el acuerdo no prueba corrección.
- 60 páginas elegidas para ingeniería, con estratos y particiones conocidos; las páginas de un mismo documento no son
  independientes. No se afirma nada sobre el resto de las 6 138 páginas.
- Se mide fidelidad literal de texto de páginas aisladas; no se evalúan por separado orden de lectura, estructura de
  tablas ni diagramas. Las unidades críticas se derivan por expresión regular, no por anotación.
- R026 sin referencia y P003 sin puntuación permanecen en el denominador planeado (60) pero no en el puntuado (58).
- La agrupación mezcla dos familias de referencia (2 páginas GPT-6.1, 56 Claude).
- Resultados válidos solo para las versiones instaladas. Latencia y memoria: no medidas de forma controlada.
- Ningún extractor se seleccionó para producción con esta medición.

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/`.

- `experiments/aj01-closure-v2/` — `freeze.json` sha256 `ee92368d1350954af78fe7718dc341d6bb408cb58106f2fb04f38f5171624e96`
  (5 194 miembros); `preregistration.md` sha256 `723caef2bec38b11daf2c9f12d8a9b96f4066c77b31ca5e3696ccc5a27fc8621`;
  `comparison-results.json`, `gate-decision-aj01.json`, `status.json`,
  `source-pages/page-ledger-v2.json` (sha256 `5d631e4372fae4d24edfe367bc675a7836f5510b677dbe70e51db64bd4644a01`),
  `source-pages/ocr-triage-353.json`, `visual-check/results/`. Corrida de 57 páginas: freeze
  `d19eae7390b75bccbb98dca6366bc5cb78317b6d15289c2772f01c939742d96b`.
- `comparisons/extraction-pilot3-comparison-v1/` — `README.md`, `summary.json`, `manifest.json`; `freeze.json` sha256
  `4ff76a618cdb52139f78794a94ad9e44ab88fd99ebdf9853949fef59ecda6037`.
- `comparisons/extraction-60-confirmed-selection-v2/selection.json` (selección, freeze
  `a0894a4e25ebaed9b7bc03d5a2b1ad954164611743b5d96029a2a14eeb9d15b7`).
- `experiments/extraction-native-arm-runtime-v3/` — `protocol.json`, `native-tools.json`, `protocol-deviation.json`,
  `metrics-contract.json` (freeze `af7ed044cfe84f1add675b9e670aa86bb0dff6b647fc2f62975b98a11f3446fd`).
- `experiments/corpus-page-ledger-machine-v2/` — `manifest.json`, `page-ledger.json`.
- `experiments/aj01-aj08-closure-report-addendum.md`; estación en
  `experiments/aj00-closure-v1/preregistration-manifest-v3.json`.
- Nota previa: `docs/research/derecho/extraccion-y-cobertura.md` (Historical para esta comparación).
- Id de plan: AJ-01.

**Discrepancias.** Ninguna entre el paper (`Cap_7_cierre.tex`) y los archivos de resultados en las cifras de este
tema. El paper da IC solo para Tesseract; los demás están en `comparison-results.json`.
