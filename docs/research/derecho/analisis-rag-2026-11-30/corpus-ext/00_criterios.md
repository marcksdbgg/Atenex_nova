# corpus-ext — criterios y topes (fijados antes de descargar o contar nada)

Fecha: 2026-12-15. Escrito antes de cualquier descarga, enumeración de fuentes o recuento de menciones.
No se han leído los ítems del benchmark ni el detalle de los errores de E3 (README «E3 v2», forense) para elegir fuentes.

## Categorías (prioridad 1 > 2 > 3 > 4)

1. **Jurisprudencia vinculante / plenaria de la Corte Suprema y plenos del PJ** — todo lo que el PJ publique de:
   Acuerdos Plenarios penales (ordinarios y extraordinarios, 2005–2026), Sentencias Plenarias Casatorias penales,
   Plenos Casatorios Civiles (todos), Plenos Jurisdiccionales Supremos (laboral/previsional, constitucional y
   contencioso administrativo), Plenos Jurisdiccionales Nacionales (civil, procesal civil, penal, procesal penal,
   laboral, familia, comercial, contencioso administrativo, constitucional). Se omite lo que ya está en el corpus
   (mismo pleno/acuerdo ya incluido como documento o compilación oficial).
2. **Precedentes vinculantes del TC**: lista oficial del TC; se descarga cada sentencia que falte en el corpus.
3. **Normas modificatorias citadas por el propio corpus**: se extraen de los textos ya ingeridos las notas del tipo
   «(*) … modificado / incorporado / derogado / sustituido … por la Ley N° X / D. Leg. N° Y / D.S. …» y se descarga
   cada norma citada que no esté ya en el corpus. Además se comprueba si las normas principales del catálogo
   (NORMS de experimentos/e4/common.py) tienen edición consolidada oficial más reciente (MINJUS ediciones oficiales
   en gob.pe, SPIJ gratuito) y, si la hay, se añade como documento nuevo (no se borra la anterior).
   Orden de descarga dentro de la categoría: por número de notas que la citan (desc.), luego por tipo y número.
4. **Normas con rango de ley o reglamentos muy citados y ausentes**: se cuentan las menciones «Ley N° X»,
   «Decreto Legislativo N° X», «Decreto Supremo N° X-AAAA-SIGLA» en todo el corpus actual.
   Umbral fijo: **≥ 25 menciones en ≥ 5 documentos distintos** y norma no presente en el corpus
   (ni en el catálogo NORMS ni como documento propio). Orden por menciones (desc.).

## Topes de volumen
- Total de descargas ≤ 3 GB y ≤ 1.500 archivos; archivo individual ≤ 150 MB.
- Categoría 1: ≤ 700 documentos. Categoría 2: ≤ 150. Categoría 3: ≤ 500 normas. Categoría 4: ≤ 80 normas.
- Pasajes nuevos ≤ 80.000 (si se supera, se recortan las categorías de menor prioridad: 4, luego 3 por el final de su orden).

## Fuentes permitidas
pj.gob.pe, tc.gob.pe, elperuano.pe / busquedas.elperuano.pe, spij.minjus.gob.pe, gob.pe (incl. cdn.www.gob.pe),
congreso.gob.pe, leyes.congreso.gob.pe, minjus.gob.pe, sunarp.gob.pe. Nada más. Sin CAPTCHA, sin login; ≥ 1 s entre
peticiones al mismo host; User-Agent genérico.

## Exclusiones
- Cualquier cuadernillo, solucionario, balotario o clave de exámenes notariales o JNJ/CNM (por URL/título y por el filtro).
- Filtro automático de contaminación: n-gramas de 13 palabras (minúsculas, solo palabras \w+) de cada documento nuevo
  contra (a) el texto de todas las preguntas de exams-benchmark-v1/inputs/items-*.json, (b) inputs/questions/*.jsonl, y
  (c) el texto de todos los archivos de acquisitions/exams-v1/ (cuadernillos y solucionarios, incluidos los no
  convertidos en ítems; conjunto reservado). Un solo n-grama compartido ⇒ documento descartado y registrado.
  Para no descartar por frases legales literales (citas textuales de un artículo que también aparecen en un
  enunciado), el descarte es igualmente automático: la regla es conservadora y se documenta cuántos caen.
