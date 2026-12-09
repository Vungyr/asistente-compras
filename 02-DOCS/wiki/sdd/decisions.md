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
| 2026-12-09 | Las fichas se redactan en castellano neutro e impersonal; el validador rechaza el voseo. | Voseo, tuteo o impersonal | El prompt original estaba escrito en voseo y la primera generación lo copió en 80 de 198 fichas. |
| 2026-12-09 | `productos` guarda los atributos propios de cada categoría en `atributos jsonb` y las compatibilidades como lista de SKU. | Una columna por atributo, o ids numéricos en `compatible_con` | Filtros como la memoria RAM salen de ahí sin cambiar el esquema por categoría; el SKU es estable entre cargas. |
| 2026-12-09 | Configuración de texto `castellano` (spanish con unaccent) para que los `tsvector` sean columnas generadas. | Llamar a `unaccent()` en cada consulta | `unaccent()` no es inmutable y no se puede usar en una columna generada; la configuración sí. |
| 2026-12-09 | Los clientes y sus pedidos se cargan una sola vez, cuando la tabla está vacía; el catálogo se sincroniza en cada arranque. | Recargar todo en cada arranque | Las solicitudes de devolución apuntan a ítems de pedidos que no pueden desaparecer. |
| 2026-12-09 | Las pruebas de base usan `<POSTGRES_DB>_pruebas` y la vacían en cada prueba; el CI corre todo en un solo job con Postgres. | Compartir la base de desarrollo, o dos jobs | Las pruebas nunca borran datos de desarrollo, y la cobertura se mide sobre todo el código. |
