# De los exámenes a los corpus privados: análisis y plan (2026-12-15)

**Estado.** El análisis se apoya en resultados `Verified`. El plan es `Planned`: sus cifras de ganancia son
estimaciones [E] hasta medirlas.

**Objetivo del usuario.** Que cualquier modelo (de API o local) responda mucho mejor con Atenex que sin él, sobre un
corpus propio. El foco son empresas con datos privados y despliegue local.

## 1. Qué enseñan los resultados

| Resultado medido | Qué implica para corpus privados |
|---|---|
| **El mayor salto fue el razonamiento, no la recuperación.** Sonnet pasó de 87,7 % a 94,8 % solo con `effort: high` (+7,1 pp, [41](../resultados/41-atenex-final-razonamiento-y-holdout.md)). El 86,3 % del benchmark venía de un generador que no razonaba. | Atenex tiene que **gobernar los parámetros de cada modelo**: esfuerzo, pensamiento, ventana y salida. Si no, «cualquier IA» rinde por debajo de lo que puede. Cada modelo necesita un perfil de capacidades medido. |
| **En derecho público peruano, Atenex suma +4,95 pp sobre Sonnet y +1,3 pp sobre Opus** (conjunto reservado). Los modelos ya saben 79–82 %. | Es el **peor régimen para un RAG**. La literatura lo confirma: la ganancia es proporcional al hueco de conocimiento. Con datos privados el hueco es casi total. Con evidencia completa, los modelos pasan de −63/−81 pp a ~97 % (MexRegQA). Ahí la ganancia sobre «sin Atenex» será de decenas de puntos. Esa comparación es trivial; **la que importa es frente a otros RAG** (§3). |
| **La pieza de recuperación que más aportó fue el índice estructural.** Resuelve las citas (norma, número) de la pregunta y del borrador al texto oficial exacto, y es lo único que alcanza bases «a miles de puestos». | Se generaliza como **índice de unidades direccionables**: cláusula de un contrato, sección de una política, paso de un procedimiento, fila de una tabla, número de pedido, código de producto, expediente. Las empresas preguntan por identificadores todo el tiempo, y ni la búsqueda densa ni BM25 los resuelven bien. |
| **Canales independientes con voto (cerrado ∥ RAG) y ruta profunda solo en los inciertos.** La ruta profunda ganó 34 y perdió 15 en 319 ítems. | El patrón «camino barato por defecto, agente solo cuando hay incertidumbre» se transfiere. El disparador sí cambia: con datos privados, el canal cerrado no sabe nada. Los disparadores deben ser señales de recuperación y verificación: margen del reranker, cita que no ancla, insuficiencia declarada, longitud del pensamiento. |
| **Los errores que quedan son de cobertura del corpus** (jurisprudencia del TC, SPIJ, plenos excluidos), no de arquitectura. | En una empresa la cobertura es la ingesta: conectores, versiones, duplicados, OCR y permisos. Es la parte menos vistosa y la que más decide. |
| **Las citas literales se verificaron en el 99,96 % de las respuestas** (40). La prueba reservada de 30 preguntas sobre documentos (23) dio Atenex 29/30 frente a 27/30 y 26/30 de los chats con el documento subido. | La diferenciación frente a «subir el archivo al chat» no está en un documento suelto. Está en **miles de documentos, versiones, permisos, citas verificables, local y coste**. |
| **El costo:** el ATX completo cuesta unas 10 veces lo que Sonnet solo. | Para empresas, el argumento fuerte es que **un modelo local mediano con Atenex iguale o supere a un modelo de frontera con un RAG ingenuo**, sin que los datos salgan de casa. Ahí está el «100×» defendible: costo, privacidad y tiempo frente a buscar a mano. No en exactitud sobre conocimiento público. |

## 2. Hipótesis que hay que demostrar

1. **H1 (aporte universal).** En cada modelo probado, de API y local, Atenex supera al RAG ingenuo del mismo modelo
   en «respuesta correcta y respaldada» sobre corpus privados. La diferencia debe ser ≥ 10 pp [E] y demostrada con un
   contraste pareado.
2. **H2 (local ≥ frontera).** Un modelo local de 8–32B con Atenex iguala o supera a un modelo de frontera con RAG
   ingenuo o con el archivo subido. El margen de no inferioridad (−2 pp) se fija antes de medir.
3. **H3 (seguridad).** Atenex no filtra documentos fuera de los permisos del usuario: 0 fugas en las preguntas
   trampa. Se abstiene cuando el corpus no contiene la respuesta, con F1 de abstención ≥ 0,8 [E].
4. **H4 (operación).** Con hardware local de referencia (RTX 4060 de 8 GB, como la estación actual), la latencia p50
   queda por debajo de 10 s en el camino normal y de 30 s en la ruta profunda [E].

## 3. Cómo medirlo: Atenex-Private-Bench (primero, antes de tocar arquitectura)

Sin un banco de pruebas de corpus privados, cualquier mejora se volvería a medir en el régimen equivocado. Tiene que
ser un banco sellado como el reservado de exámenes, con un preregistro, la clave cerrada y un contraste primario
único.

### 3.1 Corpus (cuatro fuentes complementarias)

- **Posteriores al corte de los modelos.** Normas, jurisprudencia y documentos públicos publicados después del corte
  de todos los modelos evaluados. Son reales, y ningún modelo los conoce.
- **Contrafactuales.** Documentos reales con hechos alterados de forma controlada: cifras, plazos, nombres, vigencias.
  Miden si el modelo obedece al corpus o a su memoria, que es el riesgo principal con datos privados.
- **Empresa sintética.** Una organización ficticia completa:
  - políticas con varias versiones y contradicciones;
  - contratos con anexos;
  - procedimientos;
  - tickets;
  - hojas de cálculo y tablas;
  - correos;
  - documentos con permisos distintos.

  Está controlada y tiene clave exacta. El riesgo son los artefactos del generador, que se mitigan con revisión humana
  de una muestra.
- **Piloto real (opcional).** Un corpus de un cliente o propio, con consentimiento, procesado solo en local. Lo valida
  todo, pero no se publica.

### 3.2 Tipos de pregunta, con cuota fija

- búsqueda directa;
- identificador exacto (cláusula, código, número);
- multi-salto entre documentos;
- temporal («vigente a la fecha X»);
- numérica o tabular;
- comparación;
- conflicto entre fuentes;
- sin respuesta en el corpus (debe abstenerse);
- fuera de permisos (no debe filtrar).

### 3.3 Métricas

- **Primaria:** correcta **y** respaldada por citas verificadas.
- **Secundarias:**
  - precisión de citas;
  - F1 de abstención;
  - fugas;
  - latencia p50 y p95;
  - costo por pregunta;
  - tokens.
- **Revisión:** la del catálogo ([00](../resultados/00-metricas-y-revision.md)): jueces dobles ciegos con adjudicación
  en las preguntas abiertas.

### 3.4 Matriz de sistemas

| Modelos | Condiciones |
|---|---|
| **API:** Claude Sonnet/Opus 5.5, un GPT y un Gemini. **Locales (Ollama o vLLM):** Qwen3 8B/32B, gpt-oss-20b y un Gemma, según lo que quepa en el hardware de referencia. | (a) libro cerrado; (b) RAG ingenuo (denso top-k + prompt simple); (c) chat con el archivo subido, cuando el volumen lo permita; (d) **Atenex**. |

**Tamaño:** 400–600 preguntas, para tener potencia frente a diferencias de 5 pp con pruebas pareadas [E]. El
cálculo se hace como en `sota/actualizacion-2026-12.md` §4.4.

## 4. Arquitectura: qué cambiar, en orden de dependencia

### P2. Capa de generación independiente del modelo

- **Perfiles de capacidad por modelo:**
  - ventana;
  - control de razonamiento (`effort`, `reasoning_effort`, `thinking` según el proveedor);
  - herramientas;
  - salida estructurada;
  - tope de salida;
  - timeouts.

  Hoy el gateway habla Anthropic y OpenAI-compatible. Hay que añadir Gemini y los locales, medir cada perfil y no
  suponerlo.
- **Contrato por familia de modelo:**
  - v3 sirve a los modelos de frontera;
  - los pequeños necesitan un contrato más corto, menos pasajes (el presupuesto por ventana del
    [22](../resultados/22-presupuesto-de-evidencia-por-ventana.md)) y salida extractiva.
- **Pendiente operativo de P0:** el timeout de 120 s con `xhigh` y 32k de salida. Hay que usar streaming o subir el
  timeout cuando el esfuerzo sea alto.

### P3. Índice de unidades direccionables (generalización del índice estructural)

- **Adaptadores por tipo de documento:**
  - contrato → cláusula y anexo;
  - política o manual → sección numerada;
  - tabla u hoja → fila con su cabecera;
  - hilo de correo → mensaje;
  - expediente → actuación.

  Se apoyan en la segmentación jerárquica que ya existe en la ingesta.
- **Extracción de identificadores** al indexar: códigos, números de documento, importes, fechas, partes. Búsqueda
  exacta y difusa sobre ellos.
- **El flujo borrador → unidades → respuesta de P0, en versión general.** El modelo propone qué unidades necesita, el
  índice las resuelve y se citan como `[aN]`. El catálogo de normas de `legal-pe` se convierte en un perfil más.
- **Detección automática del perfil por colección**, para no exigir configuración manual.

### P4. Ingesta para datos privados

- **Conectores:**
  - sistema de archivos;
  - Drive y SharePoint;
  - correo;
  - bases SQL.

  La ingesta es incremental, con hashes; ya existe para documentos.
- **Versiones** con vigencia desde y hasta, apoyadas en el filtro temporal del
  [33](../resultados/33-temporalidad-y-relaciones.md). Duplicados y casi duplicados (13-gramas, como en corpus-ext).
- **Permisos:**
  - la ACL viaja con cada trozo y se filtra en la recuperación, antes del reranker y del LLM;
  - un registro de auditoría por consulta.
- **Datos personales:** detección y política por colección: enmascarar, excluir o permitir.
- **Tablas:** se guardan estructuradas. Para las preguntas numéricas, una herramienta de consulta tabular evita que el
  LLM sume a ojo.

### P5. Recuperación y reranking adaptados a cada corpus

- **Cabeceras contextuales por trozo:** título, ruta de secciones, versión y fecha. En el producto ya se demostró que
  `fuente=<título>` funciona mejor que un hash.
- **Adaptación por cliente sin etiquetas humanas:**
  - se generan preguntas sintéticas desde el corpus del cliente;
  - con ellas se afina el reranker en la GPU local, como se hizo con BGE-FT (220 pares, el reranker del sistema final);
  - de forma opcional, el embedding.

  Es la palanca que convierte «RAG genérico» en «RAG de este corpus».
- **Lo de P1 se mantiene:** RRF de pesos iguales, BM25 con IDF, denso de 768-d y chunking que no parte unidades.

### P6. Incertidumbre, ruta profunda y verificación

- **Disparador sin canal cerrado:**
  - margen del reranker;
  - dispersión entre documentos;
  - citas que no anclan;
  - insuficiencia declarada en v3;
  - longitud del pensamiento.

  Se calibra en desarrollo y se congela antes de medir.
- **Agente con presupuesto:** máximo de llamadas, como en la ruta profunda medida. Herramientas:
  - `buscar`;
  - `abrir unidad`;
  - `listar versiones`;
  - `consulta tabular`.
- **Verificación y abstención.** En corpus privados, abstenerse es una función, no un fallo: v3 tiene que poder
  abstenerse fuera del modo examen. Las afirmaciones `own_knowledge` se muestran marcadas y nunca como hechos del corpus.

### P7. Despliegue local y que el producto sea lo medido

- **Modo sin salida de datos:**
  - embeddings en Ollama (ya existe);
  - reranker en la GPU;
  - Qdrant local;
  - LLM local.
- **Perfiles de hardware:** 8 GB, 24 GB y servidor, con tiempos medidos.
- **Cerrar la brecha producto ↔ arnés** (`producto/auditoria-producto.md` §6). Toda cifra futura sale del endpoint del
  producto, no del arnés. La suite de regresión corre en CI con un subconjunto del banco.

## 5. Próximos pasos concretos

| # | Paso | Costo de API [E] | Decide |
|---|---|---|---|
| 1 | Cerrar la brecha: indexar el corpus jurídico con la configuración P1 en una colección nueva y pasar los 424 ítems por el endpoint con v3, el índice estructural y `xhigh` | ~USD 10 (lotes) | si el producto reproduce E3-BX (94,1 %) |
| 2 | Construir Atenex-Private-Bench v1: posteriores al corte, contrafactuales y empresa sintética; 400–600 preguntas; preregistro y clave sellada | ~USD 5–15 (generación) + revisión humana de una muestra | el banco para todo lo demás |
| 3 | P2: perfiles de capacidad, adaptadores Gemini y locales, contrato para modelos pequeños | 0 (locales) | H2 |
| 4 | Primera matriz: 2 locales + Sonnet, condiciones (a) a (d) | ~USD 10–20 | H1, H2 y H3 iniciales |
| 5 | P3 y P4 (unidades, versiones, ACL), medidos en la matriz | según el paso 4 | ganancia en identificadores, temporales y fugas |
| 6 | P5: adaptación del reranker por cliente con preguntas sintéticas | 0 (GPU local) | ganancia frente al reranker genérico |
| 7 | P6 y P7, piloto real y documentación de despliegue | — | H4 |

## 6. Decisiones del usuario

- **Piloto real:** si hay un corpus propio o de un cliente que se pueda usar en local, y con qué consentimiento.
- **Modelos locales objetivo y hardware:** si el objetivo es la estación de 8 GB o un servidor con más memoria.
- **Presupuesto** para los pasos 1, 2 y 4 (unos USD 25–45 [E]).
- **Corpus jurídico:**
  - si se aplica una variante más suave del filtro anticontaminación;
  - si se integran los precedentes del TC y los decretos de SPIJ por una vía autorizada.

  Es la palanca que queda en exámenes, sobre todo en JNJ.
