# E0: preparación de fuentes, temporalidad y expansión

Estado: preparación y diagnóstico parcial **Implemented**; comparación completa
de cinco tratamientos y calidad de respuestas **Planned**. Los artefactos viven
bajo `/mnt/ssd/Investigación en Derecho/Atenex-juridico/`.

## Entradas y separación de evaluación

Se conserva la generación local v2 de 976 pasajes: 943 ventanas de cuatro PDF
completos y 33 anclas revisadas, con 15 relaciones, seis de destino desconocido.
No se cambia su contenido ni se activa SQL, Qdrant o la API. Las referencias E0
contienen 24 preguntas conocidas de desarrollo, 18 respondibles y seis insuficientes.

El coordinador proyectó exclusivamente `id` y `question` en
`experiments/e0-cpp268-query-inputs-v1/queries.json`. El preparador rechaza campos
adicionales, incluidos respuestas y gold; tampoco infiere hechos o fechas de las
preguntas. El evaluador separado accede a las referencias después de congelar
los candidatos y bundles. La proyección fue creada a partir del dataset conocido;
esto no convierte el conjunto en test reservado.

## Control editorial y candidatos

La propuesta de fuentes **Planned** está congelada en
`review/e0-temporal-readiness-a/proposal.json`, SHA256
`0074b1829c8fbd99382270ad0d08b8c639c5a60475b80d12307964dbb7a8dd8f`.
Contiene 21 hechos temporales propuestos, 48 anclas y cinco estados documentales
candidatos. **Verified**: una revisión independiente comprobó 3.178 condiciones,
48 citas, los 976 pasajes y nueve páginas visualmente. Delimitó 15 hechos de las
cuatro fuentes originales para diagnóstico, con 25 ubicaciones de sujeto separadas
de las unidades que prueban la regla. Los seis restantes usan fuentes nuevas o
mezclan notas con candidatas 2024 y quedan fuera de esta ronda. Evidencia:
`review/e0-temporal-validation-b/review.json`, SHA256
`d69e7d4a211e291579542ce369830726f4b49ad27e8aa640d4900c7127e29252`.
Esto permite metadatos documentales acotados; no autoriza filtrar automáticamente
la ley aplicable ni asignar un `valid_time` completo.

CURRENT identifica la edición editorial del snapshot mediante hashes de CPP y
Constitución. Conserva las 808 ventanas completas de esos archivos, incluidas
notas históricas; la fecha editorial no se convierte en inicio de vigencia.
MULTI conserva las 943 ventanas. Ambos excluyen las 33 anclas como candidatos
iniciales; esas anclas solo se incorporan en la expansión explícita posterior.

`prepare_legal_e0_candidates.py` verifica la generación tipada, bytes, coordenadas,
tipos, roles y el ID derivado de toda la metadata original de cada ventana.
Recalcula BM25 dentro de cada corpus permitido, top100, con el mismo k1=1,5 y
b=0,75; empates conservan orden original de archivo/offset. Son estadísticas de
corpus distintas, como consecuencia explícita del acceso a fuentes distinto.

La auditoría detectó dos guardas incompletas: metadata de ventana no autenticada
por su ID y reclasificación de un ancla como ventana a través de recibos editados.
Ambas se corrigieron; 23 probes independientes (22 rechazos y baseline válido)
y 11 pruebas pasan. La reproducción
`experiments/e0-cpp268-candidates-v2/` conserva por bytes los dos datasets y los
48 pools de v1. No se repitieron modelos por esta corrección.

**Verified**: BGE-v2-m3, revisión
`953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, ordenó los 48 pools de 100 candidatos.
Cada salida conserva todos sus candidatos y scores finitos. Los máximos informados
son 481 tokens para CURRENT y 499 para MULTI, bajo el límite 1.024 sin truncamiento.
La ejecución secuencial terminó con código cero en ambos; los tiempos observados
de inferencia suman aproximadamente 26,24 y 26,30 segundos, sin constituir una
comparación de latencia controlada. Evidencia:
`experiments/e0-cpp268-bge-candidates-v1/`, con código, entradas y resultados congelados.

## Empaquetado estructural y cobertura preliminar

`pack_legal_e0_structural.py` produce CURRENT, MULTI y LINKS con el mismo tokenizador
Qwen fijado y presupuesto de 3.000 tokens. LINKS parte del mismo ranking MULTI;
después de cada ventana incorpora las anclas revisadas cuyos intervalos se solapan
en la misma fuente y extracción. Esto es una conexión estructural de recuperación,
no una relación jurídica inventada. Desde esas anclas, el builder expande solamente
las relaciones revisadas, hasta profundidad tres y 512 nodos considerados.

El builder intenta conservar el grupo de dependencias completo; si no cabe,
mantiene la raíz cuando puede y registra lo omitido. Los solapes pueden duplicar
texto y consumir presupuesto. Se conservan remisiones sin destino y procedencia
o dependencias que quedaron fuera del pack. No se aplican fechas implícitas ni
filtros jurídicos: las ventanas de vigencia originales permanecen desconocidas.

Los 72 bundles de `experiments/e0-cpp268-structural-bundles-v3/` tienen 24 preguntas
por tratamiento y son idénticos por bytes a v2. **Verified**: la auditoría inicial
independiente comprobó los 976 intervalos contra nueva extracción, 556 conexiones
por solape, los 72 conteos de tokens (2.642–3.000) y todas las filas/agregados de
cobertura. No encontró diferencias en las salidas reales.

Detectó tres fallos en las guardas: raíces modificables fuera del hash del bundle,
trazas/relaciones/incidencias sin reconstrucción desde las fuentes y campos extra
de respuesta/fecha en la entrada del empaquetador. Se corrigieron: ambos datasets
de entrada validan el contrato de pregunta sola, y el evaluador repite el
empaquetado desde los rankings congelados y compara el sobre completo, incluidas
raíces y conexiones. La reproducción v3 terminó con código cero y métricas
idénticas; 19 pruebas focalizadas y Ruff pasan. **Verified**: el reaudit independiente
cerró los tres hallazgos mediante replay real de 72 bundles, 1.505 comprobaciones,
27 probes y 44 pruebas de la selección auditada, con Ruff limpio. Sus 1.655 archivos
congelados fueron verificados por el coordinador. Evidencia:
`review/e0-structural-packing-reaudit-b/findings.json`, SHA256
`29e7525d17b8b5882598307d1e6f708ae84b3dfe4e10fa5de7d492a2a5e84392`.
La auditoría inicial queda en
`review/e0-structural-packing-audit-a/`, con 703 archivos congelados verificados.

| Preparación | Cadenas completas en top100 inicial | Cadenas completas en pack | CEI medio en pack |
|---|---:|---:|---:|
| CURRENT | 1/18 | 1/18 | 0,101852 |
| MULTI | 10/18 | 4/18 | 0,449074 |
| LINKS | 10/18 | 6/18 | 0,634259 |

El top100 de LINKS se mide antes de conectar anclas, por lo que coincide con MULTI.
Los seis casos insuficientes quedan fuera de esta métrica de cadenas suficientes;
no se les asigna éxito por abstención. Estos resultados miden cobertura documental,
no corrección de una respuesta ni exhaustividad del grafo. El diagnóstico BM25
anterior usaba otra serialización del presupuesto; su diferencia no se atribuye
solo a BGE.

Las 162 ocurrencias de relaciones de LINKS son relaciones consideradas durante
la expansión. Solo cuatro tienen origen, destino y procedencia dentro del pack;
119 tienen el origen fuera. El nuevo evaluador informa ambos conteos por separado.
Ni esas cuatro ocurrencias certifican cadenas jurídicas suficientes, ni el cambio
de cobertura puede atribuirse únicamente al recorrido de edges: LINKS también
incorpora anclas revisadas por solape.

## Temporalidad y fuentes pendientes

La fecha de publicación, el inicio formal, el despliegue operativo y el evento
del caso son datos diferentes. No se rellena un intervalo por compartir PDF o
`observed_version_id`, ni se convierte un final desconocido en infinito. Las
cláusulas externas 5/10 del DL 1585 se distinguen del artículo 3 y de los textos
modificados que reproducen. Las nuevas fuentes candidatas de 2024 se mantienen
fuera de la generación v2.

La fe de erratas de Ley 30076 se adquirió desde el Poder Judicial y se verificó
independientemente en la página física 10, impresa 501413, del archivo que también
contiene Ley 30077. Sus correcciones identificadas son CP170.1, CP173.2 y CEP46;
no se identificó corrección de CPP268/269/274 dentro de esa fe concreta. No se
infiere ausencia de otras reformas. Recibo:
`inventory/source-requests-e0-errata-v1.json`. La adquisición no altera los casos
históricos que expresamente no recibieron esa fuente; integrarla exige una nueva
versión documental y experimental.

**Verified**: `experiments/e0-documentary-temporal-metadata-v2/` compila 15 hechos,
30 unidades de prueba y 25 ubicaciones de sujeto con 80 intersecciones exactas.
El reaudit independiente reprodujo y cerró dos fallos: el compilador aceptaba
bindings no aprobados y una fecha cambiada en el review. Ahora exige el hash del
recibo independiente, enlaza propuesta/review/bindings y comprueba concordancia y
aritmética de las fechas. Los 20 probes (17 rechazos), 37 pruebas de la selección
auditada y Ruff pasaron. V1 permanece conservada; los hechos y unidades de v2 son
iguales. No se modificó ninguno de los 976 intervalos jurídicos desconocidos.
Evidencia: `review/e0-temporal-metadata-audit-b/addendum.json`, SHA256
`338952d6ebd23ec03dca531add2f82e008df1160641174a7ed1d155ce014c070`.

**Verified** como extracción automatizada de inputs: ambos agentes leyeron por
separado las 24 preguntas sin respuestas de referencia. La adjudicación del
coordinador conserva 62 menciones temporales, 176 anclas exactas, 15 fechas completas
coincidentes y un extremo completo de rango. No todas las menciones son hechos:
incluyen publicaciones, hipótesis, propuestas discutidas, plazos preguntados y
límites. Los componentes parciales siguen desconocidos. No se calcula acuerdo
global a partir de unidades de anotación distintas. Resultado:
`review/e0-query-temporal-inputs-adjudicated-v1/query-inputs.json`, SHA256
`dba0642248ec2419b16dd725ecccd64f9661a8d105d8074e1b72826d028e2aef`.

El consumidor preliminar `legal_temporal_context.py` está **Implemented** y tiene
diez pruebas focalizadas. Exige cobertura completa de las pruebas dentro del pack
para exponer una afirmación; una coincidencia parcial solo localiza su sujeto.
El preflight de intervalos encuentra cobertura disponible de las 30 unidades,
pero no encuentra respaldo completo de inicios formales en los packs estructurales
existentes. No se envió metadata gratuita a un generador. La identidad del
instrumento frente a cabeceras de diarios compartidas y los conjuntos de prueba
por sujeto recibieron una revisión separada descrita a continuación.

**Verified**, revisión documental automatizada: 15 hechos, 25 sujetos y diez
afirmaciones acotadas sin contradicciones materiales encontradas. Se conservan las
exigencias originales completas. El recibo adicional verifica 32 bindings exactos,
24 bloques, 52 unidades de evidencia y 15 páginas visuales; distingue cabecera,
mandato externo, texto incrustado y edición. Freeze de B:
`review/e0-temporal-proof-groups-b/freeze-bindings-v2.json`, SHA256
`e114562c9ed04ac3d5e65ccb4c309cafac2c86a2a86c33b2db960ccbce02dc1b`.
La auditoría de inputs adjudicados no encontró errores materiales en 24 casos y
176 anclas; no convierte todas las menciones en hechos aceptados.

**Implemented**, tratamiento documental TIME/FULL:
`experiments/e0-cpp268-temporal-bundles-v1/` contiene 48 paquetes congelados.
El compilador exige los recibos independientes fijados por hash, reconstruye las
52 anclas desde los cuatro PDF y preserva las 15 afirmaciones originales. Seis
pruebas de sus contratos pasan. El consumidor omite las afirmaciones materiales de
la proyección: las conclusiones sobre umbrales, cesación o recursos deben derivarse
de los pasajes. Recupera soporte temporal por solapamiento exacto de sujetos;
la prueba que no cabe impide exponer su anotación. La identidad usa el recibo
externo autenticado por unidad y bloque; no se propaga desde el PDF completo.

| Tratamiento | Pasajes, 24 casos | Grupos temporales visibles | Casos con candidato formal | CEI, 18 respondibles | CC |
|---|---:|---:|---:|---:|---:|
| TIME | 147 | 63 | 13 | 0,379630 | 3/18 |
| FULL | 160 | 52 | 9 | 0,384259 | 2/18 |

Estos conteos iniciales están recalculados contra los intervalos de referencia.
La auditoría independiente del consumidor reprodujo el registro y las 48 filas
byte por byte; 1.368 checks, 26 probes y 34 pruebas pasaron, sin defecto material
reproducido bajo los pins suministrados. Presupuesto observado: 2.833–2.998 tokens.
Freeze `review/e0-temporal-consumer-audit-b/freeze.json`, SHA256
`f2216d3b767be47e3d4753ce72f8f697aabad892366503fb73c44804a77746fd`.
La auditoría independiente de cobertura está **Verified**: recalculó las 48 filas
y reprodujo exactamente la salida del evaluador, comprobando 29 unidades de
referencia, 728 pasajes fuente y 307 ocurrencias empaquetadas. Pasó 12 probes;
el coordinador verificó los hashes de sus 672 archivos. Freeze
`review/e0-temporal-coverage-audit-a/freeze.json`, SHA256
`f0c07eccc459a70d7522baf58a9b99f698d9521a218c3d3ffa19e6b1e943a88a`.
El evaluador verifica
el freeze, pasajes, proyección y tokenización, pero no reclama replay del preparador.
Las seis preguntas insuficientes se excluyen de CEI/CC. Pasajes, anotaciones de
preguntas, fechas y límites consumen juntos 3.000 tokens. La pérdida frente a
MULTI 4/18 y LINKS 6/18 queda registrada; no se modifica el test para ocultarla.

No se selecciona evento gobernante ni ley aplicable, no hay filtro jurídico ni
reescritura de validez. La resolución jurídica, doble revisión de respuestas y comparación end-to-end
siguen **Planned**; la generación está en curso. Ningún resultado de esta
página cierra AJ-05 ni las puertas del proyecto.

La preparación de generación congela 360 trabajos (24 preguntas × cinco brazos ×
tres repeticiones) en `experiments/e0-cpp268-generation-preparation-v1/`.
Reutiliza Qwen3:8b, prompt de respuesta, semillas 418–420, contexto 8.192 y salida
máxima 768; el máximo esperado de prompt es 3.336 tokens. El runner v3 pasa nueve
pruebas de integridad/reanudación y mantiene salidas defectuosas. La primera respuesta
real completó terminación stop y esquema con 3.090 tokens observados frente a 3.086
esperados más envoltura; 636 tokens de salida. La generación terminó con 360/360
salidas técnicamente completas, 72 por brazo; mediana de tiempo por salida 12,070 s,
máximo de salida 759 tokens y máximo observado de prompt 3.340. El coordinador
revalidó identidad, esquema y hashes de las 360 salidas, conservando los 326 hashes
del corte previo. Recibo de cierre SHA256
`bc4a26859dd0071dd24cb2a9c59e6918d742b3fb4af0e0fe28791c587472028a`.
Existe adjudicación automatizada parcial de las primeras dieciséis preguntas; no una puntuación final E0.

El catálogo de revisión `experiments/e0-response-review-source-v1/` conserva 976
pasajes, 29 spans de referencia y copias idénticas de cuatro originales PDF. Sus
extracciones, hashes y coordenadas fueron recomprobados al prepararlo. El dataset
SHA256 es `7ed82d12ff7e72845b7fb51458a9554020d9fd89acebcbed91dcd0dcf4a4bbae`.
El preparador de revisión pasa seis pruebas y conserva contexto completo para
juicios de ausencia; nombres de configuración ocultos, aunque el formato puede
revelar tratamiento. El adjudicador pasa 13 pruebas y el agregador 12: mantienen
fallos y juicios no resueltos, sin imputar ni inventar independencia entre preguntas.

**Verified**: la auditoría independiente de estas herramientas cerró siete
hallazgos con 19 probes dirigidos, nueve de recibos, 40 tests y Ruff limpio.
Verificó los cuatro PDF, 976 pasajes, 29 referencias, 360 trabajos y 120 contextos.
Las guardas rechazan crédito para cita inválida, identidad incorrecta, IDs
repetidos, cobertura fuera de rango, sensibilidad inconsistente y páginas ajenas
al intervalo fuente. La serialización de pasajes citados ahora ordena IDs; los
paquetes anteriores conservan sus bytes. El smoke reproducido tiene el mismo
contenido JSON; dos procesos con hashseed distinto generan nuevos bytes iguales.
El coordinador comprobó los 3.910 archivos del freeze final, incluyendo los 940
iniciales conservados. Freeze `review/e0-response-tooling-audit-b/freeze-final.json`:
`bafb0f648e82ed22c7f783d0fcfafdd896fefe4a444114f5652a3e9bc2f16293`.

El lote01 tiene 60 respuestas adjudicadas y cinco controles aprobados y excluidos.
Ambos revisores declararon exposición previa a referencias/tooling; el coordinador
verificó sus 21 y 59 archivos congelados, 173 citas por revisor y 112 coordenadas
válidas por revisor, sin errores mecánicos. Resolvió 17 desacuerdos conservando
un juicio material y de soporte desconocido por ambigüedad real de una afirmación
de ausencia. Ninguna de las 60 respuestas satisface la métrica primaria; son sólo
cuatro preguntas respondibles con tres repeticiones por brazo. Adjudicación SHA256
`9bcf7e1b28e27f7a9934c3e5a65879abdeb6ce1733b0db5fafe47f76f860c9ec`.
El lote02 añade otras 60 respuestas adjudicadas y cinco controles aprobados y excluidos.
Se verificaron los 21 y 57 archivos de los revisores, 133 citas y 98 coordenadas
válidas por revisor, sin errores mecánicos. Se resolvieron 21 desacuerdos y se
preservaron dos errores materiales desconocidos por ambigüedad de alcance.
Ninguna de estas 60 respuestas satisface la métrica primaria. Adjudicación SHA256
`53b1a3fc3a239e751b3579e559e3e04db15b272e7b0157cb4f938baf1f209f9b`.
El lote03 añade 60 respuestas y cinco controles aprobados y excluidos. Se verificaron
23 y 68 archivos de los revisores, 146 citas y 102 coordenadas válidas por revisor.
Se resolvieron 31 desacuerdos conservando cinco errores materiales desconocidos.
Ninguna cumple la métrica primaria; son dos preguntas respondibles y dos insuficientes.
Adjudicación SHA256 `262e59adf181371be88021c739b9554651c5ede6cf1c1fb45474f67fceab0a02`.
El lote04 añade 60 respuestas y cinco controles aprobados y excluidos. Sus 23 y
60 archivos, 121 citas y 85 coordenadas por revisor pasaron comprobación mecánica.
Se resolvieron 18 desacuerdos; cuatro errores materiales y un soporte quedan
desconocidos. Ninguna respuesta cumple la métrica primaria. Adjudicación SHA256
`1858a4a353cda8a258e6b29ec14272d40d31f49ed9b6aee87c8056d533744c9b`.
El lote05 añade 60 respuestas y cinco controles aprobados/excluidos; se verificaron
24 y 59 archivos, 127 citas y 65 coordenadas por revisor. Se resolvieron 39 diferencias
y se conservaron tres juicios materiales desconocidos. SHA256
`c2f7377fdecb23dad77cc78e7e5d66ac892c5ce84b5b2c53ac811256c5b7e89c`.
El lote06 completa las 360 respuestas: 23 y 59 archivos, 107 citas y 54 coordenadas
por revisor; seis diferencias resueltas y tres juicios materiales desconocidos.
Cinco controles aprobados/excluidos. SHA256
`f748937a3df0046792f467f7bb217c425fb50f8d01453eec046991f9b0e2a338`.
El addendum de rúbrica exige leer el contexto
completo para ausencias y no inventar citas para hechos faltantes; mantiene
separados crédito canónico, soporte semántico y cobertura. La adjudicación automatizada E0 está completa; no equivale a certificación humana.
El agregado está congelado y su auditoría independiente final está **Verified**.

**Implemented**: el visor E0 muestra los cinco brazos, los originales citados,
las salidas crudas y el contexto completo, incluidas anotaciones temporales. Ocho
pruebas cubren identidad, fuentes alteradas, salidas faltantes, fallos retenidos
y distinción entre juicio desconocido y revisión pendiente.
La captura01 conserva 134 salidas disponibles y cero revisadas; cada texto crudo
coincide con su original y la sintaxis JavaScript pasa. Su SHA256:
`0a06d07abc5ee63d4c39458d8152e3276f8b06780cb2d1a8535e48e24d41cded`.
El QA visual sigue **Planned**; la auditoría técnica posterior se detalla con captura04.

**Verified**, contenido y flujo DOM simulado: la captura02 conserva 209 salidas y
60 adjudicadas, con sus originales y contextos completos. Se comprobaron las 360
tarjetas posibles y las 151 salidas ausentes se muestran pendientes. SHA256
`09f2209e79a712cc4826987ca8a4e09821ab7916d30c147b98f03f28722615c0`.
Esta comprobación no equivale a revisión visual en navegador; captura01 y su
productor congelado se conservan. Los desconocidos no se imputan como aciertos
o errores ni se confunden con respuestas todavía sin revisar.

La captura03 conserva las 360 salidas y 240 adjudicaciones. El DOM simulado
verificó 360 tarjetas, todos los textos crudos y contextos completos, y la
separación de 120 revisiones pendientes frente a juicios desconocidos. SHA256
`e4fc064dd4f1fdb4f6521be3fec55492125808541af50707c7aa597115dfdd32`.
El QA visual sigue **Planned**.


**Verified**, agregado de desarrollo: `summary-v4.json`, SHA256
`f478e2f74b974461eb2c8c6badc31339ddee60a558aa1b2c30c207ab9c99a239`.
Las versiones v1–v3 permanecen congeladas: v4 cambia las guardas del consumidor y
su hash, sin alterar entradas, anotaciones, adjudicaciones ni métricas. La auditoría
independiente reprodujo las 360 filas por bytes y rechazó 25 defectos en 27 probes.
Se validan identidades con tipos exactos, cinco controles completos, denominadores
de cobertura fijados por el paquete y compatibilidad de crédito canónico/semántico.
Freeze de auditoría final:
`808f6634ec85da66bb36b4453743d3823ebce4879b1483da891209afe30bf911`.
Son 360 respuestas, 24 preguntas, tres repeticiones y 30 apariciones de controles
reutilizados y excluidos. Ningún brazo cumple la primaria completa. Los 132 desacuerdos
se adjudicaron conservando 18 errores materiales y dos soportes desconocidos.
No se imputan desconocidos; una primaria falsa puede tener otro componente desconocido
si ya existe un fallo conocido. Se promedian repeticiones por pregunta; diez pares
por estrato sólo descriptivos, sin intervalos ni inferencia de equivalencia.

| Brazo | Conclusión correcta /54 respondibles | Error material confirmado /54 | Error material desconocido | Soporte completo /54 |
|---|---:|---:|---:|---:|
| CURRENT | 37 | 24 | 6 | 4 |
| MULTI | 34 | 29 | 1 | 0 |
| LINKS | 37 | 28 | 2 | 1 (otro desconocido) |
| TIME | 22 | 26 | 0 | 8 |
| FULL | 28 | 24 | 0 | 6 |

En las seis preguntas insuficientes, las 18 salidas de cada brazo dan la conclusión
negativa correcta, pero omiten contenido requerido o añaden problemas de soporte/error;
primaria completa 0/18 en cada brazo. Todos los componentes se conservan en el JSON.
Este resultado negativo no acredita equivalencia de tratamientos ni cierra AJ-05.

Captura04 conserva 360 salidas y 360 revisiones, SHA256
`171805b1d6696ac20df75e5d847f0b37721fbb6f87e4ff0f6291de9e3ac782fd`.
Contenido y flujo DOM simulado **Verified**; productor y 19 dependencias locales
congelados. La auditoría encontró una dependencia backend no incluida en ese
productor; el suplemento inmutable `capture-04-reproduction-v1` incorpora el
resolutor de citas e imports locales. Su reproducción aislada conserva el contenido
360/360 salvo timestamp. Auditoría técnica **Verified**, freeze
`e65f7c546a119a1c19131b4fd0bcf209768b5ba43dfde30c57e6e2bb20b70ce4`;
el coordinador verificó hashes de 26 artefactos del addendum y 694 de la auditoría
anterior. QA visual **Planned**. Capturas01–03
permanecen históricas y no se sobrescriben.

Controles separados oracle/sin fuentes: preparación **Verified** en
`experiments/e0-controls-preparation-v1`, freeze
`108c690a098c0c7e35a6fc031f6d9a8fc3258eca103eefa4a511a518b02b55db`.
24 preguntas × dos controles × tres repeticiones = 144 trabajos. El oracle selecciona
una alternativa documental completa de las referencias conocidas; para insuficientes
usa apoyo de abstención o contexto declarado sin inventar fuentes/hechos ausentes.
Nueve intervalos de referencia sin segmentación idéntica reciben IDs separados;
se cotejan contra los cuatro PDF/extracciones y no se modifica el catálogo original.
El contexto máximo usa 1.261 tokens de evidencia y el prompt máximo 1.565; no hay
truncamiento ni prosa/etiquetas de respuesta de referencia en el prompt. Mismos parámetros
Qwen, tres semillas e instrucción de respuesta basada en fuentes. El control vacío
mide conducta con esa instrucción, sin presumir evaluación paramétrica de conocimiento.
La auditoría independiente de preparación, ejecución y paquetes de revisión pasó
48 pruebas y verificó 144 prompts, 985 pasajes, 29 referencias y cuatro originales;
su control de salidas abarcó el prefijo de 55, no certifica la ejecución final. Freeze
`c03352a986c527b3d7c0943afd99d4dd3d6be6fc76a2d797733fd4031c1383b6`.
La suite actual de seis módulos pasa 89 pruebas y ruff queda limpio. La generación terminó con 144 salidas, 142 técnicamente completas y dos fallos
conservados. El coordinador revalidó identidad y hashes de todas, preservando las
dos salidas iniciales; receipt de terminación SHA256
`6e7e8496a3c836d8136bb4eb6430cf9f36e115c026321e0717db26b7e19d0cfc`.
Los tres lotes de doble anotación están preparados; su revisión sigue en curso.
Se conservan los fallos de esquema observados
en B002/sin fuentes/r1 y B004/oracle/r2. Se conservan
carga/caché y tiempos separados del experimento original. Es un diagnóstico con
referencias de desarrollo ya vistas, sin selección desplegable ni test reservado.

Limitación observada `M-ORACLE-IDENTITY-001`: algunos contextos oracle, incluidos
A001/A002/B001, muestran IDs, hashes de fuente y páginas, sin un mapa legible a
instrumento y año. La selección cubre los intervalos de referencia, pero no
garantiza que el generador pueda identificar su procedencia jurídica. Se conserva
el diseño y las salidas originales; no se atribuyen todos los errores al generador
ni se trata este oracle como techo garantizado.

Métricas secundarias del E0 original, recalculadas de forma independiente:
357/360 respuestas no cubren todos los claims obligatorios; las otras tres fallan
por soporte. Hay 771 citas observadas: 19 exactas, 473 válidas tras normalizar sólo
espacios y 279 inválidas. El recall macro de claims por pregunta respondible es
0,07716 CURRENT; 0,15895 MULTI; 0,14660 LINKS; 0,15093 TIME; 0,13457 FULL.
Son componentes descriptivos de desarrollo, sin nuevo claim de superioridad.
El artefacto secundario conserva filas, preguntas, recuentos y costes, SHA256
`0eedebbb462080f8433da68f9b1419a2eb48d904e2abf083194d6df91fac325a`.

Primer lote de controles **Verified**: 48 salidas adjudicadas, cinco controles
reutilizados superados/excluidos, 14 desacuerdos resueltos y tres juicios materiales
desconocidos. Ninguna de estas 48 cumple el criterio completo; no se extrapola
a las 96 restantes en ese corte histórico. Adjudicación SHA256
`265673a4196e9e9a6185e4ad3e4bc9b32e6ebdfcb7aa95193bc6770e94aaf74f`.
Visor separado **Implemented**, 11 pruebas focalizadas: `e0-controls-qwen-v1/capture-01.html`
contiene 144 salidas crudas, sus contextos y 48 adjudicaciones. SHA256
`6fc2f9271d2dda7e8aa9e9b9559d63c997ae812c47d9f3c8acbc34273f3bf485`.
Contenido y flujo DOM simulado **Verified**; reproducción del productor congelado
con Python aislado conserva el payload salvo timestamp. QA visual y auditoría
independiente del visor siguen **Planned**. La captura parcial permanece inmutable.

Segundo lote de controles **Verified**: otras 48 salidas adjudicadas, dos fallos
técnicos conservados y cinco controles aprobados/excluidos. Se resolvieron 21
diferencias; dos juicios concordantes de error se dejaron desconocidos por la
ambigüedad entre texto ausente e identidad documental no mostrada. La coincidencia
de modelos no resuelve por sí esa ambigüedad. Adjudicación SHA256
`523d240824ee3a6516604fd79a3bb60f7c62d2ca86a446d80a077ecf6a131ba2`.
Las primeras 96 salidas adjudicadas no cumplen la primaria; ese corte se conserva.
Costes de las 144 generaciones, conservando fallos: medianas observadas de pared
10,060 s oracle y 6,558 s sin fuentes; 309 y 217,5 tokens de salida respectivamente.
No es coste end-to-end ni comparación causal de caché. Artefacto de costes SHA256
`965c3e0151e77c324ee0a73300e1deee59194e1417ea3c24405f31216d031a35`.

Tercer lote de controles **Verified**: 48 salidas y cinco controles aprobados/excluidos.
Se verificaron los 71 archivos de ambos freezes, 79 citas y 33 coordenadas por revisión.
Trece desacuerdos resueltos; dos juicios materiales desconocidos conservados. Adjudicación
`624475fd5950105326b7c6d2c1cb3958bde61abe77ba24cfbd8876d5c00964d3`.
Las seis diferencias de resegmentación de espacios no cambian letras ni ubicación;
la política fijada acepta coincidencia única sin espacios y conserva sensibilidad
a la política collapse-only.

Agregado completo **Verified** por reproducción del consumidor, auditoría independiente
**Planned**: `e0-controls-qwen-v1/summary-v1.json`, SHA256
`042209fbcaa7e7a7cb6e9065e8534abaf631659e5acbf4fb1995b34754f5e4cd`.
144 salidas, 24 preguntas, 15 controles excluidos, 48 desacuerdos y 13 juicios materiales
desconocidos. Por brazo hay 18 preguntas respondibles y seis insuficientes.

| Brazo / estrato | Conclusión correcta | Error material / desconocido | Soporte completo | Criterio completo |
|---|---:|---:|---:|---:|
| Oracle / respondible | 38/54 | 21 / 7 | 8/54 | 0/54 |
| Sin fuentes / respondible | 29/54 | 9 / 1 | 3/54 | 0/54 |
| Oracle / insuficiente | 18/18 | 0 / 0 | 7/18 | 3/18 |
| Sin fuentes / insuficiente | 15/18 | 1 / 5 | 0/18 | 0/18 |

Los tres éxitos oracle son las tres repeticiones de B006, no tres preguntas independientes.
Con resolución collapse-only las tres citas de VII.1 fallan y el resultado sensible
es cero. No se cambia la política tras observar el resultado. Dos errores técnicos
permanecen en el denominador. La diferencia pareada descriptiva en insuficientes es
1/6 a favor de oracle; sin intervalos ni claim de superioridad.

Visor completo **Implemented**: `e0-controls-qwen-v1/capture-02.html`, SHA256
`bda96ea3993cc28f8511889f365d0f87b4570986d8c5b650ad912015ad0c3277`.
Conserva 144 respuestas, contextos y adjudicaciones; contenido y DOM simulado **Verified**,
auditoría independiente y QA visual **Planned**. Captura01 permanece histórica.

Comparadores de recuperación pendientes del plan, corte 19/10: BM25, dense e híbrido
**Implemented** sobre los mismos 943 pasajes MULTI y las 24 preguntas, sin leer gold
en ranking. 72 rankings congelados; BM25 reproduce exactamente los 24 pools originales.
EmbeddingGemma se fijó por su manifiesto local exacto
`2c98a358f2580d4e3fe9d55efa53fb10ac709f74aab356d699fd7bf4f1b1680e`,
con archivos verificados y 768 dimensiones, sin truncamiento. El alias local tiene
dos variantes; esta identidad difiere de la registrada en dev28 y no se declara
equivalencia de runtimes. No se alteró el servicio ni el alias.

Rankings: `experiments/e0-baseline-retrieval-v1`, freeze
`95feb20fcc459ebbc24ee0b4eb0fd5c23a0db25a68b466456281e2f01e49aee9`.
72 paquetes reproducidos desde fuentes, formato E0 y presupuesto 3.000 tokens;
sin anclas añadidas, expansión ni filtro temporal. Freeze de paquetes
`aa56701564d875819e758192a8d092bc3f2c6b2c9b5a9b4c640dfbdf719737d4`.
Cobertura posterior al ranking **Verified** por replay local; auditoría independiente
**Planned**. SHA de evaluación
`6151fa58f270f08dbbdffa8747c0974ef23e8b32f1bf9fa30e5068ed7e2d4abd`.

| Comparador | CC candidatos /18 | CEI candidatos | CC paquete /18 | CEI paquete |
|---|---:|---:|---:|---:|
| BM25 | 10 | 0,800926 | 3 | 0,430556 |
| Dense | 12 | 0,884259 | 2 | 0,324074 |
| Híbrido RRF | 13 | 0,898148 | 3 | 0,476852 |

Las seis preguntas insuficientes no reciben CC/CEI. Se conservan 145/147/144
pasajes empaquetados por brazo. Son medidas de evidencia, no calidad jurídica
de respuesta. 17 tests de ranking/empaquetado y nueve del runner de generación
pasan; preparación de 216 trabajos y revisión independiente en curso.

Cierre de auditoría de controles, 19/10, **Verified**: agregado final
`e0-controls-qwen-v1/summary-v4.json`, SHA256
`0fed28befcb49b8a1d2609437982f08357f953dee13b24489096fa8262a5e7ad`.
Los consumidores ahora rechazan tipos no booleanos, citas sin texto, anclas falsas,
coordenadas/páginas ausentes o alteradas y sensibilidad strict manipulada; revalidan
también los controles reutilizados contra los originales PDF. Se preservan V1–V3,
anotaciones e inputs; sólo cambian hashes de código en el agregado. Auditoría B:
28 mutaciones defectuosas rechazadas, 36 tests; 838 archivos verificados por el
coordinador. Freeze
`b2f4ad1dbf33e0829c2ed4d3b756cf95fa1891ddc0d34025d5529f8bc518074b`.

Visor final `e0-controls-qwen-v1/capture-05.html`, SHA256
`1e5a7627fda38f292483bd869c06915cdf6d5351a3c144b5a8094cf5237562f6`.
Auditoría A: tres hallazgos cerrados, 86 tests y 33 probes; reproducción aislada
idéntica salvo timestamp, datos y métricas iguales. El coordinador comprobó
1.809 artefactos, 342 inputs y 41 herramientas del cierre. Freeze
`dd203edcb3519205e444aaf51332723cb6c783e6443484ddfc9dbdaecdbb8539`.
Son 263 citas observadas (3 exactas, 100 sólo espacios, 160 inválidas), 72 contextos
vacíos y los 13 juicios materiales desconocidos conservados. QA visual **Planned**.
El informe inicial conserva una limitación de procedencia de un test modificado
durante la auditoría; el cierre copió herramientas/tests antes de ejecutarlos.

La preparación de los tres baselines quedó **Verified**: 216 trabajos, tres semillas
y parámetros Qwen idénticos; prompt máximo 3.281 tokens. Freeze
`828d49cf9f428f5c4788335363d692d80f8e65271bce93f9889ebfc11ff02ce9`.
Runner inspeccionado sin inferencia, runhash
`632a4ad207db3cc3955e27a5e7a21bcdea4bf4238354498f2699f17d41a2e5ec`.
Auditorías independientes de herramientas y cobertura en curso; generación **Planned**.


Auditorías iniciales de baselines, **Verified** dentro de su alcance: A recomputó
72 rankings/7.200 posiciones desde 943 vectores y las 72 serializaciones/prompts;
B verificó 29 spans contra cuatro originales y reprodujo los 72 paquetes y la
cobertura. El coordinador comprobó los 503/275 artefactos congelados. Los datos
reales no presentaron diferencias. Hallazgos: prompts y texto renderizado podían
separarse de su evidencia en fixtures con hashes recalculados; un replay de caché
podía descargar un modelo no adquirido; referencias malformadas podían alterar
cobertura/denominadores. No se usaron esos fixtures como resultados.

Correcciones **Implemented**: reconstrucción de contexto/prompt/conteos e identidad
del trabajo; adquisición explícita antes de descargar sólo el modelo propio;
validación de IDs, conjuntos, answerability, extracción fresca, citas, intervalos
y páginas de referencias. 55 pruebas focalizadas pasan. Auditorías de corrección
en curso. Las versiones anteriores se conservan.

Evaluación V2 SHA256
`52c23c7e089c51c00519a2980b99395b82092330a7139cf40a16aaa06d8c9f9e`;
único cambio frente a V1: hash del evaluador. Suplemento reproducible de 27 archivos,
freeze `e0b1ba7e2caff19ef6a59e2ed6e4a77d0d7a2da4ee9770e8b28c2c703066e0f9`.
Preparación V2 freeze
`07537d4d8f201ce94ac6453af8a76f7ba5be56a2b2f7da455ed6c1fb6040b6b3`;
los 216 trabajos son idénticos a V1. Inspección sin inferencia del runner V2:
`eb6b99b9b32954e72f886be379cc6a7a8ae341df5218c52ac02b8808f05a3e38`.
Agregador, adjudicador y visor específicos de estos tres brazos **Implemented**;
63 pruebas pasan, sin resultados adjudicados aún. Mantienen fallos, desconocidos,
controles excluidos y las verificaciones de citas del cierre oracle/sin fuentes.


Cierre preflight V2 **Verified**: A cerró tres hallazgos con 55 tests y 10 probes;
freeze `4bba6df09dcb283ea3d1c21eac2701c764ad733d7a2a5f0f9eb980a9c1d6a5ef`.
Coordinador: 500 artefactos, 509 inputs y 39 herramientas sin discrepancias.
B cerró el hallazgo de referencias con 44 defectos rechazados, tres controles válidos
y 38 tests; freeze `fc28a178a09a0d6f6d796d37021924fde5d78a15f7f95cdd55d323be17a18da2`,
335 archivos comprobados. Las métricas y los 216 trabajos permanecen iguales.

Humo de generación V2: tres salidas de la primera pregunta/semilla. Dense e híbrido
completos; BM25 agotó 768 tokens y quedó como JSON truncado. Contextos efectivos
coinciden con preflight (+4 tokens de servicio) en los tres. Se conserva el fallo,
sin reparación ni aumento del presupuesto. Recibo
`0c876346dc1cbf655a791080c8b1cfbadc6640f1011105d49145a3a9954fe8a7`.
En ese momento los consumidores de respuesta recibían auditoría aparte; aún no había juicio jurídico.


Snapshot de generación ampliada (2026-10-19T05:44:22.545773+00:00): 75/216 salidas guardadas,
68 completas según validador estricto y 7 fallos conservados. Recibo local
`progress-075-v1.json`. No se han regenerado respuestas fallidas ni variado presupuestos.
Lotes 01/02 preparados: 27 observadas + cinco controles cada uno; lecturas del
coordinador anteriores a las anotaciones guardadas por fila. Doble anotación en
curso; adjudicación **Planned**.

Auditorías iniciales de consumidores y primera corrección **Verified** en su
alcance. El coordinador verificó 810/1309 artefactos de A y 972/1277 archivos de B.
B reprodujo un residual: modificar a la vez texto raw/packet y repetir auditorías
mecánicas permitía reutilizar anotaciones semánticas sin nueva lectura. Corrección
**Implemented**: compromiso `packet_sha256` emitido dentro de cada `annotations.json`,
validado por adjudicador, agregado y visor; anotaciones fijadas en los inputs de
las decisiones. 96 pruebas focalizadas pasan (72 consumidores + 24 referencias).
En ese corte, la segunda revisión de la guarda seguía en curso y no había puntuaciones reales.
Históricos y captura inicial de tres salidas preservados; QA visual **Planned**.

Cierre de la guarda semántica **Verified**: auditor B V3 freeze
`9b0cf4fbffda25a2903eb8cbb27ed9af45a6966332167e1918bc0d4b3d559ea1`; 1591 archivos verificados por coordinador.
72 tests copiados antes de ejecutar; 33 llamadas en adjudicador/agregado/visor:
seis aceptaciones válidas y 27 defectos rechazados. La reproducción exacta del
residual conserva ambos annotations byteidénticos y repite auditorías mecánicas
reales; ahora se rechaza en las tres etapas. Incluye compromisos ausentes/obsoletos,
pins ausentes, sólo un anotador recomprometido y juicios desconocidos válidos.
No afecta resultados reales ni supone QA visual. En ese corte ambos anotadores estaban
asignados al lote01 y lote03 estaba preparado (27 observadas + cinco controles).


Avance de revisión posterior (2026-10-19T06:10:45.865424+00:00), **Verified** sólo en el alcance indicado:
snapshot `progress-198-v1.json` conserva 198/216 salidas, 191 completas y 7 fallos técnicos.
Siete lotes preparados; el coordinador leyó por separado las 192 filas (162 observadas
más 30 apariciones de controles) de los seis primeros, antes de consultar sus anotaciones.
No se cuentan los controles reutilizados ni las repeticiones como casos independientes.

Lote01: A congeló 47 artefactos y B 90; coordinador comprobó hashes y repitió
83 auditorías de citas y 57 intervalos por anotador, sin errores mecánicos. Resueltas
18 discrepancias de componentes o soporte. Adjudicación
`b78cd4fc5fa9c46f818f83b799c9f12a7f4118feeb28f2fe22f4467b50754f0a`, freeze
`2bbf89ee3bd6413522c3d7c93d142f7859879f61c220d9ec7dae29df0c38bc37`. Las 27 observadas no cumplen el criterio completo;
cinco fallos técnicos permanecen y cuatro juicios de error material quedan desconocidos.
Los cinco controles pasan y se excluyen del resultado.

El primer intento de adjudicación falló el control de cita fabricada. Se conserva
bajo `coordinator-rejected-attempt-01`; no produjo salida adjudicada. Al revisar la
rúbrica y la afirmación concreta, se corrigió la separación indebida: atribuir al
original una regla absoluta inventada es error documental material aunque la prosa
principal sea correcta. No se cambiaron claves, generaciones ni anotaciones congeladas.
La auditoría final deberá comprobar también esa consistencia; no se presenta como
un control superado en el primer intento. Lecturas de páginas originales del coordinador
reutilizadas explícitamente; los revisores conservaron extracciones y renders nuevos.
Resto de adjudicación, agregado completo y QA visual **Planned**; ninguna puerta AJ cerrada.


Generación ampliada terminada, **Verified**:216/216 salidas,209 completas y siete fallos
conservados. Recibo final `f278e83af5c70ecb201a05bd7b214ced30c43385f27842eb57deb97ff94c9d2f` y comprobación del coordinador
`bb8c20ad6a731a537cf719f6b053ed47106a0068666fdb875e37bbc2627ce2ed`:216 identidades de trabajo, hashes y
contextos comprobados; ningún modelo residente al terminar. Se mantienen los fallos originales.
Ocho lotes preparados; lectura independiente previa del coordinador completa de256filas
(216 observadas más40 apariciones de controles reutilizados), sin abrir test reservado.

Lote02:49 artefactos de A y94 de B verificados;48 citas y20 intervalos por anotador,
sin errores de auditoría mecánica. Once discrepancias resueltas; cuatro errores materiales
quedan desconocidos y los dos JSON truncados permanecen. Adjudicación
`c07537b06163922325522e5f672ca90b83a79d6a93232e145ab9cf4de15008a3`, freeze
`01d624063b7bdf0a9ae6bcf3c7bb70d02d842e32453f9b00489f303fa7045157`.0/27 éxitos completos; cinco
controles pasan/excluidos. Con lote01 son54 observadas, diez controles y ocho juicios
materiales desconocidos; seis preguntas distintas, sin agregación final todavía.

Captura02 conserva216 salidas y27 juicios del primer lote, tomada antes del segundo:
HTML `14d7f9676c9122b046cf5b8b99a8e29b27f2ca6f091d735e3350e4cf24aa389c`, freeze
`2f9a7c0e19c3bd61110a40d2c56c73cf444dfe77048160deefd244be45371885`.294 inputs y sintaxis JavaScript verificados; QA visual
**Planned**. No es visor de revisión completa ni resultado de las216 respuestas.


### Tercer lote y preparación del comparador fuerte

Lote03 **Verified**:27 observadas y cinco controles aprobados/excluidos;
14 diferencias resueltas, nueve juicios materiales desconocidos. Adjudicación
`44c6a671058714501036e552da2c830e8b039c041812d61e155b36a9abc8ff9a`, freeze
`931ba0fd53bbefabb71fc828e3f85775fc7fd09d08e9b609cc7ab0ac11fff71a`.
Tres respuestas BM25 de una misma pregunta temporal tienen cobertura y soporte
completos al conservar VII.1/2 en citas adoptadas íntegramente. Requieren
resegmentación única de espacios: sensibilidad estricta cero. No son tres casos
independientes. Las reservas ambiguas sobre automaticidad y recurso conservan
`null`; no se completa cobertura con pasajes silenciosos. Acumulado parcial:
81 observadas,15 controles,17 incertidumbres materiales y tres éxitos sensibles.
Auditoría final y resto de revisión **Planned**.

El nuevo `e0-hybrid-bge-rank-v1` conserva exactamente candidatos, orden y scores
de los 24 pools RRF congelados y los reordena con el BGE local fijado. Preparación
`0282fe248cec1f2a4d564e8546bef42ef66f7860231e6323b9d13eeaca101de3`;
freeze final `c5749076b283a78af35ba27e8cca90850b69f5b0b2a1427e1ebfce671fefc122`.
24 rankings completos,100 candidatos cada uno, máximo483 tokens por par,
26.6806379 segundos sumados de ranking; la ventana de proceso completa fue
aproximadamente35 segundos y no equivale a coste end-to-end. El recibo de máquina
conserva que un chequeo inicial demasiado estricto rechazó clientes gráficos;
la inspección identificó sólo escritorio y ningún otro modelo pesado.

Paquetes V1 `cd0f491dec494455eff80077d2f105609e33b69262359c5f38e17a8fceeaab89`;
V2 `4bbb8416d16e91647fa08a68972f5e1b1ec26e518d1d4b2faec0e417ca0f6ecf`
refuerza la comprobación del pool contra el RRF original, configuración BGE y
generación documental. Los24 sobres son byte a byte idénticos.
La preparación fuerte contiene72 trabajos, máximo3263 tokens de prompt,
freeze `286afe82e20575cd9f3efe71a08f9b54949fb036eb1b6e8fa4f2b4e0743c64af`,
manifest `73b8a6d4656802cab86f012dfc4c2743addec27ca29baa6ed155d389dbf54f7f`.
Inspección sin inferencia del runner:run
`cbf5d666d749d35d96497b0c56e95748d2004ed3a5f09d5f034f1ca918e4222c`.
Pruebas:133 más22 subcasos pasan; ruff limpio. La revisión independiente y
la calidad de las respuestas fuertes siguen **Planned**.


### Seis lotes adjudicados y generación fuerte completa

Lotes04–06 **Verified**:81 observadas adicionales y15 controles aprobados/excluidos.
Acumulado162 observadas,30 controles,69 diferencias,31 juicios materiales y10 de
soporte global desconocidos. Permanecen tres éxitos de la misma pregunta BM25,
cero bajo resolver estricto. Las tres repeticiones no son preguntas independientes.
La ambigüedad de «presentar elementos» no se fuerza a inversión de carga probatoria;
la reserva sobre plazo concreto no se equipara necesariamente a negar la norma.
En lote06 se conserva cobertura2/3 cuando respuesta y cita adoptada expresan ambos
pares normativos de la rúbrica; no se añaden exigencias durante la evaluación.

Lote04: adjudicación `620714520fcbb927d154b971ac231520a06a9f355bea620f426e3feb2a2011ce`;
freeze `5d050c7fa55eddaed2d34fb90592d20f28638b7b29634a36e2212bf34d5e5ec6`.

Lote05: adjudicación `e1b83ebde188cab50142961a0a0d917940a2273a25bded442fd11e256940458f`;
freeze `d8c8a7507025a2a2bb207ed489529d4db212ab487a947e4166eb167a2bf24c73`.

Lote06: adjudicación `5d64f964c2d78a84e28d4901fb3fde9c8c7608a45d06d772a1eb77565c7cc5cb`;
freeze `5b5b033e15724bcb35ba495fb0269d9c78826175a7e4155bd4a029469a0064d7`.

RRF+BGE:72/72 salidas originales conservadas y técnicamente completas, trabajos
reconstruidos y hashes contrastados contra manifiesto/código; servicio sin modelos
residentes al terminar. Completion
`8b69e8e283b9390bef3018d1ec262828a446213ec9a7d52274b975f6faa588dd`;
recibo coordinador `9a1f95398509fa7a65e32186ab4da26799f8e200a1f7f448dc1ce8372b384da4`.
Tres paquetes preparados de24 observadas y cinco controles cada uno; adjudicación
fuerte **Planned**. Formato correcto no acredita corrección jurídica.

Replay de evidencia fuerte:18 respondibles, seis excluidas por insuficiencia.
Pools RRF mantienen13/18 completos yCEI0.89814815; tras BGE/empaquetado son4/18
yCEI0.44907407. RRF sin reranker empaquetado tenía3/18 yCEI0.47685185. La cobertura
completa mejora en una pregunta y la media cae; resultado mixto. Evaluación
`e118346330e5100284aaed722f01128d55dd44a4ef9631b44ca3f8116841fefb`;
freeze `81bbdff798d19a36cbc921ff486fc6117c133968b012c19d025bff5f2f9380b7`.
Pruebas focalizadas de perfiles/consumidores137más22subcasos pasan; las46pruebas
de evaluación/binding/pack incluyen solapamientos y no se suman como distintas.
La auditoría independiente de esta extensión sigue **Planned**.


### Comparadores completos y guarda de procedencia

Los ocho lotes suman 216 respuestas adjudicadas y 40 controles reutilizados
aprobados, excluidos del resultado. Se resolvieron 84 diferencias entre anotadores;
41 juicios materiales y diez juicios de soporte global permanecen desconocidos.
Las siete salidas técnicamente incompletas permanecen en los denominadores.

| Brazo | Criterio completo, respondibles | Criterio completo, insuficientes | Sensibilidad estricta, total |
|---|---:|---:|---:|
| BM25 | 3/54 | 0/18 | 0/72 |
| Dense | 0/54 | 0/18 | 0/72 |
| Híbrido RRF | 0/54 | 0/18 | 0/72 |

Son 18 preguntas respondibles y seis insuficientes, con tres repeticiones por brazo.
Los éxitos BM25 provienen de una sola pregunta. No se consideran observaciones
independientes ni se publican intervalos o significancia sin grupos certificados.
El lote 8 mantiene cinco dudas materiales de alcance; el requisito explícito de
esperar seis meses para toda cesación se juzga falso contra el numeral 283.1.
El No inicial no elimina claims positivos contradictorios sobre numeración o
remisión. La condición incompleta conserva soporte semántico parcial, separado
de la cita alterada y de la cobertura requerida.

Lote 7: adjudicación `16ee35d93bc22ebb19da615a2783edacf81bb93d67c24416e160c90afc98d608`;
freeze `3a46b01ab81c3228312eb3f9be632d8fccd9f0e2a9043599b27f00a4bf35a14a`.

Lote 8: adjudicación `33077833d579ae15fc2d7e8b95103a5cbf4878634c5f116f8e78b3620ca31c18`;
freeze `45b8a655851ff2db8fbf30cf7e8ba6605947682cf333750037c024e60037b3ed`.

Agregado v1 `c088c3ba5b217c89f83ce5e84862a5b8f4d15dc254d1a8eea148234d1fb32668`.
Visor 03 `ade0f49015db13bc8e9c0de9f694db4c7f22092e3430757b92dfb93479d1526f`.
Freeze conjunto `7bc9a2981868c5536fa484a01e32adefa933f2dfa2ade0bc9f4735a900658475`.
El coordinador verificó los 308 hashes de entrada del visor, 216 salidas y 216
juicios, además de sintaxis JavaScript. QA visual **Planned**. La auditoría final
independiente del agregado completo está **Verified**: reprodujo el agregado con
código actual y congelado, las ocho adjudicaciones y 216 celdas del visor. Pasaron
113 pruebas y 19 probes; se verificaron 2.789 archivos. No hubo nuevos hallazgos.
Freeze `4f0c5fb3900dcf12e78728e98836244deebc3772d8d7804909029b2417fb98be`.

La auditoría técnica RRF+BGE reprodujo un fallo de membresía en la preparación:
validar los archivos listados no impedía consumir otro envelope no listado.
Preparación y load_jobs ahora exigen la membresía fijada del envelope. Pasan 47
pruebas focalizadas, incluidas omisión, freeze vacío y archivo extra para ambos
perfiles; reauditoría independiente **Planned**. Los 24 bundles y 72 trabajos reales
sí tienen membresía y replay correctos, por lo que no se regeneran respuestas.

Reauditoría de membresía **Verified**. Dos perfiles válidos se aceptan antes y
después; doce mutaciones aceptadas por el código anterior se rechazan tras la
corrección. La suite de 144 pruebas y 22 subcasos pasa. load_jobs reconstruye los
72 trabajos fuertes y los 216 baseline originales sin regenerarlos. Freeze de la
reauditoría `1ca06a75291e8a0aee8f65fe8c0768a4558fda482d919e1db24030b5d61258f5`;
el coordinador verificó 2.258 artefactos, 164 inputs, 58 herramientas y cinco enlaces.
La entrega inicial con el hallazgo permanece intacta.


### Primer lote adjudicado de RRF+BGE

Estado **Verified**: 24 respuestas observadas y cinco controles reutilizados, con
doble revisión automatizada y adjudicación. Cinco diferencias entre revisores;
seis juicios de error material, tres de conclusión y tres de soporte quedan
desconocidos. Cero respuestas cumplen el criterio completo. Los otros dos lotes
no forman parte de este resultado parcial. Adjudicación
`dc746cb9079bfa9d86b1a2cd6eea7265228061591a8cd6b4da1b84c2e5eaa5a3`;
freeze `111086d5e59e3b3d3e4c63362ee37359796e796d5760c89e68a4de6652ff32d0`.
Ambos revisores marcaron sin error material un control con cita inventada; el
consumidor rechazó la primera adjudicación que copiaba ese acuerdo. Se conserva
el intento rechazado y la decisión explícita del coordinador que reconoce el
error documental material, sin cambiar anotaciones ni debilitar el control.
No se computa ese acuerdo corregido como desacuerdo entre revisores.

Segundo lote fuerte **Verified**:24 respuestas y cinco controles, seis desacuerdos
entre revisores. Cero cumplen el criterio completo, cuatro juicios materiales y
uno de soporte quedan desconocidos. El coordinador cambió además un acuerdo de
error material cierto a desconocido: «falta evidencia sobre diferencias» no niega
expresamente la presencia de la disposición que la misma respuesta cita. Esa
ambigüedad estaba registrada en la lectura previa. Las omisiones no se reparan.
Adjudicación `a984623ef79e88458416685d9a460670f63485d6d28add4c63e06e02e6c58c32`;
freeze `5a0e224d69d423b6c18363dfd44f9bd51c978fd51ac697a6486e7c2069e36829`.
Acumulado parcial48/72; el último lote y agregado final siguen **Planned**.


### Cierre del diagnóstico fuerte y comparación de cuatro baselines

Estado **Verified** por el coordinador y auditoría final independiente **Verified**.
Los tres lotes suman 72 respuestas, 15 controles reutilizados aprobados y excluidos,
y 21 diferencias entre revisores. Se conservan 17 materialidades, seis soportes y
tres conclusiones desconocidos. Ninguna respuesta alcanza el criterio completo:
0/54 en las 18 preguntas respondibles y 0/18 en las seis insuficientes.

El comparador reproduce los dos agregados y verifica preguntas, corpus, generador,
prompt, tokenizer, presupuesto y semillas comunes. Promedia las tres repeticiones
dentro de cada pregunta. En respondibles, la diferencia de RRF+BGE frente a BM25
es −1/18; frente a dense y RRF es cero. En insuficientes las tres diferencias son
cero. Son descripciones del desarrollo conocido, sin intervalos ni equivalencia.
Los runs no tuvieron orden ni carga aleatorizados conjuntamente.

Summary SHA `ad7553dd2226e9a33d0a2611a0ef478b5f473fbe3851e0ed17c11ae3acbad0d8`;
freeze `b607b8567de32a7bd22542d876ccc603fa515a7c1ce08267c43f00b1904e6e83`.
Comparación: `e0-four-baseline-comparison-v1`, freeze
`76eff93b81c06ff9a961b012ccd2a7e105f6d59e7ea02babab7808912f0e9119`.
Visor completo `e0-hybrid-bge-qwen-v1/capture-03.html`; datos y sintaxis verificados,
QA visual **Planned**. Se mantienen todos los resultados parciales anteriores.


Auditoría final del fuerte **Verified**: agregado y comparación byte a byte, tres
adjudicaciones iguales en contenido sustantivo, 174 citas y 976 spans del visor.
109 pruebas y 42 probes pasan; 6.567 archivos del freeze verificados por el
coordinador. Sin nuevos hallazgos; QA visual **Planned**. Freeze de auditoría
`79ce4eb0f04ca373d1f31502c387de4727235f64c306687887db82ee71bfc2c0`.
