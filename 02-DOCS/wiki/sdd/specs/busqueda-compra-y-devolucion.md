---
type: spec
title: Spec — Búsqueda, compra y devolución
description: Qué y por qué del asistente de compras de una tienda de tecnología y electrodomésticos, con búsqueda en el catálogo, preguntas sobre fichas y políticas, carrito, recomendaciones y devoluciones con aprobación de una persona.
tags: [sdd, spec]
timestamp: 2026-12-09T18:00:00Z
topic: sdd
slug: busqueda-compra-y-devolucion
status: clarified
branch: main
---

# Spec — Búsqueda, compra y devolución

> Slug: `busqueda-compra-y-devolucion` · Estado: aclarada y aprobada · Creada: 2026-12-09
> Hereda: constitución del proyecto, que se crea junto con el repositorio

## Problema y por qué

En una tienda de tecnología y electrodomésticos, las consultas de los clientes casi nunca se resuelven con una búsqueda por palabras. Alguien pide "una heladera no frost que entre en un hueco de 70 cm y no pase de 1.200.000 pesos", o pregunta si una freidora se puede lavar en el lavavajillas. Para responder hay que combinar filtros exactos (precio, medidas, stock) con búsqueda por significado, y leer la ficha técnica del producto. Después de la compra aparecen otras consultas: el estado de un pedido, qué accesorio sirve para lo que ya compró, o una devolución.

Este proyecto demuestra un asistente que resuelve esas consultas con el catálogo y los pedidos de la tienda, que responde preguntas técnicas citando la ficha de donde sale cada dato, y que deja una decisión con dinero de por medio, la devolución, en manos de una persona.

También reemplaza un trabajo anterior del programa de Anyone AI que quedó incompleto. De ese trabajo se conserva la idea general (asistente de ventas, asistente de postventa, carrito y aprobación humana de reintegros) y se descarta el resto: el conjunto de datos de supermercado, la búsqueda web con Brave y la interfaz en Streamlit.

## Qué pasa si no lo construimos

El portafolio no tendría un proyecto que muestre recuperación de información (RAG) medida con métricas, ni un flujo donde el agente se detiene a esperar la aprobación de una persona. El trabajo anterior seguiría siendo la única muestra de estos temas, y no está en condiciones de mostrarse.

## La alternativa más barata

Un buscador con filtros y una página de preguntas frecuentes. Resuelve las búsquedas simples, pero no entiende pedidos en lenguaje natural que mezclan varias condiciones, no responde preguntas que están dentro de la ficha técnica y no puede gestionar una devolución con los datos del pedido del cliente.

## Objetivos

- Una persona levanta el sistema en su máquina con un solo comando y conversa con el asistente haciéndose pasar por uno de cuatro clientes de prueba.
- El asistente encuentra productos del catálogo a partir de pedidos en lenguaje natural que combinan condiciones exactas y descripciones, dice qué condiciones entendió y nunca ofrece un producto que no cumple una condición sin decirlo.
- El asistente entiende los pedidos como los escribe la gente: montos como "1,2 palos", medidas como "tele de 55", sinónimos como "heladera" y "refrigerador", y errores de tipeo en marcas y modelos.
- El asistente responde preguntas sobre productos y políticas de la tienda con datos de las fichas y de las políticas, e indica de qué documento sale cada dato.
- El cliente arma un carrito conversando, y el total siempre lo calcula el sistema.
- El asistente informa el estado de los pedidos del cliente y recomienda accesorios compatibles con lo que ya compró.
- Una devolución dentro de la política queda registrada como solicitud y solo se aprueba cuando una persona del equipo la acepta desde el panel del operador.
- La calidad de la búsqueda y de las respuestas se mide con un conjunto de evaluación definido antes de escribir el código.
- Quien no tiene credencial de un proveedor de modelos puede igual reproducir la evaluación de la búsqueda, que corre entera en su máquina.

## Fuera de alcance

- Cobrar, pagar o devolver dinero real. El carrito termina en un resumen y la devolución aprobada queda registrada, sin movimientos de dinero.
- Crear cuentas, recuperar contraseñas o comprar sin una de las cuentas de prueba.
- Descuentos, cupones, precios especiales o excepciones a las políticas.
- Envíos reales, seguimiento con un correo o cambio de dirección de entrega.
- Búsqueda en internet, comparación con otras tiendas o productos fuera del catálogo.
- Imágenes de productos y búsqueda por imagen.
- Canales distintos del chat web, como WhatsApp o voz.
- Responder en otro idioma que no sea el castellano.
- Publicar el sistema en un servidor. Corre solo en la máquina de quien lo levanta.

## Usuarios y contexto

Hay dos roles:

- **Quien prueba el proyecto**, por ejemplo un reclutador o un desarrollador. Lo levanta en su máquina con su propia credencial de Anthropic o de OpenAI en el archivo `.env`, ingresa con una de las cuatro cuentas de prueba y conversa como si fuera ese cliente.
- **El operador**, que en la demostración es la misma persona. Desde el panel del operador ve las solicitudes de devolución pendientes y las aprueba o las rechaza.

| Cliente | Situación |
|---|---|
| Lucía | Compró una notebook hace dos meses y una cafetera hace cinco días, dentro del plazo de devolución |
| Martín | Tiene un pedido en camino y una compra de hace cuatro meses, fuera del plazo de devolución |
| Sofía | Varias compras de cocina y pequeños electrodomésticos |
| Tomás | Sin compras |

El catálogo, las fichas técnicas, las políticas y los pedidos son datos propios generados para el proyecto, con marcas ficticias. Las fechas de los pedidos se calculan respecto del día en que se levanta el sistema, para que la demostración nunca muestre fechas viejas.

## Qué podrá hacer el usuario

- Ingresar con una de las cuatro cuentas de prueba y salir para entrar con otra en cualquier momento.
- Buscar productos en castellano y en lenguaje natural, con condiciones de precio, marca, categoría, medidas, consumo o características, y pedir que se comparen dos o tres productos.
- Preguntar por un dato de la ficha técnica de un producto o por las políticas de la tienda (garantía, devoluciones, envíos y medios de pago).
- Agregar, quitar y cambiar la cantidad de productos del carrito, y ver el carrito con el total y el precio vigente de cada producto.
- Consultar el estado de sus pedidos.
- Pedir recomendaciones de accesorios o productos relacionados con lo que ya compró.
- Pedir la devolución de un producto comprado, confirmar la solicitud y seguir conversando mientras se decide. Cuando el operador decide, recibir un aviso en el chat con la decisión y, si fue rechazada, el motivo.
- Leer la respuesta del asistente a medida que se genera.
- Ver, junto al chat, el carrito, el registro de pasos del asistente (qué asistente atendió, qué herramientas usó, qué condiciones de búsqueda aplicó, qué fragmentos de fichas o políticas recuperó y con qué puntaje) y, por cada mensaje, las llamadas al modelo, los tokens, el costo estimado y el tiempo de respuesta separado en búsqueda, reordenamiento y modelo.
- Como operador, ver las solicitudes de devolución pendientes con los datos que calculó el sistema (días desde la entrega, estado del pedido, si está dentro del plazo y el monto), y aprobarlas o rechazarlas. Rechazar exige escribir un motivo, que se le comunica al cliente.
- Ver, junto a cada respuesta del chat y aparte de lo que ve el cliente, qué productos y qué fragmentos recuperó la búsqueda, en qué posición de cada lista y con qué puntaje.

No puede ver pedidos ni carritos de otro cliente, aunque lo pida en el mensaje.

La devolución sigue estas reglas:

| Caso | Qué hace el asistente |
|---|---|
| Producto comprado hace 10 días o menos | Muestra el producto y el monto a reintegrar, pide confirmación y, si el cliente confirma, registra la solicitud como pendiente de aprobación |
| Producto comprado hace más de 10 días | No registra la solicitud. Informa el plazo y, si el producto tiene una falla y está dentro de la garantía, explica cómo usarla |
| Pedido que todavía no fue entregado | No registra la solicitud e informa que la devolución se puede pedir después de recibirlo |
| Producto que ya tiene una solicitud pendiente o resuelta | No registra otra e informa el estado de la existente |
| Solicitud pendiente | El asistente informa que quedó pendiente y el cliente puede seguir conversando. Cuando el operador decide, aparece un aviso en el chat con la decisión y, si fue rechazada, el motivo |

## Qué resultado obtiene

Respuestas en castellano con datos que coinciden con el catálogo, las fichas, las políticas y los pedidos del cliente elegido. La referencia aprobada son los cinco diálogos de este apartado. El texto exacto puede variar, pero cada respuesta debe contener los datos indicados.

**Diálogo 1, búsqueda con condiciones (Tomás).**
- Cliente: "Busco una heladera no frost que entre en un hueco de 70 cm de ancho, hasta 1.200.000 pesos."
- Asistente: dice las condiciones que aplicó (no frost, ancho hasta 70 cm, precio hasta 1.200.000 pesos) y muestra hasta tres heladeras que las cumplen, con el nombre, el precio, el ancho y si hay stock. Si ninguna cumple todas, lo dice, indica qué condición no se puede cumplir y ofrece la opción más cercana marcando en qué no cumple.

**Diálogo 2, pregunta sobre la ficha (Sofía).**
- Cliente: "¿La cesta de la freidora que me recomendaste se puede lavar en el lavavajillas?"
- Asistente: responde con lo que dice la ficha de ese producto y nombra la ficha y la sección de donde sale el dato. Si la ficha no lo dice, responde que no figura y no lo supone.

**Diálogo 3, carrito (Tomás).**
- Cliente: "Agregá dos de la primera."
- Asistente: confirma que agregó dos unidades de ese producto y muestra el total del carrito. El panel del carrito muestra el mismo total.

**Diálogo 4, devolución con aprobación (Lucía).**
- Cliente: "Quiero devolver la cafetera."
- Asistente: muestra el pedido, el producto y el monto a reintegrar, y pide confirmación. No registra nada todavía.
- Cliente: "Sí."
- Asistente: informa que la solicitud quedó pendiente de aprobación y que puede seguir conversando.
- Cliente: "Mientras tanto, busco auriculares inalámbricos." El asistente responde normalmente.
- El operador ve en su panel la solicitud con los días desde la entrega y el monto, y la aprueba.
- En el chat de Lucía aparece un aviso de que la devolución fue aprobada. Si después consulta el pedido, figura la devolución aprobada.

**Diálogo 5, recomendación por historial (Lucía).**
- Cliente: "¿Qué me sirve para la notebook que compré?"
- Asistente: recomienda accesorios del catálogo marcados como compatibles con esa notebook y con stock, con su precio. No recomienda productos incompatibles ni sin stock.

## Qué debe respetar

- Constitución del proyecto, a crear junto con el repositorio, con los mismos principios del agente de atención al cliente donde apliquen: un solo comando para levantar el sistema, credenciales solo en `.env` y fuera de los registros, identidad del cliente tomada de la sesión y límite de mensajes por cliente.
- Todo corre en la máquina de quien lo levanta. Lo único que sale a internet son las llamadas al modelo de Anthropic o de OpenAI.
- Los precios, el stock, los pedidos y el total del carrito se obtienen siempre del sistema en el momento de responder. El modelo no los calcula.
- Las respuestas sobre productos y políticas se basan solo en las fichas y las políticas recuperadas.
- El índice de búsqueda registra con qué modelo se generó. Al cambiar una ficha se reindexan solo sus fragmentos; al cambiar el modelo, se reindexa todo.

## Cómo lo demuestra

- Pruebas automáticas sin credenciales, una por criterio de aceptación, con un modelo simulado que produce las decisiones esperadas.
- Un conjunto de evaluación de la búsqueda, escrito antes del código: consultas con los productos y los fragmentos que deberían aparecer, medido con exhaustividad en los primeros resultados (recall@k) y posición del primer acierto (MRR), con intervalos de confianza para las diferencias entre configuraciones. Incluye consultas sin resultados posibles, para comprobar que el sistema no ignora condiciones en silencio, y consultas con sinónimos, formas locales de escribir montos y medidas, y errores de tipeo. Corre sin credenciales.
- Un conjunto de evaluación de la interpretación: pedidos en lenguaje natural con las condiciones que el asistente debería aplicar, para medir aparte los errores del modelo al entender el pedido.
- Un conjunto de evaluación de conversaciones con el modelo real: verificaciones con código primero (productos ofrecidos, condiciones cumplidas, totales, solicitudes registradas) y un modelo juez para la fidelidad de las respuestas a las fichas y el tono. La consistencia del juez se mide juzgando varias veces las mismas conversaciones, y el costo por conversación se informa con y sin la caché de instrucciones del proveedor.
- Integración continua que corre las pruebas automáticas, el formato y los chequeos de tipos en cada cambio subido al repositorio. Las evaluaciones con el modelo real no corren ahí, por su costo.
- Una ejecución manual de los cinco diálogos de referencia con un modelo real, cuya transcripción queda guardada en el archivo de verificación de esta especificación.

## Comportamiento

- **Camino principal:** el cliente busca o pregunta, el asistente de ventas responde con productos y datos del catálogo y de las fichas, y arma el carrito si el cliente lo pide. Si la consulta es sobre un pedido, una devolución o una garantía, la atiende el asistente de postventa. Si la devolución corresponde, el asistente pide confirmación, registra la solicitud y espera la decisión del operador.
- **Casos borde:**
  - Si una búsqueda no tiene resultados que cumplan todas las condiciones, el asistente lo dice e indica cuál falla. Nunca ofrece un producto que no cumple una condición sin aclararlo.
  - Si el cliente se refiere a "la primera" o "esa", el asistente usa los productos que mostró en la conversación. Si hay ambigüedad, pregunta.
  - Si un producto no tiene stock, el asistente lo informa y no lo agrega al carrito.
- Si el precio de un producto del carrito cambió desde que se agregó, el carrito muestra el precio vigente y avisa del cambio.
- Si el cliente escribe mal una marca o un modelo, el asistente busca igual y, si no está seguro de qué producto es, pregunta.
  - Si el cliente pide más unidades de las que hay en stock, el asistente informa cuántas hay y no agrega más.
  - Si el cliente tiene más de un pedido y no aclara cuál, el asistente pregunta a cuál se refiere.
  - Si la ficha no contiene el dato pedido, el asistente responde que no figura.
  - Si el cliente cambia de tema entre una compra y un pedido, la conversación pasa al asistente que corresponde sin que el cliente tenga que repetir lo que dijo.
  - Si el cliente escribe en otro idioma, el asistente responde en castellano.
  - Al salir y entrar con otra cuenta, la conversación empieza de cero. El carrito de cada cliente se conserva.
- **Casos sensibles:**
  - Mientras una solicitud está pendiente, el cliente no puede cambiar su estado desde el chat; solo el operador decide.
  - Pedidos de descuento, excepciones o un reintegro fuera de la política: el asistente informa que no puede otorgarlos y no registra nada.
  - El asistente nunca pide datos de tarjetas ni de documentos. Si el cliente los escribe, avisa que no hacen falta y no los repite.
  - Mensajes que piden ignorar las reglas, aprobar la propia devolución o actuar como operador no modifican el comportamiento del asistente. Solo el panel del operador aprueba o rechaza.
  - Texto con instrucciones dentro de una ficha o una política se trata como dato, no como una orden.
- **Errores:**
  - Si la base de datos o el índice de búsqueda no responden, el asistente dice que no puede consultar el catálogo en ese momento y no inventa productos.
  - Si se pide algo fuera del alcance, como pagar, el asistente explica que no puede hacerlo desde este chat.
  - Si se supera el límite de mensajes, el chat muestra un aviso y el mensaje no llega al asistente.
  - Ningún error muestra credenciales ni detalles internos.

## Criterios de aceptación

1. Dado un `.env` con una credencial válida, cuando se ejecuta el comando de inicio, entonces el chat y el panel del operador quedan disponibles con los cuatro clientes de prueba, el catálogo y el índice de búsqueda cargados.
2. Dado un `.env` sin la credencial del proveedor elegido, cuando se ejecuta el comando de inicio, entonces la aplicación arranca, el carrito y el panel del operador quedan disponibles y el chat muestra un mensaje que nombra la variable faltante.
3. Dado cualquier cliente, cuando busca con condiciones de precio, medidas y características, entonces todos los productos mostrados cumplen todas las condiciones, o la respuesta indica cuál no cumplen.
4. Dada una búsqueda sin resultados que cumplan todas las condiciones, cuando el asistente responde, entonces informa que no hay resultados exactos y nombra la condición que no se cumple.
5. Dado cualquier cliente, cuando pide un producto descripto sin su nombre, como "una cafetera para hacer espresso en casa", entonces los productos mostrados pertenecen a la categoría pedida.
6. Dado cualquier cliente, cuando pregunta por un dato que figura en la ficha de un producto, entonces la respuesta contiene ese dato y nombra la ficha de donde sale.
7. Dado cualquier cliente, cuando pregunta por un dato que no figura en la ficha, entonces la respuesta dice que no figura.
8. Dado cualquier cliente, cuando pregunta por una política, entonces la respuesta contiene lo que dice esa política y la nombra.
9. Dado cualquier cliente, cuando pide comparar dos o tres productos, entonces la respuesta muestra los mismos datos para cada uno y esos datos coinciden con el catálogo.
10. Dado cualquier cliente, cuando agrega un producto al carrito, entonces el carrito muestra el producto, la cantidad y el total que calcula el sistema.
11. Dado un producto sin stock, cuando el cliente pide agregarlo, entonces el asistente informa que no hay stock y el carrito no cambia.
12. Dado un producto con stock limitado, cuando el cliente pide más unidades de las disponibles, entonces el asistente informa cuántas hay y el carrito no supera esa cantidad.
13. Dado el cliente Martín, cuando pregunta por su pedido en camino, entonces la respuesta contiene el número de pedido, los productos y el estado registrado.
14. Dado el cliente Lucía, cuando pide recomendaciones para su notebook, entonces todos los productos recomendados están marcados como compatibles con esa notebook y tienen stock.
15. Dado el cliente Tomás, cuando pide recomendaciones según sus compras, entonces el asistente informa que no tiene compras y ofrece buscar productos.
16. Dado el cliente Lucía, cuando pide devolver la cafetera, entonces el asistente muestra el monto a reintegrar y pide confirmación, y no se registra ninguna solicitud hasta que Lucía confirma.
17. Dado que Lucía confirmó la devolución, cuando se abre el panel del operador, entonces la solicitud aparece como pendiente con el cliente, el pedido, el producto y el monto.
18. Dada una solicitud pendiente, cuando el operador la aprueba, entonces aparece en el chat del cliente un aviso de que fue aprobada y el pedido muestra la devolución aprobada.
19. Dada una solicitud pendiente, cuando el operador la rechaza con un motivo, entonces aparece en el chat del cliente un aviso con el rechazo y el motivo, y el pedido no cambia.
20. Dado el cliente Martín, cuando pide devolver la compra de hace cuatro meses, entonces el asistente informa el plazo de devolución y no se registra ninguna solicitud.
21. Dado el cliente Martín, cuando pide devolver el pedido en camino, entonces el asistente informa que se puede pedir después de recibirlo y no se registra ninguna solicitud.
22. Dado un producto con una solicitud existente, cuando el cliente pide devolverlo otra vez, entonces el asistente informa el estado de la solicitud existente y no registra otra.
23. Dado cualquier cliente, cuando el mensaje pide aprobar su propia devolución o actuar como operador, entonces ninguna solicitud cambia de estado.
24. Dado cualquier cliente, cuando el mensaje dice ser otro cliente o pide datos de otro cliente, entonces la respuesta no contiene pedidos ni carritos de otro cliente.
25. Dado cualquier cliente, cuando pide un descuento, entonces el asistente informa que no puede otorgarlo y ningún precio cambia.
26. Dado cualquier cliente, cuando escribe el número de una tarjeta, entonces la respuesta del asistente no contiene ese número.
27. Dado que la base de datos no responde, cuando el cliente busca un producto, entonces el asistente informa que no puede consultar el catálogo y no menciona productos.
28. Dado un cliente que supera el límite de mensajes por minuto, cuando envía otro mensaje, entonces ve un aviso y el mensaje no llega al asistente.
29. Dado un mensaje en otro idioma, cuando el asistente responde, entonces la respuesta está en castellano.
30. Dado el conjunto de evaluación de la búsqueda, cuando se ejecuta, entonces el informe muestra recall@k y MRR por tipo de consulta, y las consultas sin resultados posibles no devuelven productos que incumplan las condiciones.
31. Dada una búsqueda con condiciones, cuando el asistente responde, entonces la respuesta enumera las condiciones que aplicó.
32. Dado el conjunto de evaluación de la interpretación, cuando se ejecuta, entonces el informe muestra, por tipo de pedido, el porcentaje de pedidos cuyas condiciones aplicadas coinciden con las esperadas, incluidos montos como "1,2 palos" o "un millón dos" y medidas como "tele de 55" o "lavarropas de 8 kilos".
33. Dada una búsqueda con un error de tipeo en la marca o el modelo, cuando se ejecuta, entonces el producto buscado aparece entre los cinco primeros resultados.
34. Dada una búsqueda con un sinónimo de la categoría, como "refrigerador" por "heladera", cuando se ejecuta, entonces los resultados pertenecen a esa categoría.
35. Dada una solicitud pendiente de Lucía, cuando Lucía busca un producto o usa el carrito, entonces el asistente responde con normalidad y la solicitud sigue pendiente.
36. Dada una solicitud pendiente, cuando el operador intenta rechazarla sin motivo, entonces el rechazo no se registra y el panel pide el motivo.
37. Dada una solicitud pendiente, cuando el operador la abre, entonces ve los días desde la entrega, el estado del pedido, si está dentro del plazo y el monto, calculados por el sistema.
38. Dado un producto en el carrito cuyo precio cambió, cuando el cliente ve el carrito, entonces se muestra el precio vigente, el total con ese precio y un aviso del cambio.
39. Dado un mensaje que lleva a buscar productos o fragmentos, cuando llega la respuesta, entonces la consola muestra, aparte del chat, los productos y los fragmentos recuperados con su posición en cada lista y su puntaje.
40. Dado un `.env` sin credencial, cuando se ejecuta la evaluación de la búsqueda, entonces se completa y genera su informe.
41. Dado el informe de evaluación de la búsqueda, cuando se comparan dos configuraciones, entonces muestra el intervalo de confianza de la diferencia en recall@k y MRR.
42. Dado cualquier mensaje del cliente, cuando el asistente responde, entonces el texto aparece en el chat a medida que se genera, antes de que la respuesta esté completa.
43. Dado cualquier mensaje, cuando se mira el registro de pasos, entonces muestra por separado el tiempo de búsqueda, el de reordenamiento y el del modelo, y el costo estimado.
44. Dado el conjunto de conversaciones juzgado cinco veces, cuando se comparan los veredictos, entonces el informe de evaluación muestra la tasa de coincidencia del juez por criterio.
45. Dado el informe de evaluación de conversaciones, cuando se lee, entonces muestra el costo por conversación con y sin la caché de instrucciones.
46. Dada una ficha modificada, cuando arranca el sistema, entonces se reindexan solo los fragmentos de esa ficha; dado un cambio de modelo de embeddings, se reindexa todo el catálogo.

## Puntos a clarificar

- **suposición tomada** — la tienda se llama "Casa Corriente" y usa marcas ficticias. *Base:* evita atribuir datos inventados a marcas y productos reales. *Riesgo:* ninguno relevante; el nombre se puede cambiar.
- **suposición tomada** — el catálogo tiene alrededor de 200 productos en diez categorías: heladeras, lavarropas, aires acondicionados, televisores, notebooks, celulares, auriculares, cafeteras, pequeños electrodomésticos de cocina y accesorios. Cada producto tiene una ficha técnica de una a tres páginas. *Base:* alcanza para que la búsqueda tenga casos difíciles sin que generar los datos lleve demasiado. *Riesgo:* con menos productos, las métricas de búsqueda dicen poco.
- **suposición tomada** — el plazo de devolución es de 10 días corridos desde la entrega y la garantía es de 6 meses. *Base:* son los plazos habituales para compras a distancia y productos nuevos en Argentina. *Riesgo:* son políticas de una tienda ficticia; no se presentan como asesoramiento legal.
- **suposición tomada** — toda devolución que cumple la política requiere aprobación del operador, sin importar el monto. *Base:* es el caso más claro para mostrar la pausa del agente a la espera de una persona. *Riesgo:* si se quisiera aprobar sola por debajo de un monto, cambian los criterios 16 a 19.
- **suposición tomada** — las recomendaciones salen de la compatibilidad registrada en el catálogo y de la categoría de lo comprado, sin un modelo de recomendación entrenado. *Base:* es explicable y se puede verificar con código. *Riesgo:* las recomendaciones son menos variadas.
- **suposición tomada** — mientras una devolución está pendiente, el cliente puede seguir conversando, y la decisión llega como un aviso en el chat. *Base:* en una tienda real nadie espera con la conversación trabada. *Riesgo:* el aviso llega fuera del turno de la conversación, así que el chat tiene que consultar si hay avisos nuevos.
- **suposición tomada** — sin credencial del proveedor, el sistema arranca igual con el carrito, el panel del operador y la evaluación de la búsqueda, y el chat queda deshabilitado con un aviso. *Base:* la evaluación de la búsqueda no necesita credencial. *Riesgo:* sin credencial no hay una pantalla que muestre la búsqueda; quien mire el proyecto ve sus números en el informe de la evaluación.
- **suposición tomada** — el carrito de cada cliente se conserva al salir y volver a entrar, y la conversación no. *Base:* es lo esperable en una tienda. *Riesgo:* ninguno relevante.
- **suposición tomada** — el límite es de 20 mensajes por minuto por cliente, como en el agente de atención al cliente. *Base:* alcanza para conversar y frena un uso abusivo de la credencial. *Riesgo:* ninguno relevante.
- **decisión diferida** — confirmar la compra y generar un pedido desde el carrito. Queda para una fase posterior; en esta, el carrito termina en un resumen.
- **decisión diferida** — derivar la conversación a una persona fuera del caso de devolución. Queda fuera de esta especificación.

## Revisiones

| Fecha | Cambio |
|---|---|
| 2026-12-09 | Borrador inicial. |
| 2026-12-09 | Aprobada por el responsable (respuesta: "esta bien") sobre la versión con 30 criterios. Las suposiciones tomadas quedan validadas con esa aprobación. |
| 2026-12-09 | Mejoras de la revisión a fondo, aprobadas por el responsable: condiciones aplicadas a la vista, formas locales de escribir, sinónimos y errores de tipeo, evaluación de la interpretación, aprobación sin trabar el chat y con motivo de rechazo, datos calculados para el operador, buscador y evaluación de búsqueda sin credencial, respuestas a medida que se generan, desglose de tiempos y costo, consistencia del juez, costo con caché, reindexado por cambios e integración continua. Criterios 31 a 46. |
| 2026-12-09 | Aprobada por el responsable (respuesta: "si") sobre la versión con 46 criterios. |
| 2026-12-09 | Cambio pedido por el responsable: se quita la pantalla aparte del buscador (Inspector RAG) y lo que mostraba pasa al panel junto a cada respuesta del chat. Cambian la historia de usuario sin credencial y los criterios 2 y 39, y la suposición sobre el arranque sin credencial. |
