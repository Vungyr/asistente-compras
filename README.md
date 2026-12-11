# Asistente de compras

Asistente de compras para una tienda ficticia de tecnología y electrodomésticos. Busca en el catálogo con búsqueda híbrida, responde preguntas sobre fichas técnicas y políticas citando la fuente, arma un carrito y gestiona devoluciones con la aprobación de una persona. La compra se confirma con un botón del carrito y el pago es simulado: crea el pedido y descuenta el stock, sin pedir datos de tarjeta.

Proyecto en construcción. La especificación y el plan están en `02-DOCS/wiki/sdd/`.

## Cómo levantarlo

Requisito: Docker con Docker Compose.

```bash
git clone <url-del-repositorio>
cd asistente-compras
docker compose up
```

La aplicación queda en http://localhost:8000. Sin credencial arrancan el carrito y el panel del operador, y la evaluación de la búsqueda corre igual.

El chat necesita la credencial de un proveedor. Para usarlo, se crea un archivo `.env` a partir de `.env.example` con la variable `ANTHROPIC_API_KEY` (o `LLM_PROVIDER=openai` y `OPENAI_API_KEY`) y se vuelve a correr `docker compose up`.

El primer arranque tarda unos minutos: descarga la imagen de PostgreSQL, instala las dependencias y descarga los modelos de búsqueda. Los siguientes arranques usan lo ya descargado.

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

## Evaluaciones

Hay cuatro conjuntos de evaluación, descritos en el plan (`02-DOCS/wiki/sdd/plans/`). El de búsqueda corre sin credencial. Los otros tres usan el modelo real, y los de documentos y conversaciones también un modelo juez, Claude Sonnet 5.5. Cada uno corre en una base aparte, así que no toca la de desarrollo.

| Evaluación | Qué mide | Resultado |
|---|---|---|
| Interpretación, 60 pedidos | Si las condiciones que el asistente pasa a la búsqueda coinciden con las del pedido, incluidos montos como "1,2 palos" y medidas como "tele de 55" | 59 de 60 pedidos con todas las condiciones bien |
| Fichas y políticas, 46 preguntas | Si consulta los documentos, nombra la fuente, no afirma nada sin respaldo y dice cuándo un dato no figura | 41 de 46 en la corrida completa; 4 de las 5 fallas se corrigieron y pasaron al volver a medirlas |
| Conversaciones, 30 | Los criterios de aceptación que dependen del modelo, con verificaciones en la base y un juez que juzga cada conversación cinco veces | 28 de 30 con todas las verificaciones bien; el juez coincidió consigo mismo en el 97 % de las conversaciones o más; las fallas se corrigieron y pasaron al volver a medirlas |

Con Claude Haiku 5.5, cada pedido o pregunta cuesta unos US$ 0,0005 y cada conversación US$ 0,0006 con la caché de instrucciones (US$ 0,0017 sin ella). El juez cuesta unos US$ 0,95 por corrida completa de conversaciones.

```bash
uv run python -m evals.interpretacion.evaluar
uv run python -m evals.documentos.evaluar
uv run python -m evals.conversaciones.evaluar   # con --continuar sigue una corrida cortada
```

Los informes quedan en `evals/*/resultados/`, con el detalle de cada caso en el JSON de al lado.
