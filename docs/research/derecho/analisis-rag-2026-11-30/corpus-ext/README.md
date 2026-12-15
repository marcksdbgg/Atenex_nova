# corpus-ext — ampliación sistemática del corpus jurídico peruano (2026-12-15)

Estado: `Implemented` (corpus, embeddings, cachés v2 e índice v2 construidos). Medido en el conjunto reservado: ver `../experimentos/holdout/README.md`. Lo marcado `Verified` se comprobó
expresamente (ver §8). Sin revisión jurídica ni visual de los textos (`Planned`). E3 no se re-ejecutó sobre v2; el corpus v2 se usó en el conjunto reservado.

- Datos: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/corpus-ext-2026-12/`
  (`raw/` PDFs descargados — datos no confiables, `downloads.jsonl` manifiesto de descargas, `text/`, `pages/`,
  `passages.json`, `manifest.json`, `build.json`, `embeddings/documents-NNNN.json`).
- Código, cachés e índice: este directorio (`code/`, `corpus-v2.pkl`, `bm25-v2.pkl`, `emb-v2.npy`, `index-v2.json`,
  `index_summary-v2.json`, `index_texts-v2.json`, `work/` intermedios, `logs/`). Todo lo grande está en `.gitignore`.
- No se tocaron `forense/corpus.pkl`, `bm25.pkl`, `emb.npy` (sha256 idénticos antes/después), ni
  `experimentos/e4/index*.json`, ni `exams-benchmark-v1/`, `freeze*.json`, `sealed-keys/` ni los corpus existentes.

## 1. Criterios (fijados antes de descargar: `00_criterios.md`)

Selección por categoría, sin mirar los ítems ni el detalle de errores de E3:
1. Jurisprudencia vinculante/plenaria del PJ: todos los PDF de los listados oficiales del CIJ y de la Sala Penal Permanente
   (Acuerdos Plenarios penales y de otras materias, Sentencias Plenarias, Plenos Casatorios Civiles, ejecutorias/precedentes
   vinculantes por materia, Plenos Jurisdiccionales Supremos y Nacionales por año; se excluyen distritales/regionales).
2. Precedentes vinculantes del TC (lista oficial).
3. Normas citadas en las notas «(*) … modificado/incorporado/derogado/sustituido … por Ley/D. Leg./D.S./D.U.» del corpus
   actual y ausentes de él (2.957 notas → 626 normas, 529 ausentes); y ediciones consolidadas oficiales más recientes de las
   normas principales del catálogo.
4. Normas con ≥ 25 menciones en ≥ 5 documentos del corpus y ausentes (umbral fijado antes del recuento): 39 normas.

Topes: ≤ 3 GB y ≤ 1.500 archivos; cat. 1 ≤ 700, cat. 2 ≤ 150, cat. 3 ≤ 500, cat. 4 ≤ 80; ≤ 80.000 pasajes nuevos.
Usado: 913 trabajos, 904 PDF (834 únicos por sha256), 1,60 GB; 14.124 pasajes. Ningún tope se alcanzó.

Reglas de construcción adicionales (fijadas en el código antes de ver resultados): texto extraído idéntico → se descarta el
duplicado; documento «redundante» si ≥ 80 % de sus 13-gramas ya están en el corpus actual o en un documento nuevo anterior
(orden de prioridad cat. 1 > 2 > 3 > 4). Desviación: el tope operativo de páginas OCR se subió de 6.000 a 9.000 durante la
extracción porque dejaba ~310 páginas sin OCR (se usaron ~6.300).

## 2. Fuentes y conteos por categoría

| Categoría | Fuente | Descargados | Incluidos | Pasajes |
|---|---|---|---|---|
| 1 Jurisprudencia PJ | pj.gob.pe: CIJ Jurisprudencia sistematizada (Acuerdos Plenarios, Ejecutorias vinculantes), SPP «Acuerdos plenarios y sentencias vinculantes», CIJ Plenos Jurisdiccionales 1997–2024 (supremos y nacionales) | 482 | 273 | 8.186 |
| 2 Precedentes TC | (sin lista oficial accesible, ver §3) | 0 (1 intento fallido) | 0 | 0 |
| 3 Normas de notas modificatorias | leyes.congreso.gob.pe (Archivo Digital de la Legislación: Leyes, D. Leg., textos TXM) | 402 de 410 | 297 | 5.268 |
| 3 Ediciones consolidadas | gob.pe (MINJUSDH, colección «Ediciones oficiales») | 1 | 0 (contaminación) | 0 |
| 4 Normas muy citadas | leyes.congreso.gob.pe | 19 | 15 | 670 |
| **Total** | | **904** | **585** | **14.124** |

Detalle cat. 1 incluidos (documentos / pasajes): acuerdos plenarios penales 41/916; sentencias plenarias y ejecutorias SPP
27/551; plenos casatorios civiles 4/714; acuerdos plenarios laborales y previsionales 8/92; ejecutorias/precedentes
vinculantes penal 78/2.111, laboral 18/469, contencioso-administrativo 8/126, previsional 2/38, constitucional 1/36; plenos
jurisdiccionales supremos 24/1.230; plenos jurisdiccionales nacionales 62/1.903 (fuerza: no vinculante, acuerdos de jueces).
Incluye, p. ej., AP 7-2023 del XII Pleno, AP Extraordinario 1-2024 y comunicados aclaratorios del XII Pleno.

Ediciones consolidadas (cat. 3): las normas principales del corpus ya están al día (CP 02/07/2026, CPP 21/07/2026,
CC 23/01/2025, CPC 07/06/2025, TUO LPAG 30/04/2026…). La única edición oficial MINJUS posterior es el TUO de la Ley 27444
actualizado al 08/07/2026; se descargó, pero cayó en el filtro de contaminación (110 13-gramas compartidos).

## 3. Lo saltado y por qué

- **D.S. y D.U. (127 normas: 114 D.S. + 5 D.U. de cat. 3; 8 D.S. de cat. 4)**: sin fuente permitida usable. SPIJ
  (`spij-ext-back`) exige autenticación/token incluso en su versión gratuita; El Peruano (busquedas/diariooficial) devolvió
  CAPTCHA en la adquisición anterior. No se intentó evadir nada. Lista en `work/skipped_normas.json`.
- **8 normas** sin PDF en ninguna ruta del Congreso (404): D. Leg. 1585 y 1247; Leyes 31105, 32549, 32678, 32684, 32697, 32704.
- **Cat. 2 (TC)**: no hay lista oficial accesible dentro de los dominios permitidos. `tc.gob.pe/jurisprudencia/precedentes-vinculantes/`
  da 404; el buscador `jurisprudencia.sedetc.gob.pe` es otro dominio, es una app JS que carga librerías de CAPTCHA y no se
  usó. Las 480 notas de prensa del listado oficial (80 páginas, 2025–2026) no anuncian precedentes nuevos. El corpus ya tiene
  70 sentencias con precedente y los dos tomos MINJUS de precedentes. Un candidato hallado por búsqueda (01501-2023-PA) resultó
  ser otro caso (el precedente Paucara es 01301-2023-PA, ya presente). **Aviso**: la API WordPress de `tc.gob.pe` publica
  entradas de spam (casinos) inyectadas; solo se usaron PDFs de `/jurisprudencia/` y nada se descargó de esas entradas.
- **PJ**: 20 páginas de plenos con bucle de redirección (enlaces rotos del portal); listados del CIJ que acaban en 2019
  (lo posterior se cubre por «Plenos Jurisdiccionales 2020–2024 › Supremos»); no hay carpeta de plenos 2025 en el portal.
  Se aceptaron las cookies estándar del portal (cookie jar normal); no apareció ningún CAPTCHA. `logs/blocked_events.log` no
  llegó a crearse: ningún host bloqueó.
- **Sin texto útil**: 3 PDFs (escaneados con OCR vacío).
- **Normas sin artículos indexables**: 111 de las 312 normas nuevas no tienen encabezados «Artículo N» reconocibles (leyes de
  artículo único, OCR de escaneos antiguos); están en el corpus pero no en el índice estructural.

## 4. Filtro de contaminación

Referencia (`code/02_contam_ref.py`, único uso de esos archivos): 13-gramas (`\w+` en minúsculas, hash blake2b-64) de
`items-{dev,test,essay}.json` (prompt + opciones), `inputs/questions/*.jsonl` (14 archivos: enunciado, contexto, opciones) y
los 270 archivos de `acquisitions/exams-v1/` (149 PDF por pdftotext + OCR de 508 páginas sin capa de texto, 121 JSON):
287 fuentes, 447.281 13-gramas. Regla: un solo 13-grama compartido ⇒ documento descartado.

- **184 documentos descartados** (cat. 1: 117; cat. 3: 63; cat. 4: 3; edición TUO 27444: 1). Mediana 5 13-gramas compartidos
  (mín. 1, máx. 265); 71 comparten ≤ 3 y 131 ≤ 10. Coinciden con archivos de exams-v1 en 181 casos, con items en 83 y con
  questions en 16 (un documento puede coincidir con varios). Registro completo (título, URL, nº de 13-gramas, archivos de
  referencia coincidentes, sin texto) en `manifest.json › excluded`.
- La regla es muy estricta: aplicada al corpus actual, **236 de sus 733 documentos** la incumplirían
  (`work/baseline_existing_overlap.json`), sobre todo porque los enunciados citan artículos de ley literalmente. Por eso
  caen, p. ej., los Plenos Casatorios III, IV, V, VII y IX, varios acuerdos del XII Pleno y el TUO LPAG 2026. Si se quiere una
  variante menos estricta (p. ej., descartar solo pasajes o exigir > k 13-gramas), los datos para decidirlo ya están en el
  manifiesto; no se aplicó.
- `Verified`: 0 13-gramas compartidos en los 585 documentos y en los 14.124 pasajes incluidos (recomprobación independiente).
- Además se excluyeron por URL/título los patrones de cuadernillo, solucionario, balotario, clave o examen (`code/dl.py`).

## 5. Otras exclusiones

319 descartes en total: 184 contaminación, 81 redundantes (≥ 80 % de 13-gramas ya presentes: 40 de cat. 1, 40 de cat. 3,
1 de cat. 4), 51 texto idéntico a otro documento nuevo (el mismo PDF enlazado desde CIJ y SPP), 3 sin texto. Limitación:
los documentos escaneados que ya estaban en compendios del corpus (p. ej., acuerdos plenarios 2009–2012, Plenos Casatorios
I, II, VI y VIII) pueden quedar por debajo del 80 % por diferencias de OCR y entrar como casi duplicados.

## 6. Tamaño final

- Nuevo: 585 documentos, 14.124 pasajes, 13,8 M caracteres, ≈ 2,08 M palabras, ≈ 3,5 M tokens (caracteres/4); 5.279 páginas,
  de ellas 3.830 por OCR (tesseract spa, tessdata del proyecto fijada por sha256, 200 dpi, oem 1, psm 3).
- corpus-v2 = corpus actual (85.662 pasajes, 733 documentos) + nuevo: **99.786 pasajes, 1.318 documentos**.
- Índice estructural v2: 257 normas, 12.223 artículos (las 56 normas de v1, idénticas; 201 nuevas con 1.534 artículos, 66
  «completas» según el criterio de E4).

## 7. Formato y rutas

- Pasajes: mismo formato que exams-corpus-v1 (`id`, `document_id`, `source_sha256`, `extraction_sha256`, `version_id`,
  `start`, `end`, `text`, `page_start`, `page_end`), generados con la función congelada `windows` de aj08 (1.200 caracteres,
  paso 1.000, página = saltos de página + 1). `document_id` = `<id de trabajo>-F01` (prefijos `C1-`, `C3-`, `C4-`).
- `manifest.json › documents`: título, categoría, URL, sha256, rol, fuerza vinculante, motivo de inclusión, método de
  extracción, páginas OCR, solape con el corpus actual. `downloads.jsonl`: cada intento (URL, archivo, bytes, sha256, fecha
  UTC, categoría, motivo, URLs probadas antes).
- Embeddings: Ollama local `embeddinggemma:bf16-stock` (digest 2c98a358…), prefijo `title: {document_id} | text: `,
  `truncate: false`, lotes de 8, trozos de 400, mismo formato que `exams-benchmark-v1/runs/atenex/embeddings-new`.
- Cachés v2 (mismo esquema y uso que las de forense):
  - `corpus-v2.pkl`: `{'P', 'titles', 'roles'}`; pasajes nuevos con `part='corpus-ext'`. `ids = list(P)`; las primeras 85.662
    claves coinciden en orden con `forense/corpus.pkl`.
  - `emb-v2.npy`: float32 (99.786 × 768), filas normalizadas en el orden de `ids`; las primeras 85.662 filas son `emb.npy`.
  - `bm25-v2.pkl`: misma clase `BM25` de `forense/06_first_stage.py`, guardada desde `__main__` (cargar como en
    `experimentos/e3/deep.py`, con la clase definida en el script que carga).
- Índice v2: `code/08_index_v2.py` es copia de `experimentos/e4/01_index.py` con solo dos cambios (importa `common_v2` y
  escribe `index-v2.json`, `index_summary-v2.json`, `index_texts-v2.json`). `code/common_v2.py` carga `e4/common.py` por ruta
  y sustituye `corpus()` por corpus-v2; `NORMS` v2 = NORMS de E4 + `code/norms_new.py` (312 claves `L<n>`/`DL<n>`, nombre,
  documento).

## 8. Verificación (`Verified`)

- sha256 de cada PDF recalculado contra `downloads.jsonl` al construir.
- Contaminación: 0 13-gramas compartidos en lo incluido (§4).
- Embeddings: re-embebidos 24 pasajes existentes al azar (semilla 20261215) con el mismo método: coseno mínimo 0,99999997
  con `emb.npy` (`work/embed_equivalence_check.json`).
- Cachés: prefijo de `corpus-v2.pkl` y de `emb-v2.npy` idéntico a las originales; sha256 de `forense/corpus.pkl`,
  `bm25.pkl`, `emb.npy` sin cambios; `bm25-v2.pkl` carga y cubre 99.786 pasajes; prueba de humo con 3 consultas genéricas
  (`work/verify_v2_smoke.json`): BM25 y denso devuelven los documentos nuevos esperados.
- Índice v2: las 56 normas de v1 salen idénticas; dos ejecuciones dan el mismo sha256.
- No verificado: calidad jurídica, completitud de los listados del PJ frente a la realidad, efecto en E3 (`Planned`).

## 9. Cómo regenerar

Desde cualquier directorio (los scripts usan rutas absolutas; Python con `-I`, y `-B` donde se indica):

```
python3 -I code/01_citas.py                    # notas modificatorias y menciones -> work/citas.json
python3 -I code/02_contam_ref.py               # referencia de contaminación -> work/contam_ref.json
python3 -I code/03_jobs_normas.py              # trabajos cat. 3/4
python3 -I code/crawl_pj.py work/crawl_pj_juris.json 500 <semillas CIJ/SPP>      # ver logs/ y 09_jobs_juris.py
ALLOW_RE='…' python3 -I code/crawl_pj.py work/crawl_pj_plenos.json 400 <raíz plenos>
python3 -I code/09_jobs_juris.py               # trabajos cat. 1
python3 -I code/dl.py work/jobs_normas.json    # (ídem jobs_juris.json, jobs_juris_plenos.json, jobs_misc.json)
python3 -I code/10_selection.py
python3 -I -B code/05_build.py --warm          # extracción/OCR con caché (work/extract_cache)
python3 -I -B code/05_build.py                 # filtros + pasajes + manifest
python3 -I -B code/06_embed.py                 # requiere Ollama local
python3 -I -B code/07_caches.py                # corpus-v2.pkl, emb-v2.npy, bm25-v2.pkl
python3 -I -B code/08_index_v2.py              # índice estructural v2
python3 -I code/11_stats.py; python3 -I -B code/12_verify_v2.py
```

Las descargas son idempotentes (`dl.py` salta lo ya registrado); la red usa ≥ 1,6 s entre peticiones por host,
User-Agent genérico, solo dominios permitidos (`code/net.py`) y abandona un host si detecta CAPTCHA. Sin llamadas a APIs
de LLM facturadas; sin commits.
