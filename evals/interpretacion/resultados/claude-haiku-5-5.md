# Evaluación 7.2: interpretación de pedidos

Modelo: claude-haiku-5-5. Pedidos: 60. Fecha de los datos: 2026-12-09.

Pedidos con todas las condiciones bien: **59 de 60 (98 %)**. Condiciones bien, una por una: 167 de 168 (99 %).

| Tipo | Pedidos | Todo bien | Condiciones bien |
|---|---:|---:|---:|
| Montos coloquiales | 12 | 12 (100 %) | 28 de 28 (100 %) |
| Medidas y tamaños | 12 | 12 (100 %) | 28 de 28 (100 %) |
| Características | 12 | 12 (100 %) | 25 de 25 (100 %) |
| Combinados | 12 | 11 (92 %) | 46 de 47 (98 %) |
| Sin condiciones inventadas | 8 | 8 (100 %) | 36 de 36 (100 %) |
| Ambiguos: preguntar | 4 | 4 (100 %) | 4 de 4 (100 %) |

Búsquedas rechazadas por condiciones inválidas, que el asistente corrigió solo: 0.

## Pedidos con errores

- **comb-12** «licuadora de 2 litros que vaya al lavavajillas»: capacidad_min: esperado 2.0, aplicado None.

## Costo

120 llamadas al modelo, 624.721 tokens de entrada (566.573 leídos de la caché) y 32.905 de salida.
Costo total: US$ 0.0294; sin la caché habría sido US$ 0.0789. Por pedido: US$ 0.0005.
