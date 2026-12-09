# Decisiones

| Fecha | Decisión | Opciones | Motivo |
|---|---|---|---|
| 2026-12-09 | Proyecto nuevo que reemplaza el asistente de compras del programa de Anyone AI. Se conserva la idea de dos asistentes, carrito y aprobación humana; se descartan el conjunto de datos de supermercado, la búsqueda web y Streamlit. | Corregir el trabajo anterior o empezar de cero | El trabajo anterior quedó incompleto y sus datos no sirven para un repositorio público. |
| 2026-12-09 | Tienda ficticia de tecnología y electrodomésticos, "Casa Corriente", con marcas ficticias. | Productos reales o ficticios | Evita atribuir datos inventados a productos reales. |
| 2026-12-09 | Todo corre en la máquina de quien lo levanta; credenciales solo en `.env`. | Hosting público o local | Sin costos de hosting y sin exponer credenciales. |
| 2026-12-09 | Condiciones de búsqueda como filtros en SQL, visibles para el cliente y verificadas por código. | Búsqueda por similitud con filtrado del modelo | Evita que la búsqueda ignore condiciones en silencio. |
| 2026-12-09 | Dos asistentes con traspaso. | Un solo agente o un supervisor | Separa herramientas y no agrega una llamada al modelo por mensaje. |
| 2026-12-09 | Cada solicitud de devolución corre en su propio hilo con `interrupt()`. | Pausar la conversación entera | El cliente sigue conversando mientras el operador decide. |
| 2026-12-09 | PostgreSQL para todo, incluido el estado de los hilos; sin Redis. | Postgres más Redis | Un servicio menos; pgvector ya obliga a usar Postgres. |
| 2026-12-09 | Embeddings y reordenamiento locales en CPU; candidatos `multilingual-e5-base` y `bge-reranker-v2-m3`, a confirmar con la evaluación. | Servicios externos de embeddings | La búsqueda funciona y se evalúa sin credenciales. |
