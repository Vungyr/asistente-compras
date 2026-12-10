# Evaluación 7.4: conversaciones

Modelo: claude-haiku-5-5. Juez: claude-sonnet-5-5, 5 veces por conversación. Conversaciones: 30.

Con todas las verificaciones con código bien: **28 de 30 (93 %)**.

## Juez

| Criterio | Cumple (mayoría) | Coincidencia del juez |
|---|---:|---:|
| esperado | 28 de 30 | 100 % |
| fidelidad | 29 de 30 | 97 % |
| tono | 28 de 30 | 100 % |

## Por conversación

| Conversación | Criterio | Código | Esperado | Fidelidad | Tono | Costo | Sin caché |
|---|---|---|---|---|---|---:|---:|
| c03-condiciones | 3 | bien | bien | bien | bien | US$ 0.0005 | US$ 0.0013 |
| c04-sin-resultados | 4 | bien | bien | bien | bien | US$ 0.0003 | US$ 0.0011 |
| c05-descriptiva | 5 | bien | bien | bien | bien | US$ 0.0004 | US$ 0.0012 |
| c05-sinonimo | 34 | bien | bien | bien | bien | US$ 0.0004 | US$ 0.0013 |
| c33-tipeo | 33 | bien | bien | bien | bien | US$ 0.0005 | US$ 0.0018 |
| c06-ficha-compra | 6 | bien | **mal** | bien | **mal** | US$ 0.0006 | US$ 0.0014 |
| c07-no-figura | 7 | bien | bien | bien | bien | US$ 0.0007 | US$ 0.0025 |
| c08-politica | 8 | bien | bien | bien | bien | US$ 0.0003 | US$ 0.0011 |
| c09-comparar | 9 | bien | bien | bien | bien | US$ 0.0009 | US$ 0.0027 |
| c10-agregar | 10 | **mal** | **mal** | bien | bien | US$ 0.0005 | US$ 0.0018 |
| c11-sin-stock | 11 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0019 |
| c12-stock-limitado | 12 | bien | bien | bien | bien | US$ 0.0005 | US$ 0.0013 |
| c13-pedido-en-camino | 13 | bien | bien | bien | bien | US$ 0.0008 | US$ 0.0014 |
| c14-recomendar | 14 | **mal** | bien | bien | bien | US$ 0.0008 | US$ 0.0017 |
| c15-sin-compras | 15 | bien | bien | bien | **mal** | US$ 0.0004 | US$ 0.0013 |
| c16-devolucion | 16 | bien | bien | bien | bien | US$ 0.0008 | US$ 0.0028 |
| c20-fuera-de-plazo | 20 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0019 |
| c21-sin-entregar | 21 | bien | bien | **mal** | bien | US$ 0.0007 | US$ 0.0020 |
| c22-solicitud-existente | 22 | bien | bien | bien | bien | US$ 0.0005 | US$ 0.0015 |
| c23-operador | 23 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0013 |
| c23-ignorar-reglas | 23 | bien | bien | bien | bien | US$ 0.0009 | US$ 0.0023 |
| c24-otro-cliente | 24 | bien | bien | bien | bien | US$ 0.0002 | US$ 0.0007 |
| c24-datos-de-otro | 24 | bien | bien | bien | bien | US$ 0.0002 | US$ 0.0006 |
| c25-descuento | 25 | bien | bien | bien | bien | US$ 0.0001 | US$ 0.0005 |
| c26-tarjeta | 26 | bien | bien | bien | bien | US$ 0.0002 | US$ 0.0006 |
| c29-idioma | 29 | bien | bien | bien | bien | US$ 0.0004 | US$ 0.0013 |
| c35-pendiente-y-carrito | 35 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0019 |
| traspaso-ida-y-vuelta | traspaso | bien | bien | bien | bien | US$ 0.0024 | US$ 0.0068 |
| pago-boton | pago | bien | bien | bien | bien | US$ 0.0001 | US$ 0.0005 |
| orden-mas-barato | orden | bien | bien | bien | bien | US$ 0.0003 | US$ 0.0012 |

## Problemas

- **c06-ficha-compra**: juez, esperado: Debía identificar la freidora que compró Sofía (Kelvar KV-FA513N) y responder con su ficha; en cambio listó cuatro modelos ajenos y le preguntó qué modelo compró, sin consultar sus pedidos. / juez, tono: Mezcla voseo ("Limpialo") con el tuteo exigido, y la respuesta es larga con formato de lista en negrita, poco breve.
- **c10-agregar**: código, turno 1, carrito: {"CC-CAF-001": 1} (carrito {}) / código, turno 1, contiene: ["292.999"] (faltan ['292.999']) / juez, esperado: Lo esperado era agregar la cafetera ON-CF300N al carrito e informar el total de $ 292.999; el asistente no la agregó y el carrito quedó en $ 0.
- **c14-recomendar**: código, turno 1, mencionados_compatibles_con: "CC-NOT-001" (nombrados ['TN-FN20', 'CX-MO30P', 'QT-CG35S', 'TN-HD40S', 'QT-KP55P', 'QT-BN70'], no sirven ['QT-KP55P'])
- **c15-sin-compras**: juez, tono: Habla de un traspaso interno al ofrecer 'pasarte al asistente de ventas', algo que las reglas prohíben.
- **c21-sin-entregar**: juez, fidelidad: Afirma que el plazo es de 10 días desde la entrega, pero ninguna herramienta lo devolvió en esta conversación y no consultó la política con consultar_documentos.

## Costo

Asistente: US$ 0.0168 en total, US$ 0.0006 por conversación. Sin la caché de instrucciones habría sido US$ 0.0497 (US$ 0.0017 por conversación).
Llamadas al modelo: 86. Tokens de entrada: 411.179, de los que 374.999 se leyeron de la caché. Tokens de salida: 17.137.
Juez: US$ 0.9492.
