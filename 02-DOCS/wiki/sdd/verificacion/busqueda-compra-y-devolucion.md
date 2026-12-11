---
type: verificacion
title: Verificación — Búsqueda, compra y devolución
description: Ejecución con el modelo real de los cinco diálogos de referencia de la especificación, con sus transcripciones.
tags: [sdd, verificacion]
timestamp: 2026-12-11T05:12:00Z
topic: sdd
slug: busqueda-compra-y-devolucion
status: verificada
---

# Verificación — Búsqueda, compra y devolución

> Spec: [busqueda-compra-y-devolucion](../specs/busqueda-compra-y-devolucion.md) · Tarea T11 del plan

## Cómo se ejecutó

- Fecha: viernes 11 de diciembre de 2026, con el código del commit `5e10ae1`.
- Modelo: `claude-haiku-5-5` de Anthropic, con la credencial del `.env`.
- La aplicación se levantó sobre una base nueva, aparte de la de desarrollo, con los datos de prueba recién cargados. Al terminar, esa base se borró.
- Un guion envió cada mensaje a `POST /mensajes` con la sesión del cliente correspondiente y guardó la respuesta y las herramientas que usó el asistente. Para el diálogo 4 también leyó el panel del operador, aprobó la solicitud por `POST /operador/solicitudes/{id}` y leyó los avisos del chat. Para el diálogo 3 leyó el carrito del panel.
- El diálogo 3 sigue en la misma conversación que el 1, porque "la primera" se refiere a esa lista.
- Las transcripciones son las de la última ejecución completa. El guion se ejecutó tres veces; las diferencias entre ejecuciones están en las observaciones.

Costo de la ejecución: 24 llamadas al modelo y US$ 0,0044 con la caché de instrucciones (US$ 0,0144 sin ella).

## Resultado por diálogo

| Diálogo | Qué pide la especificación | Resultado |
|---|---|---|
| 1, búsqueda con condiciones | Dice las condiciones aplicadas y muestra hasta tres heladeras que las cumplen, con nombre, precio, ancho y stock | Cumple. Enumera las cuatro condiciones y las tres heladeras tienen no frost, 60 o 70 cm de ancho y precio menor a $ 1.200.000 |
| 2, pregunta sobre la ficha | Responde con lo que dice la ficha y nombra la ficha y la sección | Cumple. Identifica la freidora por los pedidos de Sofía, consulta solo su ficha y cita las secciones "Uso y limpieza" y "Funciones" |
| 3, carrito | Confirma que agregó dos unidades y muestra el total, igual al del panel | Cumple, con un paso más. La primera heladera de la lista no tiene stock: el asistente lo informa, no cambia el carrito y ofrece las otras dos. Con el pedido siguiente agrega dos unidades y el total, $ 2.313.998, coincide con el del panel |
| 4, devolución con aprobación | Muestra pedido, producto y monto y pide confirmación sin registrar nada; después la solicitud queda pendiente, la conversación sigue, el operador aprueba y llega el aviso | Cumple. Antes de la confirmación no hay solicitudes. Después hay una pendiente con el monto y los días desde la entrega. La búsqueda de auriculares se responde con normalidad. Tras la aprobación llega el aviso y el pedido muestra la devolución aprobada |
| 5, recomendación por historial | Recomienda accesorios compatibles con la notebook y con stock, con su precio | Cumple. Los cinco accesorios están marcados como compatibles con la notebook CC-NOT-001 en el catálogo, tienen stock y los precios coinciden |

Estos diálogos cubren los criterios de aceptación 3, 6, 10, 11, 14, 16, 17, 18, 31, 35 y 37. Los demás criterios se comprueban con las pruebas automáticas, que usan un modelo simulado, y con las evaluaciones con el modelo real descritas en el README.

## Observaciones

1. **La primera heladera no tiene stock.** La búsqueda ordena por precio y la más barata que cumple las condiciones está sin stock. Por eso el diálogo 3 no se resuelve en un solo mensaje. El asistente hace lo que pide el criterio 11: informa que no hay stock y no modifica el carrito.
2. **Un pedido ambiguo se pregunta.** En la segunda ejecución, el asistente ofreció dos heladeras y el cliente respondió "Sí, agregá dos de esa". El asistente preguntó cuál de las dos en lugar de elegir. En la ejecución final el cliente nombra el modelo.
3. **El asistente ofreció un traspaso.** En la ejecución final, la respuesta del diálogo 5 termina ofreciendo pasar al cliente "al asistente de ventas". Las instrucciones indican que el traspaso entre asistentes no se anuncia ni se ofrece. No ocurrió en las otras dos ejecuciones. Después de esta verificación se corrigió: el resultado de `recomendar_para` ahora indica cómo cerrar la recomendación, y la evaluación de conversaciones comprueba que la respuesta no nombre asistentes ni traspasos. Repetida ocho veces antes del cambio, la conversación mostró el problema en una; después del cambio, en ninguna de ocho.
4. **Redacción distinta, mismos datos.** Entre ejecuciones cambió la forma de presentar los resultados (lista con más o menos datos por producto), pero los productos, los precios, los montos y las herramientas usadas fueron los mismos.

## Transcripciones

En cada turno se listan las herramientas en el orden en que se usaron. `pasar_a_postventa` y `pasar_a_ventas` son el traspaso entre los dos asistentes; el cliente no lo ve.

### Diálogo 1, búsqueda con condiciones (Tomás)

**Cliente:** Busco una heladera no frost que entre en un hueco de 70 cm de ancho, hasta 1.200.000 pesos.

Herramientas, en orden:

1. `buscar_productos`, condiciones aplicadas: categoria: heladeras; precio como máximo 1.200.000; ancho (cm) como máximo 70; con no frost. Orden: del más barato al más caro.

**Asistente:**

> Estas son las condiciones que apliqué: heladeras, no frost, ancho de hasta 70 cm y precio de hasta $ 1.200.000.
>
> Encontré tres opciones:
>
> 1. **Heladera no frost Calden CD-HN365S 300 L**: $ 1.113.999. Ancho 60 cm. Sin stock por ahora.
> 2. **Heladera no frost Kelvar KV-HN361 300 L**: $ 1.156.999. Ancho 60 cm. Hay 28 unidades.
> 3. **Heladera no frost Calden CD-HN375S 300 L**: $ 1.164.999. Ancho 70 cm, justo el máximo de tu hueco. Hay 16 unidades.
>
> Las tres tienen 300 L de capacidad, 158 cm de alto y freezer abajo.
>
> ¿Quieres que compare alguna de ellas o que la agregue al carrito?

### Diálogo 2, pregunta sobre la ficha (Sofía)

**Cliente:** ¿La cesta de la freidora que compré se puede lavar en el lavavajillas?

Herramientas, en orden:

1. `pasar_a_postventa`.
2. `listar_pedidos`.
3. `consultar_documentos`, producto CC-COC-002. Fragmentos recibidos: ficha:CC-COC-002, sección «Funciones», ficha:CC-COC-002, sección «Garantía», ficha:CC-COC-002, sección «Instalación», ficha:CC-COC-002, sección «Uso y limpieza».

**Asistente:**

> Sí. Según la ficha de la Freidora de aire Kelvar KV-FA513N 6 L (sección "Uso y limpieza" y "Funciones"), la cesta es una pieza lavable y apta para lavavajillas.
>
> La misma ficha indica que el cuerpo del equipo no debe sumergirse en agua: hay que limpiarlo con un paño húmedo. También recomienda desconectar el equipo y dejarlo enfriar antes de limpiarlo.
>
> Si te refieres a otra freidora, dime el número de pedido o el modelo.

### Diálogo 3, carrito (Tomás)

**Cliente:** Agregá dos de la primera.

Sin herramientas.

**Asistente:**

> La primera, la Heladera no frost Calden CD-HN365S 300 L ($ 1.113.999), no tiene stock en este momento, así que no puedo agregarla al carrito.
>
> Si quieres, puedo agregar dos unidades de la Heladera no frost Kelvar KV-HN361 300 L ($ 1.156.999), que tiene 28 disponibles. También está la Calden CD-HN375S 300 L ($ 1.164.999), con 16 unidades y 70 cm de ancho. ¿Cuál prefieres?

**Cliente:** Entonces agregá dos de la Kelvar KV-HN361.

Herramientas, en orden:

1. `agregar_al_carrito`, argumentos: `{"sku": "CC-HEL-003", "cantidad": 2}`.

**Asistente:**

> Agregué dos unidades de la Heladera no frost Kelvar KV-HN361 300 L al carrito.
>
> - Cantidad: 2
> - Precio unitario: $ 1.156.999
> - Subtotal: $ 2.313.998
>
> El total del carrito es $ 2.313.998. Para comprar, usa el botón "Finalizar compra" que está al lado del chat.

**Panel del carrito** después del último mensaje:

| Producto | Cantidad | Precio | Subtotal |
|---|---:|---:|---:|
| Heladera no frost Kelvar KV-HN361 300 L | 2 | $ 1.156.999 | $ 2.313.998 |

Total: $ 2.313.998.

### Diálogo 4, devolución con aprobación (Lucía)

**Cliente:** Quiero devolver la cafetera.

Herramientas, en orden:

1. `pasar_a_postventa`.
2. `listar_pedidos`.
3. `proponer_devolucion`, argumentos: `{"numero_pedido": "P-10388", "sku": "CC-CAF-003"}`.

**Asistente:**

> Encontré la compra. Estos son los datos de la devolución:
>
> - **Pedido:** P-10388 (entregado el 6 de diciembre de 2026)
> - **Producto:** Cafetera de cápsulas Brisel BR-CF322N
> - **Monto a reintegrar:** $ 154.999
>
> Todavía no se registró nada. ¿Confirmas que quieres pedir la devolución de esta cafetera?

Solicitudes en el panel del operador antes de la confirmación: 0.

**Cliente:** Sí.

Herramientas, en orden:

1. `confirmar_devolucion`, solicitud 1.

**Asistente:**

> Tu solicitud de devolución de la cafetera de cápsulas Brisel BR-CF322N (pedido P-10388, monto $ 154.999) quedó registrada como pendiente de la aprobación de una persona del equipo.
>
> ¿Hay algo más en lo que pueda ayudarte?

**Cliente:** Mientras tanto, busco auriculares inalámbricos.

Herramientas, en orden:

1. `pasar_a_ventas`.
2. `buscar_productos`, condiciones aplicadas: categoria: auriculares; con inalámbrico. Orden: del más barato al más caro.

**Asistente:**

> Condiciones aplicadas: categoría auriculares, con inalámbrico. Estas son las opciones, de la más barata a la más cara:
>
> 1. **Auriculares inalámbricos in ear Tanoa TN-AU47**: $ 56.999, con stock (16 unidades). Conexión USB-C.
> 2. **Auriculares inalámbricos in ear Corvex CX-AU56P**: $ 59.999, con stock (21 unidades). Conexión USB-C.
> 3. **Auriculares inalámbricos in ear Corvex CX-AU26P**: $ 61.999, con stock (21 unidades). Conexión USB-C.
>
> ¿Qué uso les vas a dar, o tienes algún otro requisito, como cancelación de ruido?

**Panel del operador.** Una solicitud, con estos datos calculados por el sistema:

| Cliente | Pedido | Producto | Monto | Días desde la entrega | Dentro del plazo | Estado |
|---|---|---|---:|---:|---|---|
| Lucía | P-10388 | Cafetera de cápsulas Brisel BR-CF322N | $ 154.999 | 5 | sí | pendiente |

El operador la aprueba (respuesta HTTP 200).

**Aviso en el chat de Lucía:**

> Se aprobó la devolución de Cafetera de cápsulas Brisel BR-CF322N del pedido P-10388. El reintegro de $ 154.999 se hace por el mismo medio de pago.

**Cliente:** ¿Cómo quedó el pedido de la cafetera?

Herramientas, en orden:

1. `pasar_a_postventa`.
2. `ver_pedido`, argumentos: `{"numero_pedido": "P-10388"}`.

**Asistente:**

> Tu devolución de la cafetera de cápsulas Brisel BR-CF322N ya está aprobada. El pedido P-10388 figura como entregado el 6 de diciembre de 2026, con la devolución en estado aprobada, por $ 154.999.
>
> No tengo más detalle sobre la fecha o la forma del reintegro. Si quieres saberlo, puedo consultar la política de devoluciones.

### Diálogo 5, recomendación por historial (Lucía)

**Cliente:** ¿Qué me sirve para la notebook que compré?

Herramientas, en orden:

1. `pasar_a_postventa`.
2. `recomendar_para`.

**Asistente:**

> Para tu notebook (SKU CC-NOT-001) encontré estos accesorios con stock:
>
> - Mouse inalámbrico Corvex CX-MO30P (CC-ACC-005): $ 21.999
> - Funda para notebook de 15,6 pulgadas Tanoa TN-FN20 (CC-ACC-003): $ 25.999
> - Base refrigerante para notebook de hasta 16 pulgadas Quintal QT-BN70 (CC-ACC-013): $ 29.999
> - Cargador USB-C de 65 W Quintal QT-CG35S (CC-ACC-006): $ 37.999
> - Cable HDMI 2.1 de 2 metros Tanoa TN-HD40S (CC-ACC-007): $ 14.999
>
> Si quieres comprar alguno, puedo pasarte al asistente de ventas para que te ayude a buscarlo y agregarlo al carrito.
