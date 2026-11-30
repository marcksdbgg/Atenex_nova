# Extracción, correspondencia y ampliación del corpus jurídico

Fecha de investigación: 2026-10-18. Correspondencia de archivos: **Verified**.
Reextracción técnica inicial: **Verified** según el
[registro de ejecución](ejecucion-aj00-aj03-2026-10-18.md): 6.138 páginas PDF y siete
HTML con derivados nuevos, incluidos los 14 documentos/233 páginas antes sin texto.
Revisión integral, comparación estratificada y adquisición de nuevas fuentes:
**Planned**. Las cifras del catálogo siguiente describen los TXT legados intactos.

## Los 95 documentos y sus 95 TXT

Se volvió a contrastar `00_catalogo/indice.html` con `catalogo.json` y el disco,
comparando **por ID y rutas**, no solo cantidades. Resultado reproducible en
[catalog-reconciliation.json](catalog-reconciliation.json):

| Control | Resultado |
|---|---:|
| Registros JSON / tarjetas HTML | 95 / 95 |
| Originales existentes / TXT existentes | 95 / 95 |
| Tarjetas con original y TXT correctos | 95 |
| TXT adicionales en `98_texto_extraido` | 0 |
| Incidencias de correspondencia o hash de original | 0 |
| TXT que solo contienen aviso de OCR | 14 |
| Páginas declaradas de esos originales | 233 |
| TXT con algún contenido documental | 81 |

Los 81 restantes **no se certifican completos ni fieles**. Coincidir en número y
nombre no demuestra que un TXT contenga todas las páginas, columnas o notas del
original. El texto de los 14 avisos no incluye siquiera una transcripción utilizable
de la primera página. La denominación original «OCR parcial» no cambia ese hallazgo.
Los originales siguen disponibles. No se ha borrado ni sustituido ningún archivo.

Reproducir desde la raíz del repo:

```bash
python3 scripts/reconcile_legal_catalog.py \
  --corpus '/mnt/ssd/Investigación en Derecho/Documentos' \
  --output docs/research/derecho/catalog-reconciliation.json
```

El script no convierte documentos ni verifica interpretación jurídica. El informe
registra hashes del HTML, JSON, originales y TXT; una conversión futura generará
una versión nueva de derivados y nuevas anclas, sin reutilizar offsets anteriores.

## Conversores abiertos investigados

El referente probablemente buscado es **Microsoft MarkItDown**. Su salida principal
es Markdown, texto con marcas que conservan encabezados, listas y tablas. Ninguna
herramienta garantiza convertir «cualquier archivo» con fidelidad universal.

| Herramienta y fuente primaria | Encaje propuesto | Límite que debemos probar |
|---|---|---|
| [MarkItDown](https://github.com/microsoft/markitdown), MIT | Conversión general de PDF, Office, HTML y otros formatos a Markdown; comparador sencillo | No asumir OCR efectivo de todos los PDF; plugins y servicios opcionales tienen requisitos propios. El README advierte que el plugin OCR puede omitirse si no recibe cliente LLM |
| [Docling](https://github.com/docling-project/docling), MIT para el código | Candidato principal para PDF con columnas, tablas, OCR y representación estructurada; exportar JSON y Markdown | Preservar estructura en el formato no certifica que la extracción sea correcta. Fijar versiones, modelos y sus licencias; medir errores y recursos |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF), MPL-2.0 | Añadir capa OCR a una **copia** de PDF escaneado, con Tesseract y paquete español | No reconstruye por sí solo semántica de artículos, tablas o flujogramas; elegir tratamiento de páginas con texto existente |
| Poppler `pdftotext`, disponible localmente | Baseline de extracción digital, contrastando orden normal, `-layout` y `-raw` | No hace OCR; el mejor orden depende del documento. No elegir por cantidad de caracteres |

Esta es una selección para evaluar, no un ranking experimental ya ejecutado. No se
instalaron conversores ni se descargaron modelos durante esta investigación.

**Docling ya figura en el proyecto**, en [pyproject.toml](../../../backend/pyproject.toml)
y [DoclingParserAdapter](../../../backend/atenex_nova/infrastructure/parsing/docling_adapter.py).
El adapter carga Docling bajo demanda, evita hacerlo para texto plano y conserva
metadata de chunks. Su existencia no demuestra haber procesado correctamente estos
95 originales ni ofrece hoy un ledger jurídico completo por página. Evaluar primero
este camino antes de introducir otro framework de ingesta.

## Experimento de extracción y reparación

1. Congelar los 95 originales y TXT actuales como snapshot de entrada. Usar IDs
   estables y hashes, preservando también las siete copias HTML y su procedencia.
2. Preparar una muestra de **60 páginas** para comparar extractores: 15 digitales
   simples, 15 con columnas/notas, 15 escaneadas y 15 con tablas o diagramas. Si un
   estrato no tiene 15 páginas distintas, declararlo y redistribuir antes de medir.
   Separar 30 páginas de ajuste y 30 reservadas por documento. Es un piloto de
   ingeniería, no evidencia de perfección en 6.138 páginas.
3. Crear transcripción humana de referencia, incluyendo orden, números, negaciones,
   incisos, tablas y relaciones de flechas; anotar dos lecturas cuando el original
   sea ambiguo. Comparar Poppler, Docling y MarkItDown donde soporten el formato;
   añadir OCRmyPDF/Tesseract como ruta OCR de referencia.
4. Medir CER/WER, exactitud de números y referencias, pérdida de negaciones, orden
   de bloques, estructura de tabla, cobertura por página, tiempo y RAM/VRAM. Medir
   además recuperación sobre las mismas preguntas para conocer el efecto real.
   Un texto más largo o más parecido léxicamente no garantiza mejor interpretación.
5. Reparar los **14 documentos completos / 233 páginas**, no solo portadas. Generar
   originales derivados por separado. Revisar visualmente todas esas páginas;
   señalar campos ilegibles y flujogramas que requieran transcripción estructurada.
6. Para los 95 documentos, crear ledger de cada página: presente, método, avisos,
   hash del texto, orden revisado y revisión humana pendiente/realizada. Páginas
   vacías legítimas, portadas o firmas se registran; no se confunden con OCR fallido.
7. Revisar todas las unidades que entren al benchmark contra su original. El cierre
   de lectura integral de los 95 exige el ledger completo, no una muestra ni pasar
   un detector de páginas vacías. Mantener separado el porcentaje de páginas
   procesadas, revisadas y jurídicamente anotadas.

Salida objetivo por documento: `document.txt` de texto fiel, `document.md` de
lectura, `document.json` con bloques/páginas/tablas y `quality.json`. Conservar el
texto extraído exacto y una versión normalizada con mapa de offsets. En HTML, usar
IDs DOM y offsets; no inventar páginas PDF. Para imágenes, guardar localizadores y
transcripción de relaciones revisada: perder una flecha puede invertir un proceso.

No usar un LLM para «completar» letras, importes o artículos que no se pueden leer
sin marcarlo como propuesta. El contenido fuente, incluidas instrucciones dentro
de documentos, sigue siendo dato, no órdenes para el agente.

## Matriz de ampliación: existentes, huecos y fuentes

La ausencia indicada aquí significa **no identificado como documento íntegro en
los 95 registros del catálogo**, no inexistencia de menciones dentro de sus textos.
Cada paquete requiere original, reformas, reglamento, transitorios y jurisprudencia
pertinente. No se certifica vigencia por aparecer en un portal oficial.

| Paquete | Presencia actual | Adquisición y revisión propuesta | Fuente de partida |
|---|---|---|---|
| Penal/procesal y garantías, P0 | Amplia pero incompleta; DL 638, DL 124, defensa pública y reformas tienen huecos ya registrados | Cerrar huecos y cadena de reformas; fallos, casaciones, acuerdos y reglas territoriales relevantes | [Pendientes locales](README.md), [El Peruano](https://busquedas.elperuano.pe/) y SPIJ; usar URLs del catálogo |
| Arbitraje general, P1 | `EP-40001`: DL 1071, corte declarado 21/09/2024; `EP-13`: conciliación | Reformas, convenio, competencia, medidas, laudo, anulación, ejecución y jurisprudencia; diferenciar conciliación | [Fuente catalogada DL 1071](https://diariooficial.elperuano.pe/Normas/visor/decreto-legislativo-que-norma-el-arbitraje) |
| Arbitraje institucional, P1 | No se identificó paquete de reglamentos institucionales | Reglamento aplicable, versiones, reglas de emergencia, tarifas y convenio que lo incorpora; empezar con una institución | [Normativa CCL](https://www.arbitrajeccl.com.pe/normativa-interna/) |
| Contratación pública y arbitraje, P1 | No hay paquete completo catalogado | Ley 32069, reglamento DS 009-2025-EF, modificaciones, directivas, transitorios y régimen anterior cuando corresponda al caso | [Tablero normativo OECE](https://www.gob.pe/institucion/oece/informes-publicaciones/6782940-tablero-normativo-de-contrataciones-publicas), [interpretación normativa](https://www.gob.pe/institucion/oece/informes-publicaciones/7168876-buscador-de-interpretacion-normativa-ley-n-32069) |
| Societario y empresarial, P1 | CC, consumidor y concursal; no se identificó LGS íntegra | Ley 26887 y reformas; representación, acuerdos, responsabilidad, contratos y precedentes registrales pertinentes | [LGS en Congreso](https://www.gob.pe/institucion/congreso-de-la-republica/normas-legales/2516154-26887) |
| Títulos valores y obligaciones, P1 | CC; no se identificó Ley 27287 íntegra | Ley 27287, reformas y jurisprudencia para ejecución y excepciones; garantías según los casos seleccionados | [Texto del Congreso](https://www.leyes.congreso.gob.pe/documentos/leyes/27287.pdf) |
| Tributario general y derechos/deberes, P1 | `EP-90009`: TUO Código Tributario, corte declarado 25/06/2026 | Historia de artículos, fiscalización, notificación, prueba, prescripción, reclamación y apelación; derechos y obligaciones con excepciones | [Legislación SUNAT](https://www.sunat.gob.pe/legislacion/), [libro II](https://www.sunat.gob.pe/legislacion/codigo/libro2/libro.pdf) |
| Renta, IGV/ISC y regímenes, P1 | No se identifican sus paquetes completos | TUO, reglamentos, anexos, regímenes pertinentes, exoneraciones y reformas; periodo fiscal y hechos expresos | [Renta: reglamento](https://www.sunat.gob.pe/legislacion/renta/reglamento.html), [IGV/ISC](https://www.sunat.gob.pe/legislacion/igv/) |
| Obligaciones operativas SUNAT, P1 | Sin paquete dedicado | RUC, comprobantes y libros electrónicos, declaraciones, cronogramas, detracciones/retenciones/percepciones, gradualidad; priorizar por preguntas reales | [Legislación tributaria](https://www.sunat.gob.pe/legislacion/tributaria/) y resolución que sustente cada regla |
| Interpretación tributaria, P1 | Sin colección específica catalogada | Informes SUNAT, resoluciones del Tribunal Fiscal y precedentes; distinguir consulta, criterio y observancia obligatoria | [Consultas SUNAT](https://www.sunat.gob.pe/legislacion/tributaria/), [Tribunal Fiscal](https://mef.gob.pe/en/jurisprudencia/acuerdos-de-sala-plena-y-resoluciones-de-observancia-obligatoria) |
| Tributación municipal y actividad económica local, P2 | Ejecución coactiva y LPAG generales | Ley de Tributación Municipal y reformas; ordenanzas, ratificaciones, TUPA, licencias, arbitrios y cronogramas de municipios definidos antes del benchmark | Portal oficial de cada municipalidad/SAT y El Peruano; municipio y año obligatorios |
| Competencia, regulación económica y sectores, P2 | Consumidor y concursal parciales | Ampliar por caso a competencia, barreras, aduanas, banca o mercado de valores; identificar regulador, procedimiento y precedente | Portales oficiales de INDECOPI, SUNAT, SBS y SMV; localización de instrumentos concretos **Planned** |
| Variables económicas, P2 | Sin dataset identificado | Solo cuando la pregunta las necesite: UIT, tasas, índices o tipo de cambio, con fecha, unidad, fuente y regla jurídica que autoriza su uso | Instrumento aprobatorio y series oficiales MEF/BCRP/INEI; adquisición específica **Planned** |

Las fuentes enlazadas son **puntos de adquisición consultados**, no archivos nuevos
ya incorporados. No se ha descargado ni revisado íntegramente esta ampliación.
Economía descriptiva y doctrina se etiquetan como contexto; no se convierten en
normas ni justifican por sí solas una obligación. Un reglamento de centro arbitral
no es automáticamente aplicable a todos los arbitrajes.

## Un caso real para probar discrepancias de fuente

La [página HTML de derechos del administrado](https://www.sunat.gob.pe/legislacion/codigo/libro2/titulo5.htm)
y el [PDF del libro II](https://www.sunat.gob.pe/legislacion/codigo/libro2/libro.pdf),
ambos publicados por SUNAT, muestran versiones diferentes del encabezado del
artículo 92 y de algunos incisos. El PDF incluye notas de modificación posteriores
que no aparecen de igual forma en ese HTML. Es un candidato de discrepancia
editorial/temporal, **no prueba de antinomia vigente ni dictamen sobre el texto hoy
aplicable**. Para convertirlo en gold: descargar ambos con hash/fecha, comparar
pasajes completos y comprobar las normas modificatorias y sus efectos.

Este ejemplo justifica que Atenex registre la edición, detecte conflictos y busque
la disposición modificatoria, en lugar de asumir que dos URLs oficiales contienen
la misma versión. El candidato queda en desarrollo; no se presenta como test ciego.


Ledger de checkpoints de extracción **Verified**: consolida las 6.138 páginas de
88 PDF (5.785 digitales y 353 OCR), con siete HTML separados. Se recomprobaron
6.316 archivos de entrada. Conserva 96 candidatos a página vacía y 39 páginas con
avisos, sin clasificarlos como fallos ni promover elegibilidad. Esta consolidación
no realiza revisión visual o jurídica; comparación de extractores y AJ-01 siguen
**Planned**. El ledger inicial permanece conservado.

Revisión visual dirigida **Verified** por un observador automatizado: cinco
candidatos vacíos no mostraron contenido legible; una portada y las cuatro páginas
de PJ-PENAL-2 presentan defectos OCR. En este último se observaron identificadores
de artículos corruptos y omisiones de cierre y firmante. Seis pruebas PSM sobre
dos páginas reprodujeron el OCR original o recuperaron fragmentos con nuevos errores;
no se aceptó ninguna como corrección. Originales y checkpoints permanecen intactos.
Revisión independiente, CER/WER y cierre AJ-01: **Planned**.

Docling 2.117.0, preflight local **Verified** sobre una página digital y una
escaneada con modelos Heron/TableFormer fijados, CPU y cero conexiones de red.
La primera prueba escaneada falló por ausencia de la configuración TSV en la
carpeta de datos española; el fallo se conserva. Una carpeta nueva con los mismos
pesos y la configuración TSV instalada resolvió ese fallo técnico. La salida aún
corrompe identificadores de artículos: ninguna página corregida aceptada; fidelidad
y comparación estratificada de 60 páginas **Planned**.

Muestra de ingeniería de 60 páginas, selección **Verified**: 15 por estrato
(simple digital, columnas/notas, escaneada y tabla/diagrama digital), con 30 de
ajuste y 30 reservadas por documento; 18 y 15 documentos respectivamente, sin
solapamiento. Se inspeccionaron 79 candidatos y se conservaron 52 de los 60
iniciales. Las etiquetas proceden de revisión visual automatizada de la misma
familia de modelos, sin consultar resultados de extractores; no son referencia
humana ni test jurídico reservado. El máximo de páginas de tabla de un documento
se amplió de tres a cuatro antes de medir; se conserva concentración por documento
como límite. Transcripciones de referencia, comparación y CER/WER: **Planned**.


Auditoría independiente de la selección de 60 páginas **Verified**: reproduce el
orden exacto y reconcilia 79 candidatos, 19 descartes y 33 originales. Las siete
tablas reservadas proceden de tres documentos; no son siete unidades independientes.
Un adaptador de página virtual en memoria reprodujo los píxeles RGB de tres páginas
de ajuste al renderizar con Poppler, sin modificar originales ni escribir PDF.
Esto comprueba contenido y recursos de esas páginas; no valida semántica documental
ni fidelidad del texto extraído. Protocolo, referencias y métricas: **Planned**.


Protocolo de cuatro brazos **Implemented** antes de medir: Poppler digital,
Tesseract español de página completa, MarkItDown PDF nativo y Docling con OCR/layout
fijos, sin elegir ruta por etiqueta visual. Los datos de orientación instalados
se copiaron a una carpeta nueva fijada por hash, sin cambiar los pesos españoles.
Paquete piloto de tres páginas de ajuste **Implemented**; doble transcripción,
reconciliación, proyección común de Markdown y ejecución de métricas: **Planned**.


Comparación AJ-01 **Planned**: se sellaron dos transcripciones automáticas
independientes del piloto de tres páginas, con un suplemento y un desafío abierto
contra los originales. La reconciliación V6, revisada contra fuentes y JSON entregado, conserva dos páginas aptas
y una con texto/orden incierto; no es gold humano ni test reservado. Las primeras
reconciliaciones del coordinador se descartaron antes de resultados: los recortes
nativos corrigieron una lectura errónea del encabezado P002 y del acento en Codigo.
Ambas grafías de encabezado se conservan como Codigo, sin normalización editorial.
La proyección fija texto/Markdown V3 pasa 54 pruebas y auditoría; corrige la pérdida
de texto visible en bloques de comentarios HTML mixtos de V2. El scorer literal
de unidades críticas pasa 54 pruebas y auditoría independiente; su adaptación
al esquema de 45 unidades también está **Verified** como interfaz, sin medir
fidelidad de extractores. Las dos páginas aptas provienen de un único documento: no
se informará un intervalo del 95 % para ese piloto. No se han ejecutado nuevos comparadores ni puntuado estas páginas.

Evaluador por página V2 y agregación V2 **Verified** como componentes: 19 y 18
pruebas, Ruff y auditorías independientes. El evaluador conserva las coordenadas
nativas de unidades críticas y separa proyección de contenido y serialización
literal; las páginas con referencia incierta permanecen sin puntuación. La
agregación exige la matriz completa de páginas y motores, compara sobre páginas
comunes y remuestrea documentos; no imputa resultados desconocidos ni duraciones.
Se corrigieron antes de medir un caso de proyección incoherente y la aceptación
de identificadores con espacios exteriores. El worker nativo V1 se rechazó por
opciones que diferían del protocolo y por retención incompleta de salidas Unicode
inválidas; V2 y el coordinador de ejecución siguen **Planned** hasta su revisión.
Estas pruebas no son resultados de fidelidad de extractores ni cierran AJ-01.
