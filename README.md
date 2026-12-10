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
