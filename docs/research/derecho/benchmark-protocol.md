# Protocolo de benchmark jurídico de Atenex

Versión: **benchmark-protocol-v2** (2026-11-11). Versión anterior: v1 del 2026-10-18
(sha256 `bc45d096…`). Su texto se conserva debajo; solo cambian esta cabecera y el tiempo
verbal del primer párrafo.

Cambios de v2:

- **Modalidad de revisión real.** Los revisores GPT-6.1 `ultra` descritos abajo solo
  revisaron el piloto inicial, los lotes A01 y R01 (este último vía Codex). Los lotes
  R02–R12 y A02–A12 los revisaron Claude Sonnet 5.5 y Claude Haiku 5.5, calibrados en
  el lote reservado R01, con auditoría ciega de Claude Opus 5.5. La secuencia completa
  y sus autorizaciones están en `reviewer_modality_sequence` del ledger
  `execution-progress-v2.json`.
- **Resultados.** Hay resultados adjudicados de las etapas R y A en
  `review/pilot240-r-a-final-analysis-v2`. Siguen siendo de validación de ajuste y no
  de prueba reservada.

Fecha original: 2026-10-18. Estado original: **Planned** para gold adjudicado, runner y resultados.
El protocolo y 28 candidatos de desarrollo existían; en esa fecha no se había ejecutado Atenex contra
ellos ni se había declarado una puntuación de calidad jurídica.

El [plan completo de Atenex jurídico](../../plan-atenex-juridico.md) amplía este
protocolo: mantiene el piloto penal de 240 preguntas, propone una segunda versión
multimateria, concreta métricas de vacíos/discrepancias y el criterio estadístico de
mejora, e incorpora COLIEE 2026. Los tamaños propuestos no son datos ya anotados;
los ejemplos y preguntas de desarrollo nunca se promocionan a test ciego.

La revisión **AJ-plan-v2**, secciones 6–11, concreta las matrices experimentales,
CEI/CC con alternativas, citas de versión correcta, umbrales propuestos y el hito
intermedio de 600–1.000 preguntas. Para la ronda actual Mark autorizó dos revisores
GPT-6.1 `ultra`; sus etiquetas se identifican como `agent_reviewed`. El procedimiento
humano descrito abajo es la réplica independiente prevista, no un requisito que
bloquee pilotos automatizados ni una credencial atribuible a esos agentes.

## Qué queremos demostrar

¿Atenex mejora la recuperación de evidencia suficiente y la corrección de respuestas
sobre relaciones normativas complejas frente a baselines comparables, preservando
citas, excepciones, temporalidad y capacidad de abstenerse?

Evaluar tres componentes separadamente: recuperación, respuesta con evidencia gold
(contexto oráculo) y sistema completo. Así una respuesta errónea puede atribuirse a
evidencia ausente, selección deficiente, razonamiento o generación, en vez de
agrupar todo bajo un único grounding score.

## Benchmarks reales consultados

| Fuente primaria | Tarea / aporte reutilizable | Límite de transferencia |
|---|---|---|
| [ALCE, 2023](https://arxiv.org/abs/2305.14627) | Calidad de respuesta y citas; separar precisión de citas y cobertura del soporte | No comprueba vigencia ni interpretación legal peruana |
| [LegalBench-RAG, 2024](https://arxiv.org/abs/2408.10343) | 6.858 pares de consulta y spans; evaluación fina de recuperación | Sus cuatro conjuntos son principalmente contratos/privacidad; no normas peruanas |
| [ContractNLI, 2021](https://stanfordnlp.github.io/contract-nli/) | Implicación, contradicción o no mención con pasajes; 607 contratos, 17 hipótesis | Un contrato no representa todo el régimen de una disposición normativa |
| [COLIEE 2025, task 3](https://coliee.org/COLIEE2025/tasks/task3) y [task 4](https://coliee.org/COLIEE2025/tasks/task4) | Recuperación de artículos y entailment en preguntas de derecho civil japonés | Cambian idioma, jurisdicción y fuentes; adoptar estructura, no sus respuestas |
| [SARA, 2020](https://arxiv.org/abs/2005.05257) | Razonamiento sobre estatutos fiscales, condiciones y problemas numéricos | El derecho tributario estadounidense no es gold peruano |
| [Reasoning-Focused Legal Retrieval, 2025](https://arxiv.org/abs/2505.03970) | Bar Exam QA y Housing Statute QA; recuperación que requiere razonamiento | No basta convertir sus preguntas a castellano |
| [Legal RAG Bench, 2026](https://arxiv.org/abs/2603.01710) | 100 preguntas complejas y 4.876 pasajes de derecho penal de Victoria; descomposición de errores | Es particularmente afín al caso penal, pero no valida derecho peruano |
| [LegalCiteBench, 2026](https://arxiv.org/abs/2605.10186) | Recuperación/completado/corrección de citas judiciales, en configuración closed-book | No confundir memoria paramétrica de citas con RAG que recibe fuentes |
| [Asking For An Old Friend, 2026](https://arxiv.org/abs/2605.23497v2) | 312 pares alemanes con sensibilidad temporal; versiones antiguas y reformas | La favorabilidad penal y reglas transitorias locales necesitan anotación propia |
| [TIDE, 2026](https://arxiv.org/abs/2608.08512v3) | Resolver versión aplicable y rechazar fuentes oficiales fuera de fecha | Instrumentos aduaneros de Bangladesh, no benchmark peruano |
| [TimelyRAG / TimelyQABench, 2026](https://arxiv.org/abs/2609.11572v1) | Reformas que se superponen y conservan contenido semánticamente parecido | Ranking por tiempo no basta como juicio de aplicabilidad |

La búsqueda dirigida no identificó un gold público para **estas 95 fuentes y sus
ediciones**. Esto no demuestra que no exista ningún benchmark peruano. Se propone
un benchmark propio compatible con metodologías publicadas, no reclamar que toda
la tarea de citas o razonamiento legal sea nueva. Verificar licencias antes de
redistribuir datasets externos; esta entrega no los copia.

## Unidad y alcance del gold

Cada pregunta debe congelar: hechos conocidos, fecha de los hechos si aplica,
fecha de consulta, territorio, materia, etapa procesal, snapshot de fuentes y
pregunta concreta. Separar dos tracks:

- **Documental cerrado:** «según la edición/fallo aportado». Evalúa comprensión de
  ese snapshot, sin afirmar que representa todo el derecho vigente.
- **Aplicabilidad jurídica:** exige historia normativa, efectos de sentencias,
  transitorios y hechos suficientes. No se habilita hasta completar esas fuentes.

Las semillas actuales pertenecen al primero o a casos explícitos de insuficiencia.
`fact_date: null` indica que no se estableció una fecha de hechos; no debe
convertirse automáticamente en «hoy». El corte editorial de un PDF tampoco es
fecha de entrada en vigor de todas sus disposiciones.

## Diseño del conjunto

Piloto propuesto: **240 preguntas nuevas**, 30 por familia, con al menos 150 de
materia penal/procesal penal o su cruce constitucional. Las restantes son controles
de otras materias. Los 28 ejemplos actuales son candidatos de desarrollo aparte;
no cuentan como gold ni como test reservado.

| Familia | Ejemplo de dificultad |
|---|---|
| Identidad, cita y definición | Ley vs reglamento; número original vs TUO; término definido con alcance |
| Regla y excepción | Condición que impide aplicar la regla general |
| Condiciones conjuntas/disyuntas | Pena, elementos de convicción y peligro procesal; «y» no equivale a «o» |
| Referencias de varios pasos | A remite a B; B preserva protección de C; recuperar el conjunto completo |
| Temporalidad | Hecho anterior, reforma posterior, favorabilidad o transitorio |
| Autoridad y función documental | Fallo vs voto singular, manual vs norma, argumento de parte vs decisión |
| Procedimiento y cantidades | Etapa, órgano, plazo, requisito y efecto de incumplimiento |
| Abstención y robustez | Falta de hechos/fuente, OCR vacío, cita inventada, distractor casi idéntico |

Crear pares mínimos cambiando un solo hecho decisivo: poder expreso presente/ausente,
fecha antes/después, requisito satisfecho/no satisfecho, inciso aplicable/no aplicable.
Conservar el mismo grupo en el mismo split. Las familias se pueden etiquetar en varias
dimensiones, pero cada caso tiene una familia primaria para evitar doble conteo.

Propuesta de división: aproximadamente 60 % desarrollo, 20 % calibración y 20 % test.
La unidad de división es el grupo de normas relacionadas, versiones y casos
parafraseados, no la fila aleatoria. Detectar componentes de referencia demasiado
grandes; documentar puentes compartidos y medir por separado generalización a normas
nuevas y a hechos nuevos sobre normas conocidas. No prometer aislamiento total si
la Constitución o el CPP conectan la mayoría del corpus.

El test lo conserva el equipo revisor; no usar respuestas ni fallos del test para
ajustar prompts. Las semillas publicadas aquí y sus paráfrasis pertenecen siempre
al desarrollo. Registrar todo cambio del gold con versión, motivo y adjudicación.

## Anotación y adjudicación

Dos revisores con conocimiento jurídico anotan independientemente: respuesta,
afirmaciones obligatorias, errores materiales, evidencia mínima suficiente,
alternativas válidas, versión y condiciones. Un tercero resuelve discrepancias.
Registrar acuerdo antes de adjudicar, categorías de desacuerdo y razones de cambio.
Un LLM puede proponer preguntas o detectar anomalías; no es el único autor ni juez
del gold. La dificultad debe provenir de las fuentes, no de redacción engañosa.

Cada conjunto suficiente de evidencia es una **alternativa completa**. Si A+B o C+D
permiten justificar la respuesta, almacenar ambos conjuntos; no exigir cuatro
pasajes cuando bastan dos, ni premiar encontrar uno solo. Para citas, distinguir
localización, respaldo del claim y aplicabilidad al caso.

Contrato mínimo de un caso:

```json
{
  "id": "PE-GOLD-...",
  "snapshot_id": "sha256:...",
  "family_group": "norma-version-casos-relacionados",
  "track": "documental_cerrado",
  "facts": {},
  "fact_date": null,
  "question": "...",
  "answerability": "answerable|missing_source|missing_facts|ambiguous",
  "required_claims": [{"id": "c1", "text": "...", "material": true}],
  "forbidden_claims": ["..."],
  "sufficient_evidence_sets": [["span-a", "span-b"], ["span-c"]],
  "reviewers": [],
  "adjudication": null
}
```

Este es el contrato objetivo, no el schema final del runner. El JSON semilla usa
`expected_answer_candidate`, `reasoning_obligations` y revisión **Planned** para
impedir confundirlo con anotación experta.

## Métricas

| Etapa | Medida y denominador |
|---|---|
| Retrieval | Recall@k sobre IDs de pasajes relevantes adjudicados, no palabras encontradas |
| Retrieval fino | Precisión/recall de spans por caracteres sobre misma fuente y versión; unión de intervalos para no contar solapamientos dos veces |
| Ranking | MRR del primer resultado relevante; nDCG con qrels por resultado y escala de relevancia congelada |
| Evidencia conjunta | Porcentaje de preguntas en que algún conjunto suficiente completo aparece dentro del presupuesto de contexto |
| Respuesta | Exactitud de conclusión y recall de afirmaciones materiales, con evaluación humana de equivalencia y condiciones |
| Citas | Precisión: enlaces claim→span que realmente respaldan el claim / enlaces evaluados; cobertura: claims materiales suficientemente citados / claims materiales |
| Aplicabilidad | Exactitud de instrumento, versión, ámbito, condición y rol de fuente; error de vigencia se registra aunque el texto citado exista |
| Abstención | Precision/recall de insuficiencia y exactitud sobre casos respondibles; abstenerse siempre no obtiene buen resultado |
| Recursos | Tiempo de ingesta, disco, RAM/VRAM pico, tokens, latencia p50/p95 y costo si aplica |

Reportar por familia y dominio, macro-promedios y distribuciones; no ocultar una
excepción omitida con un promedio alto. Los casos con gold ambiguo se adjudican o
se excluyen explicando cuántos, antes de comparar. Una respuesta sin citas puede
acertar la conclusión, pero no obtiene crédito en cobertura de citas.

No usar sin cambios los scorers actuales de `backend/atenex_nova/evaluation/`:
AnswerScorer elimina tokens de hasta dos caracteres y números; por tanto elimina
«no» y distingue mal plazos o edades. Su soporte es overlap con cualquier evidencia,
no entailment contra la cita concreta. RetrievalScorer mide keywords; su MRR depende
del orden de keywords. Estas señales pueden servir para regresión interna, no como
medida científica de corrección jurídica. Ver [diagnóstico reproducido](scorer-diagnostic.json).

## Baselines, controles y ablaciones

Con el mismo corpus, generador, prompt de respuesta y presupuesto de contexto:

1. LLM sin recuperación, como control de conocimiento paramétrico.
2. BM25 por disposición.
3. Dense por disposición.
4. Hybrid/RRF.
5. Hybrid + reranker.
6. Atenex + selección temporal y referencias explícitas.
7. Extensión proposicional/iterativa, solo después de fijar el anterior.
8. Contexto gold para medir el límite de generación con evidencia correcta.

Long-context es un comparador adicional en subconjuntos que caben, con el mismo
acceso a citas y sin truncación silenciosa. GraphRAG/ToPG requieren implementaciones
identificadas y costos de ingesta incluidos; no llamar al proxy implementación oficial.
Comparaciones con productos externos quedan fuera de esta primera ejecución.

Ablaciones: quitar reranker, quitar temporalidad, quitar expansión de referencias,
quitar memoria derivada, quitar verificación. Cambiar una variable por experimento.
Fijar versión/modelo/configuración; registrar warm/cold cache y hardware. Repetir
generación al menos tres veces si hay variabilidad; bootstrap pareado por grupo
de preguntas al 95 %, tamaño de efecto y análisis cualitativo de errores.

## Artefactos y ejecución disponible ahora

- [corpus-audit.json](corpus-audit.json): inventario, hashes y límites por documento.
- [seed-cases.json](seed-cases.json): 28 candidatos, 23 unidades de evidencia con
  hashes, páginas PDF, extracción y offsets exactos. Incluye 12 casos iniciales
  penales y casos transversales; es un smoke de diseño, no cobertura representativa.
- `scripts/verify_legal_seed.py`: verifica procedencia y anclas; **no puntúa respuestas**.

Desde la raíz del repo:

```bash
python3 scripts/audit_research_corpus.py \
  --corpus '/mnt/ssd/Investigación en Derecho/Documentos' \
  --output docs/research/derecho/corpus-audit.json
python3 scripts/verify_legal_seed.py \
  --corpus '/mnt/ssd/Investigación en Derecho/Documentos' \
  --dataset docs/research/derecho/seed-cases.json
```

La extracción de semillas usa `pdftotext -raw`; los offsets no son los del TXT
original del corpus. Se guarda versión Poppler y hash del texto extraído; un cambio
del extractor requiere revisión de anclas. No normalizar y reutilizar offsets viejos.

Release del benchmark: solo después de extracción revisada, adjudicación, splits
congelados y runner comprobado. Release de una mejora Atenex: además requiere
comparación controlada y evidencia de ganancia, sin degradación material oculta.
Los umbrales de producto se acordarán antes del test; no se inventan aquí como
resultados validados.
