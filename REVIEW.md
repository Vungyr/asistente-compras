# Guía de revisión

Lo que el revisor mira primero en este repositorio. Complementa a `02-DOCS/wiki/sdd/constitution.md`.

## Qué es un fallo grave aquí

- Una herramienta o consulta que devuelve pedidos, carritos o solicitudes de un cliente distinto al de la sesión.
- Un identificador de cliente tomado de un parámetro que eligió el modelo o del texto del mensaje, y no de la sesión.
- Un producto devuelto por la búsqueda que no cumple una condición pedida, sin que la respuesta lo diga.
- Un precio, total, stock o monto de reintegro calculado por el modelo en lugar del código.
- Un cambio de estado de una solicitud de devolución que no viene del panel del operador.
- Texto de una ficha o política que llega al modelo sin las marcas que lo identifican como dato.
- Una credencial escrita en un registro, en una respuesta de error o en el repositorio.
- Un cambio que obliga a un paso manual además de `docker compose up`.

## Rutas que no se revisan

- `uv.lock`
- `datos/fichas/` (datos generados; los revisa el validador)
- `.rsc/`, `.claude/` y `02-DOCS/wiki/harness/`

## Límite de observaciones menores

Como máximo 3 observaciones menores por revisión. Las demás se descartan.

## Rutas que siempre revisa una persona

- `asistente/herramientas.py` (identidad del cliente)
- `tienda/devoluciones.py` (reglas y estados de las solicitudes)
- `busqueda/filtros.py` (verificación de condiciones)
- `docker-compose.yml` y `.env.example`

## Formato del resumen

El resumen empieza con el conteo, por ejemplo: "3 hallazgos: 1 bloqueante, 2 menores".
