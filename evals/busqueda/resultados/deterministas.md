# Evaluación de la búsqueda: deterministas

Fecha: 2026-12-09. Consultas: 130.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.000 | 1.000 | 1.000 | 1.000 |
| tipeo | 0.839 | 0.210 | 0.567 | 0.567 |
| descriptiva | 0.512 | 0.310 | 0.507 | 0.507 |
| sinonimo | 0.933 | 1.000 | 1.000 | 1.000 |
| condiciones | 1.000 | 1.000 | 1.000 | 1.000 |
| sin_resultado | 1.000 | 1.000 | 1.000 | 1.000 |
| ficha | 0.582 | 0.351 | 0.564 | 0.564 |
| politica | 0.650 | 0.447 | 0.683 | 0.683 |
| **total** | 0.778 | 0.610 | 0.749 | 0.749 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 0.20 / 0.27 | 0.67 / 0.87 | 0.67 / 0.87 |
| descriptiva | 0.53 / 0.73 | 0.28 / 0.31 | 0.55 / 0.64 | 0.55 / 0.64 |
| sinonimo | 0.96 / 0.92 | 0.96 / 0.93 | 0.98 / 0.94 | 0.98 / 0.94 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 0.60 / 0.63 | 0.83 / 0.90 | 0.83 / 0.90 |
| politica | 0.90 / 0.90 | 0.60 / 0.80 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 2 | 7 |
| solo_vectores | 0 | 2 | 4 |
| hibrida | 0 | 3 | 8 |
| hibrida_con_reordenador | 0 | 3 | 8 |

## Diferencias de MRR con intervalo al 95 %

| Comparación | Diferencia | Intervalo |
|---|---|---|
| solo_vectores menos solo_texto | -0.168 | [-0.240, -0.095] |
| hibrida menos solo_vectores | +0.139 | [+0.086, +0.190] |
| hibrida_con_reordenador menos hibrida | +0.000 | [+0.000, +0.000] |
