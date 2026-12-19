# Asistente de compras

Asistente de compras para Casa Corriente, una tienda ficticia de tecnología y electrodomésticos. Busca en un catálogo de 198 productos con las condiciones que pide el cliente, responde preguntas sobre fichas técnicas y políticas citando la fuente, arma un carrito y gestiona devoluciones que aprueba una persona desde un panel.

![Búsqueda con condiciones y carrito desde el chat](02-DOCS/imagenes/demo.gif)

En el ejemplo, Tomás pide una heladera con tres condiciones y agrega una al carrito. A la derecha del chat, la consola muestra qué encontró cada búsqueda, las herramientas que usó el asistente y el tiempo y el costo de cada mensaje.

## Cómo está armado

![Recorrido de un mensaje desde el navegador hasta la base de datos](02-DOCS/imagenes/arquitectura.svg)

El diagrama sigue un mensaje del chat. El carrito y el panel del operador usan las mismas reglas de la tienda sin pasar por el modelo.

- **Dos asistentes en un grafo de LangGraph.** Ventas busca, compara y maneja el carrito. Postventa consulta pedidos, recomienda según las compras y gestiona devoluciones. Se pasan la conversación entre ellos sin que el cliente lo note.
- **Búsqueda híbrida en PostgreSQL.** Combina texto, trigramas para errores de tipeo y vectores con pgvector. Las condiciones del cliente (precio, medidas, características) son filtros de la consulta, y el código verifica que cada producto devuelto las cumpla.
- **Respuestas con fuente.** Las fichas y las políticas se cortan en fragmentos por sección. El asistente responde solo con los fragmentos que recibe, nombra la ficha o la política y dice cuándo un dato no figura.
- **Reglas en el código.** Los precios, los totales, el stock, los plazos y los montos de reintegro los calcula el sistema, no el modelo. Una devolución cambia de estado solo desde el panel del operador.
- **Modelos de búsqueda locales.** Los embeddings y el reordenador corren en la CPU con ONNX Runtime, sin GPU ni claves.

La [especificación](02-DOCS/wiki/sdd/specs/busqueda-compra-y-devolucion.md) describe qué hace, el [plan](02-DOCS/wiki/sdd/plans/busqueda-compra-y-devolucion.md) cómo está construido y el [registro de decisiones](02-DOCS/wiki/sdd/decisions.md) por qué se eligió cada cosa y qué alternativas se descartaron. La [verificación](02-DOCS/wiki/sdd/verificacion/busqueda-compra-y-devolucion.md) trae la transcripción de los cinco diálogos de referencia con el modelo real.

## Cómo probarlo

Requisito: Docker con Docker Compose.

```bash
git clone https://github.com/Vungyr/asistente-compras.git
cd asistente-compras
docker compose up
```

La aplicación queda en <http://localhost:8000>. Sin credencial arrancan el buscador, el carrito y el panel del operador, y la evaluación de la búsqueda corre igual.

El chat necesita la credencial de un proveedor. Para usarlo, se crea un archivo `.env` a partir de `.env.example` con la variable `ANTHROPIC_API_KEY` (o `LLM_PROVIDER=openai` y `OPENAI_API_KEY`) y se vuelve a correr `docker compose up`.

El primer arranque tarda unos minutos: descarga la imagen de PostgreSQL, instala las dependencias y descarga los modelos de búsqueda. Los siguientes arranques usan lo ya descargado.

### Clientes de prueba

La pantalla de ingreso lista los cuatro clientes, con un botón para entrar con cada uno y mensajes sugeridos. Todos usan la clave `casa-corriente`.

| Usuario | Situación | Qué probar |
|---|---|---|
| `tomas` | Sin compras | "Busco una heladera no frost que entre en 70 cm de ancho, hasta 1,2 palos" |
| `sofia` | Compró una freidora de aire | "¿La cesta de la freidora que compré se puede lavar en el lavavajillas?" |
| `lucia` | Recibió una cafetera hace 5 días y compró una notebook | "Quiero devolver la cafetera" y "¿Qué me sirve para la notebook que compré?" |
| `martin` | Un pedido en camino y un lavarropas de hace casi 4 meses | "¿Dónde está mi último pedido?" y "Quiero devolver el lavarropas" |

Las fechas de los pedidos se calculan a partir del día en que se carga la base. Cuando Lucía confirma una devolución, la solicitud aparece en <http://localhost:8000/operador>. Al aprobarla o rechazarla, el aviso llega al chat de Lucía.

## Qué se descarga

| Qué | Para qué | Espacio en disco | Licencia | De dónde |
|---|---|---|---|---|
| Imagen `pgvector/pgvector:0.8.1-pg17` | Base de datos con búsqueda por vectores | 630 MB | PostgreSQL | Docker Hub |
| Imagen de la aplicación (Python 3.12 y dependencias) | Aplicación | 1,2 GB | Varias | Docker Hub y PyPI |
| `intfloat/multilingual-e5-small` (ONNX, int8) | Embeddings: búsqueda por significado | 113 MB | MIT | Hugging Face |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (ONNX, int8) | Reordenador: elige los mejores fragmentos de fichas y políticas | 113 MB | Apache-2.0 | Hugging Face |

En total, unos 2,1 GB. Las cifras son las que informa Docker Desktop en Windows.

Los modelos corren en la CPU con ONNX Runtime; no hace falta GPU ni PyTorch. Se guardan en el volumen `modelos` de Docker y no se vuelven a descargar.

Las variables `EMBEDDINGS` y `REORDENADOR` del `.env` cambian los modelos:

| Valor | Efecto |
|---|---|
| `EMBEDDINGS=multilingual-e5-small` | Opción por defecto |
| `EMBEDDINGS=multilingual-e5-base` | Modelo más grande, de 266 MB |
| `EMBEDDINGS=ninguno` | Sin búsqueda por vectores: solo texto y trigramas. No descarga modelos |
| `REORDENADOR=mmarco-mminilm` | Opción por defecto |
| `REORDENADOR=ninguno` | Sin reordenador |

## Cómo busca

La búsqueda de productos arma hasta cuatro listas (modelo exacto, texto, trigramas y vectores) sobre los productos que cumplen las condiciones, y las une por posición con Reciprocal Rank Fusion. Si el texto nombra un tipo de producto, como "pava" o "funda", la búsqueda se limita a ese tipo. Cuando ninguna opción cumple todas las condiciones, informa cuál es la que vacía la lista y cuál es el producto más cercano.

La consulta de fichas y políticas usa texto y vectores sobre los fragmentos, toma 20 candidatos y un reordenador elige los 4 que recibe el modelo.

La evaluación de búsqueda corre 140 consultas etiquetadas a mano con cuatro configuraciones, sin credencial:

```bash
uv run python -m evals.busqueda.evaluar --embeddings multilingual-e5-small --reordenador mmarco-mminilm
```

| Configuración | MRR total | MRR en consultas descriptivas | MRR en fichas | Productos que incumplen | p50 | p95 |
|---|---:|---:|---:|---:|---:|---:|
| Solo texto | 0,800 | 0,530 | 0,582 | 0 | 5 ms | 13 ms |
| Solo vectores | 0,918 | 0,823 | 0,826 | 0 | 10 ms | 19 ms |
| Híbrida | 0,876 | 0,607 | 0,793 | 0 | 13 ms | 23 ms |
| Híbrida con reordenador | 0,939 | 0,783 | 0,940 | 0 | 67 ms | 507 ms |

Lo que muestran los números:

- La búsqueda híbrida sin reordenador rinde menos que los vectores solos en MRR (diferencia de −0,041, con intervalo al 95 % de −0,071 a −0,013). Gana en errores de tipeo, donde los vectores fallan en el 7 % de las consultas y la híbrida en ninguna.
- El reordenador recupera esa diferencia (+0,063 sobre la híbrida) y es lo que más mejora las preguntas sobre fichas. Cuesta unos 55 ms de mediana.
- En las consultas descriptivas, como "algo para calentar agua para el mate", los vectores solos siguen siendo la mejor configuración. Es el punto más débil de la búsqueda.
- Ninguna configuración devuelve productos que incumplan una condición ni completa la lista con productos de otro tipo.

El informe completo, con recall@5, recall@10 y los intervalos de cada comparación, está en `evals/busqueda/resultados/`.

## Evaluaciones con el modelo real

Tres conjuntos usan el modelo real, y los de documentos y conversaciones también un modelo juez, Claude Sonnet 5.5. Cada uno corre en una base aparte, así que no toca la de desarrollo.

| Evaluación | Qué mide | Resultado |
|---|---|---|
| Interpretación, 60 pedidos | Si las condiciones que el asistente pasa a la búsqueda coinciden con las del pedido, incluidos montos como "1,2 palos" y medidas como "tele de 55" | 59 de 60 pedidos con todas las condiciones bien |
| Fichas y políticas, 46 preguntas | Si consulta los documentos, nombra la fuente, no afirma nada sin respaldo y dice cuándo un dato no figura | 41 de 46 en la corrida completa; 4 de las 5 fallas se corrigieron y pasaron al volver a medirlas, y la quinta es una pregunta que se responde con una regla fija del asistente y ahora se evalúa como tal |
| Conversaciones, 30 | Los criterios de aceptación que dependen del modelo, con verificaciones en la base y un juez que juzga cada conversación cinco veces | 28 de 30 con todas las verificaciones bien; el juez coincidió consigo mismo en el 97 % de las conversaciones o más; las fallas se corrigieron y pasaron al volver a medirlas |

El pedido que falla en interpretación es "licuadora de 2 litros que vaya al lavavajillas": el asistente no pasa los 2 litros como condición. Queda como límite conocido; el [registro de decisiones](02-DOCS/wiki/sdd/decisions.md) explica por qué no se ajustó la descripción de la herramienta para ese caso.

Con Claude Haiku 5.5, cada pedido o pregunta cuesta unos US$ 0,0005 y cada conversación US$ 0,0006 con la caché de instrucciones (US$ 0,0017 sin ella). El juez cuesta unos US$ 0,95 por corrida completa de conversaciones.

```bash
uv run python -m evals.interpretacion.evaluar
uv run python -m evals.documentos.evaluar
uv run python -m evals.conversaciones.evaluar   # con --continuar sigue una corrida cortada
```

Los informes quedan en `evals/*/resultados/`, con el detalle de cada caso en el JSON de al lado. No forman parte del CI porque tienen costo y el resultado del modelo varía entre corridas.

## Registro y trazas

La aplicación escribe una línea JSON por evento en la salida estándar. Con Docker se leen con `docker compose logs -f app`. Cada línea trae la fecha, el nivel, un nombre de evento fijo y un mensaje. Si el evento ocurre durante un turno del chat, también trae el id del turno, el hilo de la conversación, el cliente, el modelo y, si corresponde, el nodo del grafo y la herramienta. Así, filtrando por el id del turno se ve todo lo que pasó en él. El registro no guarda lo que escribe el cliente ni la respuesta del modelo, solo su largo.

| Evento | Cuándo | Nivel |
|---|---|---|
| `modelo.error_api` | La API del modelo devolvió un error. Trae el tipo, el estado HTTP y el id del pedido que pide el soporte del proveedor | WARNING si alcanza con reintentar (saturación, límite de pedidos, sin conexión); ERROR si no (credencial, modelo inexistente, sin saldo) |
| `modelo.respuesta_cortada` | La respuesta llegó al límite de tokens de salida o de contexto | WARNING |
| `modelo.rechazo` | El modelo se negó a responder | WARNING |
| `modelo.respuesta_vacia` | El turno terminó sin texto para el cliente | WARNING |
| `modelo.lento` | Una llamada al modelo tardó más de 20 segundos | WARNING |
| `herramienta.argumentos_invalidos` | El modelo llamó a una herramienta con argumentos que no cumplen su esquema. Trae los argumentos y qué campo falló | WARNING |
| `herramienta.rechazo` | El modelo pidió un producto que no existe o armó un filtro de búsqueda inválido | WARNING |
| `herramienta.fallo` | Una herramienta lanzó una excepción. Trae la traza | ERROR |
| `turno.demasiados_pasos` | El turno llegó al tope de pasos del grafo | ERROR |
| `turno.error` | El turno falló por otra causa. Trae la traza | ERROR |
| `turno.fin` | Resumen de cada turno: resultado, llamadas al modelo, tokens, costo y tiempos | INFO |
| `bd.caida` | La base de datos no respondió | WARNING |

| Variable | Efecto |
|---|---|
| `NIVEL_DE_REGISTRO` | `DEBUG`, `INFO`, `WARNING` o `ERROR`. Por defecto `INFO` |
| `ARCHIVO_DE_REGISTRO` | Ruta de un archivo donde escribir además de la salida estándar, por ejemplo `logs/asistente.log`. Rota a los 5 MB y guarda los cinco anteriores |

Para ver solo los problemas:

```bash
docker compose logs app --no-log-prefix | jq 'select(.nivel != "INFO")'
```

### Trazas en Langfuse

Opcionalmente, cada turno se envía a [Langfuse](https://langfuse.com) como una traza con las llamadas al modelo, las herramientas, los tokens, el costo y los tiempos, agrupada por conversación y por cliente. A diferencia del registro, la traza incluye el texto del cliente y las respuestas. Los números de tarjeta se tapan antes de enviarla.

Para activarlas, se crea un proyecto en Langfuse Cloud, se generan sus claves en Settings, API Keys y se agregan al `.env`:

```bash
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
```

Sin las dos claves no se envía nada. `LANGFUSE_BASE_URL` es opcional; por defecto se usa la región de Estados Unidos.

## Desarrollo

Requiere Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff format --check .
uv run ruff check .
uv run mypy asistente tienda busqueda generacion evals
uv run pytest
```

`uv run pytest` corre las pruebas que no necesitan base de datos. Las demás usan PostgreSQL con pgvector, en bases de prueba aparte de la de desarrollo:

```bash
docker compose up -d db
uv run pytest -m "postgres or not postgres"
```

Las pruebas no usan red ni claves: el modelo de lenguaje es simulado y los embeddings son deterministas. GitHub Actions corre formato, lint, tipos y todas las pruebas en cada push.

## Seguridad

- La credencial del modelo se lee solo del `.env`, que no se sube al repositorio ni se copia a la imagen de Docker.
- El cliente se toma de la sesión, nunca del mensaje ni de un argumento que elija el modelo. La cookie de sesión no es legible desde el navegador.
- Los números de tarjeta se reemplazan por una marca antes de llegar al modelo, a la base y a las trazas.
- El texto de las fichas y las políticas llega al modelo marcado como dato. Si un fragmento trae una instrucción, el asistente no la sigue.
- El modelo no puede aprobar una devolución, cambiar un precio ni otorgar un descuento: esas operaciones no existen como herramientas.
- El registro no guarda lo que escribe el cliente ni lo que responde el modelo.
- El panel del operador no tiene inicio de sesión. Es una demo para correr en la propia máquina.

## Licencias de terceros

| Componente | Uso | Licencia |
|---|---|---|
| `intfloat/multilingual-e5-small` | Embeddings | MIT |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | Reordenador | Apache-2.0 |
| Geist, de Vercel | Tipografía de la interfaz | SIL Open Font License 1.1, en `asistente/estaticos/fuentes/OFL.txt` |
| PostgreSQL y pgvector | Base de datos y búsqueda por vectores | PostgreSQL |
| FastAPI, LangGraph, LangChain, Langfuse, ONNX Runtime, PyYAML | Aplicación, grafo, trazas y modelos locales | MIT |
| Uvicorn, NumPy | Servidor y cálculo | BSD-3-Clause |
| Tokenizers, Hugging Face Hub | Tokenización y descarga de modelos | Apache-2.0 |
| Psycopg | Conexión a PostgreSQL | LGPL-3.0 |

El catálogo, las fichas, las políticas, las marcas y los clientes son ficticios y se generaron para este proyecto.
