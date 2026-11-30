# Atenex como RAG jurídico peruano independiente del LLM: evaluación crítica de Jev, Jeff y Laya frente a rerankers modernos

## Resumen ejecutivo

La hipótesis de Atenex es técnicamente razonable, pero conviene **separarla en dos problemas distintos**. El primero es construir una capa de evidencia jurídica correcta, versionada y trazable; el segundo es decidir cuánto cómputo gastar para ordenar, expandir y validar esa evidencia. En derecho, el primer problema es más importante: un reranker excelente no puede recuperar una excepción que nunca entró al índice, escoger la versión histórica correcta si el corpus solo conserva el texto vigente, ni reconstruir una remisión normativa que se perdió al fragmentar los artículos. La investigación de 2026 sobre *temporal misgrounding* muestra precisamente este fallo: en un benchmark versionado de derecho tributario francés, un RAG sobre el corpus estático vigente recuperó la versión jurídicamente aplicable el **0%** de las veces, mientras que una arquitectura con índice multiversión llegó a **98,3%** de exactitud estricta media. Es un resultado de un dominio concreto y un preprint, no una garantía universal, pero es una advertencia extraordinariamente pertinente para Atenex. citeturn20academia33turn20academia32

La segunda conclusión es terminológica pero importante: **Jeff no es un tercer modelo comparable con Jev y Laya**. El repositorio de Jeff lo describe como una CLI escrita en Go para usar el modelo Jev de TypeSafe; su comando de ranking formula evaluaciones a Jev y combina las puntuaciones/pesos en código. Por tanto, la comparación científicamente correcta es **Jev —eventualmente operado mediante Jeff— frente a Laya**, no “Jeff vs. Jev vs. Laya” como tres modelos independientes. citeturn5view0

Sobre los tres usos propuestos, mi conclusión es desigual:

| Uso propuesto | Veredicto para Atenex | Razón principal |
|---|---|---|
| **Sustituir un reranker compacto** | **Débil como primera apuesta** | Jev y Laya son motores generales de decisiones tipadas, no modelos con evidencia pública comparable a rerankers especializados en IR jurídico/multilingüe. Laya reconoce que sus checkpoints base rinden cerca del azar en su propio benchmark hasta ser especializados. citeturn19view1 |
| **Controlar una cascada adaptativa** | **La hipótesis más prometedora** | Decidir “¿basta este retrieval?”, “¿expando remisiones?”, “¿uso reranker caro?”, “¿escalo?” encaja directamente con salidas discretas y probabilísticas. Hay además evidencia científica independiente de que routers y RAG adaptativo pueden ahorrar cómputo manteniendo calidad. citeturn15search1turn22search5 |
| **Enseñar un reranker por destilación** | **Plausible, pero prematuro** | La destilación funciona en reranking moderno, pero un profesor solo es útil si sabe ordenar evidencia jurídica mejor que el alumno. Hoy eso no está demostrado para Jev ni Laya; Jina v3.5, por ejemplo, ya usa una receta explícita de self-distillation dentro de un reranker especializado. citeturn20academia31 |

**Qué probaría primero:** construiría primero el benchmark peruano versionado y una línea base fuerte con recuperación híbrida + un reranker especializado; después probaría **Laya como controlador de cascada**, calibrado o afinado con datos de Atenex y compitiendo contra un controlador trivial/logístico. Laya tiene la ventaja científica de ser inspeccionable y reproducible: su repositorio es Apache 2.0, ofrece un checkpoint multilingüe de 322 M parámetros y código para entrenamiento e inferencia local. Jev sería el siguiente controlador que probaría, pero como servicio propietario y con claims de desempeño aún predominantemente publicados por su fabricante, es más difícil convertir un resultado positivo en evidencia reproducible. citeturn19view1turn19view2

No encontré en la búsqueda realizada un paper o repositorio público inequívocamente identificable como **Atenex** asociado a esta arquitectura. Por ello, en lo que sigue trato “Atenex” como la arquitectura/objetivo descrito en la hipótesis, no como un producto cuyo desempeño actual haya podido auditar externamente.

## Verificación de modelos y calidad de la evidencia

### Jeff y Jev no son dos competidores independientes

Jev es el modelo de decisiones de TypeSafe. Su interfaz pública recibe un estado y preguntas tipadas —`choice`, `score` y `noul`— y devuelve valores estructurados y distribuciones/probabilidades en vez de generar una respuesta textual. TypeSafe recomienda que el software use esos valores para ramificar, ordenar o enrutar. citeturn17search12turn17search21turn18search17

Jeff, en cambio, es una capa de aplicación sobre Jev. Su repositorio dice expresamente que es una CLI para Jev; el modo `rank` puede evaluar ítems en varias dimensiones y sumar las puntuaciones ponderadas en código, sin que Jev necesite recibir los pesos. En otras palabras, Jeff demuestra **cómo convertir decisiones Jev en un pequeño pipeline de ranking**, pero no aporta un segundo modelo, un nuevo entrenamiento de relevancia ni evidencia independiente de mayor calidad de recuperación. citeturn5view0

Esto cambia el diseño del experimento: una condición “Jeff” separada de “Jev” solo tendría sentido para medir **overhead e ingeniería de la CLI**, no calidad de modelo. Para calidad de ranking, la condición correcta sería algo como **Jev-relevance**, especificando exactamente el esquema de preguntas y la agregación usada.

### Qué está demostrado y qué es marketing en Jev

TypeSafe anunció Jev el 15 de septiembre de 2026 como su primer “System One Model”. Afirma haber desarrollado una arquitectura, sampler paralelo y método de entrenamiento denominado *Reinforcement Learning for Calibrated Decisions* (RLCD), y posiciona el sistema como un motor para decisiones estructuradas en software. En el material público consultado, esas afirmaciones proceden de TypeSafe; no encontré un paper técnico público con suficiente detalle para reproducir arquitectura y entrenamiento ni pesos abiertos de Jev. Eso convierte la arquitectura interna y los claims generales de “inteligencia” en **afirmaciones del fabricante**, no en resultados científicos independientemente reproducidos. citeturn19view3turn17search23

TypeSafe anuncia en su web **193,6× menor tiempo y 444,6× menor coste** en determinados workflows propios, con un ejemplo agregado de 0,114 s y US$0,000081 para Jev frente a 8,566 s y US$0,013880 para los LLM comparados. La misma página indica que esas cifras están basadas en sus workflows para tareas System One; también publica un precio de **US$42 por mil millones de tokens de entrada**, equivalente a US$0,042 por millón. El lanzamiento habla de aproximadamente 70–500 ms end-to-end y de mejoras de 40–200× de velocidad en sus comparaciones. Todo esto debe catalogarse como **benchmark comercial/autopublicado**, útil para formular una hipótesis de coste, pero insuficiente para proyectar p95 desde Lima, cargas concurrentes o reranking jurídico de cien candidatos. citeturn19view2turn19view3

La frase comercial “Zero Hallucinations” necesita una distinción especialmente cuidadosa. Jev no genera prosa libre y sus tipos de salida están predeterminados, de modo que no puede “inventar una cita” en el mismo sentido en que un generador textual puede fabricar el nombre de una sentencia; sin embargo, eso **no implica que la decisión semántica sea correcta**. Un `noul` puede asignar una probabilidad errónea a “esta norma es aplicable” y un `choice` puede escoger la disposición equivocada. Eliminar la generación libre elimina una clase de fallo de formato/generación; no elimina los falsos positivos o falsos negativos de clasificación. Las propias interfaces de TypeSafe expresan incertidumbre precisamente mediante probabilidades/confianza y recomiendan umbrales o revisión según el coste del error. citeturn17search2turn17search6turn19view2

Además, la documentación de TypeSafe reconoce una “jaggedness” importante para Atenex: Jev es más fiable en juicios semánticos que en operaciones numéricas, las comparaciones de fechas no deben delegarse ciegamente al modelo, instrucciones indirectas o dobles negaciones pueden degradar el resultado, estados con información irrelevante perjudican la calidad y contenido adversarial dentro del estado puede influir en la decisión. Son exactamente los tipos de riesgos que aparecen al procesar disposiciones con vigencias, excepciones, derogaciones y remisiones. citeturn8search0

Por eso, **no usaría Jev para “calcular jurídicamente” qué versión estaba vigente el 17 de abril de 2018**. Atenex debería resolver intervalos temporales, sucesión de versiones, derogaciones y relaciones explícitas mediante datos estructurados y código determinista; Jev puede decidir después sobre la relevancia o necesidad de escalar.

### Qué sabemos realmente de Laya

Laya sí dispone de repositorio y pesos públicos. Su proyecto se presenta como un motor de decisiones no autoregresivo para `choice`, `score` y `noul`. El repositorio actual ofrece tres checkpoints: `laya` basado en ModernBERT-large, 421 M parámetros y 512 tokens; `laya-multilingual`, 322 M parámetros, 100+ idiomas y una ventana nominal de 1024 que puede extenderse hasta 8192; y un checkpoint especializado `laya-typed-decisions` de 421 M. La licencia declarada es Apache 2.0. citeturn19view1

El propio repositorio reporta unos **33 ms** para una pregunta y unos **7,2 ms por pregunta en batch** sobre una T4. También advierte que el contexto largo debe medirse con cuidado: para el checkpoint multilingüe, el desempeño del pequeño benchmark de longitud se hace más variable después de aproximadamente 4000 tokens y una entrada de 4000 tokens ronda 1,7 s en el Apple GPU usado por el autor. Es decir, “33 ms” no debe extrapolarse a meter una resolución completa o cien fragmentos extensos en un solo estado. citeturn19view1

La limitación más relevante es reconocida por los propios autores: en su benchmark de decisiones tipadas, los checkpoints base obtienen aproximadamente **0,36 y 0,35 de accuracy frente a un azar de 0,318**, mientras que el checkpoint afinado llega a **0,766** sobre 2000 decisiones. Los autores concluyen explícitamente que Laya debe tratarse como una base rápida para **especializar**, no como un motor zero-shot universal. Es evidencia autopublicada, pero precisamente por ser un resultado negativo declarado por el desarrollador merece bastante peso al decidir cómo probarlo. citeturn19view1

También hay una limitación práctica para un enfoque `choice` que intente convertir los cien candidatos recuperados en cien opciones: el repositorio señala que Jev está actualmente mejor preparado para listas de 50+ opciones sin ajuste. Laya ofrece mecanismos de shortlist y, más apropiadamente para un reranker, puede procesar estados por batch; así que esto no descarta Laya, pero favorece evaluar **relevancia query-documento por lote** o usarlo como controlador, en vez de plantear “elige el mejor de estos cien artículos” como una única clasificación de alta cardinalidad. citeturn19view1

### Resultados científicos, afirmaciones comerciales e hipótesis

La separación que considero correcta es esta:

| Proposición | Categoría | Fuerza de evidencia |
|---|---|---|
| Routers pueden aprender a elegir dinámicamente entre modelos más y menos caros y reducir coste manteniendo calidad en los benchmarks estudiados. | **Resultado científico** | RouteLLM fue publicado en ICLR 2025; reportó ahorros superiores a 2× en algunos escenarios. No es un benchmark jurídico ni de reranking. citeturn15search1turn15search21 |
| Se puede hacer RAG adaptativo sin usar un LLM como controlador. | **Resultado científico** | EMNLP 2025 evaluó 27 features sobre seis datasets y reportó calidad comparable a métodos adaptativos basados en LLM con mayor eficiencia. No demuestra específicamente Jev/Laya. citeturn22search2turn22search5 |
| Adaptar la profundidad/estrategia de RAG según complejidad puede mejorar eficiencia. | **Resultado científico** | Adaptive-RAG fue publicado en NAACL 2024 y formaliza selección dinámica de estrategias según complejidad de pregunta. citeturn15search2 |
| Los RAG jurídicos necesitan evaluación precisa de evidencia, no solo “documento correcto”. | **Resultado científico** | LegalBench-RAG contiene 6858 pares sobre más de 79 M caracteres y permite evaluar spans jurídicos precisos. citeturn22search1turn22search4 |
| Tratar solo la versión vigente como corpus puede producir errores temporales graves. | **Resultado científico reciente, preprint** | El benchmark FiscalQA Pro de 2026 muestra temporal misgrounding sistemático y una enorme diferencia entre corpus estático y multiversión en su dominio. citeturn20academia33 |
| Chunking plano pierde definiciones, excepciones y remisiones que cruzan artículos. | **Análisis científico reciente, preprint** | El trabajo de 2026 sobre limitaciones estructurales/temporales del RAG jurídico formaliza precisamente esta clase de fallos. citeturn20academia32 |
| Jev es 193,6× más rápido y 444,6× más barato. | **Afirmación comercial** | Medición publicada por TypeSafe sobre workflows propios; no equivalente a un benchmark independiente de Atenex. citeturn19view2 |
| Jev ofrece “zero hallucinations”. | **Afirmación comercial que requiere acotación** | Es defendible en el sentido de no generar strings arbitrarios; no significa cero decisiones semánticamente incorrectas. citeturn19view2turn17search23 |
| Laya logra 33 ms y 0,766 tras fine-tuning en typed-decisions. | **Resultado de repositorio/autoevaluación reproducible** | Código y pesos están abiertos, pero el benchmark y las cifras proceden del mismo proyecto, no de una evaluación legal independiente. citeturn19view1 |
| Jev/Laya pueden superar un reranker jurídico especializado. | **Hipótesis sin demostrar** | No encontré benchmark público español/jurídico que sostenga esto. |
| Jev/Laya pueden controlar una cascada de Atenex. | **Hipótesis con buen respaldo indirecto** | El tipo de salida encaja, y routing/adaptive-RAG están respaldados científicamente, pero falta el experimento peruano. citeturn17search12turn22search5 |
| Las probabilidades Jev/Laya pueden destilarse a un reranker jurídico mejor. | **Hipótesis plausible pero condicionada** | La destilación es efectiva en reranking moderno; no se ha demostrado que esos dos modelos sean profesores superiores en relevancia jurídica. citeturn20academia31 |

## Qué exige realmente un RAG jurídico peruano

Para Atenex, la independencia respecto del LLM debería definirse como **independencia de la capa de evidencia respecto del generador**: la misma consulta debe producir un objeto de evidencia estable —normas, versiones, spans, remisiones, excepciones y procedencia— que después pueda entregarse a cualquier generador. Esto es más fuerte y comprobable que afirmar que el resultado final “no depende del LLM”. La literatura reciente incluso muestra que el control adaptativo puede hacerse con información externa sin consultar un LLM, lo que respalda el diseño desacoplado. citeturn22search2turn22search5

En Perú hay una razón adicional para modelar procedencia explícita. El **Sistema Peruano de Información Jurídica (SPIJ)** del Ministerio de Justicia se describe oficialmente como el medio informático con carácter de edición oficial para la difusión de normas jurídicas; existe además acceso libre a normativa a través de sus portales. Para una arquitectura auditable, Atenex debería conservar el identificador y procedencia de cada disposición y relacionar los textos consolidados con sus actos de publicación/modificación, en vez de almacenar únicamente chunks anónimos. citeturn20search3turn20search7

Mi diseño recomendado para la capa jurídica sería un **índice bitemporal/versionado más grafo normativo**, no simplemente una vector database. Cada unidad debería tener, como mínimo, identificador de instrumento, artículo/inciso, texto de esa versión, fecha de publicación, intervalo de vigencia jurídica conocido, fuente y relaciones salientes/entrantes. La motivación empírica es fuerte: el trabajo sobre temporal misgrounding concluye que la QA jurídica debe tratar la recuperación como temporalmente indexada; el análisis estructural de 2026 argumenta que relaciones entre artículos, cambios diacrónicos y procedencia institucional no se resuelven adecuadamente con similitud plana. citeturn20academia33turn20academia32

Las relaciones que convendría materializar incluyen, al menos, `remite_a`, `define`, `exceptúa`, `modifica`, `deroga`, `sustituye` y `reglamenta`. Esto es una **propuesta de arquitectura**, no una taxonomía científicamente establecida. La operación importante es la *closure* de evidencia: si un artículo recuperado contiene “salvo lo previsto en el artículo X”, el sistema debe tener una forma determinista de intentar incorporar X; si X remite a una definición Y indispensable para interpretar el supuesto, Y debe entrar al conjunto de evidencia aunque su similitud semántica directa con la pregunta sea baja. Ese mecanismo responde directamente a la clase de “ceguera mereológica/estructural” descrita en la literatura reciente. citeturn20academia32

La selección temporal debería preceder, siempre que sea posible, al juicio semántico. Una pregunta con fecha de hechos conocida debería filtrar o penalizar versiones fuera del intervalo aplicable **mediante datos**, no pedir al reranker que “razone” aritméticamente sobre fechas. El benchmark francés de 2026 es especialmente ilustrativo: la versión vigente era un distractor altamente plausible y recuperable, pero jurídicamente incorrecto para la fecha de la pregunta. citeturn20academia33

Esto sugiere un pipeline de Atenex aproximadamente así:

`consulta → extracción de tiempo/jurisdicción → retrieval lexical+dense → fusión → filtro/versionado → expansión estructural de remisiones/excepciones → reranking de aplicabilidad → evidence bundle → generación → verificación de citas`

La recuperación híbrida puede conservar la fortaleza lexical de números de artículos, nombres de leyes y frases normativas, mientras el componente denso cubre paráfrasis. La decisión de expansión y la profundidad del reranking son precisamente los puntos donde un controlador rápido puede ahorrar trabajo; no conviene mezclar esa decisión con la resolución determinista de vigencia.

LegalBench-RAG refuerza otra decisión: la unidad de evaluación debe ser **el span o proposición probatoria**, no solo el documento. Ese benchmark fue construido para medir recuperación precisa y reporta ground truth a nivel de spans, justamente porque una gran ventana de contexto con el documento “más o menos correcto” puede ocultar que falta la frase que decide el caso. citeturn22search1turn22search4

Para las respuestas, tampoco basta con contar cuántas citas aparecen. ALCE propuso evaluar sistemas generativos con citas distinguiendo si las afirmaciones tienen respaldo y si las referencias realmente apoyan el texto; para Atenex habría que añadir una dimensión jurídica ausente en benchmarks generales: **que la cita corresponda a la versión temporalmente aplicable**. citeturn15search3

## Comparación de las tres opciones con rerankers actuales

### Sustituir el reranker compacto

La idea sería pedir a Jev o Laya, para cada pareja consulta–fragmento, algo equivalente a: “¿Este pasaje contiene evidencia jurídicamente necesaria para responder esta consulta en la fecha indicada?”, obtener una probabilidad, y ordenar candidatos por ella.

Eso **puede funcionar computacionalmente**, especialmente con batch en Laya y preguntas paralelas en Jev. El problema es epistemológico: no existe todavía evidencia pública de que esos modelos hayan aprendido una función de relevancia/ranking tan buena como modelos entrenados específicamente para IR. En cambio, los rerankers especializados actuales sí tienen objetivos, datos y benchmarks de ranking. Qwen3 Embedding publica rerankers en 0,6 B, 4 B y 8 B, con entrenamiento multilingüe y modelos abiertos bajo Apache 2.0; el modelo de 0,6 B ofrece una línea base especialmente natural para Atenex. citeturn21search0turn21search4turn21search16

Otra línea base necesaria es `bge-reranker-v2-m3`, cuyo model card oficial lo presenta como un reranker multilingüe ligero, destinado precisamente a puntuar relevancia query-passage. citeturn21search2

Más interesante aún para este caso es **jina-reranker-v3.5**. El paper de 2026 presenta un reranker listwise de 0,6 B que permite interacción entre candidatos, usa una mezcla de entrenamiento que incluye retrieval legal, aplica self-distillation y reporta 63,20 nDCG@10 en BEIR y hasta 1,56× menor latencia que su predecesor en su evaluación. Es un punto de comparación mucho más duro que un cross-encoder antiguo, porque combina tamaño compacto, información entre documentos y entrenamiento directamente orientado al ranking. Sus pesos se publican bajo licencia no comercial, detalle relevante para una eventual producción aunque no impide usar el paper como benchmark metodológico. citeturn20academia31

Así, **reemplazar** el reranker con Jev/Laya solo estaría justificado si demuestra una de dos cosas: igualdad práctica de recuperación a mucho menor coste/latencia, o superioridad en una noción jurídica que los rerankers genéricos no aprendieron —por ejemplo, distinguir “relevante semánticamente” de “normativamente aplicable dada esta excepción”. La segunda posibilidad es la más interesante. En vez de pedirle que sustituya al reranker general, podría convertirse en un **tercer estadio de aplicabilidad jurídica** sobre, por ejemplo, los 10–20 mejores candidatos.

Con Laya hay una señal de cautela adicional: su propio benchmark dice que los checkpoints no especializados están cerca del azar y que el valor aparece al hacer fine-tuning. Por eso un resultado de “Laya zero-shot pierde contra Qwen/BGE” sería poco informativo; la comparación científicamente interesante es **Laya especializado con el mismo presupuesto de etiquetas** frente a un reranker compacto especializado con esas mismas etiquetas. citeturn19view1

### Controlar una cascada adaptativa

Esta es, a mi juicio, la mejor función.

El controlador no necesita resolver toda la pregunta. Solo debe responder preguntas discretas como:

> ¿La evidencia top-k es suficientemente clara?  
> ¿Hay ambigüedad temporal?  
> ¿Existe una remisión no resuelta?  
> ¿Hay candidatos con versiones incompatibles?  
> ¿La diferencia entre los primeros scores es demasiado pequeña?  
> ¿Debemos rerankear 20, 50 o 100 candidatos?  
> ¿Debe este caso pasar a un modelo más caro o a revisión humana?

Eso encaja directamente con `noul`, `choice` y `score` de Jev y Laya. TypeSafe incluso diseña su API alrededor de umbrales y escalamiento según la confianza. citeturn17search2turn17search12turn19view2

Y, a diferencia del reemplazo de reranker, aquí sí existe evidencia científica próxima al problema. RouteLLM demostró en ICLR 2025 que routers pequeños pueden elegir entre modelos fuertes/débiles para mejorar el trade-off coste-calidad; FrugalGPT había demostrado antes que cascadas aprendidas podían moverse sobre una frontera de coste y calidad. Esos resultados no son jurídicos ni son prueba de Jev, pero validan el **principio de routing adaptativo**. citeturn15search0turn15search21

Más directamente, *LLM-Independent Adaptive RAG* —EMNLP 2025— exploró 27 señales externas en seis datasets y obtuvo calidad comparable a métodos adaptativos más complejos con mayores ganancias de eficiencia. Esto implica que Jev/Laya **no deben competir solo contra un LLM router**: deben competir también contra una regresión logística, árboles boosted o reglas con features baratas. Si `top1-top2 margin + temporal_flag + unresolved_edges + lexical/dense disagreement` ya decide bien cuándo escalar, añadir 322 M parámetros puede ser innecesario. citeturn22search2turn22search5

Éste es un punto crítico para la falsabilidad: **“Jev/Laya es rápido” no basta**. Debe ser mejor que un controlador de microsegundos/milisegundos que utiliza las señales que Atenex ya calculó.

### Destilar a un reranker

La tercera hipótesis es que las probabilidades o decisiones de Jev/Laya generen etiquetas blandas para entrenar un reranker más pequeño.

El mecanismo es perfectamente plausible: para cada pareja pregunta–artículo, el teacher entrega, por ejemplo, `P(evidencia_indispensable)`, `P(aplicable_temporalmente)` y `P(excepción_relevante)`, y un estudiante aprende esas funciones con millones de pares sintéticos. La ventaja potencial es convertir un servicio API o modelo de 322–421 M en un estudiante mucho más barato en producción.

Pero hay un requisito lógico que no debe omitirse: **el profesor debe saber más que el alumno en la tarea jurídica objetivo**. Hasta ahora no hay evidencia de que Jev o Laya sean teachers superiores a un reranker moderno para relevancia jurídica peruana. Hacer cien millones de etiquetas baratas con un profesor sesgado puede industrializar el error.

La comparación contemporánea más relevante es Jina v3.5, que usa una receta de tres fases de self-distillation desde un teacher de atención completa a un student de atención dispersa y reporta que recupera calidad manteniendo la mejora de eficiencia. Esto demuestra que la destilación es una técnica actual y útil para reranking; no demuestra que un modelo genérico de decisiones sea el mejor teacher. citeturn20academia31

También Qwen3 muestra una tendencia importante: los rerankers modernos se benefician de foundation models y de datos sintéticos multilingües generados dentro de un pipeline de entrenamiento específicamente orientado a embedding/ranking. Por eso la comparación justa no es “destilación vs. nada”, sino **Jev teacher vs. Laya teacher vs. teacher de reranking especializado**, todos con el mismo student, el mismo número de pares y el mismo presupuesto de entrenamiento. citeturn21search0

Mi orden de probabilidad de éxito sería, por tanto:

**controlador de cascada > judge de aplicabilidad sobre top-k > reranker sustituto zero-shot > teacher de destilación sin validación previa**.

La destilación subiría de prioridad inmediatamente si Jev o un Laya especializado demostraran primero, sobre un test legal peruano separado, que sus probabilidades de aplicabilidad son más precisas que las del student y aportan información complementaria al reranker especializado.

## Experimento falsable y comparaciones justas

Propondría un protocolo en tres etapas, porque evaluar las tres hipótesis dentro de una sola “accuracy final” haría imposible saber qué componente fue responsable del resultado.

### Corpus y gold set

El corpus experimental debería congelarse en una fecha determinada y conservar **todas las versiones disponibles**, no solo el texto vigente. SPIJ sería una fuente oficial fundamental para construir esa capa normativa; la procedencia completa y los eventos de publicación/modificación deberían conservarse junto al texto. citeturn20search3turn20search7

Propongo entre **600 y 1000 preguntas** adjudicadas por abogados peruanos, con un test final que nunca se use para prompts, calibración ni fine-tuning. Las preguntas deberían etiquetarse de forma multi-label: directa, remisión, excepción, definición externa, temporal/versionada, concurrencia de normas y combinaciones de las anteriores. Haría además un subconjunto adversarial de **pares contrafactuales temporales**: la misma cuestión de hecho formulada para dos fechas en las que cambia la respuesta jurídica. Esa construcción está inspirada en el tipo de fallo aislado por FiscalQA Pro, aunque el benchmark tendría que ser genuinamente peruano. citeturn20academia33

Cada pregunta tendría un **conjunto gold de evidencia indispensable**, no únicamente “respuesta correcta”. Por ejemplo:

`{artículo A versión v3, artículo B inciso 2, excepción C, definición D}`

La anotación debe marcar cuáles son necesarias y cuáles meramente útiles. LegalBench-RAG demuestra la utilidad de disponer de referencias precisas a spans en lugar de etiquetas documentales gruesas. citeturn22search1turn22search4

### Primera etapa: aislar el reranking

Todos los sistemas deben recibir **exactamente el mismo pool top-100** producido por la misma recuperación híbrida. El presupuesto final podría fijarse, por ejemplo, en top-12 o en un número idéntico de tokens de evidencia. No permitiría que un modelo vea 100 candidatos y otro 20, salvo que la reducción forme parte explícita del experimento de cascada.

Compararía:

| ID | Sistema |
|---|---|
| `H0` | Recuperación híbrida, sin reranking |
| `BGE` | híbrido + `bge-reranker-v2-m3` |
| `QWEN` | híbrido + `Qwen3-Reranker-0.6B` |
| `JINA` | híbrido + `jina-reranker-v3.5`, donde la licencia permita el experimento |
| `JEV` | mismo top-100 + score/noul de relevancia con Jev |
| `LAYA-ZS` | mismo top-100 + Laya multilingüe zero-shot |
| `LAYA-FT` | el mismo Laya afinado únicamente con train/validation peruano |

Los tres rerankers especializados están respaldados por artefactos o publicaciones específicas de ranking, y Laya aporta además una comparación importante entre uso zero-shot y especialización. citeturn21search0turn21search2turn20academia31turn19view1

El módulo temporal y la expansión de grafo deben permanecer **idénticos** en esta primera etapa. De lo contrario, un modelo podría “ganar” porque recibió una excepción adicional y no porque rankeó mejor.

### Segunda etapa: probar la cascada

Aquí fijaría el mejor reranker compacto encontrado anteriormente y permitiría que el controlador elija entre acciones:

`sin rerank → rerank top-20 → rerank top-100 → expansión de grafo → reranker/validador fuerte → revisión`

Compararía al menos cuatro controladores: reglas manuales; un modelo tabular barato entrenado con las mismas features; Laya; y Jev. Una quinta referencia razonable sería implementar un controlador inspirado en *LLM-Independent Adaptive RAG*, para verificar que la ganancia no provenga simplemente de features obvias. citeturn22search5

Las features disponibles para **todos** los controladores deberían ser las mismas: score top-1, margen top1-top2, dispersión de scores, desacuerdo lexical/dense, número de versiones candidatas, bandera de fecha explícita, número de remisiones pendientes, excepciones detectadas y presupuesto consumido.

El umbral de confianza debe aprenderse solo en validation. No se puede ajustar después de mirar el test.

### Tercera etapa: probar destilación

Elegiría **un único student reranker compacto multilingüe** y mantendría fija su arquitectura, datos base, número de pasos, batch y presupuesto de entrenamiento.

Las condiciones serían:

`S-hard`: solo etiquetas humanas.  
`S-Jev`: mismas etiquetas humanas + soft labels de Jev.  
`S-Laya`: mismas etiquetas + soft labels del mejor Laya.  
`S-reranker`: mismas etiquetas + soft labels de un teacher de reranking más fuerte.  
`S-LLM`, opcional: teacher generativo fuerte, con presupuesto de etiquetado equivalente.

El número de ejemplos sintéticos debe ser idéntico. Si el coste de crear una etiqueta difiere, además de la comparación de calidad se calcula **calidad conseguida por dólar de supervisión**. Jina v3.5 demuestra que una condición con distillation especializada no es un straw man, sino una línea base contemporánea seria. citeturn20academia31

### Métricas primarias

No usaría nDCG como métrica principal del producto jurídico, aunque sí la reportaría. La métrica central sería la **Cobertura de Evidencia Indispensable (CEI)**:

\[
CEI(q)=\frac{\sum_{e \in E_q} w_e \cdot I(e\ recuperada)}{\sum_{e \in E_q} w_e}
\]

donde \(E_q\) es el conjunto gold de evidencia necesaria. Añadiría una métrica más dura, **Cobertura Completa (CC)**:

\[
CC(q)=I(\text{todas las piezas indispensables están disponibles})
\]

Esto importa porque tener tres de cuatro artículos necesarios puede seguir haciendo imposible una respuesta jurídicamente correcta. LegalBench-RAG ya orienta la evaluación de recuperación legal hacia el contenido preciso; Atenex extendería el principio desde un span individual a un **conjunto cerrado de evidencia jurídica**. citeturn22search1

La **corrección jurídica** sería evaluada en ciego por, idealmente, dos juristas y adjudicada cuando discrepen. El score debe separar: conclusión; norma temporalmente aplicable; tratamiento correcto de excepciones/remisiones; y ausencia de proposiciones jurídicas no sustentadas. El evaluador automático puede servir para desarrollo, pero no lo usaría como ground truth primario en el test que pretende demostrar seguridad jurídica. El benchmark temporal de 2026 siguió una filosofía relacionada al privilegiar scoring determinista de nuggets en vez de un LLM judge para el fenómeno temporal que estaba evaluando. citeturn20academia33

Las **citas** deberían medirse al menos con:

\[
CitationPrecision =
\frac{\text{citas que realmente respaldan la afirmación}}
{\text{citas emitidas}}
\]

\[
CitationRecall =
\frac{\text{afirmaciones que requieren apoyo y están correctamente citadas}}
{\text{afirmaciones que requieren apoyo}}
\]

y una tercera métrica específica de Atenex, **Version-Correct Citation Rate**, que exija que artículo, versión y fecha sean compatibles con la pregunta. Esta separación se alinea con la evaluación de soporte y cobertura de citas desarrollada en ALCE. citeturn15search3

El **coste total** debería ser end-to-end y no solo “precio por token del reranker”:

\[
C_{total}
=
C_{retrieval}
+
C_{graph}
+
C_{rerank}
+
C_{controller}
+
C_{generation}
+
C_{infra}
\]

Reportaría coste por 1000 consultas y, para infraestructura propia, tanto coste marginal a utilización observada como un coste amortizado declarado. Para Jev deben contarse la API y el tráfico real; para Laya/Qwen/BGE/Jina, GPU/CPU y utilización.

La **latencia** debe medirse end-to-end y por componente, reportando **p50 y p95**, tanto en warm state como, por separado, cold start cuando sea relevante. Las cifras comerciales de Jev y de laboratorio de Laya no pueden mezclarse con inferencia local hasta medirlas desde la misma región, carga y concurrencia. citeturn19view2turn19view1

Para la cascada añadiría una curva **riesgo–cobertura**: a medida que el controlador permite más respuestas por la ruta barata, cuánto aumenta el error. Un controlador que ahorra 50% de cómputo pero concentra errores jurídicos precisamente en casos de alta confianza es peor que una cascada que escala correctamente la incertidumbre.

### Control del generador

Para preservar la tesis de “independiente del LLM”, la comparación primaria debe usar **el mismo generador, prompt, contexto máximo, temperatura y política de citas** para todas las variantes. Así se atribuyen las diferencias al retrieval/reranking.

Después repetiría el test end-to-end con **un segundo LLM de familia distinta**. El criterio de éxito de Atenex no sería que ambos generadores den la misma redacción, sino que las diferencias de CEI y evidencia recuperada sean esencialmente cero —porque se calculan antes del generador— y que las ventajas relativas del mejor pipeline se mantengan en corrección/citas. Esto convierte “LLM-independent” en una propiedad comprobable en vez de una descripción de arquitectura.

### Estadística

Pre-registraría las comparaciones y usaría bootstrap pareado por pregunta para obtener intervalos del 95% de CEI, cobertura completa, corrección y citation F1. Para comparaciones múltiples aplicaría una corrección como Holm. La no inferioridad debe juzgarse por el **intervalo de confianza de la diferencia**, no porque un promedio quede 0,3 puntos por encima.

Los splits tampoco deberían hacerse al azar por chunks de la misma ley. Separaría familias de instrumentos, modificaciones o ventanas temporales cuando sea posible para impedir que train y test contengan casi el mismo artículo en versiones vecinas.

## Criterios de refutación y decisión

La propuesta debe poder perder. Sugiero registrar de antemano los siguientes criterios; los márgenes numéricos son **umbrales de producto propuestos**, no resultados científicos, y pueden ajustarse una vez en un pequeño piloto previo al test ciego.

### Refutación de “Jev/Laya sustituye al reranker”

Tomaría como referencia el mejor compacto entre Qwen3-0.6B, BGE-v2-m3 y Jina-v3.5. La sustitución solo se consideraría exitosa si el decision model resulta no inferior con un margen, por ejemplo, de **−2 puntos porcentuales en CEI y corrección jurídica**, y simultáneamente proporciona una mejora material como **≥30% de reducción de coste total o ≥25% de reducción de p95**.

La hipótesis quedaría refutada para Atenex si el intervalo del 95% muestra una pérdida mayor que el margen en evidencia/corrección; si el ahorro desaparece al medir top-100 real; o si solo resulta competitivo después de añadir tanta lógica y modelos auxiliares que ya no reduce coste ni latencia.

Una derrota particularmente clara sería que `LAYA-FT` o `JEV` tengan buen nDCG pero menor **Cobertura Completa** en preguntas con excepciones/remisiones. En derecho, eso mostraría que el modelo está optimizando relevancia aparente y no evidencia suficiente.

### Refutación de “Jev/Laya controla mejor una cascada”

La referencia sería `always-rerank`, es decir, usar siempre el mejor reranker compacto y todas las expansiones necesarias.

Propondría exigir que la cascada mantenga la corrección dentro de **−1 pp** y CEI dentro de **−2 pp**, mientras reduce como mínimo **25–30% del coste total** y **20% de p95**. Si la calidad es igual pero el ahorro es trivial, la cascada no justifica su complejidad.

Pero la comparación decisiva es contra el **controlador simple**. Si una regresión logística o boosted tree basada en score margin, ambigüedad temporal y remisiones pendientes obtiene la misma curva riesgo–coste que Laya/Jev, la hipótesis de que un “System One decision model” es necesario para Atenex queda refutada, aunque el modelo sea técnicamente capaz de hacer el routing.

También la refutaría una mala calibración: muchos casos jurídicamente incorrectos que el controlador clasifique como ruta barata con alta confianza son un fallo más grave que un pequeño empeoramiento del promedio.

### Refutación de “Jev/Laya es un buen teacher”

El mismo student entrenado con soft labels del decision model debería superar `S-hard` y competir con la destilación desde un teacher de reranking especializado.

Un criterio razonable sería exigir una mejora reproducible de **≥2 pp de CEI o corrección/citation F1**, sin degradar otra métrica primaria, o alcanzar la calidad del teacher alternativo con una reducción sustancial del coste de crear etiquetas.

La hipótesis quedaría refutada si las soft labels Jev/Laya no mejoran al student sobre el mismo conjunto de hard labels; si un reranker teacher obtiene una mejora mayor al mismo presupuesto; si el student aprende los errores temporales/excepciones del teacher; o si Laya/Jev no supera al propio student en el test gold antes de la destilación.

Esta última condición es esencial: **no destilaría a gran escala desde un teacher que todavía no haya demostrado ser teacher**.

## Recomendación y evidencia que falta

La primera inversión de Atenex no debería ser Jev, Laya ni siquiera un nuevo reranker. Debería ser el **gold set jurídico peruano versionado y el modelo de evidencia estructural**. La literatura de 2026 sugiere con bastante fuerza que versiones, dependencias entre artículos y procedencia no son detalles de postprocesamiento: son parte del problema de recuperación jurídica. SPIJ ofrece una fuente oficial relevante para construir esa capa, pero Atenex necesitará transformar la normativa en eventos/versiones y relaciones auditables. citeturn20academia32turn20academia33turn20search3

Después establecería una línea base realmente difícil de superar: recuperación híbrida, tratamiento temporal determinista, expansión de remisiones/excepciones y al menos Qwen3-Reranker-0.6B y BGE-reranker-v2-m3; añadiría Jina v3.5 al estudio cuando sus condiciones de licencia sean compatibles con el entorno experimental. No compararía una idea nueva únicamente contra “vector search + cosine”, porque en 2026 eso sería un baseline demasiado débil. citeturn21search0turn21search2turn20academia31

**Entre los modelos de decisión, probaría primero Laya como controlador de cascada**, no como sustituto del reranker. La razón no es que hoy tenga mejor accuracy probada —no la tiene en este dominio— sino que el experimento es falsable, local, reproducible y permite fine-tuning/calibración. Además, su propio repositorio deja claro que la especialización es donde aparece el valor. En paralelo debe competir contra un controlador tabular muy barato; si no lo supera, se abandona esta rama. citeturn19view1turn22search5

**Después probaría Jev como el mismo controlador**, usando exactamente las mismas observaciones y acciones. Su interfaz de probabilidades y umbrales encaja muy bien con routing y TypeSafe lo presenta explícitamente para decisiones embebidas en software; además, sus precios publicados hacen que la hipótesis económica sea interesante. Pero no usaría los multiplicadores comerciales de 193,6×/444,6× para decidir: mediría p50/p95 y coste real desde la infraestructura de Atenex. citeturn19view2turn17search12

**Solo si un controlador resulta bueno probaría el rol de “judge de aplicabilidad”** sobre los diez o veinte mejores candidatos. Esta tarea —“¿este pasaje es indispensable dadas estas condiciones, fecha y excepciones?”— explota mejor la naturaleza semántica de Jev/Laya que intentar desplazar a un reranker que ya fue entrenado específicamente para relevancia.

**El reemplazo completo del reranker vendría después.** Los modelos especializados actuales tienen evidencia mucho más directa sobre ranking; Qwen3 ofrece un baseline multilingüe 0,6 B abierto y Jina v3.5 combina listwise interaction, entrenamiento multi-dominio y destilación específicamente diseñada para reranking. citeturn21search0turn20academia31

**La destilación sería la última prueba**, una vez que exista evidencia de superioridad del teacher. Ahí sí puede ser valiosa: si Jev o un Laya jurídico aprende una noción de “aplicabilidad” que un reranker general no posee, millones de soft labels podrían trasladarla a un student barato. Pero, sin esa demostración previa, un teacher de reranking especializado es una referencia científicamente más sólida. citeturn20academia31

La principal evidencia faltante, a fecha del **18 de octubre de 2026**, es muy concreta. No encontré una evaluación independiente de **Jev sobre ranking jurídico**, ni una evaluación de **Laya sobre derecho peruano o español jurídico**, ni una comparación pública Jev/Laya contra Qwen3-Reranker, BGE-v2-m3 o Jina-v3.5 con el mismo pool de candidatos. Jev carece además, en el material público localizado, de pesos y detalle técnico suficiente para reproducir externamente sus claims de arquitectura/entrenamiento; Laya sí es reproducible, pero sus cifras relevantes siguen siendo principalmente del propio repositorio. citeturn19view3turn19view1

Falta también evidencia de **calibración en el dominio objetivo**. La probabilidad que interesa no es “0,92 en tickets de soporte”, sino algo como “cuando Atenex afirma con ≥0,95 de confianza que no hace falta expandir una remisión, ¿esa decisión falla realmente ≤5% —y cuánto en el subgrupo de preguntas temporales o con excepciones?”. TypeSafe publica mecanismos explícitos para usar probabilidades y umbrales, pero esa calibración debe validarse con datos de Atenex, no heredarse por marca. citeturn17search2turn17search6

Finalmente falta el activo que probablemente determinará más el éxito que la selección de modelo: un **benchmark peruano con evidencia indispensable, versiones, remisiones y excepciones adjudicadas por juristas**. LegalBench-RAG demuestra que es posible evaluar recuperación legal a nivel preciso; FiscalQA Pro demuestra la importancia de versionar; la literatura estructural de 2026 explica por qué un índice plano es insuficiente. Ninguno sustituye el gold set peruano. citeturn22search1turn20academia33turn20academia32

El veredicto final, por tanto, no es “Jev/Laya reemplazarán el reranker”. Es más específico: **Atenex tiene una hipótesis fuerte para usar un modelo de decisión rápido como plano de control de una arquitectura jurídica determinista y versionada; tiene una hipótesis interesante pero aún no demostrada para usarlo como judge de aplicabilidad; y una hipótesis actualmente débil para reemplazar de manera general a rerankers especializados o convertirse automáticamente en su mejor teacher**. La prueba decisiva no será un benchmark genérico de “accuracy”, sino conseguir **toda la evidencia jurídicamente indispensable de la versión correcta, citarla correctamente y hacerlo más barato y con mejor p95 sin aumentar el riesgo jurídico**.