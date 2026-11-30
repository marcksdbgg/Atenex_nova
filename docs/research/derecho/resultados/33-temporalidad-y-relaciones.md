# Filtro temporal conservador y resolución de relaciones entre normas en E0

**Pregunta.** ¿Puede el sistema elegir el evento que gobierna un caso y descartar versiones de normas no aplicables
en la fecha, y resolver las remisiones entre normas, con los metadatos disponibles? ¿Cambia eso la cobertura de
evidencia o la calidad de las respuestas?
**Estado.** Implemented (módulo temporal y resolución de relaciones); mediciones Verified. Filtro temporal real sobre
el corpus: no disponible por falta de datos (impedimento medido).
**Fecha.** 2026-10-18/19 (metadatos documentales, registro y paquetes TIME/FULL), 2026-11-12 (módulo v2 y
cobertura), 2026-11-13 (comparación a nivel de respuesta e impedimentos).

Tablas en formato máquina: [`data/33-temporalidad-y-relaciones.json`](data/33-temporalidad-y-relaciones.json).

## Diseño / datos

- **Generación documental E0.** 976 pasajes (943 ventanas de 4 PDF + 33 anclas revisadas), 13 ids de versión,
  15 relaciones entre normas (6 sin destino resuelto al inicio). Instantánea `e0-3a395340…`.
- **Metadatos temporales documentales.** 15 hechos temporales de las 4 fuentes originales (de 21 propuestos), 30
  unidades de prueba, 25 ubicaciones de sujeto, 80 intersecciones exactas. Registro temporal: 25 grupos.
- **Preguntas.** 24 preguntas E0 de desarrollo (18 respondibles, 6 insuficientes); de ellas 4 traen una fecha de
  hechos completa (día ISO), 2 entre las respondibles. Además, las 36 preguntas de ajuste del piloto 240 en cuatro
  brazos de recuperación.
- **Configuraciones.** Selladas: E0-LINKS, E0-TIME, E0-FULL (anotación temporal documental, sin evento ni filtro).
  Nuevas: E0-TIME-v2 (evento gobernante + filtro conservador), E0-FULL-v2 (ídem + relaciones resueltas),
  E0-LINKS-v2 (relaciones resueltas). Diagnósticos y ablaciones: solo relaciones, solo temporal, fecha de hechos
  ingenua (`NAIVE-FACT`), todos los eventos (`ALL-EVENTS`).
- **Comparación a nivel de respuesta (M5).** Solo los pares (caso, configuración) cuyo prompt v2 difiere del sellado
  v1: E0-LINKS 12, E0-TIME 4, E0-FULL 4 (20 pares). Los otros 52 pares tienen prompt idéntico byte a byte y heredan
  el resultado sellado.

## Sistemas, herramientas y configuraciones

| id | Herramienta o modelo y versión | Parámetros clave | Hardware |
|---|---|---|---|
| Módulo temporal | `backend/atenex_nova/legal_evidence/domain/temporal_resolution.py` | `select_governing_event` (fecha de hechos ISO completa como evento primario; parcial, ausente o en conflicto → desconocido y sin filtro); `decide_passage` (intervalo semiabierto; elimina solo si el intervalo está autorizado, completo, con régimen conocido y excluye todo evento candidato; disposiciones transitorias nunca se eliminan) | CPU |
| Empaquetador temporal sellado | `scripts/pack_legal_e0_temporal.py`, `legal_temporal_context.py` | anotación JSON «CONTEXTO TEMPORAL» dentro del presupuesto de 3 000 tokens; `hard_legal_filter_active=False` | CPU |
| Resolución de relaciones | revisión documental de los 6 destinos pendientes | contra la edición oficial MINJUS (dic. 2024) y textos de la generación | — |
| Generador (M5) | `qwen3:8b` (digest `500a1f06…`) | `num_ctx 8192`, `num_predict 768`, `temperature 0.2`, semilla 418, instrucción E0 sellada | RTX 4060 |
| Revisores (M5) | dos subagentes Claude Code (a `claude-opus-5-5`, b Sonnet) | ciegos, mezclados | — |

## Métricas

- **CEI / CC.** Cobertura de intervalos de evidencia requerida en el paquete: fracción de unidades requeridas
  cubiertas de la mejor alternativa (CEI) y cadena completa (CC); solo preguntas respondibles.
- **Pasajes eliminados / marcados.** Candidatos que el filtro quita o solo marca con un motivo.
- **Unidades requeridas eliminadas por el filtro.** Unidades de referencia que el filtro quita (pérdida medida).
- **Criterio completo (M5).** Respaldada y correcta (`overall_supported_correct`), por acuerdo de ambos revisores.
- **Impedimento.** Pasajes con límite de vigencia respaldado por procedencia; grupos del registro que autorizan un
  filtro duro; preguntas con fecha de hechos completa.

## Verificación

- Configuraciones selladas reproducidas byte a byte: 24/24 paquetes en E0-LINKS, E0-TIME y E0-FULL; scripts
  sellados idénticos a sus copias congeladas.
- Pruebas: 46 de `test_legal_temporal_resolution.py` y 18 de `test_legal_temporal_v2.py`.
- Metadatos documentales: revisión independiente de 3 178 condiciones, 48 citas, los 976 pasajes y 9 páginas
  visuales; reauditoría que cerró dos fallos del compilador (20 sondas, 17 rechazos). Paquetes TIME/FULL: auditoría
  independiente reprodujo las 48 filas byte a byte.
- M5: preregistrado (`aj03-aj07-closure-v2/preregistration.md`); dos revisores independientes, sin desacuerdos en la
  primaria.
- Revisión jurídica independiente de las relaciones resueltas: Planned. Sin revisión humana.

## Resultados

### Impedimento: datos disponibles para un filtro temporal

| Comprobación | n | Resultado |
|---|---:|---|
| Pasajes con límite de vigencia respaldado por procedencia | 976 | 0 |
| Grupos del registro con fecha de fin | 25 | 0 |
| Grupos del registro que autorizan filtro duro | 25 | 0 |
| Grupos con candidato a inicio formal | 25 | 14 |
| Aplicabilidad al caso conocida | 25 | 0 (todas `unknown`) |
| Preguntas E0 con fecha de hechos completa | 24 | 4 |
| Preguntas de ajuste del piloto con fecha de hechos | 36 | 0 |
| Documentos del manifiesto v3 que certifican derecho vigente | 96 | 0 |

Señales en el texto de los 976 pasajes: 295 notas de modificación, 12 de derogación, 11 cláusulas de entrada en
vigor, 6 encabezados transitorios. Fuente: `aj03-aj07-closure-v2/tables/aj05-impediments.json`,
`aj05-closure-v1/status.json`.

### Resolución de relaciones pendientes

| Estado | n de 6 | Relaciones |
|---|---:|---|
| Resueltas a un pasaje de la generación | 3 | A-N01, A-R02-268, A-R04 |
| Localizadas fuera de la generación | 2 | A-R02-283, A-R02-284 (texto solo en la edición MINJUS-CPP-2024, no incluida) |
| Sin resolver (falta la fuente) | 1 | A-N02 (decreto supremo del calendario de vigilancia electrónica, no adquirido) |

### Cobertura de evidencia en E0 (18 respondibles; 2 con fecha de hechos)

| Configuración | CEI | CC | CC con fecha (2) | Paquetes idénticos al sellado | Eventos seleccionados | Eliminados | Marcados | Unidades requeridas eliminadas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E0-LINKS | 0,634 | 6/18 | 0/2 | — | — | — | — | — |
| E0-TIME | 0,380 | 3/18 | 0/2 | — | — | — | — | — |
| E0-FULL | 0,384 | 2/18 | 0/2 | — | — | — | — | — |
| E0-LINKS-v2 | 0,657 | 8/18 | 0/2 | 12/24 | 0 | 0 | 0 | 0 |
| E0-TIME-v2 | 0,380 | 3/18 | 0/2 | 23/24 | 4 | 0 | 204 | 0 |
| E0-FULL-v2 | 0,370 | 2/18 | 0/2 | 21/24 | 4 | 0 | 222 | 0 |
| E0-TIME-v2-ABL-NAIVE-FACT | 0,352 | 3/18 | 0/2 | 21/24 | 4 | 33 | 171 | 4 |
| E0-FULL-v2-ABL-NAIVE-FACT | 0,343 | 2/18 | 0/2 | 20/24 | 4 | 42 | 180 | 4 |
| E0-TIME-v2-ABL-ALL-EVENTS | 0,380 | 3/18 | 0/2 | 22/24 | 4 | 13 | 191 | 0 |
| E0-FULL-v2-ABL-ALL-EVENTS | 0,370 | 2/18 | 0/2 | 20/24 | 4 | 18 | 204 | 0 |

E0-LINKS-v2 gana 2 cadenas completas (A-001, B-001) y pierde unidades en A-008 y B-011 sin cambiar su CC. En E0-FULL-v2
el caso B-005 baja de CEI 0,25 a 0. Fuente: `aj05-closure-v1/coverage/comparison-table.md`,
`comparison-summary.json`.

### Cobertura en las 36 preguntas de ajuste del piloto 240 (30 respondibles)

| Brazo | Evento gobernante | Pasajes eliminados | CEI base = v2 | CC base = v2 |
|---|---|---:|---:|---:|
| E0-BM25 | desconocido 36/36 | 0 | 0,586 | 13/30 |
| E0-DENSE | desconocido 36/36 | 0 | 0,670 | 15/30 |
| E0-HYBRID | desconocido 36/36 | 0 | 0,674 | 15/30 |
| E0-HYBRID-BGE | desconocido 36/36 | 0 | 0,733 | 17/30 |

Con `E0-HYBRID-BGE`, las preguntas que nombran el artículo o la norma cubren 0,871 (CC 12/14) y las que no, 0,612
(CC 5/16). Fuente: `aj05-closure-v1/coverage/pilot-tuning36-coverage-v2.json`.

### Nivel de respuesta: configuraciones v2 frente a v1 (M5)

| Configuración | Pares con prompt distinto | Criterio completo v1 | Criterio completo v2 |
|---|---:|---:|---:|
| E0-LINKS | 12 | 0/12 | 0/12 |
| E0-TIME | 4 | 0/4 | 0/4 |
| E0-FULL | 4 | 0/4 | 0/4 |
| **Total** | **20** | **0/20** | **0/20** |

Acuerdo entre revisores antes de adjudicar: 40/40 en la primaria, 35/40 en conclusión correcta y en error material,
34/40 en soporte completo. Componentes por revisor, sin adjudicar: conclusión correcta en E0-LINKS 10 → 8 (revisor a)
y 11 → 11 (revisor b). Fuente: `aj03-aj07-closure-v2/tables/m3-m5.json`.

### Tratamientos temporales sellados a nivel de respuesta (E0, `qwen3:8b`, 3 repeticiones)

| Brazo | Criterio completo (54 resp.) | Conclusión correcta | Error material | Soporte completo |
|---|---:|---:|---:|---:|
| E0-LINKS | 0/54 | 37/54 | 28/54 | 1/54 |
| E0-TIME | 0/54 | 22/54 | 26/54 | 8/54 |
| E0-FULL | 0/54 | 28/54 | 24/54 | 6/54 |

Fuente: `e0-cpp268-qwen-responses-v3/summary-v4.json` (detalle de todos los brazos en
`32-baselines-e0-y-dev28.md`).

## Lectura

- Con los metadatos actuales el filtro temporal conservador no elimina ningún pasaje: ninguna norma tiene vigencia
  respaldada por procedencia ni fecha de fin, y ningún grupo del registro autoriza filtrar.
- Las ablaciones muestran el riesgo de filtrar sin esos datos: usar la fecha de hechos de forma ingenua elimina 4
  unidades requeridas y baja la cobertura; la política conservadora no elimina ninguna.
- Resolver relaciones sí ayuda a la evidencia: E0-LINKS-v2 sube las cadenas completas de 6/18 a 8/18.
- Nada de esto cambia la calidad de respuesta medida: 0/20 frente a 0/20 en los pares con prompt distinto, y los
  brazos temporales sellados no superan a los demás (0/54).

## Límites

- No hay filtro temporal real hasta disponer de un registro revisado con intervalos de vigencia (`valid_to`),
  régimen y autorización de filtro; la ruta de eliminación solo se ejerce en pruebas unitarias y ablaciones.
- 3 relaciones requieren fuentes que no están en la generación (una sin adquirir).
- 24 preguntas de desarrollo conocidas, solo 2 respondibles con fecha de hechos; una semilla en M5; revisores de la
  misma familia; sin revisión jurídica de relaciones ni de vigencias.
- La anotación temporal consume el mismo presupuesto de 3 000 tokens que la evidencia.

## Procedencia

Raíz: `/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/`.

- `aj05-closure-v1/` — `freeze.json` sha256 `5d7db3b6d90db1ce8f3e6114eeb86d95fca39482518b007c766996cab0cadab8`;
  `status.json`; `coverage/comparison-table.md`, `comparison-summary.json`, `e0-coverage-v2.json`,
  `pilot-tuning36-coverage-v2.json`; `relations/`; `bundles/manifest.json`; `inputs/temporal-metadata-survey.json`;
  `logs/tests-aj05-new.log`.
- `aj03-aj07-closure-v2/` — `freeze.json` sha256 `92add1878ae478ae32f406c88d2aefe63b10568e60a0b4eaeac1ab8613ef35ba`;
  `tables/aj05-impediments.json`, `tables/m3-m5.json`, `inputs/m5-pairs.json`, `review/m5/`,
  `gate-decision-aj05.json` (sha256 `36086906…`). Addendum: `aj03-aj07-closure-v2-report-addendum.md`.
- `e0-documentary-temporal-metadata-v2/` (`metadata.json`, `reproduction-v1.json`), `e0-temporal-registry-v1/registry.json`,
  `e0-temporal-proof-preflight-v1/preflight.json`, `e0-cpp268-temporal-bundles-v1/` (`manifest.json`,
  `coverage-v1.json`).
- `e0-cpp268-qwen-responses-v3/summary-v4.json`.
- Nota previa (Historical): `docs/research/derecho/experimento-e0-2026-10-18.md`.
- Id de plan: AJ-05.

**Discrepancias.** Ninguna en cifras. `Cap_6.tex` («resolvió 3 de 6 enlaces pendientes y subió las cadenas completas
de 6/18 a 8/18») y la partición por tipo de pregunta (0,871, 12/14; 0,612, 5/16) coinciden con `aj05-closure-v1`.
