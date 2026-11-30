# Corpus jurídico peruano y conjuntos de preguntas usados en la evaluación

**Pregunta.** ¿Sobre qué documentos y con qué preguntas se midió Atenex jurídico: versiones del corpus, subconjuntos,
y cómo se construyeron, revisaron y separaron los conjuntos de preguntas (desarrollo, variantes llanas, prueba
reservada)?
**Estado.** Verified (manifiestos, conteos y hashes recalculados por el coordinador); revisión humana o jurídica de
corpus y preguntas: no realizada.
**Fecha.** 2026-10-18 (corpus v1, piloto, dev28, E0) a 2026-11-14 (HO-PE-x1, AJ-08).

Tablas en formato máquina: [`data/30-corpus-y-conjuntos-de-preguntas.json`](data/30-corpus-y-conjuntos-de-preguntas.json).

## Diseño / datos

### Versiones del corpus

| Corpus | Contenido | Uso |
|---|---|---|
| `legal-cbe13bdb…` (legal v1, 95 documentos) | 88 PDF + 7 HTML de normas, códigos, manuales, protocolos y jurisprudencia peruanos; 25 categorías de catálogo | base de todas las mediciones penales/procesales |
| `legal-v3-e36ec9c6…` (instantánea delta) | los 95 documentos de v1 congelados + fe de erratas de la Ley 30076 (96 entradas) y metadatos AJ-00 v2 | instantánea cerrada de referencia |
| Piloto de 5 normas | Código Procesal Penal (EP-70003), Código Penal (EP-2), Constitución (EP-1), Código Procesal Constitucional (EP-7), D. Leg. de arbitraje (EP-40001); 1 591 pasajes de 1 200 caracteres con solape 200 | piloto 240 |
| Corpus completo de 95 documentos | 19 575 pasajes, construido con el código del piloto (reproduce los 1 591 del piloto) | preguntas llanas, prueba reservada, comparación con chats |
| Generación E0 (4 fuentes) | 976 pasajes: 943 ventanas de 4 PDF completos + 33 anclas revisadas; 15 relaciones | E0 |
| Corpus diagnóstico dev28 | 104 pasajes de 34 páginas en 11 PDF + 1 TXT, ventanas de 360 tokens BGE con solape 80 | dev28 |
| `aj08-corpus-v1` (4 dominios nuevos) | 483 documentos, 12 808 páginas PDF, 38 989 pasajes | cobertura declarada de nuevos dominios |
| Índice unido | 19 575 + 38 989 = 58 564 puntos (colección `atenex_legal_aj04_aj08_f47277f2cbb4de9e`) | prueba de humo de recuperación |

Libro de páginas: 6 138 páginas PDF del corpus (353 con OCR) más 20 páginas de gaceta usadas en E0; ver
`31-extraccion-de-texto.md`.

### Conjuntos de preguntas

| Conjunto | n | Respondibles / insuficientes / ambiguas | Corpus | Papel |
|---|---:|---|---|---|
| dev28 | 28 | 26 / 2 / 0 | dev28 (104 pasajes) | diagnóstico de desarrollo |
| E0 | 24 | 18 / 6 / 0 | E0 (976 pasajes) | diagnóstico de desarrollo (temporal y relaciones) |
| Piloto 240 | 240 | 192 / 46 / 2 | 5 normas | desarrollo: 168 entrenamiento, 36 validación de ajuste, 36 validación del maestro |
| Preguntas naturales, nivel 1 | 72 (59 evaluables) | — | 5 normas | variante sin número de artículo de las 72 preguntas de ajuste + maestro |
| Preguntas naturales, nivel 2 (llanas) | 72 (59 evaluables) | — | 95 documentos | variante en español cotidiano sin términos jurídicos |
| Comparación con chats | 12 | 10 / 2 / 0 | 95 documentos | 12 preguntas llanas de nivel 2 del rol de validación de ajuste |
| HO-PE-v1 (prueba reservada sellada) | 151 | 112 / 39 / 0 | 95 documentos | prueba reservada para una sola corrida final |
| HO-PE-x1 (extensión reservada sellada) | 239 | 180 / 59 / 0 | 95 documentos | segunda reserva sellada |
| Humo AJ-08 | 20 (5 por dominio) | — | `aj08-corpus-v1` | prueba de humo de recuperación, no de calidad |

## Sistemas, herramientas y configuraciones

| id | Herramienta o modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| Autores y revisores del piloto 240 y dev28 | dos agentes GPT-6.1-sol ultra + adjudicación del coordinador | revisión cruzada ciega por lotes de 80 | — |
| Autores y revisores de E0 | dos agentes autores, revisión cruzada ciega de los casos del otro, adjudicación del coordinador | — | — |
| Autores de HO-PE | 4 subagentes Claude Code (Opus 5.5), uno por lote | muestreo determinista `select_heldout_units.py`, semilla 20261113 (x1: 20261114) | — |
| Revisores de HO-PE | subagente A Opus 5.5, subagente B Sonnet, ciegos, sin contexto compartido | adjudicación con reglas escritas R1–R5 | — |
| Reescritor de variantes llanas | Opus 5.5 (nivel 2) | auditoría mecánica de términos prohibidos, 4 rondas | — |
| Construcción de `aj08-corpus-v1` | `pdftotext` / OCR Tesseract, mismo esquema de pasajes | embeddings e índice Qdrant | CPU / GPU local |

## Métricas

- **Respondible / insuficiente / ambigua.** Etiqueta de referencia: hay evidencia suficiente; falta un hecho o
  documento decisivo; la pregunta admite lecturas distintas.
- **Unidades de evidencia / spans / afirmaciones requeridas.** Unidades que deben cubrirse completas (todos sus spans);
  afirmaciones que la respuesta debe hacer.
- **Componentes de solapamiento.** Grupos de preguntas conectadas por evidencia compartida (mecánico) o por
  adjudicación semántica (operativo / conservador).
- **Control de solapamiento con el piloto.** Guardia de shingles de 12 tokens contra los textos de spans del piloto.
- **Acuerdo de revisores.** Acuerdo bruto aceptar / no aceptar y kappa de Cohen sobre ítems reales; detección de
  controles plantados.

## Verificación

- Corpus v3: auditoría independiente sin inconsistencias de identidad o hash; 4 fallos corregibles reparados
  (`aj00-closure-v1/gate-decision-aj00.json`). `aj08-corpus-v1`: freeze recalculado sin discrepancias (1 748 miembros
  del cierre).
- Piloto 240: anclas verificadas contra originales; agrupamiento semántico adjudicado de forma automatizada.
- HO-PE: 280/280 spans de v1 verificados por re-corte de la extracción; controles plantados detectados 60/60 por
  cada revisor (24 en v1, 36 en x1); muestra de auditoría 10/10 (v1) y 8/8 (x1). Sellado por sha256.
- Variantes llanas de nivel 2: auditoría mecánica final con 0 violaciones (ninguna palabra de las afirmaciones
  requeridas ni de la respuesta aceptable).
- Revisión humana o jurídica: ninguna en ningún conjunto.

## Resultados

### Corpus legal v1 / v3 por categoría (96 entradas en v3)

| Categoría (agrupada) | Documentos |
|---|---:|
| Manuales y protocolos (penal 14, civil 10, laboral 8, resoluciones 2, acceso 1) | 35 |
| Bases y organización | 8 |
| Complementarias penales | 7 |
| Jurisprudencia (constitucional 5, otras 4) | 9 |
| Contencioso y administrativo | 6 |
| Familia, niñez y violencia | 6 |
| Históricos y ediciones anteriores | 5 |
| Procesos especiales y militar-policial | 5 |
| Proceso penal | 3 |
| Garantías internacionales | 3 |
| Proceso civil, laboral, constitucional | 5 |
| Arbitraje y conciliación | 2 |
| Justicia penal adolescente, ejecución penal | 2 |

Formatos: 89 PDF (88 + fe de erratas) y 7 HTML. Metadatos: 20 documentos sin fecha de versión del texto, 33 con
redistribución no verificada, 0 que certifiquen derecho vigente. Fuente: `inventory/coverage-manifest-v3.json`,
`aj00-closure-v1/gate-decision-aj00.json`, `aj05-closure-v1/status.json`.

### `aj08-corpus-v1`: cobertura declarada por dominio

| Dominio | Documentos | Páginas PDF | Páginas OCR | Documentos solo OCR | Pasajes | Archivos excluidos | Faltantes declarados |
|---|---:|---:|---:|---:|---:|---:|---:|
| Arbitral | 108 | 2 521 | 177 | 6 | 6 742 | 67 | 2 |
| Empresarial | 15 | 368 | 24 | 2 | 1 860 | 15 | 2 |
| Tributario | 106 | 1 286 | 0 | 0 | 4 690 | 69 | 4 |
| Municipal | 254 | 8 633 | 561 | 27 | 25 697 | 280 | 4 |
| **Total** | **483** | **12 808** | **762** | **35** | **38 989** | **431** | **12** |

Adquisición: 914 archivos; solicitudes 200 adquiridas, 7 parciales, 2 fallidas, 1 omitida. Faltantes declarados
incluyen el índice del Tribunal Fiscal (MEF), 18 cámaras o centros de arbitraje, municipalidades de capitales
regionales parciales (17 de 24 con algún documento) y las ~1 890 municipalidades distritales (no intentadas).
Prueba de humo de recuperación híbrida, hit@10: arbitral 3/5, empresarial 5/5, tributario 5/5, municipal 4/5, total
17/20 (no es medida de calidad). Fuente: `aj08-closure-v1/coverage-manifest.json`, `gate-decision-aj08.json`.

### Piloto 240

| Medida | Valor |
|---|---:|
| Preguntas | 240 (200 penales/procesales/constitucionales, 40 de arbitraje) |
| Respondibles / insuficientes / ambiguas | 192 / 46 / 2 |
| Unidades de evidencia / spans / afirmaciones requeridas | 369 / 370 / 415 |
| Fuentes originales | 5 |
| Componentes mecánicos de solapamiento (máximo) | 171 (14) |
| Componentes semánticos operativos / conservadores | 154 / 138 |
| Partición (semilla 418, 138 grupos conservadores) | entrenamiento 168 (133/34/1), validación de ajuste 36 (30/6/0), validación del maestro 36 (29/6/1) |
| BM25 sobre las 5 fuentes: CC antes / después de empaquetar (192 respondibles) | 169/192 / 123/192 |

Fuente: `review/dataset-card-240-v2.json`, `experiments/pilot240-development-split-v1/split.json`,
`experiments/pilot240-bm25-fullsources-v1/metrics.json`.

### Variantes de preguntas naturales y llanas

| Conjunto | Preguntas | Evaluables | Cambio | Control |
|---|---:|---:|---|---|
| Nivel 1 | 72 | 59 (40 cambiadas) | 47 sin número de artículo, 25 sin cambios | variantes congeladas antes de recuperar |
| Nivel 2 | 72 | 59 | español cotidiano, sin identificadores; 314 términos jurídicos sustituidos | 4 rondas de auditoría mecánica, 0 violaciones finales |
| Chats | 12 | 12 | preguntas de nivel 2 del rol de validación de ajuste, `random.Random(20261113)` | 4 PDF oficiales con la evidencia como condición «con archivos» |

Fuente: `natural-questions-v1-report.md`, `natural-questions-v2-report.md`, `chat-vs-atenex-v1/preregistration-v1.md`.

### Prueba reservada HO-PE

| Medida | HO-PE-v1 | HO-PE-x1 |
|---|---:|---:|
| Ítems | 151 | 239 |
| Respondibles / insuficientes | 112 / 39 | 180 / 59 |
| Variantes por ítem (experta y llana) | 2 | 2 |
| Afirmaciones requeridas | 248 | 298 |
| Spans de evidencia | 280 | 328 |
| Documentos fuente (no piloto) | 29 | 29 |
| Aceptados por ambos revisores | 146/151 | 236/239 |
| Acuerdo bruto aceptar / no aceptar; kappa | 0,980; 0,563 | 0,992; 0,497 |
| Corregidos / excluidos en adjudicación | 5 / 0 | 3 / 0 |
| Controles plantados detectados (A; B) | 24/24; 24/24 | 36/36; 36/36 |
| sha256 del conjunto sellado | `95e7f317…` | `4f801d84…` |

Controles de separación: ningún instrumento del piloto (CPP, Constitución, Código Penal, Código Procesal
Constitucional, arbitraje) ni ediciones o comentarios suyos; guardia de shingles de 12 tokens contra 448 textos de
spans del piloto (1 unidad eliminada; 0 citas finales con solapamiento). x1 excluye los artículos de v1 y su vecindad;
se eliminaron 6 unidades por solapamiento con el piloto y 5 por compartir ≥ 8 shingles con v1. x1 comparte
instrumentos (no artículos) con v1. Total con doble revisión y adjudicación: 240 + 151 + 239 = 630 ítems. Fuente:
`aj02-closure-v2/dataset-card-HO-PE.json`.

## Lectura

- Las mediciones de desarrollo (dev28, E0, piloto 240) usan pocas fuentes conocidas; el corpus de 95 documentos y la
  prueba reservada HO-PE son los únicos datos que no se usaron para ajustar.
- HO-PE cubre otras ramas del derecho que el piloto (civil, administrativo, tributario, laboral, familia, etc.), con
  0 solapamiento literal con los spans del piloto.
- Los conjuntos de preguntas llanas cambian el vocabulario, no la evidencia de referencia.
- `aj08-corpus-v1` amplía a cuatro dominios con cobertura y faltantes declarados, pero sin preguntas evaluadas más allá
  de una prueba de humo de 20.

## Límites

- Sin revisión humana ni jurídica del corpus, de las referencias ni de la prueba reservada; autores y revisores de
  HO-PE son todos de la familia Claude (los revisores GPT-6.1 del plan no se usaron); los controles plantados eran
  evidentes.
- Ítems de HO-PE de un solo artículo: sin preguntas temporales, de varios saltos ni entre documentos. No hay ítems
  «no está en el corpus».
- Vigencia de las normas no certificada; la clasificación de dominios de AJ-08 es heurística y su OCR no se corrigió.
- Las preguntas del piloto y de E0 son sintéticas y conocidas por los desarrolladores; su distribución no refleja
  consultas reales. Los componentes de solapamiento no certifican independencia.
- dev28 usa un corpus construido desde anclas conocidas.

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/`.

- Corpus: `snapshots/legal-cbe13bdbf4378cba6b9fa0cb074acf9956bb67a3ef4df286a73b18d4a6ef4334/`,
  `snapshots/legal-v3-e36ec9c6b70a8cd6ed370598879b6270ad5e3fa7a952cc78badd68393399ac45/`,
  `inventory/coverage-manifest-v3.json` (sha256 `880dc854…`), `inventory/coverage-metadata-aj00-v2.json`;
  `experiments/aj00-closure-v1/gate-decision-aj00.json`, `preregistration-manifest-v3.json`.
- `experiments/aj08-corpus-v1/` (`freeze.json` sha256
  `0aaa7a1075ef6b091139dc52fc08144a553c4ceb26ba659b7804799cd9cfbca2`; `manifest.json`, `build.json`, `passages.json`);
  `experiments/aj08-closure-v1/` (`freeze.json` sha256
  `c983ea91c3a4b87401f98e8141d1d77c95ff291c215f6f797f7e3a6d128f5bc3`; `coverage-manifest.json`,
  `gate-decision-aj08.json`, `smoke/`); `inventory/source-acquisitions-aj08-v2.json`.
- Piloto: `review/dataset-card-240-v2.json`, `review/normalized-development-240-v1.json` (sha256 `8e4f2105…`),
  `review/semantic-grouping-240/`, `experiments/pilot240-development-split-v1/split.json`,
  `experiments/pilot240-bm25-fullsources-v1/`.
- dev28: `experiments/dev28-v1/dataset.json`; E0: `review/e0-cpp268-v1/adjudicated-development-v1.json`.
- Variantes: `experiments/natural-questions-v1*/`, `experiments/natural-questions-v2/` (`variants-tier2.json`,
  `audit-tier2-roundfinal.json`; freeze `9493fd10…`); `experiments/chat-vs-atenex-v1/inputs/questions-and-files.json`.
- HO-PE: `experiments/aj02-closure-v2/` (`freeze.json` sha256
  `297111e85b49133bb79fdec26c2cf28c1719495e84f1ae9419f8accc1e4d255a`; `heldout-freeze.json` sha256
  `3272edb9…`; `heldout-x1-freeze.json` sha256 `a6b77677…`; `dataset-card-HO-PE.json`, `gate-decision-AJ-02.json`).
  Addendum: `experiments/aj02-aj10-aj11-closure-report-addendum.md`.
- Ids de plan: AJ-00 (corpus), AJ-02 (conjuntos y prueba reservada), AJ-08 (nuevos dominios).

**Discrepancias.**
- El corpus se cita como de 95 documentos; `coverage-manifest-v3.json` lista 96 entradas porque añade la fe de erratas
  de la Ley 30076 (89 PDF + 7 HTML). Las mediciones usan los 95 originales.
- `Cap_6.tex` (AJ-08) habla de «209 recibos (914 archivos, 1 105 MB, 200 adquiridos, 7 parciales, 2 fallidos)» y dice
  que «nada de esto forma parte todavía de una versión del corpus evaluada». `aj08-closure-v1/coverage-manifest.json`
  coincide en 914 archivos y 200/7/2, y añade 1 solicitud omitida; además el cierre posterior construyó
  `aj08-corpus-v1` (483 documentos), evaluado solo con la prueba de humo de 20 preguntas. El tamaño de 1 105 MB no se
  verificó en los archivos abiertos.
