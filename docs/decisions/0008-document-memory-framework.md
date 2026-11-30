# ADR-0008: Atenex como framework de memoria documental

- Fecha: 2026-10-18.
- Estado documental: **Implemented**.
- Nuevas capacidades de runtime: **Planned**.
- Sustituye la prioridad de producto de ADR-0001; mantiene sus límites técnicos.

## Decisión

Por aclaración explícita de Mark, Atenex es el concepto principal: un framework
para respuestas fundamentadas sobre corpus de alta complejidad conceptual y
relacional, con integración futura de distintos LLM. Repo Context es su
especialización para repositorios de código, con CLI/MCP y un bounded context
independiente. No se elimina ni se fusiona su implementación.

El siguiente caso de investigación es el corpus peruano de Investigación en
Derecho, priorizando materia penal y procesal penal. Primero se necesita controlar
la calidad y versión de las fuentes y construir una evaluación jurídica; no se
presupone que las métricas del corpus literario o del código midan ese objetivo.

## Consecuencias

- README y baseline distinguen visión, implementación y evidencia fechada.
- La portabilidad del generador es un objetivo; los adapters existentes delimitan
  el soporte efectivo. CLI, API y MCP son superficies, no el propósito del producto.
- Los invariantes Repo Context siguen vigentes en su propio contexto. Su activación
  para Codex sigue desautorizada por la instrucción del 2026-10-11.
- La guía y el benchmark de Derecho son investigación **Planned** en cuanto a
  validación jurídica y resultados; no constituyen una capacidad jurídica entregada.
- No se ejecuta un rebuild ni se alteran modelos, servicios o bases con esta decisión.

## Evidencia y continuación

[Visión](../vision-atenex.md), [revisión](../research/README.md),
[protocolo](../research/derecho/benchmark-protocol.md) y
[guía](../research/derecho/guia-tecnica.md).
