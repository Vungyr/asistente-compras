# Evaluación 7.2: interpretación de pedidos

Modelo: claude-haiku-5-5. Pedidos: 60. Fecha de los datos: 2026-12-09.

Pedidos con todas las condiciones bien: **53 de 60 (88 %)**. Condiciones bien, una por una: 156 de 168 (93 %).

| Tipo | Pedidos | Todo bien | Condiciones bien |
|---|---:|---:|---:|
| Montos coloquiales | 12 | 9 (75 %) | 23 de 28 (82 %) |
| Medidas y tamaños | 12 | 12 (100 %) | 28 de 28 (100 %) |
| Características | 12 | 11 (92 %) | 24 de 25 (96 %) |
| Combinados | 12 | 10 (83 %) | 45 de 47 (96 %) |
| Sin condiciones inventadas | 8 | 7 (88 %) | 32 de 36 (89 %) |
| Ambiguos: preguntar | 4 | 4 (100 %) | 4 de 4 (100 %) |

Búsquedas rechazadas por condiciones inválidas, que el asistente corrigió solo: 1.

## Pedidos con errores

- **monto-02** «algo para la cocina que no pase las 80 lucas»: no llamó a buscar_productos.
- **monto-09** «lavarropas de más de un palo y menos de 1,4»: precio_min: esperado 1000000.0, aplicado 1000001.0; precio_max: esperado 1400000.0, aplicado 1399999.0.
- **monto-12** «funda que salga menos de 25 mil pesos»: categoria: esperado accesorios, aplicado None.
- **carac-10** «cafetera de cápsulas»: etiquetas: esperado ['capsulas'], aplicado None.
- **comb-06** «lavarropas inverter de carga superior»: etiquetas: esperado ['carga_superior', 'inverter'], aplicado ['inverter'].
- **comb-08** «cafetera espresso Brisel hasta 300 mil»: etiquetas: esperado ['espresso'], aplicado None.
- **vago-03** «una notebook para la facu»: no llamó a buscar_productos.

## Costo

117 llamadas al modelo, 552.610 tokens de entrada (503.834 leídos de la caché) y 31.330 de salida.
Costo total: US$ 0.0268; sin la caché habría sido US$ 0.0709. Por pedido: US$ 0.0004.
