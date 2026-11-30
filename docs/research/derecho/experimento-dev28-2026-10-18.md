# Experimento diagnóstico dev28

Fecha: 2026-10-18. Plan vigente: **AJ-plan-v2**. Runner **Implemented**;
ejecución y revisión de respuestas en curso. El [registro persistente](execution-progress-v2.json)
conserva el alcance AJ-00–AJ-11 y las 34 configuraciones. Mark revocó la pausa;
la API del objetivo sigue devolviendo `paused` y no permite cambiar ese estado
ni su texto. El control de reanudación de la interfaz es necesario para las
continuaciones automáticas; el trabajo autorizado continúa durante este turno.

## Diseño congelado

El experimento utiliza las 28 preguntas conocidas de desarrollo, con referencias
de los dos agentes GPT-6.1-sol ultra y adjudicación documental automatizada del
coordinador. No es un test reservado, revisión profesional humana ni validación
de vigencia externa. El manifiesto previo se verificó: ningún hash discrepante.

El corpus diagnóstico contiene **104 pasajes**: ventanas de las 34 páginas que el
revisor B registró como leídas en 11 PDF, y el TXT de aviso que una pregunta exige
usar exclusivamente. La selección de páginas parte de anclas conocidas: favorece
fuertemente la recuperación y no representa búsqueda en los 95 documentos.
Los pasajes incluyen texto contextual y distractores de esas páginas; no se
construyeron únicamente a partir de las citas de referencia.

- Snapshot: `legal-cbe13bdbf4378cba6b9fa0cb074acf9956bb67a3ef4df286a73b18d4a6ef4334`.
- Dataset: `dev28-df7008ac76a5c1616b0b0e90135f1e31722ef97d9ae67e3ee12b77e33dcde41b`.
- Extracción para estos offsets: `pdftotext -raw`, hashes por documento; no mezclar
  con los offsets de la extracción `-layout`/OCR anterior.
- Ventanas: 360 tokens BGE con overlap 80; nunca se unen páginas no revisadas.
- Recuperación: BM25 (`k1=1.5`, `b=0.75`) + cosine dense, RRF `k=60`; hasta 100
  candidatos únicos. Una pregunta restringida al TXT tiene un único candidato.
- Embedding: `embeddinggemma:bf16-stock`, 768 dimensiones, digest fijado; sin
  fallback y con `truncate=false`. No constituye selección de embedding óptimo.
- Rankers: H0 conserva RRF; BGE y Qwen reciben exactamente el mismo pool.
  Revisiones/modelos/licencias y hashes de pesos en `models.json`.
- Presupuesto principal: 4.096 tokens del tokenizer Qwen fijado, incluyendo
  identificadores de pasaje. Packing greedy sin truncar chunks; sensibilidad
  top-12 del ranking bajo el mismo techo. Las cadenas pueden perderse al empaquetar.
- Generador: `qwen3:8b`, digest fijado, `think=false`, salida JSON, contexto 8.192,
  hasta 768 tokens de salida, temperatura 0,2, tres semillas 418–420. Orden cíclico
  intercalado entre H0/BGE/Qwen. Las repeticiones no son nuevas preguntas.

## Contratos y comprobaciones

`scripts/legal_experiment_core.py` calcula CEI y CC sobre conjuntos alternativos,
con pesos positivos, cobertura completa de intervalos y misma fuente, extracción
y versión. Dos chunks adyacentes pueden cubrir una unidad; un hueco o versión
distinta no recibe crédito. Duplicados no inflan cobertura. Los dos casos no
respondibles tienen CEI/CC `null`. Caso 014 conserva alternativas mínimas para la
conclusión central; los claims adicionales generados necesitan soporte separado.

El bundle incorpora snapshot, generación y hash determinista. Las citas se
comprueban contra pasajes efectivamente entregados. La existencia de una cita no
califica su soporte, una negación de la respuesta ni la corrección jurídica.
Estas métricas permanecen `null` hasta revisión explícita de las respuestas.
Los costes monetarios no medidos son `null`, no cero.

La suite focalizada pasó **35 pruebas**; diez nuevas cubren alternativas,
intervalos incompletos, versiones, duplicados, no respondibles, hashes/bundles,
citas inventadas o alteradas, coste sin aciertos y bootstrap pareado por grupos.
Esas pruebas no acreditan competencia de un juez semántico.

## Evidencia y reproducción

Raíz local: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/dev28-v1`.
Conserva `dataset.json`, código congelado en `code/`, hardware, modelos,
manifiestos por etapa, embeddings, pools, rankings, bundles y respuestas.
Los manifiestos rechazan reanudar con código/configuración distintos.

El entorno usado es `backend/.venv-context/bin/python`, con
`LD_LIBRARY_PATH=/mnt/ssd/Atenex/Atenex_nova/backend/.venv-context-runtime/usr/lib`.
Los comandos ejecutados hasta ahora son las etapas `pool` y `rank --config BGE`
de `scripts/run_legal_dev_experiment.py`, siempre con `--root` igual a la raíz
anterior; Qwen se ejecuta secuencialmente para no compartir memoria de GPU.
Los comandos restantes se registrarán como probados cuando se ejecuten.

Incidente de recursos: `/api/embed` con `keep_alive=0` dejó el embedding residente.
El guard del ranker abortó antes de inferencia; se descargó exclusivamente ese
modelo propio con `/api/generate` y `keep_alive=0`, se comprobó `/api/ps` vacío
y se repitió el mismo comando. La evidencia está en `preflight-events.json`.

El runner es una herramienta experimental aislada. No publica datos en los stores
SQL/Qdrant del runtime ni implementa por sí solo las puertas de producción AJ-04.
## Primer resultado de recuperación y packing

Los cuatro rankings terminaron sobre los mismos pools y se verificaron hashes,
IDs y cobertura. La generación/revisión de respuestas continúa. Resultados sobre
los **26 respondibles**, sin incluir los dos CEI/CC nulos:

| Configuración | CEI medio | CC: cadenas completas |
|---|---:|---:|
| H0 | 0,9615 | 24/26 |
| BGE | 0,9808 | 25/26 |
| Qwen | 0,9808 | 25/26 |
| Laya zero-shot | 0,1154 | 2/26 |

La revisión de respuestas se registra por separado más abajo. Estos datos describen este
subconjunto y esta configuración: no justifican superioridad universal ni
descartan Laya afinado. El bootstrap exploratorio usa ocho grupos normativos y
2.000 muestras; los intervalos y casos completos están en `metrics.json` y
`metrics-LAYA-ZS.json`. BGE y Qwen no truncaron candidatos (máximos observados:
404 y 684 tokens por par/plantilla). Laya informó cero texto descartado.

La rama Laya fija código `d74e8be46ef5241e4ba2b16cd25e896f24f71373` y checkpoint
`1720e3e3357cfe1e281542e223f8273b0890ca34`, backend eager/CUDA, batch 4, `max_len=2048`,
pregunta `noul` de relevancia en español. Solo aplica las temperaturas del release;
no está calibrado para Derecho. Conserva las respuestas crudas del SDK. La copia
de checkpoint es local al run: la corrección de compatibilidad del tokenizer queda
registrada mediante hashes antes/después. Una ordenación posterior de imports del
script no altera la copia ejecutada, preservada en `code/` y su hash histórico.

La comprobación literal inicial rechaza citas que el generador une en una línea.
`analyze_legal_citations.py` produce un diagnóstico posterior separado: solo
normaliza espacios y devuelve el texto original y sus offsets. No cambia los
resultados congelados, no corrige palabras y no convierte existencia en soporte.

Ochenta candidatos adicionales fueron redactados por los agentes y entraron a
revisión cruzada ciega. La auditoría de originales verificó 119 citas. Hay solapes
temáticos entre autores: deben agruparse/deduplicarse antes de contabilizar casos
independientes. No constituyen todavía un piloto adjudicado de 240 ni test reservado.

Los comandos `pool`, `rank --config BGE`, `rank --config QWEN`, `pack`,
`generate --limit 3` y `summarize` del runner ya se ejecutaron. La invocación sin
`--limit` reanuda las tres repeticiones. `run_legal_laya_diagnostic.py` ejecutó
Laya y `compare_legal_rankings.py --config LAYA-ZS` aplicó el mismo packing.
Preparar o completar este diagnóstico no cierra AJ-00–AJ-11.


## Revisión y publicación local adicionales

Los dos agentes completaron revisión cruzada de 80 formulaciones nuevas de
desarrollo. El coordinador verificó las 120 citas finales contra una extracción
raw nueva del mismo original y registró adjudicación automatizada en
`review/pilot-batch-01/adjudicated-development-v1.json` (SHA-256
`1333d27139094edb3a44689252c265eaacda477204b49096bba83a6caa0f7199`).
Hay cinco grupos explícitos de solape; no se presentan 80 observaciones
independientes. La coincidencia de etiquetas de respondibilidad fue 80/80 antes
de adjudicar; no mide por sí sola exactitud ni elimina error correlacionado entre
modelos de la misma familia. El piloto240 y el test reservado siguen **Planned**.

La evaluación ciega de respuestas empezó con 36 respuestas reales de las primeras
cuatro preguntas, mezcladas con cinco controles. Ambos revisores reciben el mismo
paquete anónimo, sin modelo/configuración ni clave de controles. Corrección,
completitud de claims y soporte semántico se puntúan separados de resolución de
anclas; los controles se excluyen del score experimental. La evaluación completa
de las 252 salidas aún está en curso.

El store local independiente publicó 30 artefactos base y una segunda generación
de 142 artefactos, verificó hashes, volvió a la primera y restauró la segunda.
Evidencia: `local-publication-verification.json`. Generación de almacenamiento
final: `b7a57f61589d517101e6c6dfeca5536b52c77fb7ddcff58038afe154f435fd4f`.
Ese identificador externo no reemplaza la generación de evidencia congelada del
dataset. Dieciséis pruebas backend verifican contratos, citas y almacenamiento;
la integración SQL/Qdrant/API sigue **Planned**.

Los pesos de Jina v3.5 y Jeff v1.3 + adapter ground están descargados y fijados por
revisión. El adapter Jina limita cada forward listwise a diez pasajes y 4096 tokens
reales de prompt, sin truncar candidatos, con agregación publicada y variante de
orden invertido. La variante Jeff es `noul` binaria por pasaje en español; no es
el benchmark publicado de selección múltiple en inglés. Sus resultados permanecen
**Planned** hasta ejecutar la inferencia y verificar sus salidas.

## Primer lote ciego adjudicado — resultado parcial

Estado: **Verified** para las 36 respuestas de las primeras cuatro preguntas y
cinco controles; evaluación completa **Planned**. Ambos agentes detectaron los
cuatro controles negativos y aceptaron el control correcto. Coincidieron en el
resultado primario de los 41 registros. Un desacuerdo de clasificación se resolvió
separando una afirmación correcta con pasaje mal atribuido del error jurídico
material; esa respuesta sigue fallando por falta de soporte. La clave del control
de cita inventada contenía una expectativa incorrecta sobre error material: se
conservó intacta y la corrección quedó explícita en la adjudicación.

| Configuración | Correctas, completas y soportadas | Conclusión correcta | Error material | Todas las afirmaciones soportadas |
|---|---:|---:|---:|---:|
| H0 | 3/12 | 12/12 | 0/12 | 9/12 |
| BGE | 6/12 | 12/12 | 1/12 | 6/12 |
| Qwen | 6/12 | 12/12 | 0/12 | 6/12 |

Son tres repeticiones por pregunta, **cuatro preguntas distintas** por sistema;
los controles se excluyen. No se calcula superioridad ni intervalo confirmatorio
a partir de este prefijo. La respuesta BGE con error material añade una abstención
injustificada a una conclusión negativa correcta. Citas válidas tampoco aseguran
cobertura de todas las condiciones exigidas.

Se comprobaron las 51 anclas de las anotaciones con el resolver literal/espacios
del backend. Evidencia: `blind-review-batch-01/adjudication-v1.json`, SHA-256
`5a033ee00522335323dd4bf23211e14fd4e6068d81fc3b7387fb1bc6c7bf7cf7`.
La revisión es automatizada; dos instancias del mismo modelo pueden compartir
errores. Los scripts de preparación y adjudicación están preservados en `code/`
del lote.

## Segundo lote y cierre de generación

La generación terminó: **252/252** respuestas con estado `ok` y finalización
`stop`. La revisión acumulada cubre **108 respuestas de 12 preguntas distintas**;
las otras 144 ya están en dos paquetes ciegos congelados, pendientes de revisión.
La captura `reports/comparison-capture-04.html` conserva las 252 salidas, las
108 revisiones y enlaces a originales; su navegación fue verificada en navegador.

El segundo lote aporta 72 respuestas de ocho preguntas y cinco controles. Ambos
agentes coincidieron en los 77 resultados primarios; hubo cuatro discrepancias
entre componentes. Se adjudicó como error material convertir el peligro de fuga
en requisito universal y se resolvieron tres diferencias de cobertura temporal.
Todos los controles cumplieron su expectativa. Resultados exclusivos de este lote:

| Configuración | Correctas, completas y soportadas | Conclusión correcta | Error material | Todas las afirmaciones soportadas |
|---|---:|---:|---:|---:|
| H0 | 6/24 | 24/24 | 4/24 | 10/24 |
| BGE | 9/24 | 24/24 | 3/24 | 15/24 |
| Qwen | 9/24 | 24/24 | 0/24 | 13/24 |

Nueve citas del artículo 8 del Código Penal conservan los caracteres pero
reinsertan espacios perdidos en la extracción. Se verificó visualmente la página
17 del PDF; el criterio revisado las acepta y conserva por separado el fallo del
resolvedor que solo colapsa espacios existentes. Con ese resolvedor estricto, los
aciertos completos serían 3/24, 6/24 y 6/24, respectivamente. No se modificaron
salidas ni métricas históricas. Después de que B comunicó haber terminado su
revisión semántica, se consultó su política de espacios mostrando las nueve
diferencias mecánicas de A; B conservó intacto el hash de sus anotaciones. Esa
consulta técnica se registra para delimitar el cegamiento.

Adjudicación: `blind-review-batch-02/adjudication-v1.json`, SHA-256
`75b039bae0573e56fc4d42a5a556ac8a0468b0553cb036d5800c8612d6bfe248`.
No se infiere superioridad de estos prefijos conocidos ni del acuerdo entre agentes.

El segundo lote del piloto nuevo quedó adjudicado: 80 formulaciones, 64 respondibles,
14 insuficientes y dos ambiguas; 111 unidades finales verificadas contra originales.
El total es 160 formulaciones revisadas, no 160 observaciones independientes. Falta
cerrar las otras 80, la agrupación semántica y la custodia del test.

## Jina y benchmark público completo

Jina v3.5 terminó 28 rankings normales y 28 con candidatos invertidos, conservando
cada candidato y sin truncamiento. Con el mismo packing, el orden normal obtiene
CEI 0,9615 y CC 24/26; el invertido, CEI 0,9423 y CC 23/26. La inversión cambia
posición y composición de ventanas: no aísla exclusivamente posición dentro del
forward. No hay todavía respuestas generadas/evaluadas para estas dos variantes.
Las colas interrumpidas con salida 143 se conservaron antes de reanudar los pasos
pendientes; los resultados normales no se sobrescribieron.

LegalBench-RAG completo produjo 6.889 consultas sobre 714 documentos del mirror
fijado. El baseline BM25 usa chunks de 1.024 caracteres, sin overlap y top-5.
El evaluador de spans de los autores se mantuvo intacto; una verificación posterior
recalculó los 6.889 scores y los agregados. Precisión macro: **0,01430054**; recall
macro: **0,11437006**, con peso igual por cada uno de los cuatro subconjuntos.
Indexación: 6,410 s; suma de recuperación: 1.865,082 s. Esto evalúa recuperación,
no corrección de respuestas ni una reproducción de los modelos de los autores.

Evidencia: `experiments/legalbenchrag-full-bm25-v1/{manifest,results,metrics,completion-audit}.json`
bajo la raíz de investigación. La cola terminó sin registrar su cierre (salida143);
los artefactos finales fueron verificados independientemente, sin afirmar una salida
limpia del proceso. La equivalencia byte a byte con el archivo oficial indisponible
continúa sin verificar; la integridad del mirror y sus spans sí fue comprobada.

## Jeff y corrección del resolver de citas

**Verified**: Jeff terminó 28 rankings por cada orden de opciones. Su auditoría
offline comprueba las 5.402 distribuciones binarias, el índice de la opción
verdadera, los candidatos originales, hashes y métricas de los bundles. El orden
normal obtiene CEI 0,34615 y CC 8/26; el invertido, CEI 0,44231 y CC 10/26.
Cambian 26/28 conjuntos empaquetados; Jaccard medio del top-12: 0,74906. No hubo
truncamiento (máximo 716 tokens). Los tiempos medios por pregunta fueron 9,025 y
9,013 segundos con kernels de referencia PyTorch; no son latencias de un despliegue
optimizado. Se preservan ambas variantes, sin seleccionar una por su resultado.
Esto evalúa relevancia binaria en español y cobertura de evidencia, no corrección
de respuestas generadas ni el benchmark del editor del modelo.

Evidencia: `dev28-v1/jeff-order-audit.json`, manifiestos, rankings, bundles y
`code-jeff-completed/`. Gemma pasó el smoke con los mismos bytes de prompt y
evidencia de G1 y comenzó el replay completo; aún no tiene evaluación jurídica.
Los 13 archivos de AutoAIS están descargados y verificados; su prueba de carga y
controles queda en cola tras Gemma. No existe todavía score ALCE de esta ejecución.

La auditoría del tercer lote de respuestas detectó un defecto del resolver:
una cita exacta con salto de línea final producía dos intervalos, uno exacto y
otro sin ese espacio, y se clasificaba como ambigua. La corrección deduplica solo
el mismo núcleo de caracteres y conserva ocurrencias en ubicaciones distintas.
Pasaron siete pruebas, incluidas dos regresiones. El archivo de auditoría v1 se
conserva; v2 vuelve a comprobar las mismas anotaciones de B y sus 109 citas sin
errores. Los hashes del resolver y del auditor quedan registrados. No se
reescribieron anotaciones, informes previos ni resultados generados.

## Tercer lote de respuestas y piloto completo de desarrollo

**Verified**: el tercer lote añade 72 respuestas de Q013–Q020 y cinco controles
separados. La revisión acumulada alcanza 180/252 respuestas de 20 preguntas.
Ambos agentes coinciden en el desenlace primario de 77/77 filas; se adjudicaron
siete discrepancias de componentes y una de soporte de cita. Los cinco controles
pasaron. H0/BGE/Qwen obtienen, cada uno, 6/24 respuestas correctas, completas y
sustentadas; errores materiales: 3/0/1, respectivamente. El acuerdo no certifica
corrección externa. Quince citas con espacios resegmentados fueron comprobadas
contra los PDF y sus páginas; con el resolvedor estricto, el desenlace adicional
es 2/24, 0/24 y 2/24. Se mantienen ambas medidas.

Adjudicación: `blind-review-batch-03/adjudication-v1.json`, SHA-256
`a55bea862a6942161a2fdf32c976e1655a2ec710183b6a64cd677ca2a03f8894`.

El tercer lote del piloto también quedó adjudicado y verificado: 80 preguntas y
139 unidades finales. Los tres lotes suman **240 preguntas**: 192 respondibles,
46 insuficientes y dos ambiguas. El dataset normalizado conserva 369 unidades,
370 spans y 415 claims obligatorios de cinco fuentes; no transforma contextos de
insuficiencia en evidencia suficiente. Las alternativas completas siguen
separadas y los spans dentro de una unidad son conjuntamente necesarios.
SHA-256 de `review/normalized-development-240-v1.json`:
`8e4f21057e9241fc40383ae5eaeef96c1d3740601315aa52e8ea394fc1ddb3c0`.

El agrupamiento mecánico produce 171 componentes, con un máximo de 14 preguntas.
No equivale a independencia semántica ni a un split aprobado. La agrupación
semántica, custodia del test y cierre integral de AJ-02 siguen **Planned**.

Un diagnóstico BM25 indexó los cinco documentos completos en 1.591 ventanas de
1.200 caracteres con overlap de 200. Usa solo la pregunta como consulta, top-100,
k1=1,5 y b=0,75; empaqueta pasajes completos en orden con presupuesto de 3.000
tokens del tokenizer Qwen fijado. CEI antes/después: **0,94674 / 0,76349**;
cadena completa: **169/192 / 123/192**. Los 48 casos no respondibles quedan fuera
de estos denominadores. Se recalcularon por separado todos los rankings, scores,
coberturas por intervalos y agregados; el auditor no repite el conteo del
tokenizer ni la elección voraz. Evidencia: `experiments/pilot240-bm25-fullsources-v1/`.

Los documentos fueron seleccionados durante la autoría conocida. Aunque las
anclas finales están verificadas, no todas las páginas indexadas tienen revisión
de fidelidad. No es test reservado ni un experimento pareado con dev28, cuya
segmentación y corpus difieren; tampoco mide corrección de respuestas.

## Cierre de la revisión automatizada de las 252 respuestas

**Verified**: el cuarto lote cierra Q021–Q028, con 72 salidas y cinco controles.
Ambos revisores verificaron 107 citas contra originales; se adjudicaron 18 filas
con diferencias de componentes o soporte. Ocho equivalencias adicionales de
espacios se verificaron en las páginas originales, conservando sensibilidad al
resolvedor estricto. Los cinco controles pasaron. Adjudicación SHA-256:
`b2bd2a8cbfaf503859130a780b09eef445ea182aac33f620eea9d8b6458e3085`.

Los cuatro lotes reúnen 252 salidas y 20 controles separados. Para cada sistema
hay 78 respuestas de 26 preguntas respondibles, más seis salidas de dos preguntas
insuficientes. El resumen `response-review-summary-v1.json` verifica identidad de
cada salida y bundle, ausencia de duplicados y todas las celdas del diseño.

| Desenlace en respondibles | H0 | BGE | Qwen |
|---|---:|---:|---:|
| Correcta, completa y sustentada | 18/78 | 24/78 | 24/78 |
| Error material | 10/78 | 9/78 | 4/78 |
| Soporte íntegro de claims materiales | 43/78 | 42/78 | 41/78 |
| Criterio completo con resolvedor estricto | 9/78 | 12/78 | 16/78 |

El núcleo de la conclusión se calificó correcto en todas las salidas observadas;
esto coexiste con fundamentos falsos, condiciones omitidas y citas incorrectas,
por lo que no representa corrección jurídica integral. En las dos preguntas
insuficientes, cumplir la referencia completa obtiene 2/6, 0/6 y 0/6; errores
materiales: 0/6, 0/6 y 3/6, respectivamente. La abstención sola no satisface la
rúbrica. La adjudicación cuenta condiciones expresas en citas auténticas cuando
la prosa no las contradice; conserva errores de atribución y soporte por separado.
Dos citas complementarias pueden sostener conjuntamente un claim compuesto.

Tras promediar las tres repeticiones por pregunta, el bootstrap exploratorio
de 2.000 muestras sobre ocho grupos normativos da diferencia BGE−H0 y Qwen−H0
de 7,69 puntos porcentuales, IC 95 % [0;12]. Qwen y BGE coinciden por pregunta en
este desenlace, con diferencia e intervalo empíricos cero; esto no demuestra
equivalencia externa. Los grupos y preguntas conocidos no constituyen muestreo
independiente ni prueba confirmatoria; no se afirma superioridad.

`reports/comparison-capture-04.html` contiene las 252 respuestas revisadas,
referencias, incidencias y enlaces a originales. Su generación e integridad
estructural están verificadas. Chrome bloqueó la navegación a `file:` por política
del navegador: la revisión visual de esta captura sigue **Planned**. La QA de
capture03 permanece como evidencia histórica independiente.

## Corrección del visor y agrupación del piloto

**Verified**: la auditoría independiente reprodujo los agregados de las 252
respuestas y detectó que capture04 omitía mostrar el soporte de cada cita.
`reports/comparison-capture-05.html` corrige esa omisión: presenta soporte y motivo
junto a la validez del ancla. El control DOM independiente verificó 252 tarjetas
y 361 etiquetas; 14 citas tienen ancla válida y soporte nulo. La captura anterior
se conserva. SHA-256 de capture05:
`e092aa191a30392f2d8b8c4d93c952a10b41244bf5157defbadf3ddbe8ff2ab7`.
La revisión visual en navegador continúa **Planned**.

**Verified**, exclusivamente como adjudicación automatizada de agrupación de
desarrollo: dos agentes revisaron las 240 preguntas y sus 369 unidades. Sobre las
135 aristas mecánicas coincidieron en 123 decisiones de conservación/exclusión
(91,11 %); las otras 12 recibieron resolución explícita. También se adjudicaron
34 enlaces semánticos candidatos. No se interpreta una propuesta ausente de un
revisor como desacuerdo ni se estima acuerdo exhaustivo entre todos los pares.

El grafo operativo conserva 103 aristas y produce **154 componentes**, máximo
siete preguntas. La sensibilidad conservadora retiene las 135 aristas mecánicas
y los 34 enlaces propuestos, incluidos los inciertos: **138 componentes**, máximo
20. El grafo mecánico original permanece intacto, con 171 componentes. Se
recalcularon las tres particiones con un algoritmo independiente de unión de
conjuntos. Evidencia: `review/semantic-grouping-240/adjudicated-grouping-v1.json`,
SHA-256 `e0c68676099d24c6e795536fe8a18df939b8b8e23a71486ad517471ae14b48dd`.

Los componentes son restricciones de agrupación, no observaciones independientes,
grupos de paráfrasis estrictas ni un split aprobado. La búsqueda semántica de pares
fue acotada; puede omitir vínculos. No modifica preguntas, referencias ni métricas
previas y no convierte desarrollo conocido en test reservado.

Para iniciar E0 se adquirieron los PDF oficiales de Ley 30076 y DL 1585 desde
El Peruano, con procedencia, hashes y extracciones bajo
`acquisitions/e0-cpp268-v1/`. Los dos agentes preparan casos temporales de forma
independiente. La cadena histórica, incluida la fe de erratas identificada de
Ley 30076, todavía requiere cierre; adquirir dos reformas no demuestra cobertura
de todas las versiones ni aplicabilidad actual.

Los dos autores congelaron después **24 candidatos E0** (12 por autor), con
25 y 29 unidades de evidencia. La auditoría coordinadora verificó las 54 unidades
contra hashes de PDF, nueva extracción raw, citas exactas y páginas, sin errores.
Esto verifica anclas; las respuestas siguen **Planned** hasta revisión cruzada y
adjudicación. Los paquetes ciegos entregan sólo preguntas, fecha declarada y
originales, sin respuestas, etiquetas, claims ni selección de evidencia del autor.
Congelación: `review/e0-cpp268-v1/crossreview-freeze-v1.json`.

La revisión de fuentes motivó una corrección del contrato temporal: referencias
explícitas por pasaje sustituyen el uso implícito de `fact_date` para comparar
vigencia. **Verified**: 29 pruebas de software y revisión independiente, incluido
rechazo de un binding de otra generación aunque no esté empaquetado. Se conservan
los pasajes fuera de intervalo y los estados desconocidos. No resuelve todavía
favorabilidad, transitorios ni aplicabilidad real; los identificadores de base de
selección requieren revisión aguas arriba. Evidencia:
`review/backend-temporal-reference-v1/verification-v2.json`.

En una adquisición posterior e independiente se congelaron los PDF oficiales de
las leyes [32026](https://busquedas.elperuano.pe/dispositivo/NL/2289141-1/),
[32181](https://busquedas.elperuano.pe/dispositivo/NL/2352315-2) y
[32182](https://busquedas.elperuano.pe/dispositivo/NL/2352315-3). La lectura de los
textos y comprobación visual de sus cinco páginas localizaron límites de cada
instrumento: los PDF también contienen normas vecinas. El manifiesto conserva
hashes, offsets, páginas y esa distinción bajo
`acquisitions/e0-cpp268-reforms-2024-v1/`. Es revisión coordinadora de identidad y
contenido impreso; no certifica historia exhaustiva ni aplicabilidad actual.
Estas fuentes no se añadieron a los paquetes E0 ya congelados.

## Adjudicación E0 y diagnóstico inicial de recuperación

**Verified**, como referencias automatizadas de desarrollo: las 24 preguntas E0
recibieron revisión cruzada ciega y adjudicación coordinadora. Ambos revisores
coincidieron en las 24 etiquetas de respondibilidad, pero hubo diferencias en
evidencia mínima y alcance de claims. La adjudicación conserva 18 respondibles,
seis insuficientes, 62 claims y 29 unidades exactas sobre cuatro fuentes. No
convierte acuerdo de agentes de la misma familia en certificación humana.

Se verificaron nuevamente las 42 unidades de las revisiones contra PDF, extracción,
offsets y páginas. La auditoría adicional de mínimos distinguió hechos estipulados,
traza documental ampliada y requisitos realmente preguntados. En B009 la ausencia
explícita de la errata y de una cadena completa permite abstenerse sin inventar
una cita normativa; el soporte queda en la pregunta y manifiesto congelados.
Los comparadores 4/5 son contexto opcional para ese caso. A012 sí pide distinguir
lo observado y conserva el literal b como apoyo de su respuesta parcial.

Artefacto final: `review/e0-cpp268-v1/adjudicated-development-v1.json`, SHA-256
`69080f63ccc50b10cb03ff92df039e49addbaab61fb9d7f6e5a4fa0502f09e20`.
Exportación: `review/normalized-e0-cpp268-v1.json`, SHA-256
`843e5d998653e669162306852fed44e0433f9a3d1dfdab709bf8459b71c341d5`.
La validación final comprobó identidad de preguntas, cobertura por intervalos de
los claims en cada conjunto respondible y ausencia de anotaciones de referencia
en los hechos de entrada. El normalizador pasó siete pruebas focalizadas.

El subgrafo revisado contiene 15 relaciones documentales, seis destinos sin
resolver y cuatro observaciones comparativas/analíticas que no se promueven a
aristas de expansión. Las diferencias impresas no prueban antinomia, sucesión
inmediata ni intervalos exhaustivos. Se conservan como desconocidos las versiones
previas reemplazadas, el destino temporal de 274/278 y el calendario efectivo.
La interacción VII.1/VII.2 permanece interpretación condicionada, sin fabricar
una remisión textual. Las 33 unidades del subgrafo pasaron nueva comprobación
coordinadora. Artefacto: `review/e0-cpp268-v1/adjudicated-documentary-relations-v1.json`,
SHA-256 `32c2087b48c20374a9d261bb9e4c599941202735c4dac43b41ca0c15d9f30de5`.
No se publicaron estas relaciones en una generación backend.

El diagnóstico `experiments/e0-cpp268-bm25-fullsources-v1/` indexó los cuatro PDF
completos en 943 ventanas de 1.200 caracteres con solapamiento de 200. BM25 usa
sólo la pregunta. Entre los 18 casos respondibles, top100 alcanza CEI 0,800926 y
CC 10/18; el pack de 3.000 tokens alcanza CEI 0,444444 y CC 4/18. Los seis casos
insuficientes no reciben puntuación de cobertura suficiente. El tiempo de índice
fue 0,115 s, recuperación acumulada 0,105 s y packing 16,944 s; son tiempos de
esta ejecución bajo carga concurrente, no comparación controlada de latencias.

Una segunda implementación reprodujo todos los scores BM25, rankings y coberturas
por sustracción de intervalos. La auditoría no volvió a ejecutar el tokenizer ni
las decisiones greedy: verificó el límite almacenado. Las páginas completas
indexadas no tienen todas revisión de fidelidad. Este resultado mide recuperación
del desarrollo conocido; no es la matriz E0 de cinco tratamientos, no incluye
generación y no mide calidad jurídica ni calidad de abstención.

## Preparación de la revisión de Gemma

`prepare_legal_replay_review.py` verifica hashes de entradas, identidad de cada
respuesta, prompt y bundle; rechaza lotes con trabajos ausentes y mantiene salidas
fallidas o truncadas. Cinco pruebas focalizadas pasaron. Se congeló el primer
lote con 108 respuestas de las primeras 12 preguntas y cinco controles de G1
reutilizados y etiquetados por separado. Una respuesta falló la estructura JSON;
las otras 107 completaron técnicamente. No se reparó ni excluyó el fallo.

La revisión doble está en curso. La ceguera cubre configuración/ranker y repetición;
los revisores conocen la familia generadora. El estado técnico se separa del
contenido jurídico: JSON malformado no demuestra por sí una proposición falsa,
y salida truncada no cuenta como generación completa aunque se pueda parsear.
Los controles reutilizados no constituyen nueva calibración independiente.

## Inventario local y límites de los archivos originales

La revisión coordinadora de límites confirmó que los PDF de Ley30076 y DL1585
también contienen normas vecinas. Ley30076 ocupa el intervalo raw `[88,89577)`;
DL1585 ocupa `[1549,36190)`. La cabecera del diario está fuera de esos intervalos
y sólo apoya metadata de publicación. Se inspeccionaron visualmente tres páginas
de borde y se comprobó que las 20 unidades adjudicadas de esos dos archivos caen
en el instrumento correcto o son cabeceras explícitas. Evidencia:
`acquisitions/e0-cpp268-v1/instrument-scope-review-v1.json`. El diagnóstico BM25
anterior conserva todos los archivos, incluidos distractores vecinos; no se
reescriben corpus ni métricas retroactivamente.

**Verified**: la publicación local tipada contiene 943 ventanas completas y 33
anclas del subgrafo, 976 pasajes en total, con 15 relaciones y seis destinos
desconocidos. Las ventanas planas conservan identidad de instrumento desconocida;
las anclas distinguen norma contenedora y disposición modificada. Todos los
intervalos de aplicabilidad jurídica siguen desconocidos. La generación
`9fb669de9b8930ab1b35af8f5dcc84f7ba3a387893638be6f4f4d75c505914e8`
se leyó de vuelta sin mezcla y nueve raíces pasaron expansión de software,
preservando remisiones no resueltas y procedencia no empaquetada.

El lector fija una generación antes de leer y valida sus hashes. Quince pruebas
de serialización/store pasaron, junto a ruff y mypy en once archivos. Se conserva
el código original de publicación y el del lector endurecido que añadió rechazo
de definiciones incompatibles bajo un mismo ID de versión. Artefactos:
`experiments/e0-cpp268-local-inventory-v1/`. No se leyeron preguntas/gold para
publicar; el subgrafo sí procede de desarrollo conocido. El smoke usa caracteres
como contador de software, no tokens de modelo. La auditoría independiente está
en curso. No hay activación API/SQL/Qdrant ni resultado de los cinco tratamientos E0.


## Reaudit del inventario y primera adjudicación de G2

**Verified**: la auditoría independiente del inventario local comprobó los 976
spans y páginas contra una extracción nueva de los cuatro PDF, las 15 relaciones,
seis destinos desconocidos y nueve raíces de expansión. Detectó dos defectos de
frontera: aceptación de tipos incorrectos y referencia directa cuyo snapshot no
se contrastaba con el manifiesto. Ambos se corrigieron y verificaron mediante
30 pruebas focalizadas y nueve probes independientes. Un fallo de fsync posterior
al reemplazo del puntero conserva la referencia visible y declara durabilidad
incierta. El publicador E0 prepara inventario y recibos antes de exponer el
directorio final; el fallo de recibo deja staging diagnosticable y permite
reintento. No se certifican cortes de energía. La publicación
`experiments/e0-cpp268-local-inventory-v2/` reproduce el mismo hash de generación.
Auditoría: `review/backend-inventory-publication-audit-a/reaudit-final-v1/`.

G2 lote01 quedó adjudicado con 108 respuestas de 12 preguntas respondibles,
tres repeticiones y cinco controles reutilizados separados, todos aprobados.
Por configuración, sobre 36 salidas: H0 obtuvo 15 respuestas correctas con
cobertura y soporte íntegros; BGE13 y QWEN14. Los errores materiales fueron
4,3,8 y la terminación técnica 36,35,36 respectivamente. El fallo estructural
no se reparó ni retiró. La sensibilidad con el resolver estricto dio 12,12,11.
Son resultados parciales de desarrollo, no comparación completa entre generadores.

Las dos revisiones coincidieron en 24 anclas exactas, 150 con sólo diferencias
de blancos y 36 inválidas. Se resolvieron 25 filas con desacuerdo de componentes
o soporte. El coordinador cuenta una condición expresamente emitida en una cita
adoptada cuando no contradice la respuesta; no exige repetirla en prosa ni la
infiere de texto disponible pero no emitido. Una cita correcta no repara una
contradicción afirmada. Se contrastó esta regla con las 18 respuestas G1 de
CPP253 y71.4, conservando los resultados anteriores. El estado técnico se
recalculó desde salida cruda y terminación del runner, separado del juicio
jurídico y de elementos no evaluables. La auditoría mecánica independiente
replicó las 108 filas y sus totales sin errores. La auditoría independiente de
las decisiones está en curso. Ocho pruebas de preparación/adjudicación pasaron.

Evidencia: `experiments/dev28-gemma4-v1/blind-review-batch-01/`;
`adjudication-v1.json` SHA256
`d4fa086cdf402a353b81390f98e7d0dc9662ef34d5b77ae5afbe78b98634eab3`.
El lote02 contiene otras 72 respuestas y cinco controles reutilizados; su doble
revisión sigue en curso. La ceguera cubre configuración y repetición; la familia
Gemma es conocida. Las anotaciones y adjudicaciones son automatizadas.


La auditoría independiente del lote01 confirmó las 25 decisiones y los totales
sin establecer un error material que exigiera reescribirlos. Reprodujo dos
fallos de guardas: un override de juicio podía cambiar citas/IDs, y el auditor
original no verificaba los offsets/páginas/hashes informados por el revisor.
Ambos se corrigieron. Las coordenadas ahora tienen auditoría separada contra
extracción nueva, y el adjudicador exige ese artefacto congelado. Una primera
versión del checker confundió las páginas del pasaje de A con las de su cita;
se preservó ese diagnóstico fallido y se corrigió el mapeo. La versión corregida
verificó 174 anclas válidas por revisor en lote01, sin errores. La reproducción
con guardas conserva exactamente todas las filas, controles y métricas previas;
no reemplaza el resultado congelado. Auditoría independiente:
`review/g2-adjudication-audit-b/`.

**Verified**: lote02 adjudicado, 72 salidas de ocho preguntas respondibles y cinco
controles reutilizados excluidos, todos aprobados. H0, BGE y QWEN obtuvieron
6/24 respuestas con cobertura y soporte íntegros cada uno; errores materiales
0,1,0; terminación técnica 21,21,24; sensibilidad del resolver estricto 3,3,3.
Se retuvieron seis salidas sin `insufficiency` y seis pares `passage_id/quote`
fuera del arreglo canónico, sin promoverlos a citas ni reparar la respuesta.
Dos filas requirieron decisión explícita; los 82 intervalos de cita válida de
cada revisor se comprobaron contra originales. SHA256 adjudicación:
`8a1759c670e6a4503e715e5ca18f33abe0a493e44dfad8900558915f553fb1dc`.
Los dos lotes suman 180 salidas revisadas; no constituyen todavía G2 completo.
Dieciséis pruebas de preparación, adjudicación, agregación y offsets pasaron.

**Verified**: ejecución G2 completa con recuperación. El exec original terminó
con código 143 después de guardar 251 salidas; `recovery-v1.json` conserva esa
interrupción y verifica que ninguna de las 251 cambió al producir la última.
La auditoría de las 252 identidades, prompts, bundles y entradas congeladas no
encontró errores. Terminación/esquema válidos: H0 81/84, BGE 80/84, QWEN 84/84.
Los siete fallos permanecen en el denominador. Los tokens informados por el
servidor no exceden los límites; no es una retokenización independiente.
El lote03 está bajo revisión independiente de A/B.

El visor G2 `reports/comparison-capture-01.html` conserva las 252 salidas originales,
180 juicios y los siete fallos técnicos visibles. Tres regresiones cubren claims
malformados, claims nulos y respuesta no objeto, sin modificar el archivo fuente.
La sintaxis JavaScript y el contenido se verificaron; no se afirma QA visual.

**Verified**: AutoAIS ejecutó cuatro controles manuales en inglés con las etiquetas
esperadas 1,0,0,0. El intento v1 falló al repartir pesos compartidos entre CPU/GPU;
su código y log se conservaron. La versión v2 ata los pesos después del contexto
de inicialización vacía y verifica que cada grupo comparta dispositivo, manteniendo
bf16 y límites de 6 GiB GPU/16 GiB CPU. Los archivos del checkpoint se verificaron
por hash antes de cargar. Evidencia: `experiments/autoais-smoke-v2/`. Esta prueba
no es un score de ALCE ni una calibración jurídica. La estrategia de carga usa
el mecanismo documentado de [Accelerate](https://huggingface.co/docs/accelerate/usage_guides/big_modeling).

## Cierre diagnóstico de G2 y comparación entre generadores

**Verified**: el lote03 completa las 252 salidas de Gemma. Contiene 72 salidas
observadas y cinco controles reutilizados excluidos; 27 decisiones explícitas
resuelven los desacuerdos. Las auditorías contra los originales verifican 68
intervalos válidos por revisor. Los tres lotes suman 15 apariciones de cinco
controles, todos aprobados; no son 15 controles independientes. El TXT del caso
de OCR sigue siendo un aviso, sin promoverlo al contenido del PDF no suministrado.

Resultados en las 26 preguntas respondibles, tres repeticiones por configuración:

| Generador / configuración | Criterio completo | Conclusión correcta | Error material | Soporte completo | Esquema y terminación válidos |
|---|---:|---:|---:|---:|---:|
| G1 / H0 | 18/78 | 78/78 | 10/78 | 43/78 | 78/78 |
| G1 / BGE | 24/78 | 78/78 | 9/78 | 42/78 | 78/78 |
| G1 / QWEN | 24/78 | 78/78 | 4/78 | 41/78 | 78/78 |
| G2 / H0 | 24/78 | 75/78 | 5/78 | 47/78 | 75/78 |
| G2 / BGE | 27/78 | 78/78 | 5/78 | 51/78 | 74/78 |
| G2 / QWEN | 24/78 | 75/78 | 10/78 | 44/78 | 78/78 |

El criterio completo incluye cobertura de las condiciones obligatorias, ausencia
de error material y soporte de todas las afirmaciones materiales; el desenlace
de despliegue exige además formato y terminación válidos. Los siete fallos de
formato G2 ya incumplían el criterio jurídico, por lo que ambos conteos completos
coinciden en este conjunto. Un fallo técnico no se interpreta como una proposición
jurídica falsa. Los dos casos insuficientes aportan seis salidas por configuración:
G2 obtiene 2/6, 0/6 y 0/6 en el criterio completo, con conclusión correcta 6/6
en las tres y sin errores materiales; se mantienen fuera del denominador anterior.

El bootstrap exploratorio promedia primero las tres repeticiones de cada pregunta
y remuestrea los ocho grupos existentes, 2.000 veces, semilla 418. Diferencias G2−G1:

| Configuración | Diferencia | IC exploratorio 95 % |
|---|---:|---:|
| H0 | +7,69 puntos porcentuales | [0; 12,00] |
| BGE | +3,85 puntos porcentuales | [−11,11; 10,34] |
| QWEN | 0 puntos porcentuales | [−2,00; 5,88] |

Todos incluyen cero; no demuestran equivalencia. Con QWEN como reranker, el número
de errores materiales aumenta de 4 a 10 pese a igual criterio completo. Los
prompts, bundles y límite de salida se conservan, pero cambian familia,
tokenizador y contexto asignado (8.192 frente a 16.384). Es una comparación de
configuraciones sobre desarrollo conocido, sin aislamiento causal del modelo ni
medición emparejada de latencia. Los revisores automatizados comparten familia;
esta adjudicación no equivale a certificación humana ni test reservado.

El soporte semántico se determina sobre el pasaje suministrado identificado por
la cita. Una cita breve puede remitir a condiciones presentes en ese pasaje; esto
no es entailment de la cita breve aislada. La fidelidad de las palabras citadas
se evalúa separadamente, y una cita fabricada no recibe crédito aunque el pasaje
real sostenga la proposición. La cobertura exige que la respuesta afirme las
condiciones, también mediante citas adoptadas; su presencia silenciosa en las
fuentes no completa la respuesta.

El comparador recalcula medias, componentes, controles y hashes desde las
adjudicaciones antes de aceptar los resúmenes. La auditoría detectó que la primera
versión podía aceptar una media manipulada sin modificar sus fuentes; los
resultados reales sí coincidían. La guarda corregida conserva comprobación exacta
en medias, métricas e identidades; solo admite redondeo absoluto de 1e−15 en floats
del bootstrap por diferencias de suma entre versiones de Python. Nueve pruebas
del comparador y seis del visor pasan. La comparación corregida se conserva en
`paired-generators-v2.json`; v1 permanece como evidencia histórica.

La captura `reports/comparison-capture-04.html` contiene 252 salidas originales,
252 juicios y 415 citas canónicas. Se verificaron el texto original de cada salida,
los siete fallos técnicos visibles, el aviso de granularidad del soporte y la
sintaxis JavaScript. Su QA visual en navegador permanece **Planned**. SHA256:
`9a1c93da01bd7ab5ce1775ccdaaa02751e0880defd956accad8106aff030960f`.
El resumen G2 conserva SHA256
`fcc5829a5bee032b81fcd5b5dc1f56620e373c9839955b397d8a5d8dc6336b11`;
la adjudicación del lote03,
`c8ed7225611414464d35da26fe28e82453f79bab58a99772e461b291dcd3f077`.
Estos resultados no cierran AJ-07 ni las puertas del proyecto.

La auditoría también reprodujo un falso indicador de completitud en el visor al
sustituir una celda faltante por una copia de otra: el conteo seguía siendo 252.
La versión corregida rechaza identidades repetidas o ajenas al factorial y compara
los conjuntos de preguntas/configuraciones/repeticiones, además de informar las
celdas faltantes. La captura04 real tiene las 252 celdas únicas y sus revisiones;
las capturas anteriores y el fixture fallido se conservan.

**Verified**: la auditoría independiente cerró ambos hallazgos, con 7.270
comprobaciones principales y 752 de cierre, 38 pruebas pertinentes y Ruff limpio.
No encontró errores en los totales reales. Su freeze contiene 683 artefactos,
verificados también por el coordinador. Evidencia:
`review/g2-complete-aggregation-audit-b/findings.json`, SHA256
`73890bd527013c7c76094141eb29d71787e5c56fa90fe72e16844adab8b6cb31`.
Uno de los ocho grupos reúne 14 de las 26 preguntas respondibles; los intervalos
siguen siendo exploratorios y no acreditan ocho unidades independientes.

## Generación adicional y revisión por lotes

**Implemented**: JINA, LAYA-ZS y JEFF-OPEN ejecutan el protocolo Qwen original
sobre sus bundles congelados, con 252 salidas previstas. La guarda de preflight
reproduce el empaquetado y verifica la tokenización del prompt completo; la
reauditoría cerró tres fallos de integridad y reanudación sin cambiar los packs.
Los fallos de formato, truncamiento o contexto se conservan explícitamente.
La generación completa está **Verified**: 252 salidas guardadas, 251 con esquema
válido y un fallo conservado. La revisión automatizada completa está **Verified**;
la auditoría independiente del agregado está **Verified**.

**Historical**: el primer lote de cuatro preguntas tiene 36 respuestas con doble
revisión automatizada y adjudicación. Los cinco controles reutilizados pasan y
quedan excluidos. Hay ocho desacuerdos de componentes, dos de ellos en el
criterio completo; todos tienen decisión razonada. Las auditorías del coordinador
comprobaron 46 citas y 28 coordenadas válidas por revisión, sin errores de
identidad; las otras 18 citas permanecen inválidas.

| Configuración | Salidas | Criterio completo | Conclusión correcta | Error material | Soporte completo |
|---|---:|---:|---:|---:|---:|
| JINA | 12 | 6 | 12 | 0 | 7 |
| LAYA-ZS | 12 | 1 | 9 | 3 | 1 |
| JEFF-OPEN | 12 | 3 | 9 | 0 | 6 |

Las 36 salidas cumplen el esquema y terminación. Son resultados parciales sobre
cuatro preguntas conocidas, no una estimación final ni evidencia confirmatoria.
La asociación canónica claim→cita se conserva: una cita válida en otro claim no
repara una quote inválida. También se evalúan afirmaciones documentales de
`insufficiency` que contradicen el propio contexto, separadas de la corrección de
la regla sustantiva. La adjudicación mantiene los juicios originales de ambos
agentes, sus fuentes y las razones para resolver cada diferencia.

Artefacto: `experiments/dev28-additional-rankers-qwen-v4/blind-review-batch-01/adjudication-v1.json`,
SHA256 `f8d5af5063b51e8c82bedb26649e75d074284a5c4e7d37d9564393958fb0b67b`.
El adjudicador específico pasa nueve pruebas. El comparador preparado para las
seis configuraciones pasa 15 pruebas y verifica las 252 identidades originales
G1. Ese estado parcial queda sustituido por el agregado completo siguiente.

Los lotes 02–04 también quedaron adjudicados. En total hay144salidas de16preguntas
y 20 controles reutilizados superados/excluidos. Los resultados se conservan por lote;
no sustituyen el agregado de las 28 preguntas. Lote 03 conserva una cita de título con
dos ocurrencias al eliminar espacios: ambas coordenadas quedan registradas,
ambigüedad primaria y sensibilidad collapse-only separadas. El auditor v2 pasa cuatro
pruebas de normalización y no corrige letras, puntuación o acentos. Lote 04 resuelve
tres juicios de ausencia al inspeccionar todos los pasajes realmente suministrados;
no equipara ausencia del paquete con inexistencia en el corpus.

SHA256 adjudicación 02: `265de58f102f7f2dc8214cca10300a97d5cb5588f7e6173643cc3e6f47070b41`.
SHA256 adjudicación 03: `a9344f7813559b72eb1f626ca16e2071a833e70fa29341d39291924c8fe189c9`.
SHA256 adjudicación 04: `32f7321b812414ec286cd036ea45fe0a84c583d1380d94fd11c1cc64d4d7d6c3`.


## Agregado completo de los tres rerankers adicionales

**Verified**: siete lotes, 252 salidas, 28 preguntas y tres repeticiones, con doble
revisión automatizada y adjudicación. Se excluyen 35 apariciones de los cinco
controles reutilizados, todos superados. La salida con esquema inválido permanece
en el denominador y conserva su texto original. El agregado y la comparación de
seis configuraciones están **Verified** por reproducción independiente.

| Configuración | Salidas respondibles | Criterio completo | Conclusión correcta | Error material | Soporte completo |
|---|---:|---:|---:|---:|---:|
| JINA | 78 | 23 | 78 | 8 | 56 |
| LAYA-ZS | 78 | 4 | 63 | 20 | 15 |
| JEFF-OPEN | 78 | 9 | 68 + 3 desconocidas | 15 + 3 desconocidos | 22 |

Las dos preguntas insuficientes producen seis salidas por configuración; ninguna
cumple el criterio completo. Jina tiene una falla técnica en este estrato y cuatro
errores materiales; Laya tiene uno; Jeff tiene uno y dos juicios no resueltos.
Estos desconocidos conservan su denominador. El criterio completo puede ser falso
por cobertura o soporte aun cuando otro componente sea desconocido.

Frente a BGE y Qwen, Jina obtiene una salida completa menos sobre 78. Frente a H0,
obtiene cinco más. Las nueve comparaciones nuevas promedian las tres repeticiones
por pregunta antes del bootstrap por ocho grupos existentes; los intervalos son
exploratorios y no prueban independencia, equivalencia o superioridad universal.
Jina−BGE y Jina−Qwen: −0,012821, IC95% [−0,02;0]; Jina−H0: +0,064103,
IC95% [0;0,1]. La calidad de recuperación y la calidad de respuesta se reportan
separadamente: contener evidencia no garantiza que el generador la use completa.

La auditoría inicial reprodujo tres defectos: consumo G1 sin verificar recibo ni
recalcular el criterio completo; override que concedía crédito a cita inválida;
etiqueta del visor que confundía crédito canónico y soporte semántico. Las guardas
corregidas pasan pruebas dirigidas; los resultados históricos y los fixtures de
fallo se conservan. El consumidor G1 exige el hash del recibo histórico, verifica
sus adjudicaciones y entradas, y recalcula los componentes. Las nuevas
adjudicaciones tienen freeze individual. No se reescriben las salidas originales.

Artefactos bajo `experiments/dev28-additional-rankers-qwen-v4/`:

- `response-review-summary-v1.json`: `1d8c4c7f7ef8dac6a078d1047fa7bafdbd42b63ef6f14650140e0609bf617d21`.
- `paired-rankers-v1.json`: `0e0a22c279b99b26a26d5d00924017e4bf88a70cbf38ca9d9e6b9954e1d4e0d8`.
- `capture-02.html`: `c34585b9d6e19f78c0e4f349dcb2b3c6ca0391f43dcdab372db4e315dfd5f374`.
- Lote07: `8e0f3f1063a7318a63e2d028097eaefc1d193e17002954fedf0bd2b1dbbb07e0`.

La captura02 contiene las 252 respuestas y revisiones; distingue crédito canónico,
soporte semántico y resultado del resolvedor estricto. Su sintaxis JavaScript está
verificada; el QA visual en navegador sigue **Planned**. Ninguna cifra cierra las
puertas AJ ni constituye revisión humana o evaluación reservada.


**Verified**: la reaudit independiente cerró los tres hallazgos, reprodujo el JSON
completo del agregado y de los nueve pares, y comprobó 352 asociaciones canónicas
incluyendo controles. Su ejecución de 76 pruebas pasó; la suite del coordinador de
82 incluye también el preparador E0. El coordinador verificó los 48 archivos del
manifiesto final y cuatro enlaces del recibo. El ensayo DOM local recorrió 252
tarjetas y confirmó texto crudo, fallos y etiquetas separadas; no es QA visual.
Freeze `review/additional-rankers-tooling-audit-a/reaudit/freeze.json`:
`95f19532dcd2eb3cfd9a4086546087fcb5b60012be1d3a6da407e4c480bcf505`.


Los comparadores actuales de rerankers y generadores exigen `--baseline-pin`
con el SHA256 del recibo G1 histórico:
`1b172a14bbf3776243a773f48e5841ee27b5347e777fd292e431211518e14748`.
El coordinador verificó que propagar ese pin también en G1/G2 reproduce exactamente
las métricas, medias por pregunta y diferencias de `paired-generators-v2.json`;
26 pruebas de ambos comparadores pasan. Esta comprobación adicional no cambia el
informe histórico ni se presenta como nueva auditoría jurídica independiente.
