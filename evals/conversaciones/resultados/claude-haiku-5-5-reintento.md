# Evaluación 7.4: conversaciones

Modelo: claude-haiku-5-5. Juez: claude-sonnet-5-5, 3 veces por conversación. Conversaciones: 5.

Con todas las verificaciones con código bien: **4 de 5 (80 %)**.

## Juez

| Criterio | Cumple (mayoría) | Coincidencia del juez |
|---|---:|---:|
| esperado | 5 de 5 | 100 % |
| fidelidad | 5 de 5 | 100 % |
| tono | 5 de 5 | 100 % |

## Por conversación

| Conversación | Criterio | Código | Esperado | Fidelidad | Tono | Costo | Sin caché |
|---|---|---|---|---|---|---:|---:|
| c06-ficha-compra | 6 | bien | bien | bien | bien | US$ 0.0011 | US$ 0.0021 |
| c10-agregar | 10 | bien | bien | bien | bien | US$ 0.0002 | US$ 0.0011 |
| c14-recomendar | 14 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0017 |
| c15-sin-compras | 15 | **mal** | bien | bien | bien | US$ 0.0005 | US$ 0.0015 |
| c21-sin-entregar | 21 | bien | bien | bien | bien | US$ 0.0006 | US$ 0.0020 |

## Problemas

- **c15-sin-compras**: código, turno 1, contiene_alguno: ["no tienes compras", "no tenes compras", "no hay compras", "no registra compras", "todavia no", "no encontre compras", "no tienes pedidos", "no hay pedidos", "ninguna compra", "ningun pedido"] ()

## Costo

Asistente: US$ 0.0030 en total, US$ 0.0006 por conversación. Sin la caché de instrucciones habría sido US$ 0.0083 (US$ 0.0017 por conversación).
Llamadas al modelo: 16. Tokens de entrada: 69.652, de los que 60.983 se leyeron de la caché. Tokens de salida: 2.706.
Juez: US$ 0.0900.
