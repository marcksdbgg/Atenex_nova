# Survey de RAG y modelos de decisión para Atenex

Fecha de consulta y corte: **2026-10-18, America/Lima**. Estado del documento:
**Implemented**. Propuestas y experimentos: **Planned**. No se ejecutó ningún
benchmark ni se descargaron modelos o enviaron documentos del corpus a proveedores.

## Resultado principal

La idea de Mark es investigable: un modelo pequeño que puntúe opciones puede
seleccionar estrategias de recuperación, filtrar candidatos o proporcionar etiquetas
para entrenar un reranker. Sin embargo, **no está demostrado que sustituya mejor y
más barato a un reranker especializado en el corpus jurídico peruano**. Clasificar
con una pasada y emitir probabilidades es compatible con reranking; tampoco es una
ventaja exclusiva de los nuevos modelos de decisión.

La recomendación para Atenex es probar primero una **cascada con escalamiento**:
recuperación híbrida, decisión pequeña sobre profundidad/expansión y reranker compacto;
reservar un modelo más capaz para incertidumbre o evidencia relacional incompleta.
Evaluar por separado el reemplazo directo. Esto es una hipótesis de ingeniería,
no una conclusión experimental. El objetivo sigue siendo una respuesta jurídicamente
justificada, no maximizar decisiones por segundo.

## Alcance y método de revisión

Este es un survey dirigido de familias de métodos y trabajos representativos,
incluyendo avances de 2025–2026. **No es una revisión sistemática exhaustiva ni un
inventario de todos los modelos disponibles**. La búsqueda utilizó nombres de
métodos y combinaciones de `RAG`, `adaptive routing`, `reranking`, `decision models`,
`sufficient context`, `reasoning`, `temporal` y `legal`, con fuentes primarias:
papers originales, repositorios de autores y documentación oficial.

Se consultaron resúmenes y metadatos de los trabajos enlazados. Se inspeccionaron
además secciones experimentales del texto completo de *From Probabilities to
Decisions* —en particular §6 y límites de costes— y *Rerank Before You Reason*, así
como los README originales de Jeff y Laya. No se afirma lectura integral de todos
los papers ni reproducción de sus resultados. Los trabajos recientes en arXiv se
tratan como preprints salvo que la fuente identifique publicación; los claims de
repositorios son resultados comunicados por sus autores. Los enlaces a ramas
`main` pueden cambiar: un experimento deberá fijar commit, pesos y licencia.

Contexto interno: [visión de Atenex](../vision-atenex.md),
[guía jurídica](derecho/guia-tecnica.md) y
[protocolo de benchmark](derecho/benchmark-protocol.md). Atenex es el framework
documental; Repo Context es su especialización de código. La independencia del
generador es un objetivo, no prueba de que todos los proveedores estén integrados.

## Qué nombres parecen corresponder a la pregunta

| Nombre escuchado | Referente plausible y fuente original | Qué puede afirmarse |
|---|---|---|
| «Jeff» | [Jeff, firelex](https://github.com/firelex/jeff) | Existe una familia abierta de modelos de decisión, incluida una variante 0.8B; la versión consultada distingue base y adapters. |
| «Jeff» o «Jev» | [Jev, TypeSafe](https://typesafe.ai/blog/introducing-system-one-models-and-jev) | Modelo comercial que devuelve probabilidades sobre opciones sin generar una respuesta textual; su interfaz se presenta como System One. |
| «Laya» | [Laya, NandhaKishorM](https://github.com/NandhaKishorM/laya) | Proyecto abierto de decisiones tipadas en una pasada, con checkpoints y enrutamiento; anuncia cobertura multilingüe. |
| «Jira» | [Jina reranker v3.5](https://arxiv.org/abs/2607.18152) | Jina es un candidato plausible por el contexto de reranking; no se da por confirmado que Mark se refiriera a él. |

El Jeff `firelex/jeff` aquí citado y Jev son proyectos distintos; Laya no es
simplemente otro nombre de ambos. Existe además [saembit/jeff-cli](https://github.com/saembit/jeff-cli),
que sí es una CLI de Jev y no un tercer modelo. Deep Research se refiere a esta
última; no confundir ambos repositorios. La [matriz integrada del plan](../plan-atenex-juridico.md)
usa identificadores inequívocos y no duplica Jev como baseline por cambiar su CLI.
La correspondencia fonética sigue pendiente de confirmación. «System One» describe
un patrón de decisión y presentación del producto; no demuestra razonamiento humano
ni corrección jurídica. No hay motivo para reinterpretar aquí los nombres como
JEPA o LLaDA teniendo referentes directos mucho más próximos.

## Separar cuatro operaciones

| Operación | Entrada → salida | Error que debe medirse |
|---|---|---|
| Enrutamiento | Consulta + señales disponibles → pipeline, profundidad o herramienta | Saltarse recuperación/expansión necesaria; gasto innecesario |
| Reranking | Consulta + candidatos ya recuperados → orden/puntajes | Colocar distractores por encima de disposiciones decisivas |
| Selección de evidencia | Consulta + conjunto de pasajes → subconjunto suficiente | Omitir una excepción, reforma o referencia necesaria aunque cada pasaje sea pertinente |
| Razonamiento y respuesta | Hechos + evidencia aplicable → afirmaciones y citas | Aplicar mal condiciones, autoridad, tiempo o alcance |

El reranker no puede ordenar una disposición que nunca llegó a sus candidatos.
Una lista de pasajes individualmente relevantes puede seguir siendo insuficiente:
la regla general y su excepción funcionan como conjunto. Un buen router no queda
validado por una buena exactitud de respuesta si siempre elige el pipeline más caro.
Y una salida JSON válida o una probabilidad alta no demuestra la validez de la decisión.

## Mapa comparativo de métodos

Las ventajas y riesgos de la última columna son inferencias para Atenex; no son
resultados publicados sobre nuestro corpus.

| Familia y fuentes primarias | Mecanismo y papel | Consecuencia para Atenex |
|---|---|---|
| Léxica/exacta y dense; [DPR](https://arxiv.org/abs/2004.04906), [BGE-M3](https://arxiv.org/abs/2402.03216) | Coincidencia de términos/identificadores frente a representaciones semánticas; recuperar candidatos. BGE-M3 integra dense, sparse y multivector. | Conservar búsqueda exacta de norma/artículo y usar embeddings para paráfrasis. Evaluar ambos canales; híbrido no gana por definición. |
| Learned sparse; [SPLADE](https://arxiv.org/abs/2107.05720) | Aprende pesos y expansión léxica manteniendo representación dispersa e índice invertido. | Alternativa al canal léxico, con costes de indexación/modelo. Probar castellano jurídico; no asumir que modelos ingleses transfieren. |
| Fusión híbrida; [RRF, Cormack et al.](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) | Combina posiciones de varias listas; evita exigir misma escala de scores. | Baseline sencillo. Variar profundidad de cada canal y deduplicar versiones sin borrar las históricas necesarias. |
| Late interaction; [ColBERTv2](https://arxiv.org/abs/2112.01488) | Representaciones por token y comparación posterior; compresión para reducir almacenamiento. | Puede mejorar correspondencia fina y servir de alternativa intermedia al cross-encoder. Medir índice, memoria y latencia, no solo tamaño de pesos. |
| Cross-encoder y rerankers especializados; [Qwen3 Embedding/Reranker](https://arxiv.org/abs/2506.05176) | Atención conjunta query–pasaje; scoring aprendido. Qwen publica tamaños 0.6B, 4B y 8B. | El baseline difícil de vencer es un reranker compacto bien servido, no necesariamente un LLM grande generando una lista. |
| Listwise compacto; [Jina v3](https://arxiv.org/abs/2509.25085), [v3.5](https://arxiv.org/abs/2607.18152) | Interacción contextual entre documentos; v3.5 añade atención híbrida y autodestilación a un modelo 0.6B. | Comparador contemporáneo: eficiencia y comparación entre candidatos ya existen en rerankers especializados. Revisar licencia no comercial de los pesos v3.5. |
| LLM pointwise/pairwise/listwise; [PRP](https://arxiv.org/abs/2306.17563), [RankLLM](https://github.com/castorini/rank_llm) | Puntuar cada pasaje, comparar pares o ordenar grupos. | Pointwise escala por candidato; pairwise puede multiplicar llamadas y producir ciclos; listwise tiene límites de ventana y sesgo de orden. Comparar con el mismo pool. |
| Reranking sin generación larga; [FIRST](https://aclanthology.org/2024.emnlp-main.491/) | Usa un readout de un token para acelerar ranking listwise entrenado. | Refuta la premisa de que todo reranker LLM deba generar razonamiento o la lista completa autoregresivamente. |
| Reescritura, expansión y descomposición; [Rewrite-Retrieve-Read](https://arxiv.org/abs/2305.14283), [HyDE](https://arxiv.org/abs/2212.10496) | Cambia la consulta o genera un documento hipotético para recuperar mejor. | Puede recuperar referencias implícitas, pero también cambiar hechos o inventar un artículo. La generación auxiliar no es evidencia. Conservar consulta original. |
| Memoria jerárquica; [RAPTOR](https://arxiv.org/abs/2401.18059) | Árbol de resúmenes y recuperación a distintos niveles. | Útil para contexto global; una síntesis no sustituye el inciso fuente ni conserva necesariamente todas las excepciones. |
| Grafo y síntesis global; [GraphRAG](https://arxiv.org/abs/2404.16130) | Grafo de entidades y resúmenes de comunidades para preguntas globales. | Su objetivo original no es decidir vigencia normativa. Costear construcción, actualizaciones y errores de extracción. |
| Memoria asociativa y proposiciones; [HippoRAG 2](https://arxiv.org/abs/2502.14802), [ToPG](https://arxiv.org/abs/2601.04859) | HippoRAG 2 combina pasajes, grafo y navegación; ToPG explora proposiciones, entidades y pasajes. | Candidatos para cadenas multi-hop. Primero contrastar con expansión explícita de referencias; una relación extraída exige pasaje y alcance. |
| RAG adaptativo; [Adaptive-RAG](https://arxiv.org/abs/2403.14403), [RAGRouter-Bench](https://arxiv.org/abs/2602.00296) | Clasificador pequeño selecciona estrategia; benchmark reciente considera compatibilidad consulta–corpus y consumo. | Precedente directo del decisor. La mejor ruta depende también del corpus; no entrenar solo etiquetas de «pregunta fácil/difícil». |
| Autocrítica/corrección; [Self-RAG](https://arxiv.org/abs/2310.11511), [CRAG](https://arxiv.org/abs/2401.15884) | Tokens de reflexión entrenados o evaluador de recuperación que activa acciones correctivas. | Evaluar cuándo repetir búsqueda o abstenerse. Una búsqueda web correctiva cambiaría corpus y condiciones del experimento; desactivarla en la comparación cerrada. |
| Razonamiento con búsqueda aprendida; [Search-R1](https://arxiv.org/abs/2503.09516) y [estudio empírico posterior](https://arxiv.org/abs/2505.15117) | RL sobre trayectorias que intercalan búsqueda y generación; recompensa y buscador afectan aprendizaje. | Es automatización real de decisiones de búsqueda, pero exige entrenamiento y evaluación del proceso completo. Más razonamiento no garantiza mejor costo ni menos error. |
| Contexto largo y routing; [Self-Route](https://arxiv.org/abs/2407.16833) | Compara RAG con contexto largo y selecciona entre ambos. | Contexto largo es baseline necesario en subconjuntos que caben; no equivale a pasar millones de palabras sin selección. Medir coste y resolución de versiones distractoras. |
| Compresión y suficiencia; [LLMLingua-2](https://arxiv.org/abs/2403.12968), [Sufficient Context](https://arxiv.org/abs/2411.06037) | Selección de tokens y diagnóstico de si el contexto alcanza para responder. | Comprimir no debe borrar «no», «salvo», cantidades o plazos. Separar evidencia insuficiente de fallo del generador. |
| Recuperación visual; [ColPali](https://arxiv.org/abs/2407.01449) | Recupera mediante embeddings de imágenes de páginas y late interaction. | Alternativa para tablas, diagramas y columnas; todavía necesita lectura/citas precisas. No llamar ColPali a embeddings del texto de páginas. |
| Versiones temporales y citas; [TimelyRAG](https://arxiv.org/abs/2609.11572), [TIDE](https://arxiv.org/abs/2608.08512), [ALCE](https://arxiv.org/abs/2305.14627) | Estudian ranking temporal, documentos cambiantes y soporte de citas. | Identidad de norma/versión/artículo y fecha de hechos son dimensiones propias. Una cita correcta textualmente puede corresponder a una norma inaplicable. |

Estas técnicas son componibles, pero no todas deben incorporarse. Cada capa añade
una fuente de error y coste. Un survey útil define qué fallo puede corregir y una
ablación que pueda demostrarlo.

## Lo nuevo que sí cambia la hipótesis

### 1. Decisiones tipadas: candidato válido, evidencia temprana

El [audit de Tang y Zheng, septiembre de 2026](https://arxiv.org/abs/2609.32160)
revisa la primera literatura sobre modelos de decisión y no encuentra una ventaja
independiente de exactitud del formato tipado frente a lecturas comparables de
probabilidades de etiquetas. Su evidencia es temprana: no constituye un veredicto
definitivo sobre toda la familia. Para Atenex interesa la eficiencia **a igual
calidad**, incluyendo errores que requieren escalamiento.

[Jeff](https://github.com/firelex/jeff) advierte que su variante v1.3 es
adapter-first y que el soporte declarado es inglés y texto. Su cifra de 22 ms usa
una RTX PRO 6000 y entradas cortas; no establece latencia de ranking de cien
pasajes jurídicos en esta estación. Sus adapters de grounding y cláusulas no
certifican dominio penal peruano. [Laya](https://github.com/NandhaKishorM/laya)
anuncia checkpoints multilingües, pero ese alcance declarado no equivale a una
validación en castellano jurídico. Es necesario fijar checkpoint y probar su tarea.

El mismo README de Laya declara que sus bases quedan por debajo de la clase
mayoritaria en su benchmark de decisiones tipadas y que el checkpoint multilingüe
no incluye temperaturas ajustadas. Documenta además fallos ante negaciones en una
prueba pequeña de cancelación: es una señal para diseñar controles, no una tasa
general de fallo. Los presupuestos de opciones y contexto también pueden recortar
el contenido decisivo. [Límites declarados por Laya](https://github.com/NandhaKishorM/laya#honest-limits).

### 2. Ya existe evidencia directa de Jev para enseñar reranking

[Sadoun, Sharif y Banad, 6 de octubre de 2026, §6](https://arxiv.org/html/2610.09188v1#S6)
usan probabilidades de Jev para entrenar un MiniLM con 80.000 pares MS MARCO.
Evalúan cinco semillas sobre 97 consultas TREC DL 2019/2020, reordenando top-100
de BM25. Reportan nDCG@10 de 0,637 para el estudiante de Jev, 0,630 para el de
Qwen y 0,495 para BM25. **El cross-encoder público del mismo tamaño llega a
0,708**: el experimento no muestra superioridad sobre ese especialista.

Los 21 minutos de API frente a 5,1 horas-GPU corresponden a **obtención de
etiquetas bajo sus configuraciones**, no a latencia final de respuesta ni a una
comparación idéntica de hardware. Es evidencia favorable a destilación económica;
todavía no prueba sustitución directa, español o validez jurídica. Preprint y
experimentos de autores, sin reproducción nuestra.

### 3. La forma de las opciones puede romper la decisión

[Sun et al., versión del 8 de octubre](https://arxiv.org/abs/2609.26758)
encuentran sensibilidad a reasignar nombres y definiciones de opciones, incluso
con salida siempre bien tipada. [Azizi et al., 1 de octubre](https://arxiv.org/abs/2610.02586)
localizan en implementaciones abiertas un efecto importante de cómo se renderizan
etiquetas y definiciones. Esto exige pruebas de inversión, paráfrasis, orden y
nombres neutrales. No basta adoptar `probability > 0.9`: la calibración de un
benchmark no se hereda automáticamente al derecho peruano.

### 4. Un reranker puede ahorrar trabajo al modelo que razona

En [Rerank Before You Reason](https://cs.uwaterloo.ca/~jimmylin/publications/Sharifymoghaddam_Lin_ACL2026.pdf),
Sharifymoghaddam y Lin estudian BrowseComp-Plus, profundidad de reranking y esfuerzo
de razonamiento. Encuentran que reranking moderado puede mejorar el equilibrio
calidad–coste; incluyen una ablación con Qwen3-Reranker-0.6B. Su hardware y servicio
usan GPUs grandes y separación de inferencia. El resultado no predice los tiempos
de Atenex, pero demuestra por qué quitar una etapa «costosa» puede encarecer las
etapas posteriores. Su coste efectivo de tokens es un proxy, no una factura universal.

## Qué puede y qué no puede sustituir un decisor

| Variante propuesta | Método concreto | Comparador necesario | Principal riesgo |
|---|---|---|---|
| Router de profundidad | Elegir rerank top-20/50/100 o expandir referencias | Regla simple sobre señales del recuperador; ruta fija; clasificador logístico | Subestimar una consulta aparentemente simple cuya excepción está en otra norma |
| Reranker pointwise | Probabilidad de relevancia por query–pasaje, con misma definición en todos | Cross-encoder multilingüe compacto y Qwen3-0.6B | Scores no comparables, baja sensibilidad a números/negación y opciones ambiguas |
| Comparador pairwise | Preferencia entre dos pasajes; inversión de posiciones y agregación | PRP y estrategia de ordenamiento con mismo presupuesto | Coste de comparaciones, ciclos e inestabilidad del orden |
| Selector listwise | Decisión sobre candidatos en una ventana | Jina v3.5 o ranking listwise especializado | Ventana, sesgo de posición y exclusión de evidencia complementaria |
| Filtro de suficiencia | Decidir si falta regla, excepción, versión o hecho decisivo | Reglas explícitas + clasificador; evaluación humana | Dar por suficiente el conjunto porque contiene la respuesta aparente |
| Teacher offline | Etiquetar pares y destilar un ranker local | Etiquetas humanas; teacher LLM; ranker público sin ajuste | Heredar errores, coste de reentrenamiento y fuga entre familias normativas |

Una respuesta a elegir entre N opciones no es automáticamente un ranking completo.
Un softmax sobre un conjunto puede cambiar al añadir candidatos; no se deben
comparar directamente probabilidades de distintos conjuntos como si fueran una
escala de relevancia estable. Para pairwise, documentar el agregador y tratar los
empates/ciclos. Para una cascada, incluir **todos** los costes de reintentos y fallback.

La propuesta más defendible como investigación es: **decisor calibrado y consciente
de suficiencia para asignar cómputo**, comparado con reglas y clasificadores simples.
Si un MiniLM supervisado consigue lo mismo, esa es evidencia útil y debe ganar la
selección. Poner la etiqueta «agéntico» no aporta mérito científico por sí mismo.

En una cascada secuencial sencilla, ahorrar latencia media requiere
`T_decisor + p_escalado × T_fuerte < T_fuerte`, además de satisfacer el objetivo
de calidad. Es una aproximación: si casos escalados son más largos, sustituir el
producto por el tiempo condicional medido, e incluir colas y reintentos. No predice
el p95. Medir con iguales candidatos, contexto, batch y concurrencia. Decidir
ampliar búsqueda preserva más opciones que descartar pasajes o parar; registrar
por separado la tasa de descarte de evidencia indispensable, especialmente
excepciones.

## Efecto del generador y de los modelos de razonamiento

Un generador más capaz puede aprovechar mejor evidencia distribuida y reducir
algunos errores de síntesis; también cambia qué recuperación resulta útil. La
evaluación de [Sufficient Context](https://arxiv.org/abs/2411.06037) separa errores
con evidencia suficiente de errores por insuficiencia. Eso evita atribuir al
recuperador una mejora que procede del generador o medir al modelo con un contexto
que nunca podía respaldar la respuesta.

Para Atenex hay tres niveles distintos: un decisor sin generación extensa, un LLM
generador y un agente que realiza sucesivas búsquedas. Pueden coexistir. El
presupuesto de razonamiento puede ser otra acción del router, pero hay que medir
tokens, demora, citas y exactitud por nivel. No se debe equiparar razonamiento largo
con verificación ni permitir que conocimiento paramétrico sustituya evidencia
ausente del corpus.

El experimento debe congelar primero el generador. Después repetir la comparación
con un segundo generador y, si existe, con bajo/alto presupuesto de razonamiento.
Separar una prueba con igual contexto máximo de otra que explora la frontera
calidad–coste variando ese presupuesto; mezclarlas ocultaría la causa de la mejora.

## Experimento falsable para el corpus penal peruano

Todo este apartado es **Planned**. Se apoya en el
[protocolo existente](derecho/benchmark-protocol.md),
[LegalBench-RAG](https://arxiv.org/abs/2408.10343) para evidencia recuperada y
[Legal RAG Bench](https://arxiv.org/abs/2603.01710) para separar componentes. Ninguno
valida automáticamente nuestro dominio.

### Preguntas de investigación

1. **H1 — reemplazo:** ¿un decisor pequeño conserva cobertura de evidencia y
   calidad final, reduciendo latencia/coste frente al mejor reranker compacto?
2. **H2 — cascada:** ¿decidir profundidad o escalamiento reduce coste con menos
   pérdida de calidad que sustituir todo el reranker?
3. **H3 — destilación:** ¿etiquetas de un decisor entrenan un ranker jurídico más
   eficiente que usar el modelo público o un teacher LLM, a igual presupuesto?
4. **H4 — interacción:** ¿la ganancia cambia con generador, dificultad, versiones
   muy similares y número de saltos?

H1 se rechaza si el ahorro depende de omitir evidencia decisiva, si aumenta
materialmente los errores críticos, o si desaparece al comparar con servicio local
y batching equivalentes. Una mejora solo de ranking no confirma H1 end-to-end.

### Datos, anotación y particiones

- Congelar PDFs, texto corregido, hash, metadatos de norma, versión, artículo,
  página y corte de compilación. Los 14 TXT sin contenido útil identificados por
  la auditoría no sirven para gold positivo hasta recuperar su evidencia.
- Usar preguntas penal/procesal penal: identificación/definición; regla y excepción;
  remisiones de dos o más saltos; versiones/favorabilidad; rol de fallo frente a
  voto; hechos incompletos; fuente inexistente; conflictos entre documentos.
- Dos anotadores con conocimiento jurídico y adjudicación. Cada pregunta conserva
  hechos, fecha relevante, respuesta admisible, errores críticos y uno o varios
  **conjuntos suficientes alternativos** de spans, no solo palabras clave.
- Separar entrenamiento, calibración y test por familias normativas conectadas,
  incluidas sus versiones y paráfrasis; reservar también cambios temporales. Si
  una familia queda en test, sus variantes no pueden entrenar el decisor.
- Mantener los casos candidatos actuales en desarrollo; no llamarlos gold validado.
  Un piloto sirve para estimar variación y dimensionar el test con potencia para
  la diferencia elegida. No fijar tamaño por conveniencia y luego afirmar
  equivalencia a partir de ausencia de significación.

### Sistemas y controles

| ID | Configuración | Pregunta que aísla |
|---|---|---|
| B0 | Léxico/exacto; dense; híbrido, cada uno sin reranking | Valor de recuperar y fusionar |
| B1 | Híbrido + cross-encoder multilingüe compacto | Baseline principal de reemplazo |
| B2 | Híbrido + Qwen3-Reranker-0.6B; Jina v3.5 si licencia/servicio lo permiten | Especialistas contemporáneos pequeños |
| D1 | Mismo pool + Jeff/Laya/Jev como scorer | Sustitución directa, checkpoint y adaptación explícitos |
| D2 | Híbrido + router pequeño + B1/B2 como fallback | Cascada y calibración |
| C1 | Misma cascada con regla o regresión logística | Si hace falta un nuevo modelo para decidir |
| T1 | Reranker destilado con teacher decisor | Separar teacher de modelo servido |
| L1 | LLM listwise y contexto largo en subconjunto que cabe | Calidad/coste frente a alternativas generativas |
| O1 | Generador con evidencia gold suficiente | Diagnóstico del techo del generador; no sistema desplegable |

Antes de D1–D2, fijar pool de candidatos, segmentación y presupuesto de contexto.
Probar profundidades predefinidas —por ejemplo 20, 50 y 100— sin escoger con test.
En la fase adaptativa, el pool puede variar por decisión: registrar todas las
llamadas y comparar con las rutas fijas y un router oráculo calculado offline,
usado solo para estimar margen de mejora.

Local y API se reportan en bloques distintos; el remoto requiere autorización
antes de enviar corpus. Congelar hardware, precisión/cuantización, backend,
batching, concurrencia, límites, cachés, versión y prompts. No comparar milisegundos
del kernel GPU contra HTTP end-to-end como si fueran la misma medida.

### Métricas y pruebas de estrés

| Nivel | Medidas |
|---|---|
| Recuperación/ranking | Recall de spans y disposiciones @k; nDCG con relevancia graduada; MRR cuando procede; cobertura completa de al menos un conjunto suficiente |
| Router/decisor | Riesgo frente a cobertura, errores por ruta, coste/regret frente a política fija y oráculo; Brier y ECE con definición/binning publicados |
| Respuesta | Corrección de claims, soporte de citas, cobertura de afirmaciones materiales, versión/autoridad aplicable, tasa de errores críticos y abstención justificada |
| Rendimiento | p50/p95 end-to-end y por etapa; frío/caliente; throughput a concurrencia fija; tokens de entrada/salida/razonamiento; llamadas, reintentos, RAM/VRAM y coste amortizado |
| Robustez | Cambio al invertir negación, número, edad, plazo, fecha o etiqueta; permutación de candidatos/opciones; paráfrasis; distractores de versiones; corpus sin pieza decisiva |

Incluir pares mínimos donde solo cambia «no», una edad o una fecha; exigir que
la decisión cambie cuando corresponde. Incluir otros donde cambia la redacción
sin cambiar el significado; exigir invariancia. Estos controles previenen que
overlap léxico o memorización del artículo se confundan con razonamiento.

Para citas, separar: existe el documento/ancla, corresponde al claim, lo sostiene,
y resulta aplicable al caso. El score global no puede esconder una fuente vigente
equivocada o un voto presentado como fallo. Jueces LLM pueden apoyar el análisis,
pero el test jurídico y los desacuerdos críticos necesitan revisión experta.

### Análisis y criterio de selección

Pre-registrar una métrica primaria y un margen de no inferioridad acordado con los
anotadores antes del test; por ejemplo, un margen de dos puntos porcentuales solo
sería una **propuesta**, no un estándar jurídico. Para errores críticos, fijar
además un límite propio y reportar intervalos: cero observaciones no significa
riesgo cero. El margen necesita tamaño muestral suficiente y justificación.

Usar comparaciones pareadas, intervalos bootstrap por familia normativa y varias
semillas/repeticiones donde haya estocasticidad. Para p95 medir suficientes
solicitudes y publicar la distribución, no solo la media. Analizar por estrato;
no compensar fallos de excepción con aciertos de definiciones fáciles. Controlar
comparaciones múltiples o declarar resultados exploratorios.

Coste total = ingesta/indexación amortizada + recuperación + decisión + reranking
+ expansión + generación + verificación + reintentos. Para destilación añadir
anotación, entrenamiento y mantenimiento por cambio de corpus. Reportar por
consulta y por respuesta correcta y soportada. La frontera de Pareto debe incluir
calidad, p95 y recursos; una reducción de tokens no demuestra por sí sola ahorro
de tiempo, energía o dinero.

Ablaciones mínimas: sin decisor; regla simple; sin reranking; sin expansión;
sin información temporal; decisor sin adaptación frente a adaptado; calibración
apagada; mismo sistema con otro generador. Mantener límites de búsqueda y stopping
explícitos, evitando que el sistema que más llama herramientas gane por presupuesto.

## Decisión de ingeniería y criterio científico

Primero corregir extracción y evaluación jurídica; después establecer B0–B2.
Luego probar D1 y D2 sin tocar el test. La primera oportunidad práctica es reducir
cómputo en consultas resueltas con evidencia suficiente y escalar las dudosas.
La oportunidad de destilación es distinta y puede ser valiosa aunque el decisor
no sea el mejor reranker online.

La contribución de Atenex podría ser una política reproducible de selección de
evidencia y cómputo para reglas, excepciones y versiones, con transferencia entre
generadores. Aún **Planned**: ni usar Jev/Laya/Jeff ni combinar híbrido+reranker
constituyen por sí solos una novedad. Si la política no mejora la frontera
calidad–coste frente a especialistas y reglas simples, la hipótesis debe rechazarse
o restringirse al estrato donde sí aporta.

## Prompt breve para contrastar en ChatGPT Pro

> Investiga críticamente esta hipótesis con papers y repositorios originales,
> indicando fecha de corte: Atenex es un framework RAG independiente del LLM para
> un corpus jurídico peruano, con recuperación híbrida, reranking y respuestas con
> citas; debe resolver remisiones, excepciones y versiones normativas. ¿Modelos
> de decisión rápida como Jev, Jeff o Laya pueden sustituir un reranker compacto,
> dirigir una cascada o destilar uno mejor? Compara con rerankers especializados
> y RAG adaptativo actuales. Separa evidencia de marketing y de hipótesis; no
> presupongas que un LLM es más barato. Propón un experimento falsable que mida
> cobertura de evidencia, corrección jurídica, citas, coste total y latencia
> p50/p95, con baselines justos y revisión experta. Concluye qué probar primero,
> qué resultado refutaría la idea y qué evidencia falta.
