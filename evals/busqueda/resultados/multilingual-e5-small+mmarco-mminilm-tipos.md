# Evaluación de la búsqueda: multilingual-e5-small con mmarco-mminilm

Fecha: 2026-12-11. Consultas: 140.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.000 | 1.000 | 1.000 | 1.000 |
| tipeo | 0.839 | 0.883 | 0.883 | 0.883 |
| descriptiva | 0.530 | 0.823 | 0.607 | 0.783 |
| sinonimo | 0.933 | 1.000 | 1.000 | 1.000 |
| clase | 1.000 | 1.000 | 1.000 | 1.000 |
| condiciones | 1.000 | 1.000 | 1.000 | 1.000 |
| sin_resultado | 1.000 | 1.000 | 1.000 | 1.000 |
| ficha | 0.582 | 0.826 | 0.793 | 0.940 |
| politica | 0.700 | 0.900 | 0.850 | 0.933 |
| **total** | 0.800 | 0.918 | 0.876 | 0.939 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 0.93 / 0.93 | 1.00 / 1.00 | 1.00 / 1.00 |
| descriptiva | 0.55 / 0.72 | 0.74 / 0.80 | 0.70 / 0.83 | 0.69 / 0.87 |
| sinonimo | 0.96 / 0.93 | 0.96 / 0.97 | 0.96 / 0.97 | 0.96 / 0.97 |
| clase | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 0.97 / 0.97 | 1.00 / 1.00 | 1.00 / 1.00 |
| politica | 0.90 / 0.90 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 5 | 13 |
| solo_vectores | 0 | 10 | 19 |
| hibrida | 0 | 13 | 23 |
| hibrida_con_reordenador | 0 | 67 | 507 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | +0.118 | [+0.065, +0.171] |
| solo_vectores menos solo_texto | recall@5 | +0.062 | [+0.014, +0.109] |
| solo_vectores menos solo_texto | recall@10 | +0.050 | [+0.006, +0.096] |
| hibrida menos solo_vectores | MRR | -0.041 | [-0.071, -0.013] |
| hibrida menos solo_vectores | recall@5 | +0.010 | [-0.009, +0.035] |
| hibrida menos solo_vectores | recall@10 | +0.018 | [+0.001, +0.042] |
| hibrida_con_reordenador menos hibrida | MRR | +0.063 | [+0.033, +0.095] |
| hibrida_con_reordenador menos hibrida | recall@5 | -0.002 | [-0.023, +0.019] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.006 | [-0.007, +0.020] |
