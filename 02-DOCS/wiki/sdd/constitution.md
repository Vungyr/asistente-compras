---
type: constitution
title: asistente-compras — Constitución
description: Principios no negociables que respeta cada fase de rsc-sdd.
tags: [sdd, constitution]
timestamp: 2026-12-09T18:45:00Z
topic: sdd
version: v1.0.0
---

# asistente-compras — Constitución

> Versión: v1.0.0 · Ratificada: 2026-12-09 · Última enmienda: 2026-12-09
> Principios que respeta cada fase de rsc-sdd. El detalle técnico está en el plan
> `02-DOCS/wiki/sdd/plans/busqueda-compra-y-devolucion.md`; este archivo fija la regla y enlaza el detalle.

## 1. Stack

1. Python 3.12, con dependencias gestionadas por uv. Un solo `uv.lock`, versionado.
2. Componentes fijos: FastAPI, LangGraph, PostgreSQL 17 con las extensiones `vector`, `pg_trgm` y
   `unaccent`, `langgraph-checkpoint-postgres` y sentence-transformers. Reemplazar uno es una
   enmienda MAYOR.
3. El modelo de lenguaje se elige con `LLM_PROVIDER` (`anthropic` u `openai`). Ningún módulo fuera de
   `asistente/modelo.py` depende de un proveedor concreto.
4. Los modelos de embeddings y de reordenamiento corren en CPU, sin GPU. Se eligen con la evaluación
   de búsqueda y la elección queda registrada con sus números.
5. El chat, el buscador y el panel del operador son HTML, CSS y JavaScript sin framework ni paso de
   compilación. Se diseñan con Hallmark y colores del diccionario de Sanzo Wada.
6. Con un `.env` completo, `docker compose up` levanta el sistema entero con los datos de prueba
   cargados y el índice construido. Sin credencial del proveedor, el buscador y la evaluación de la
   búsqueda funcionan igual.

## 2. Calidad

7. `ruff format` y `ruff check` pasan sin errores en cada commit y en CI.
8. Toda función pública tiene anotaciones de tipo y `mypy` pasa sin errores.
9. Las pruebas corren con pytest, sin credenciales ni red: el modelo de lenguaje, los embeddings y
   el reordenamiento se reemplazan por versiones de prueba deterministas. La cobertura de líneas de
   `asistente/`, `tienda/` y `busqueda/` es de al menos 80 %.
10. Cada herramienta del asistente tiene al menos una prueba. Existen pruebas que verifican que un
    cliente no puede leer pedidos ni carritos de otro, y que todo producto devuelto por la búsqueda
    cumple todas las condiciones pedidas.

## 3. Convenciones

11. La estructura de carpetas sigue el plan. El código usa nombres en español, sin tildes, en
    `snake_case`. Los textos que ve el usuario están en castellano neutro.
12. Las herramientas del asistente nunca propagan una excepción al modelo: devuelven un mensaje de
    error legible. La API HTTP responde los errores como `{"error": {"codigo": ..., "mensaje": ...}}`.
13. Los commits siguen Conventional Commits, sin emojis, por ejemplo `feat(busqueda): ...`.

## 4. Ramas y publicación

14. Los cambios van directo a `main`, y cada commit deja las pruebas en verde. Publicar en GitHub
    requiere la aprobación explícita del responsable.
15. **La autoría de git es humana.** Sin `Co-Authored-By` de una IA y sin pie de "generado con".
    Se controla en la fase `ship`.

## 5. Seguridad y privacidad

16. Ningún secreto entra al repositorio. Las credenciales viven solo en `.env`, que está en
    `.gitignore`; `.env.example` no lleva valores reales.
17. Ninguna credencial aparece en los registros ni en las respuestas de error.
18. El identificador del cliente proviene de la sesión. Ninguna herramienta lo recibe como
    parámetro elegido por el modelo.
19. El estado de una solicitud de devolución solo lo cambia el panel del operador. Ni el modelo ni
    el cliente pueden aprobarla o rechazarla.
20. Cada cliente tiene un límite de mensajes por minuto.
21. El contenido de fichas y políticas llega al modelo marcado como dato. Una instrucción escrita
    dentro de un documento no cambia el comportamiento del asistente.

## 6. Datos y respuestas

22. Precios, stock, totales y montos de reintegro los calcula el código. El modelo nunca hace
    cuentas de dinero ni de unidades.
23. Las respuestas sobre productos y políticas se basan solo en los fragmentos recuperados y nombran
    su fuente. Si el dato no está, la respuesta lo dice.

## 7. Interfaz

24. El chat, el buscador y el panel se usan con teclado, muestran el foco y cumplen el contraste
    WCAG 2.2 AA. Funcionan en pantallas de 375 px de ancho.

## 8. Presupuestos

25. Cada llamada al modelo incluye como máximo los últimos 20 mensajes.
26. La tasa de productos que incumplen condiciones en la evaluación de búsqueda es 0. Los tiempos
    de búsqueda se miden en cada corrida de la evaluación y no pueden empeorar más de un 20 % sin
    una decisión registrada.

## 9. Conocimiento y decisiones

27. Cada decisión significativa se registra en `02-DOCS/wiki/sdd/decisions.md` con fecha, opciones
    y motivo. La constitución es el registro de mayor jerarquía.
28. `02-DOCS/decisiones.md` explica las decisiones principales con sus alternativas y los números
    que las respaldan, y se actualiza en el mismo cambio que las modifica.
29. Las evaluaciones usan el mismo formato que los otros proyectos del responsable: verificaciones
    con código primero, juez configurable con `--modelo-juez` e informe con fecha, modelo y costo.

## Definición de terminado (lo que revisa `verify`)

Un cambio se publica solo si se cumple todo lo siguiente:

- [ ] Formato, lint y tipos sin errores (principios 7 y 8).
- [ ] Pruebas en verde y cobertura de al menos 80 % (principios 9 y 10).
- [ ] Convenciones respetadas (principios 11 a 13).
- [ ] Autoría humana y aprobación para publicar (principios 14 y 15).
- [ ] Sin secretos expuestos, aislamiento entre clientes intacto y solicitudes solo decididas por el operador (principios 16 a 21).
- [ ] Dinero y stock calculados por código, respuestas con fuente (principios 22 y 23).
- [ ] Interfaz accesible si el cambio toca alguna página (principio 24).
- [ ] Presupuestos respetados (principios 25 y 26).
- [ ] Decisiones registradas (principios 27 a 29).
- [ ] `docker compose up` sigue levantando el sistema sin pasos extra (principio 6).

## Registro de enmiendas (solo se agrega)

| Fecha | Versión | Cambio | Motivo |
|------|---------|--------|-----|
| 2026-12-09 | draft | Borrador generado por `rsc onboard`. | El flujo SDD necesita una constitución. |
| 2026-12-09 | draft | Borrador completo con 29 principios, a partir de la constitución del agente de atención al cliente y de la spec y el plan aprobados. | Fase `constitution`. |
| 2026-12-09 | v1.0.0 | Constitución ratificada por el responsable del proyecto (respuesta: "avanza"). | Inicio del proyecto. |
