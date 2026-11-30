# Corpus jurídico peruano: inventario y análisis inicial

Fecha: 2026-10-18. Integridad y escaneo: **Verified**. Lectura jurídica completa,
reconciliación de versiones y validación del benchmark: **Planned**.

Fuente local: `/mnt/ssd/Investigación en Derecho/Documentos/`.

Continuación: [extracción y ampliación del corpus](extraccion-y-cobertura.md) y
[plan completo de Atenex jurídico](../../plan-atenex-juridico.md). La nueva
[reconciliación HTML/JSON/archivos](catalog-reconciliation.json) confirma que los
95 documentos tienen sus 95 TXT correctos asociados; no resuelve los 14 avisos ni
certifica completitud de los otros 81.
Autoridad del inventario original: `00_catalogo/catalogo.json`, `LEEME.txt` y
`00_catalogo/cobertura_y_pendientes.txt`. Se conservan sin cambios.

## Qué contiene y qué se verificó

95 fuentes: **88 PDF y 7 HTML**, con **6.138 páginas declaradas**. Sus 95 TXT suman
**2.982.986 palabras** separadas por espacios y **24.573.911 caracteres**, incluidos
avisos. Se leyeron todos los bytes de los originales para calcular SHA-256 y todos
los TXT para el escaneo. Los 95 hashes de originales coinciden con el catálogo.
No son 95 códigos distintos: hay compilaciones, reglamentos, manuales, sentencias,
ediciones históricas y fuentes que se superponen.

El escaneo localizó 24.863 menciones léxicas de artículos, 6.694 menciones de normas,
2.620 marcadores de excepción y 4.725 marcadores de cambios. **No son cantidades de
relaciones jurídicas resueltas**: puede haber repeticiones, omisiones o usos no
normativos. Los candidatos guardan posición para revisión, no inferencias legales.

## Bloqueos de fuente

Catorce TXT contienen únicamente este aviso, sin texto OCR debajo:

> [OCR SOLO DE LA PRIMERA PÁGINA. Consultar PDF completo; reconocimiento no corregido.]

Corresponden a 233 páginas de PDF. Ni siquiera permiten inferir que la primera
página esté transcrita. Deben extraerse/OCR y revisarse, o excluirse explícitamente
del conjunto respondible; no rellenarlos con conocimientos del modelo.

| ID | Páginas PDF declaradas |
|---|---:|
| OEA-30077 | 9 |
| PJ-CIVIL-8 | 12 |
| PJ-CIVIL-9 | 13 |
| PJ-CIVIL-7 | 13 |
| PJ-CIVIL-10 | 29 |
| PJ-FLUJO-4 | 1 |
| PJ-FLUJO-2 | 1 |
| PJ-FLUJO-3 | 1 |
| PJ-FLUJO-1 | 1 |
| PJ-PENAL-1 | 48 |
| PJ-PENAL-3 | 28 |
| PJ-PENAL-5 | 25 |
| PJ-PENAL-2 | 4 |
| PJ-PENAL-4 | 48 |

En algunas compilaciones el TXT mezcla columnas: una regla puede quedar intercalada
con otro artículo. Las semillas usan una extracción alternativa `pdftotext -raw`
y anclas propias, pero tampoco se declara que ese extractor resuelva todos los
problemas de lectura. Conservar encabezados, notas de modificación y separación
entre ley y reglamento; eliminar un pie de página indiscriminadamente puede perder
la identidad de la versión.

## Cobertura normativa: límites conocidos

La fecha de consulta/descarga del 17 de octubre no actualiza automáticamente las
compilaciones. Cortes declarados: CPP 21/07/2026; CPC 07/06/2025; Nuevo CPC
05/11/2024; NLPT 24/01/2026; LPAG 30/04/2026; Constitución 11/12/2024; Código Civil
23/01/2025; conciliación 17/11/2021. Donde no hay corte declarado no se inventa uno.

El propio catálogo identifica ausencias o cobertura parcial: DL 638 de 1991 y DL 124
no están completos; defensa pública aporta solo el artículo 3.g de la Ley 29360;
Ley 30077 es texto de 2013; DL 1094 y Ley 32735 no completan por sí solos la cadena
de reformas. El inventario advierte una compilación LPAG más reciente que la incluida.
Tampoco contiene toda la implementación territorial ni todos los aranceles o
regímenes sectoriales. Estos gaps impiden certificar un corpus íntegramente vigente.

## Mapa de procesos para la lectura jurídica

Esta tabla organiza la investigación; no afirma que todos los regímenes sigan el
mismo procedimiento ni que ya se hayan leído jurídicamente completos.

| Área | Secuencia que hay que reconstruir | Fuentes y controles |
|---|---|---|
| Penal / procesal penal | Inicio de investigación → diligencias y derechos → coerción → etapa intermedia → juzgamiento → impugnación → ejecución | CPP, CP, Constitución, leyes especiales, TC, casaciones, protocolos; distinguir norma de manual |
| Salidas y procesos especiales | Supuesto habilitante → requisitos → intervención fiscal/judicial → acuerdo/decisión → efectos | Guías MINJUS y CPP; guía práctica no desplaza norma ni reforma posterior |
| Adolescentes | Edad/hechos → régimen competente → medidas → decisión y ejecución | CRPA, Código de Niños, Ley 32330 y fallo TC; distinguir reconducción de absolución |
| Extinción de dominio | Presupuestos → trámite → medidas → decisión y efectos temporales | DL 1373, Ley 32326, reglamento y sentencia; no confundir declaración parcial con derogación total |
| Constitucional | Derecho y acto lesivo → procedencia/vía previa → tutela → efectos | Constitución, Nuevo CPC y jurisprudencia; excepción de procedencia no decide el fondo |
| Civil / familia | Pretensión → conciliabilidad → competencia/admisibilidad → prueba → decisión → ejecución | CPC, CC, leyes especiales y TUO 30364; separar prohibido, obligatorio y facultativo |
| Laboral | Competencia → vía → audiencia/prueba → acuerdo o sentencia → recurso | NLPT, plenos y manuales; derechos disponibles y rol del trabajador |
| Administrativo | Acto/omisión → vía administrativa → excepción → pretensión judicial | LPAG y TUO 27584; correspondencia entre numeración original/TUO |
| Arbitraje | Materia disponible → convenio → competencia → procedimiento → laudo/control | DL 1071; forma escrita puede incluir comunicación electrónica |
| Internacional / histórico | Jerarquía, ámbito y versión relevante → regla aplicable | CADH, PIDCP y textos anteriores; coexistencia temporal no significa libre sustitución |

## Relaciones concretas observadas

- **Remisión protectora:** TUO 30364, artículo 40, remite al CPP 194.3; permitir que
  una víctima solicite participar no convierte su asistencia en obligación general.
- **Renumera:** ese artículo 40 incluye la nota «texto según artículo 25» de la ley
  de origen; citar «artículo 25 del TUO» confunde identidades.
- **Regla/excepción:** conciliación 7, 7-A y 9 distinguen disponibilidad, no
  procedencia e inexigibilidad. No se pueden colapsar en una etiqueta booleana.
- **Cadena de requisitos:** TUO 27584, 5.4 → 20.2 → 21.1; excepción al agotamiento
  no elimina el reclamo escrito previsto para esa pretensión.
- **Concurrencia:** CPP 268 no reduce prisión preventiva al umbral de pena; su
  relación con los principios del 253 permite detectar respuestas incompletas.
- **Autoridad:** TC-INVESTIGACION-III contiene un fallo y votos singulares distintos.
  Recuperar una frase del voto no autoriza atribuirla a la decisión del Tribunal.
- **Efecto procesal:** TC-32330 dispone reconducción de investigaciones juveniles;
  «archivo» aislado no sustenta «absolución».
- **Temporalidad:** Constitución 103 y CP 6/8 exigen más que elegir el PDF reciente.

Son observaciones del snapshot y candidatos de evaluación, no dictámenes de
aplicabilidad actual. Las citas exactas y localizadores están en
[seed-cases.json](seed-cases.json); las sentencias también pueden contrastarse en
[TC, investigación III](https://www.tc.gob.pe/jurisprudencia/2026/00005-2025-AI.pdf)
y [TC, Ley 32330](https://www.tc.gob.pe/jurisprudencia/2026/00023-2025-AI.pdf).

## Continuación de lectura completa

Trabajar por familias de normas, empezando por penal/procesal penal y sus conexiones
constitucionales. Para cada documento: verificar extracción página por página;
registrar disposiciones, remisiones, cambios y ámbitos; resolver destinos contra
fuentes completas; revisar excepciones; comprobar ediciones y efectos; anotar
preguntas y desacuerdos. Un documento puede tener pasajes estudiados sin tener
lectura integral cerrada. El ledger mantiene ambos conceptos separados.

No se ha cerrado la lectura jurídica completa de ninguno de los 95 documentos en
esta revisión. El análisis dirigido sí produjo 28 candidatos de prueba con
procedencia comprobada. Convertirlos en gold exige revisión y adjudicación, según
[el protocolo](benchmark-protocol.md). La [guía técnica](guia-tecnica.md) conecta
estos hallazgos con el desarrollo de Atenex.

## Catálogo completo

Corte = fecha editorial declarada, no garantía de vigencia. «Solo aviso» indica TXT
sin contenido documental. Todos los registros mantienen lectura jurídica completa
**Planned**. Rutas locales, hashes, cobertura y offsets están en
[corpus-audit.json](corpus-audit.json).

| ID | Fuente | Páginas | Corte declarado | TXT |
|---|---|---:|---|---|
| EP-1 | [CONSTITUCIÓN POLÍTICA DEL PERÚ](https://diariooficial.elperuano.pe/Normas/visor/constitucion-politica-del-peru) | 31 | 11/12/2024 | Texto presente; revisión pendiente |
| PJ-DEFENSA | [Extracto de Ley 29360: artículo 3, literal g, interculturalidad en la defensa pública](https://www.pj.gob.pe/wps/wcm/connect/e40c15004fead5efb737b7e9e95470c5/LEY+DEL+SERVICIO+DE+DEFENSA+P%C3%9ABLICA+-+19.pdf?MOD=AJPERES&CACHEID=e40c15004fead5efb737b7e9e95470c5) | 1 | No declarado | Texto presente; revisión pendiente |
| EP-120008 | [LEY DE COMPETENCIA NOTARIAL EN ASUNTOS NO CONTENCIOSOS](https://diariooficial.elperuano.pe/Normas/visor/ley-de-competencia-notarial-en-asuntos-no-contenciosos) | 7 | 07/06/2025 | Texto presente; revisión pendiente |
| EP-120014 | [LEY DE JUSTICIA DE PAZ Y SU REGLAMENTO](https://diariooficial.elperuano.pe/Normas/visor/ley-de-justicia-de-paz-y-su-reglamento) | 25 | 25/10/2018 | Texto presente; revisión pendiente |
| EP-60001 | [LEY DE RONDAS CAMPESINAS   REGLAMENTO DE LA LEY DE  RONDAS CAMPESINAS](https://diariooficial.elperuano.pe/Normas/visor/ley-de-rondas-campesinas-reglamento-de-la-ley-de-rondas-campesinas) | 7 | 10/08/2008 | Texto presente; revisión pendiente |
| EP-90011 | [LEY GENERAL DE LA PERSONA CON DISCAPACIDAD Y SU REGLAMENTO](https://diariooficial.elperuano.pe/Normas/visor/ley-general-de-la-persona-con-discapacidad-y-su-reglamento) | 57 | 10/07/2026 | Texto presente; revisión pendiente |
| EP-72 | [LEY ORGÁNICA DEL MINISTERIO PÚBLICO](https://diariooficial.elperuano.pe/Normas/visor/ley-organica-del-ministerio-publico) | 14 | 24/03/2023 | Texto presente; revisión pendiente |
| EP-71 | [TEXTO ÚNICO ORDENADO DE LA LEY ORGÁNICA DEL PODER JUDICIAL](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-de-la-ley-organica-del-poder-judicial) | 42 | 26/10/2022 | Texto presente; revisión pendiente |
| EP-70003 | [CÓDIGO PROCESAL PENAL](https://diariooficial.elperuano.pe/Normas/visor/codigo-procesal-penal) | 126 | 21/07/2026 | Texto presente; revisión pendiente |
| MINJUS-CPP-2024 | [Código Procesal Penal octava edición oficial diciembre 2024](https://cdn.www.gob.pe/uploads/document/file/7451652/6346160-codigo-procesal-penal-decreto-legislativo-final.pdf?v=1735935872) | 396 | No declarado | Texto presente; revisión pendiente |
| EP-COLABORACION-2026 | [Reforma reglamento colaboración eficaz febrero 2026](https://busquedas.elperuano.pe/dispositivo/NL/2483144-1) | 0 | No declarado | Texto presente; revisión pendiente |
| EP-60 | [CÓDIGO CIVIL](https://diariooficial.elperuano.pe/Normas/visor/codigo-civil) | 181 | 23/01/2025 | Texto presente; revisión pendiente |
| EP-120007 | [Texto Único Ordenado del Código Procesal Civil](https://diariooficial.elperuano.pe/Normas/visor/tuo-codigo-procesal-civil) | 98 | 07/06/2025 | Texto presente; revisión pendiente |
| EP-7 | [Nuevo Código Procesal Constitucional — Ley 31307](https://diariooficial.elperuano.pe/Normas/visor/codigo-procesal-constitucional) | 24 | 05/11/2024 | Texto presente; revisión pendiente |
| EP-47 | [LEY GENERAL DE INSPECCIÓN DEL TRABAJO    REGLAMENTO DE LA LEY GENERAL DE INSPECCIÓN DEL TRABAJO](https://diariooficial.elperuano.pe/Normas/visor/ley-general-de-inspeccion-del-trabajo-reglamento-de-la-ley-general-de-inspeccion-del-trabajo) | 44 | 26/02/2023 | Texto presente; revisión pendiente |
| EP-48 | [NUEVA LEY PROCESAL DEL TRABAJO](https://diariooficial.elperuano.pe/Normas/visor/nueva-ley-procesal-del-trabajo) | 18 | 24/01/2026 | Texto presente; revisión pendiente |
| EP-17 | [CÓDIGO DE PROTECCIÓN Y DEFENSA DEL CONSUMIDOR](https://diariooficial.elperuano.pe/Normas/visor/codigo-de-proteccion-y-defensa-del-consumidor) | 46 | 12/02/2026 | Texto presente; revisión pendiente |
| EP-16 | [LEY GENERAL DEL SISTEMA CONCURSAL](https://diariooficial.elperuano.pe/Normas/visor/ley-general-del-sistema-concursal) | 38 | 11/05/2020 | Texto presente; revisión pendiente |
| EP-14 | [TEXTO ÚNICO ORDENADO DE LA LEY 27584,  LEY QUE REGULA EL PROCESO CONTENCIOSO ADMINISTRATIVO](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-de-la-ley-27584-ley-que-regula-el-proceso-contencioso-administrativo) | 11 | 08/12/2021 | Texto presente; revisión pendiente |
| EP-19 | [TEXTO ÚNICO ORDENADO DE LA LEY Nº 26979, LEY DE PROCEDIMIENTO DE EJECUCIÓN COACTIVA   REGLAMENTO DE LA LEY DE PROCEDIMIENTO DE EJECUCIÓN COACTIVA](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-de-la-ley-n-26979-ley-de-procedimiento-de-ejecucion-coactiva-reglamento-de-la-ley-de) | 17 | 25/06/2026 | Texto presente; revisión pendiente |
| EP-90009 | [TUO CÓDIGO TRIBUTARIO](https://diariooficial.elperuano.pe/Normas/visor/tuo-codigo-tributario) | 137 | 25/06/2026 | Texto presente; revisión pendiente |
| EP-12 | [TUO de la Ley 27444, Procedimiento Administrativo General — DS 006-2026-JUS](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-de-la-ley-n-27444-ley-del-procedimiento-administrativo-general) | 66 | 30/04/2026 | Texto presente; revisión pendiente |
| EP-8 | [CÓDIGO DE LOS NIÑOS Y ADOLESCENTES](https://diariooficial.elperuano.pe/Normas/visor/codigo-de-los-ninos-y-adolescentes) | 26 | 29/05/2026 | Texto presente; revisión pendiente |
| EP-100013 | [D. LEG. PARA LA PROTECCION DE NIÑAS, NIÑOS Y ADOLESCENTES SIN CUIDADOS PARENTALES O EN RIESGO](https://diariooficial.elperuano.pe/Normas/visor/d-leg-para-la-proteccion-de-ninas-ninos-y-adolescentes-sin-cuidados-parentales-o-en-riesgo) | 85 | 03/10/2024 | Texto presente; revisión pendiente |
| EP-120027 | [LEY QUE CREA EL REGISTRO DE DEUDORES ALIMENTARIOS MOROSOS Y SU REGLAMENTO](https://diariooficial.elperuano.pe/Normas/visor/ley-que-crea-el-registro-de-deudores-alimentarios-morosos-y-su-reglamento) | 9 | 14/11/2023 | Texto presente; revisión pendiente |
| EP-10 | [LEY QUE REGULA EL PROCEDIMIENTO NO CONTENCIOSO DE LA SEPARACIÓN CONVENCIONAL Y DIVORCIO ULTERIOR EN LAS MUNICIPALIDADES Y NOTARÍAS REGLAMENTO DE LA LEY Nº 29227](https://diariooficial.elperuano.pe/Normas/visor/ley-que-regula-el-procedimiento-no-contencioso-de-la-separacion-convencional-y-divorcio-ulterior-en-las) | 7 | 16/05/2008 | Texto presente; revisión pendiente |
| EP-86 | [LEY QUE REGULA EL PROCESO DE FILIACIÓN JUDICIAL DE PATERNIDAD EXTRAMATRIMONIAL LEY Nº 28457](https://diariooficial.elperuano.pe/Normas/visor/ley-que-regula-el-proceso-de-filiacion-judicial-de-paternidad-extramatrimonial-ley-n-28457) | 3 | 03/08/2017 | Texto presente; revisión pendiente |
| EP-9 | [TEXTO ÚNICO ORDENADO DE LA LEY Nº 30364, LEY PARA PREVENIR, SANCIONAR Y ERRADICAR LA VIOLENCIA LAS MUJERES Y LOS INTEGRANTES DEL GRUPO FAMILIAR  REGLAMENTO DE LA LEY Nº 30364](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-de-la-ley-n-30364-ley-para-prevenir-sancionar-y-erradicar-la-violencia-las-mujeres-y) | 75 | 27/05/2025 | Texto presente; revisión pendiente |
| EP-83 | [Código de Responsabilidad Penal de Adolescentes y su reglamento — DL 1348](https://diariooficial.elperuano.pe/Normas/visor/codigo-de-responsabilidad-de-adolescentes) | 82 | 04/02/2026 | Texto presente; revisión pendiente |
| EP-120039 | [TEXTO UNICO ORDENADO DEL CÓDIGO DE EJECUCIÓN PENAL](https://diariooficial.elperuano.pe/Normas/visor/texto-unico-ordenado-del-codigo-de-ejecucion-penal) | 59 | No declarado | Texto presente; revisión pendiente |
| EP-40001 | [DECRETO LEGISLATIVO QUE  NORMA EL ARBITRAJE](https://diariooficial.elperuano.pe/Normas/visor/decreto-legislativo-que-norma-el-arbitraje) | 22 | 21/09/2024 | Texto presente; revisión pendiente |
| EP-13 | [LEY DE CONCILIACIÓN  REGLAMENTO DE LA LEY DE CONCILIACIÓN](https://diariooficial.elperuano.pe/Normas/visor/ley-de-conciliacion-reglamento-de-la-ley-de-conciliacion) | 67 | 17/11/2021 | Texto presente; revisión pendiente |
| EP-2 | [CÓDIGO PENAL](https://diariooficial.elperuano.pe/Normas/visor/codigo-penal) | 116 | No declarado | Texto presente; revisión pendiente |
| EP-10002 | [D. LEG. QUE REGULA EL USO DE LA FUERZA POR PARTE DE LA POLICÍA NACIONAL DEL PERÚ Y SU REGLAMENTO](https://diariooficial.elperuano.pe/Normas/visor/d-leg-que-regula-el-uso-de-la-fuerza-por-parte-de-la-policia-nacional-del-peru-y-su-reglamento) | 12 | 31/12/2025 | Texto presente; revisión pendiente |
| EP-20001 | [D.LEG. DE LUCHA EFICAZ CONTRA EL LAVADO DE ACTIVOS Y OTROS DELITOS  RELACIONADOS](https://diariooficial.elperuano.pe/Normas/visor/dleg-de-lucha-eficaz-contra-el-lavado-de-activos-y-otros-delitos-relacionados) | 11 | 28/04/2021 | Texto presente; revisión pendiente |
| EP-120030 | [LEY DE DELITOS INFORMÁTICOS](https://diariooficial.elperuano.pe/Normas/visor/ley-de-delitos-informaticos) | 7 | 13/02/2026 | Texto presente; revisión pendiente |
| EP-49 | [LEY DE LA POLICÍA NACIONAL DEL PERÚ    REGLAMENTO DEL DECRETO LEGISLATIVO Nº 1267, LEY DE LA POLICÍA NACIONAL DEL PERÚ](https://diariooficial.elperuano.pe/Normas/visor/ley-de-la-policia-nacional-del-peru-reglamento-del-decreto-legislativo-n-1267-ley-de-la-policia-nacional) | 237 | 05/07/2026 | Texto presente; revisión pendiente |
| OEA-30077 | [Ley 30077 contra el crimen organizado texto de 2013](https://www.oas.org/juridico/pdfs/mesicic5_per_32_ley_%2030077.pdf) | 9 | No declarado | Solo aviso |
| SPIJ-DL1094 | [Código Penal Militar Policial DL 1094 — boletín SPIJ del 01/09/2010](https://spij.minjus.gob.pe/Normas/textos/010910T.pdf) | 170 | No declarado | Texto presente; revisión pendiente |
| EP-DL1373 | [Decreto Legislativo 1373 extinción de dominio texto de publicación](https://busquedas.elperuano.pe/dispositivo/NL/1677448-2) | 0 | No declarado | Texto presente; revisión pendiente |
| EP-LEY32326 | [Ley 32326 modificación de extinción de dominio](https://busquedas.elperuano.pe/dispositivo/NL/2397811-5) | 0 | No declarado | Texto presente; revisión pendiente |
| EP-LEY32735 | [Ley 32735 modificación del Código Penal Militar Policial y CPP](https://busquedas.elperuano.pe/dispositivo/NL/2536798-1) | 0 | No declarado | Texto presente; revisión pendiente |
| PJ-DS007-2019 | [Reglamento de extinción de dominio DS 007-2019-JUS](https://www.pj.gob.pe/wps/wcm/connect/df001380450ade0a895e9b4b847eb1b8/DECRETO%2BSUPREMO%2B007-2019-JUS.pdf?MOD=AJPERES) | 12 | No declarado | Texto presente; revisión pendiente |
| PJ-MPE | [Manual de ingreso de demandas por Mesa de Partes Electrónica 2020](https://www.pj.gob.pe/wps/wcm/connect/826d998048f323068f2fff9026c349a4/Manual%2Bde%2Bingreso%2Bde%2Bdemandas%2Bpor%2Bla%2BMPE.pdf?CACHEID=826d998048f323068f2fff9026c349a4&MOD=AJPERES) | 18 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-8 | [Procedimiento de actuación de Juzgado Especializado — Módulo Corporativo Civil de Litigación Oral](https://www.pj.gob.pe/wps/wcm/connect/1ce2fd804d273e86be74ffe93f7fa794/Procedimiento+de+Actuaci%C3%B3n+JE+del+MCCLO.pdf?MOD=AJPERES&CACHEID=1ce2fd804d273e86be74ffe93f7fa794) | 12 | No declarado | Solo aviso |
| PJ-CIVIL-9 | [Procedimiento de actuación de Juzgado de Paz Letrado — Módulo Corporativo Civil de Litigación Oral](https://www.pj.gob.pe/wps/wcm/connect/dfd10c804d273cc7be4effe93f7fa794/Procedimiento+de+Actuaci%C3%B3n+JPL+del+MCCLO.pdf?MOD=AJPERES&CACHEID=dfd10c804d273cc7be4effe93f7fa794) | 13 | No declarado | Solo aviso |
| PJ-CIVIL-7 | [Procedimiento de actuación de Sala Superior — Módulo Corporativo Civil de Litigación Oral](https://www.pj.gob.pe/wps/wcm/connect/e4c0f3804d27401abecdffe93f7fa794/Procedimiento+de+Actuaci%C3%B3n+SP+del+MCCLO.pdf?MOD=AJPERES&CACHEID=e4c0f3804d27401abecdffe93f7fa794) | 13 | No declarado | Solo aviso |
| PJ-CIVIL-1 | [Protocolo de actuación en el Módulo Corporativo Civil de Litigación Oral — RA 426-2025-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/cdfea480468c8da39c47bd2bc810e57b/RESOLUCION+ADMINISTRATIVA+N+000426-2025-CE-PJ.pdf?MOD=AJPERES&CACHEID=cdfea480468c8da39c47bd2bc810e57b) | 46 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-3 | [Protocolo de implementación de oralidad civil — RA 010-2025-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/18fd7d8042daad49bf83ffc55454d062/RESOLUCION+ADMINISTRATIVA+N+000010-2025-CE-PJ+Protocolo+de+Implementaci%C3%B3n.pdf?MOD=AJPERES&CACHEID=18fd7d8042daad49bf83ffc55454d062) | 24 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-5 | [Protocolo de oralidad civil, versión de 2023 — RA 533-2023-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/67f437804e3ab1fd8876b9bd73eeae1c/Resoluci%C3%B3n_Administrativa_533-2023-Protocolo+MCCLO+Version1.pdf?MOD=AJPERES&CACHEID=67f437804e3ab1fd8876b9bd73eeae1c) | 54 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-2 | [RESOLUCION ADMINISTRATIVA N 000262-2025-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/80937b0045470ade871ccfe5406a4592/RESOLUCION+ADMINISTRATIVA+N+000262-2025-CE-PJ.pdf?MOD=AJPERES&CACHEID=80937b0045470ade871ccfe5406a4592) | 9 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-4 | [RESOLUCION ADMINISTRATIVA-000374-2024-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/32a6950041e5f650994ffd442639fddb/RESOLUCION+ADMINISTRATIVA-000374-2024-CE-PJ.pdf?MOD=AJPERES&CACHEID=32a6950041e5f650994ffd442639fddb) | 18 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-6 | [RESOLUCION ADMINISTRATIVA-000482-2023-CE](https://www.pj.gob.pe/wps/wcm/connect/8a8e86804dddb8bbb4bfb5bd73eeae1c/RESOLUCION+ADMINISTRATIVA-000482-2023-CE.pdf?MOD=AJPERES&CACHEID=8a8e86804dddb8bbb4bfb5bd73eeae1c) | 21 | No declarado | Texto presente; revisión pendiente |
| PJ-CIVIL-10 | [Reglamento de actuación de los módulos civiles de litigación oral](https://www.pj.gob.pe/wps/wcm/connect/58c4bb804d273586bd48ffe93f7fa794/Reglamento+de+Actuaci%C3%B3n+para+los+MCCLO.pdf?MOD=AJPERES&CACHEID=58c4bb804d273586bd48ffe93f7fa794) | 29 | No declarado | Solo aviso |
| AMAG-LABORAL-1 | [Curso procesos especiales en la Nueva Ley Procesal del Trabajo](https://repositorio.amag.edu.pe/bitstreams/9b796b61-790b-43e3-a2e6-d1f28c529056/download) | 84 | No declarado | Texto presente; revisión pendiente |
| PJ-FLUJO-4 | [Flujograma Casación laboral](https://www.pj.gob.pe/wps/wcm/connect/92bfde004483e556b572bd297173aa5c/Flujograma4.pdf?MOD=AJPERES) | 1 | No declarado | Solo aviso |
| PJ-FLUJO-2 | [Flujograma Proceso abreviado laboral](https://www.pj.gob.pe/wps/wcm/connect/8184ad804483e440b54fbd297173aa5c/Flujograma2.pdf?MOD=AJPERES) | 1 | No declarado | Solo aviso |
| PJ-FLUJO-3 | [Flujograma Proceso laboral segunda instancia](https://www.pj.gob.pe/wps/wcm/connect/f0760b004483e501b564bd297173aa5c/Flujograma3.pdf?MOD=AJPERES) | 1 | No declarado | Solo aviso |
| PJ-FLUJO-1 | [Flujograma Proceso ordinario laboral](https://www.pj.gob.pe/wps/wcm/connect/2261b9004614faedb771ffca390e0080/Flujograma1.pdf?MOD=AJPERES) | 1 | No declarado | Solo aviso |
| AMAG-LABORAL-4 | [Procesos laborales anexo de casos](https://repositorio.amag.edu.pe/bitstreams/cc4c3740-f2a4-41b0-bba0-7ac68ff0c2c5/download) | 86 | No declarado | Texto presente; revisión pendiente |
| AMAG-LABORAL-2 | [Procesos laborales lecturas complementarias I](https://repositorio.amag.edu.pe/bitstreams/3f280e43-3e7f-41f2-83d1-ee50f6d7793f/download) | 32 | No declarado | Texto presente; revisión pendiente |
| AMAG-LABORAL-3 | [Procesos laborales lecturas complementarias II](https://repositorio.amag.edu.pe/bitstreams/b8ae91b4-fd2d-4c79-b550-4cca4a587cab/download) | 9 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-6 | [Estructura organizacional de órganos jurisdiccionales penales — RA 061-2013-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/adc4ab0042c354828852fdc55454d062/RA_061_2013_CE_ESTRUCTURA+ORGANIZACIONAL.pdf?MOD=AJPERES&CACHEID=adc4ab0042c354828852fdc55454d062) | 38 | No declarado | Texto presente; revisión pendiente |
| MINJUS-AUDIENCIAS | [Guía de litigación en audiencias preliminares](https://cdn.www.gob.pe/uploads/document/file/4512379/GUIA%20DE%20LITIGACION%20EN%20AUDIENCIAS%20PRELIMINARES.pdf) | 256 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-1 | [Guía del administrador del módulo penal](https://www.pj.gob.pe/wps/wcm/connect/9c44640042c65b42a146f5c55454d062/GUIA+DEL+ADMINISTRADOR-comprimido.pdf?MOD=AJPERES&CACHEID=9c44640042c65b42a146f5c55454d062) | 48 | No declarado | Solo aviso |
| MINJUS-LITIGACION | [Guía operativa de litigación oral con el Código Procesal Penal](https://cdn.www.gob.pe/uploads/document/file/1737011/Gu%C3%ADa%20Operativa%20de%20Litigaci%C3%B3n%20Oral%20con%20el%20C%C3%B3digo%20Procesal%20Penal.pdf.pdf) | 238 | No declarado | Texto presente; revisión pendiente |
| MINJUS-SALIDAS | [Guía práctica salidas alternativas y simplificación procesal penal](https://cdn.www.gob.pe/uploads/document/file/1611018/guia-practica-ncpp.pdf.pdf?v=1611850283) | 129 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-10 | [Implementación del CPP y reubicación de órganos jurisdiccionales — RA 116-2021-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/69dcb78044773d2fbbc0bfc9d91bd6ff/UETICPP-RA-N-116-2021-CE-PJ.pdf?MOD=AJPERES&CACHEID=69dcb78044773d2fbbc0bfc9d91bd6ff) | 10 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-3 | [LINEAMIENTOS](https://www.pj.gob.pe/wps/wcm/connect/0164ed0042c36a5f8a24ffc55454d062/LINEAMIENTOS.pdf?MOD=AJPERES&CACHEID=0164ed0042c36a5f8a24ffc55454d062) | 28 | No declarado | Solo aviso |
| PJ-PENAL-5 | [Manual Tipo de Procedimientos del Código Procesal Penal — RA 082-2013-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/24e3ef8042c365a889bffdc55454d062/R.+A+N%C2%B0+82-2013-CE-PJ-MOF+de+los+OOJJ+Penales+de+las+Cortes+Superiores+de+Justicia.pdf?MOD=AJPERES&CACHEID=24e3ef8042c365a889bffdc55454d062) | 25 | No declarado | Solo aviso |
| PJ-PENAL-8 | [Mapeo de procesos en órganos jurisdiccionales penales — RA 364-2021-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/45c3850044cd1ab9871497c9d91bd6ff/UETICPP_RA_N_000364-2021-CE-PJ.pdf?MOD=AJPERES&CACHEID=45c3850044cd1ab9871497c9d91bd6ff) | 2 | No declarado | Texto presente; revisión pendiente |
| MINJUS-PROTOCOLOS | [Protocolos de actuación interinstitucional para aplicación del CPP](https://cdn.www.gob.pe/uploads/document/file/1526234/PROTOCOLOS-DE-ACTUACI%C3%93N-INTERINSTITUCIONAL-VERSI%C3%93N-FINAL%20%281%29.pdf.pdf?v=1609857149) | 188 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-2 | [RA_179_2017_CE_PJ - 17_05_2017](https://www.pj.gob.pe/wps/wcm/connect/2ab3a08042c36d1f8a5effc55454d062/RA_179_2017_CE_PJ+-+17_05_2017.pdf?MOD=AJPERES&CACHEID=2ab3a08042c36d1f8a5effc55454d062) | 4 | No declarado | Solo aviso |
| PJ-PENAL-7 | [RESOLUCION ADMINISTRATIVA-000375-2024-CE (1)-1](https://www.pj.gob.pe/wps/wcm/connect/a403e70041e93d088281ef442639fddb/RESOLUCION+ADMINISTRATIVA-000375-2024-CE+%281%29-1.pdf?MOD=AJPERES&CACHEID=a403e70041e93d088281ef442639fddb) | 4 | No declarado | Texto presente; revisión pendiente |
| PJ-PENAL-4 | [Reglamento del Nuevo Despacho Judicial del Módulo Penal — RA 014-2017-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/54efe60042c3679489f1fdc55454d062/RA+N%C2%B0+14-2017-CE-PJ+Aprueban+Reglamento+del+Nuevo+Despacho+Judicial+del+M%C3%B3dulo+Penal.pdf?MOD=AJPERES&CACHEID=54efe60042c3679489f1fdc55454d062) | 48 | No declarado | Solo aviso |
| PJ-PENAL-9 | [UETICPP-RA-N-039-2021-P-CE-PJ](https://www.pj.gob.pe/wps/wcm/connect/83b3898044774eecbcb2bcc9d91bd6ff/UETICPP-RA-N-039-2021-P-CE-PJ.pdf?MOD=AJPERES&CACHEID=83b3898044774eecbcb2bcc9d91bd6ff) | 2 | No declarado | Texto presente; revisión pendiente |
| AMAG-RESOLUCIONES | [Manual de redacción de resoluciones judiciales 2008](https://repositorio.amag.edu.pe/bitstreams/03e3c552-f624-4c6e-a365-b4ef661dc489/download) | 174 | No declarado | Texto presente; revisión pendiente |
| PJ-LENGUAJE | [Manual judicial de lenguaje claro y accesible a los ciudadanos](https://www.pj.gob.pe/wps/wcm/connect/7b17ec0047a0dbf6ba8abfd87f5ca43e/MANUAL%2BJUDICIAL%2BDE%2BLENGUAJE%2BCLARO%2BY%2BACCESIBLE.pdf?MOD=AJPERES) | 43 | No declarado | Texto presente; revisión pendiente |
| PJ-PLENOS-SUPREMOS | [Índice y síntesis de sentencias y acuerdos plenarios de la Corte Suprema — 2022](https://www.pj.gob.pe/wps/wcm/connect/3772310049b4b29d9ea7fe9026c349a4/SENTENCIAS%2BY%2BACUERDOS%2BPLENARIOS%2BCORTE%2BSUPREMA%2BDE%2BJUSTICIA%2B%281%29.pdf?CACHEID=3772310049b4b29d9ea7fe9026c349a4&MOD=AJPERES) | 38 | No declarado | Texto presente; revisión pendiente |
| PJ-PLENO-CIVIL-X | [Décimo Pleno Casatorio Civil prueba de oficio](https://www.pj.gob.pe/wps/wcm/connect/2ceb3a00459603ac9e7bde807c1f73f9/WEB_D%C3%A9cimo%2BPleno%2BCasatorio%2BCivil_12-01-22.pdf?CACHEID=2ceb3a00459603ac9e7bde807c1f73f9&MOD=AJPERES) | 438 | No declarado | Texto presente; revisión pendiente |
| TC-INVESTIGACION-III | [Caso reforma CPP investigación del delito III Exp 00005-2025](https://www.tc.gob.pe/jurisprudencia/2026/00005-2025-AI.pdf) | 33 | No declarado | Texto presente; revisión pendiente |
| TC-EXTINCION-2025 | [Sentencia 135-2025 caso extinción de dominio Exp 00008-2024](https://www.tc.gob.pe/jurisprudencia/2025/00008-2024-AI.pdf) | 112 | No declarado | Texto presente; revisión pendiente |
| TC-INVESTIGACION-I | [Sentencia 150-2025 reforma CPP investigación del delito I](https://www.tc.gob.pe/jurisprudencia/2025/00014-2024-AI.html) | 0 | No declarado | Texto presente; revisión pendiente |
| TC-INVESTIGACION-II | [Sentencia 83-2026 reforma CPP investigación del delito II](https://www.tc.gob.pe/jurisprudencia/2026/00024-2024-AI.html) | 0 | No declarado | Texto presente; revisión pendiente |
| TC-32330 | [Sentencia sobre Ley 32330 responsabilidad penal adolescente expedientes acumulados](https://www.tc.gob.pe/jurisprudencia/2026/00023-2025-AI.pdf) | 109 | No declarado | Texto presente; revisión pendiente |
| PJ-PLENO-LABORAL-II | [Informe II Pleno Jurisdiccional Supremo en materia laboral](https://www.pj.gob.pe/wps/wcm/connect/8e488d804f0a46f4902dbbcbf3045089/7.1.%2BInforme%2BII%2BPleno.pdf?CACHEID=8e488d804f0a46f4902dbbcbf3045089&MOD=AJPERES) | 74 | No declarado | Texto presente; revisión pendiente |
| PJ-CASACIONES-CPP | [Compendio casaciones y acuerdos plenarios del Código Procesal Penal](https://www.pj.gob.pe/wps/wcm/connect/51241f8040999e839e90de1007ca24da/Libro%2BCasaciones%2By%2Bacuerdos%2Bplenarios%2BCPP.pdf?CACHEID=51241f8040999e839e90de1007ca24da&MOD=AJPERES) | 416 | No declarado | Texto presente; revisión pendiente |
| OEA-CADH | [Convención Americana sobre Derechos Humanos](https://www.oas.org/dil/esp/tratados_B-32_Convencion_Americana_sobre_Derechos_Humanos.htm) | 0 | No declarado | Texto presente; revisión pendiente |
| OEA-BASICOS-2012 | [Documentos básicos del sistema interamericano 2012 incluye Convención Americana](https://cidh.oas.org/pdf%20files/BASICOS2012ESP.pdf) | 304 | No declarado | Texto presente; revisión pendiente |
| ONU-PIDCP | [Pacto Internacional de Derechos Civiles y Políticos](https://www.ohchr.org/sites/default/files/ccpr_SP.pdf) | 17 | No declarado | Texto presente; revisión pendiente |
| TC-28237 | [Código Procesal Constitucional anterior Ley 28237](https://tc.gob.pe/wp-content/uploads/2021/05/Codigo-Procesal-Constitucional-TC.pdf) | 49 | No declarado | Texto presente; revisión pendiente |
| UMN-9024 | [Código de Procedimientos Penales Ley 9024 edición histórica](https://hrlibrary.law.umn.edu/research/Peru-Codigo%20de%20Procedimientos%20Penales.pdf) | 72 | No declarado | Texto presente; revisión pendiente |
| MINJUS-CRPA-2018 | [Código de Responsabilidad Penal de Adolescentes segunda edición y reglamento](https://cdn.www.gob.pe/uploads/document/file/1582639/Codigo-de-responsabilidad-penal-de-adolescentes-2da-Edicion.pdf.pdf) | 300 | No declarado | Texto presente; revisión pendiente |
| PJ-26636 | [Ley Procesal del Trabajo 26636 régimen anterior](https://www.pj.gob.pe/wps/wcm/connect/e2a20f004cdc7b848ef0feafc0711c6e/Ley+26636+-+Ley+Procesal+de+trabajo.pdf?MOD=AJPERES) | 32 | No declarado | Texto presente; revisión pendiente |
| TC-31307-ORIGINAL | [Nuevo Código Procesal Constitucional Ley 31307 texto 2021](https://www.tc.gob.pe/wp-content/uploads/2021/08/Nuevo-Codigo-Procesal-Constitucional.pdf) | 40 | No declarado | Texto presente; revisión pendiente |
