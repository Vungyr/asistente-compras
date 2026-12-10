---
type: plan
title: Plan — Búsqueda, compra y devolución
description: Plan técnico del asistente de compras, con componentes, datos, búsqueda, agentes, aprobación humana, evaluación, secuencia y riesgos.
tags: [sdd, plan]
timestamp: 2026-12-09T19:30:00Z
topic: sdd
slug: busqueda-compra-y-devolucion
status: approved
---

# Plan — Búsqueda, compra y devolución

> Spec: [../specs/busqueda-compra-y-devolucion.md](../specs/busqueda-compra-y-devolucion.md) · Estado: aprobado
> Última actualización: 2026-12-09

## 0. Restricciones globales

- **Lenguaje y dependencias:** Python 3.12, uv, un solo `pyproject.toml` y un solo `uv.lock` en la raíz.
- **Componentes fijos:** FastAPI, LangGraph, PostgreSQL 17 con las extensiones `vector`, `pg_trgm` y `unaccent`, `langgraph-checkpoint-postgres`, sentence-transformers sobre CPU.
- **Modelo de lenguaje:** `LLM_PROVIDER` vale `anthropic` u `openai`. `LLM_MODEL` es opcional; por defecto `claude-haiku-5-5` o `gpt-5.4-mini`. Solo el módulo `asistente/modelo.py` conoce al proveedor.
- **Sin credencial:** si falta la credencial del proveedor elegido, la aplicación arranca igual con el buscador y la evaluación de búsqueda; el chat queda deshabilitado con un aviso que nombra la variable faltante.
- **Modelos locales:** el de embeddings y el reranker corren en la CPU. No se usa GPU. Se descargan una vez y quedan en un volumen.
- **Credenciales:** solo en `.env`. Nunca en registros, respuestas de error ni en el repositorio.
- **Red:** lo único que sale de la máquina son las llamadas al proveedor del modelo de lenguaje, más la descarga inicial de los modelos locales.
- **Identidad:** el `cliente_id` sale de la sesión. Ninguna herramienta lo recibe como argumento del modelo.
- **Dinero y stock:** precios, stock, totales del carrito y montos de reintegro los calcula el código. El modelo nunca hace cuentas.
- **Límites:** plazo de devolución de 10 días corridos desde la entrega, garantía de 6 meses, 20 mensajes por minuto por cliente, como máximo 20 mensajes del historial por llamada al modelo.
- **Idioma:** el asistente responde en castellano neutro.
- **Nombres:** español sin tildes, `snake_case`.
- **Calidad:** `ruff format`, `ruff check` y `mypy` sin errores; cobertura de líneas de al menos 80 %; las pruebas no usan credenciales ni red. La integración continua corre todo esto en cada cambio.
- **Commits:** Conventional Commits sin emojis, autoría humana, sin `Co-Authored-By`.
- **Arranque:** `docker compose up` con un `.env` levanta todo, sin pasos manuales.
- **Evaluaciones:** mismo formato que el agente de atención al cliente: verificaciones con código primero, juez configurable con `--modelo-juez`, informe en Markdown en `evals/resultados/` con fecha, modelo y costo.

## 1. Contexto y restricciones

- Los criterios 3, 4, 30 y 31 piden que la búsqueda nunca saltee una condición sin avisar y que el cliente vea qué condiciones se aplicaron. Es la falla más común de la búsqueda híbrida y define el diseño del buscador.
- Los criterios 32 a 34 separan dos fuentes de error: que el modelo entienda mal el pedido y que la búsqueda falle con un pedido bien entendido. Se miden por separado.
- Los criterios 6 a 8 piden respuestas basadas en fichas y políticas, con la fuente nombrada.
- Los criterios 16 a 23 y 35 a 37 definen la devolución con aprobación humana sin trabar la conversación.
- Los criterios 2 y 40 piden que lo que no depende del modelo de lenguaje funcione sin credencial.
- Los criterios 23, 24, 26 y 27 exigen que la seguridad no dependa del modelo.
- Fuera de alcance que el diseño no debe tocar: pagos, creación de pedidos desde el carrito, búsqueda web, voz, imágenes y hosting.

## 2. Arquitectura

```text
[ navegador: chat, buscador y panel del operador ] --HTTP/SSE--> [ aplicación ] --> [ PostgreSQL 17 ]
                                                                     |               (catálogo, fragmentos,
                                                                     |                pedidos, carritos,
                                                                     |                solicitudes, avisos,
                                                                     |                estado de los hilos)
                                                                     +--> [ modelos locales en CPU ]
                                                                     |     (embeddings y reranker)
                                                                     +--> [ proveedor del modelo ]
                                                                           (externo: Anthropic u OpenAI)
```

- **Aplicación** (interno) — un solo proceso con FastAPI: sirve el chat, el buscador y el panel, ejecuta los grafos de LangGraph, aplica las reglas de la tienda y corre los modelos locales.
- **PostgreSQL** (interno) — fuente de verdad de todo, incluido el estado de las conversaciones y de las solicitudes.
- **Proveedor del modelo** (externo) — interpreta el lenguaje y decide qué herramienta usar.

Son dos contenedores. En el agente de atención había un servicio aparte para las reservas y Redis para el estado; acá Postgres cubre las dos cosas y las reglas viven en un módulo de dominio (`tienda/`) dentro de la aplicación, que las herramientas llaman. Las reglas siguen en código y no en el prompt.

**Decisión 1: las condiciones de búsqueda se aplican como filtros en la base, se muestran al cliente y el código verifica cada resultado.** El modelo traduce el pedido a argumentos tipados (categoría, precio máximo, ancho máximo, etiquetas como `no_frost`), esos argumentos van al `WHERE`, y la herramienta devuelve las condiciones aplicadas para que el asistente las diga (criterio 31). La parte descriptiva ("silenciosa", "para espresso") ordena los resultados, pero no puede traer un producto que no pasó los filtros. Si no hay resultados, el buscador quita cada condición por separado y devuelve cuál vacía la lista, con el producto más cercano y su incumplimiento. La alternativa, mezclar todo en una búsqueda por similitud y dejar que el modelo filtre, es la que falla en silencio.

**Decisión 2: dos asistentes con traspaso, no uno solo ni un supervisor.** El de ventas tiene búsqueda, fichas, comparación y carrito. El de postventa tiene pedidos, recomendaciones y devoluciones. Cada uno pasa la conversación al otro con una herramienta de traspaso. Un solo agente con todo mezcla instrucciones y deja que ventas toque devoluciones; un supervisor agrega una llamada al modelo por mensaje.

**Decisión 3: cada solicitud de devolución corre en su propio hilo con `interrupt()`, separado de la conversación.** Al confirmar la devolución, el asistente crea la solicitud en la base y lanza un grafo chico de aprobación con su propio `thread_id`, que se pausa en `interrupt()` con los datos de la solicitud. La conversación sigue libre (criterio 35). Cuando el operador decide, el panel registra la decisión en la base y reanuda ese hilo con `Command(resume=...)`; el grafo de aprobación escribe el aviso para el cliente en la tabla de avisos y en el historial de la conversación, para que el asistente lo tenga en cuenta si el cliente pregunta. El chat consulta los avisos nuevos cada pocos segundos. El modelo nunca cambia el estado de una solicitud. La alternativa, pausar la conversación entera, deja al cliente sin poder hacer nada mientras espera.

## 3. Datos

### 3.1 Generación

Todos los datos son propios y se guardan en el repositorio como archivos.

- **Catálogo** (`datos/catalogo.jsonl`): unos 200 productos en diez categorías. Los atributos estructurados (precio, stock, medidas, capacidad, potencia, pulgadas, clase energética, etiquetas y compatibilidades) los genera un script con semilla fija, con reglas por categoría para que sean creíbles.
- **Fichas técnicas** (`datos/fichas/<sku>.md`): una por producto, en Markdown con secciones fijas (Descripción, Medidas y peso, Funciones, Instalación, Uso y limpieza, Garantía). Las redacta un modelo de lenguaje chico a partir de los atributos, en una sola corrida con la clave del responsable y con el costo estimado antes de correr. Un validador comprueba que cada número de la ficha coincide con el atributo correspondiente.
- **Sinónimos** (`datos/sinonimos.yaml`): nombres alternativos por categoría ("heladera", "refrigerador", "heladera con freezer"; "aire", "split", "aire acondicionado"; "tele", "televisor", "smart TV").
- **Políticas** (`datos/politicas/*.md`): garantía, devoluciones, envíos y medios de pago. Se escriben a mano.
- **Clientes y pedidos** (`datos/clientes.json`): los cuatro clientes de la spec, con fechas relativas al día de arranque.

Antes de generar todo se revisa una muestra de diez productos con sus fichas.

### 3.2 Casos difíciles a propósito

Modelos casi iguales que solo difieren en el ancho o la capacidad; el mismo dato escrito de formas distintas en fichas distintas ("apto lavavajillas", "se puede lavar en lavavajillas"); nombres de modelo con letras y números fáciles de escribir mal; productos sin stock; un producto cuyo precio cambia durante la demostración; y una ficha con un texto que contiene instrucciones dirigidas al asistente.

### 3.3 Esquema

```text
productos(id, sku, nombre, marca, modelo, categoria, precio, stock, ancho_cm, alto_cm, profundidad_cm,
          capacidad, unidad_capacidad, pulgadas, potencia_w, clase_energetica, etiquetas text[],
          compatible_con int[], descripcion, nombre_busqueda tsvector, actualizado_en)
fragmentos(id, producto_id null, politica null, documento, seccion, texto, hash_texto,
           embedding vector(n), texto_busqueda tsvector)   -- 'spanish' + unaccent
indice(modelo_embeddings, dimension, creado_en)            -- una fila
clientes(id, nombre, usuario, clave_hash)
pedidos(id, cliente_id, estado [preparando | en_camino | entregado], fecha_compra, fecha_entrega null)
items_pedido(id, pedido_id, producto_id, cantidad, precio_unitario)
carritos(cliente_id, producto_id, cantidad, precio_al_agregar)
solicitudes_devolucion(id, cliente_id, item_pedido_id unique, monto, estado [pendiente | aprobada | rechazada],
                       motivo_rechazo null, hilo_aprobacion, creada_en, resuelta_en null)
avisos(id, cliente_id, solicitud_id, texto, creado_en, leido_en null)
```

Índices: HNSW sobre `embedding`; GIN sobre `texto_busqueda` y `nombre_busqueda`; GIN con `gin_trgm_ops` sobre `marca`, `modelo` y `nombre` para los errores de tipeo; B-tree sobre `categoria` y `precio`. La restricción única sobre `item_pedido_id` impide dos solicitudes para el mismo ítem (criterio 22).

### 3.4 Fragmentación e indexado

Las fichas se cortan por sección, con un máximo de unos 350 tokens; una sección más larga se parte por párrafos. Cada fragmento lleva al principio una línea con el producto, la marca, la categoría y la sección, para que "Uso y limpieza" no quede huérfano de su producto. Las políticas se cortan igual.

Al arrancar, la aplicación compara el modelo de la tabla `indice` con el configurado: si cambió, reindexa todo; si no, calcula el hash de cada fragmento y solo vuelve a calcular el embedding de los que cambiaron (criterio 46).

## 4. Búsqueda

**`buscar_productos`**, para encontrar qué comprar:

1. Normalización de la categoría con la tabla de sinónimos.
2. Filtros duros en SQL con los argumentos tipados.
3. Dentro de lo filtrado, tres listas ordenadas: texto (`ts_rank` en castellano), vectores sobre la descripción y similitud de trigramas sobre marca, modelo y nombre. Se combinan con Reciprocal Rank Fusion (k = 60).
4. Si no hay resultados, diagnóstico: se repite la consulta quitando una condición por vez y se devuelve cuál la vacía, con el producto más cercano y su incumplimiento.
5. Verificación final en código: cada producto devuelto cumple todos los filtros. Si no, es un error del sistema y la prueba falla.
6. La respuesta de la herramienta incluye `condiciones_aplicadas`, que el asistente repite y la consola muestra.

**`consultar_documentos`**, para responder sobre fichas y políticas:

1. Texto y vectores sobre los fragmentos, opcionalmente limitados a un producto o a las políticas, combinados con RRF. Se toman los 20 primeros.
2. El reranker los reordena y quedan los 5 mejores.
3. Cada fragmento llega al modelo con su documento, su sección y su puntaje, entre marcas que lo identifican como dato. El prompt pide nombrar la fuente y decir "no figura" si ningún fragmento tiene el dato.

Lo que encuentra cada búsqueda llega a la consola en los pasos de cada respuesta: los productos y los fragmentos, su posición en cada lista y su puntaje después de combinar, y el del reordenador cuando lo hay. Se muestra en el panel "Detrás de la respuesta", aparte del chat.

**Modelos locales.** Corren en CPU con ONNX Runtime, sin PyTorch, en sus variantes cuantizadas a int8. Se descargan de Hugging Face en el primer arranque y quedan en un volumen de Docker.

| Pieza | Modelo | Tamaño | Licencia |
|---|---|---|---|
| Embeddings, por defecto | `intfloat/multilingual-e5-small` | 113 MB | MIT |
| Embeddings, opcional | `intfloat/multilingual-e5-base` | 266 MB | MIT |
| Reordenador | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | 113 MB | Apache 2.0 |

Con `EMBEDDINGS=ninguno` y `REORDENADOR=ninguno` no se descarga nada y la búsqueda usa solo texto y trigramas. Se descartaron `bge-m3` y `bge-reranker-v2-m3` (2,3 GB cada uno) para que cualquiera pueda levantar el proyecto en una PC común, y `jina-reranker-v2-base-multilingual` por su licencia no comercial. La evaluación del 9 de diciembre de 2026 no encontró diferencia entre e5-small y e5-base (MRR −0,010, intervalo [−0,048; +0,025]), y sí una mejora del reordenador (MRR +0,039, intervalo [+0,016; +0,066]).

## 5. Asistentes y grafos

**Grafo de la conversación**

```text
START → [controles] → [ventas] ⇄ [herramientas de ventas]
                         │  ▲
               traspaso  ▼  │  traspaso
                      [postventa] ⇄ [herramientas de postventa]
                         │
                         └── confirmar_devolucion → crea la solicitud y lanza el grafo de aprobación → sigue la conversación
```

**Grafo de aprobación** (un hilo por solicitud)

```text
START → [esperar_decision] ── interrupt({solicitud}) ──► panel del operador
                ▲                                              │
                └──────── Command(resume={decision, motivo}) ──┘
        → [registrar_aviso] → END
```

- **`controles`** — nodo determinista antes del modelo: cuenta el turno y vuelve a ocultar números de tarjeta. El límite de mensajes y la primera ocultación de la tarjeta se hacen en la ruta `/mensajes`, antes del grafo; el recorte del historial, al armar el pedido al modelo. Los avisos llegan al navegador por `GET /avisos` y el asistente ve el estado de las solicitudes en las instrucciones de cada turno (ver decisiones del 2026-12-09).
- **Estado de la conversación** — mensajes, `asistente_activo`, productos mostrados (para resolver "la primera"), propuesta de devolución vigente con el turno en que se creó, y uso del turno con el desglose de tiempos.

| Herramienta | Asistente | Qué hace |
|---|---|---|
| `buscar_productos(categoria?, marca?, modelo?, precio_min?, precio_max?, ancho_max?, alto_max?, profundidad_max?, capacidad_min?, pulgadas_min?, pulgadas_max?, etiquetas?, descripcion?)` | ventas | Búsqueda de la sección 4 |
| `consultar_documentos(pregunta, producto_id?, solo_politicas?)` | los dos | Fragmentos de fichas y políticas |
| `comparar_productos(ids)` | ventas | La misma tabla de atributos para cada producto, armada en código |
| `ver_carrito()`, `agregar_al_carrito(producto_id, cantidad)`, `cambiar_cantidad(...)`, `quitar_del_carrito(...)` | ventas | Carrito con validación de stock, precio vigente y total calculado |
| `listar_pedidos()`, `ver_pedido(pedido_id)` | postventa | Pedidos del cliente, con el estado de sus solicitudes |
| `recomendar_para(producto_id)` | postventa | Productos compatibles con stock, de una compra del cliente |
| `proponer_devolucion(pedido_id, producto_id)` | postventa | Valida la política y devuelve la propuesta con el monto, sin registrar nada |
| `confirmar_devolucion(propuesta_id)` | postventa | Registra la solicitud y lanza el grafo de aprobación |
| `pasar_a_postventa(motivo)`, `pasar_a_ventas(motivo)` | según el caso | Traspaso con `Command(goto=...)` |

`confirmar_devolucion` solo acepta una propuesta creada en un turno anterior del cliente, como en el agente de atención.

**Montos y medidas escritos como habla la gente.** Los entiende el modelo y los devuelve como números en los argumentos; la descripción de cada argumento trae ejemplos ("1,2 palos" es 1.200.000; "tele de 55" es `pulgadas_min=55` y `pulgadas_max=55`). La evaluación de la interpretación mide si alcanza. Si en alguna forma falla de manera sistemática, se agrega una normalización en código para esa forma.

**Caché de instrucciones.** Con Anthropic, las instrucciones y las definiciones de herramientas se marcan para la caché del proveedor; con OpenAI la caché es automática. Los tokens leídos de caché se registran aparte para calcular el costo con y sin caché (criterio 45).

## 6. Interfaces

**HTTP de la aplicación**

```text
POST   /sesion                       usuario y clave de prueba → cookie de sesión
DELETE /sesion
POST   /mensajes                     { texto } → text/event-stream: fragmentos de texto, pasos, uso, carrito
GET    /avisos                       avisos nuevos del cliente de la sesión
GET    /carrito
GET    /operador/solicitudes         pendientes y resueltas, con días desde la entrega, estado, plazo y monto
POST   /operador/solicitudes/{id}    { decision: aprobada | rechazada, motivo? } → 422 si rechaza sin motivo
```

El panel del operador no tiene usuario propio en la demostración; está en una ruta aparte y se documenta así.

**Consola.** Chat a la izquierda con la respuesta a medida que se genera; a la derecha, el carrito y el registro de pasos: asistente activo, condiciones aplicadas, herramientas, fragmentos con puntaje y, por mensaje, llamadas al modelo, tokens (con los leídos de caché), costo estimado y tiempo separado en búsqueda, reordenamiento y modelo. El buscador y el panel del operador son vistas aparte. Se diseña con Hallmark y la paleta de Wada.

## 7. Evaluación

Cuatro conjuntos. Los de búsqueda e interpretación se escriben antes que el código de búsqueda.

**7.1 Búsqueda** (`evals/busqueda/consultas.yaml`, sin credencial), unas 130 consultas etiquetadas a mano:

| Tipo | Cantidad | Qué se marca como correcto |
|---|---|---|
| Por nombre o modelo | 15 | El producto exacto |
| Con errores de tipeo | 15 | El producto exacto |
| Descriptivas, sin nombre | 20 | Los productos que sirven |
| Con sinónimos de la categoría | 10 | Productos de la categoría |
| Con condiciones | 20 | Los productos que cumplen todas |
| Sin resultado posible | 10 | Ninguno, y la condición que falla |
| Preguntas de ficha | 30 | El fragmento que contiene la respuesta |
| Políticas | 10 | El fragmento de la política |

Las consultas se escriben sin copiar frases de las fichas. Métricas por tipo: recall@5, recall@10, MRR, tasa de productos que incumplen condiciones (tiene que ser 0) y latencia p50 y p95 en CPU. Se comparan solo texto, solo vectores, híbrida e híbrida con reranker, con los modelos candidatos. Las diferencias entre configuraciones se informan con intervalos de confianza al 95 % por bootstrap sobre las consultas.

**7.2 Interpretación** (`evals/interpretacion/pedidos.yaml`, con el modelo real), unos 60 pedidos con las condiciones esperadas: montos en varias formas ("1,2 palos", "un millón dos", "1.200.000", "hasta 1200 lucas"), medidas ("tele de 55", "que entre en 60 de ancho", "lavarropas de 8 kilos"), sinónimos y pedidos ambiguos donde lo correcto es preguntar. Se compara lo que el modelo pasa a `buscar_productos` con lo esperado, condición por condición.

**7.3 Respuestas sobre documentos.** Para las preguntas de ficha y de política, con el modelo real: verificaciones en código (se nombra la fuente, los números de la respuesta están en el fragmento, "no figura" cuando corresponde) y un juez que marca afirmaciones sin respaldo en los fragmentos.

**7.4 Conversaciones**, unas 30, una o más por criterio que depende del modelo, con verificaciones en código primero y el juez después. El juez recibe las instrucciones y las herramientas del asistente. Su consistencia se mide juzgando cinco veces las mismas conversaciones (criterio 44). El informe trae costo por conversación con y sin caché.

## 8. Pruebas e integración continua

- Una prueba por criterio de aceptación con un modelo simulado que produce las decisiones esperadas.
- Las pruebas de base usan Postgres con pgvector en un contenedor de prueba. Los embeddings y el reranker se reemplazan por versiones deterministas de prueba, así no se descargan modelos.
- Pruebas propias del buscador: cada filtro, los sinónimos, los trigramas, el diagnóstico de condición vacía, la verificación final y el reindexado por hash.
- Pruebas del flujo de aprobación: la solicitud crea su hilo, la conversación sigue, el panel aprueba o rechaza, el rechazo sin motivo falla, el aviso llega y la decisión se registra aunque la conversación ya no esté activa.
- GitHub Actions corre formato, lint, tipos y pruebas en cada push. Las evaluaciones con el modelo real quedan fuera por costo. El archivo del flujo de trabajo se escribe desde la terminal de la PC del responsable, porque la herramienta de copia de archivos no permite escribir en `.github/workflows`.

## 9. Documentación

- README con qué hace, cómo levantarlo con y sin credencial, los números de las evaluaciones, el costo real, el GIF y el diagrama de arquitectura.
- `02-DOCS/decisiones.md` con cada decisión, sus alternativas y los números que la respaldan, como en el agente de atención.
- Tabla de licencias de los modelos y las dependencias principales.

## 10. Secuencia

| Tarea | Entrega | Revisión del responsable |
|---|---|---|
| T1 | Repositorio con rsc-harness y Ponytail, constitución, `pyproject.toml`, `docker compose` con Postgres, CI | — |
| T2 | Generador del catálogo y muestra de diez productos con fichas | Sí, antes de generar todo |
| T3 | Catálogo, fichas, sinónimos, políticas y pedidos completos, con su validador | — |
| T4 | Conjuntos de evaluación de búsqueda e interpretación | Sí, una muestra |
| T5 | Esquema, carga, fragmentación e indexado incremental al arrancar | — |
| T6 | Buscadores, página del buscador y evaluación 7.1 de las configuraciones; elección de modelos | Sí, con los números |
| T7 | Dominio: carrito, pedidos, recomendaciones, devoluciones y avisos, con sus reglas | — |
| T8 | Grafos, herramientas, traspaso, aprobación en hilo propio, caché y streaming | — |
| T9 | Chat, buscador y panel del operador con Hallmark y Wada | Sí, en Brave |
| T10 | Evaluaciones 7.2 a 7.4 con el modelo real | Sí, con los resultados |
| T11 | README, decisiones, licencias, diagrama, GIF y archivo de verificación | Sí, antes de publicar |

## 11. Riesgos

| Riesgo | Efecto | Qué se hace |
|---|---|---|
| El reranker es lento en CPU | Respuestas de varios segundos | Solo reordena 20 fragmentos cortos; se mide y se quita si no se justifica |
| Descarga inicial de modelos (unos 230 MB) | El primer arranque tarda | Volumen persistente y aviso en el README con el tamaño de cada descarga |
| Fichas con datos que contradicen los atributos | Respuestas incorrectas atribuidas a la ficha | Validador de números contra atributos antes de cargar |
| Consultas de evaluación escritas mirando el texto de las fichas | Métricas infladas | Redactar por intención, revisar una muestra y medir aparte las consultas sin palabras en común |
| Pocas consultas por tipo | Diferencias entre configuraciones que son ruido | Intervalos de confianza y no declarar mejora sin significancia |
| El modelo entiende mal montos o medidas | Búsquedas correctas sobre condiciones equivocadas | Condiciones visibles para el cliente, evaluación 7.2 y normalización en código donde falle |
| Aviso de aprobación fuera del turno | El cliente no se entera | Tabla de avisos, consulta periódica del chat y entrega del aviso al historial |
| Costo de generar fichas y correr evaluaciones | Gasto con la clave del responsable | Modelo chico, estimación antes de correr, caché de instrucciones y costo real en el README |

## 12. Pendientes

- **Búsqueda descriptiva.** La búsqueda híbrida queda en un MRR de 0,67 sobre las 35 consultas descriptivas. Lo probado y descartado está en las decisiones del 9 de diciembre de 2026: pesos de fusión por tipo de consulta (no generalizó) y reordenador de productos (mejora no concluyente, +260 ms). Próximos pasos posibles:
  - ampliar el conjunto de validación a 50 consultas o más, porque con 15 los intervalos son de ±0,2;
  - medir cuánto resuelve el asistente al traducir descripciones a filtros ("grande para muchos" a capacidad, "de vincha" a tipo), con la evaluación 7.2;
  - volver a medir el reordenador de productos con el conjunto ampliado.

## Revisiones

| Fecha | Cambio |
|---|---|
| 2026-12-09 | Borrador inicial. |
| 2026-12-09 | Mejoras de la revisión a fondo: aprobación en hilo propio sin trabar la conversación, trigramas y sinónimos, evaluación de la interpretación, intervalos de confianza, buscador sin credencial, caché de instrucciones, streaming, reindexado por hash, consistencia del juez, integración continua y tabla de licencias. |
| 2026-12-09 | Aprobado por el responsable (respuesta: "si") junto con la spec revisada. |
| 2026-12-09 | Sin la página aparte del buscador: lo que encuentra cada búsqueda se muestra en el panel de la consola, junto a cada respuesta. Pedido por el responsable. |
| 2026-12-10 | T10 hecho: evaluaciones 7.2, 7.3 y 7.4 con el modelo real, con juez Claude Sonnet 5.5. Lo que encontraron se corrigió en las instrucciones, las herramientas y la política de medios de pago; los resultados están en `evals/*/resultados/`. |
