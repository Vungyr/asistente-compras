# Evaluación de la búsqueda: multilingual-e5-small con mmarco-mminilm

Fecha: 2026-12-09. Consultas: 130.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.000 | 1.000 | 1.000 | 1.000 |
| tipeo | 0.839 | 0.883 | 0.883 | 0.883 |
| descriptiva | 0.530 | 0.823 | 0.607 | 0.607 |
| sinonimo | 0.933 | 1.000 | 1.000 | 1.000 |
| condiciones | 1.000 | 1.000 | 1.000 | 1.000 |
| sin_resultado | 1.000 | 1.000 | 1.000 | 1.000 |
| ficha | 0.582 | 0.826 | 0.793 | 0.940 |
| politica | 0.650 | 0.900 | 0.800 | 0.933 |
| **total** | 0.780 | 0.911 | 0.863 | 0.907 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 0.93 / 0.93 | 1.00 / 1.00 | 1.00 / 1.00 |
| descriptiva | 0.55 / 0.72 | 0.74 / 0.80 | 0.70 / 0.83 | 0.70 / 0.83 |
| sinonimo | 0.96 / 0.93 | 0.96 / 0.97 | 0.96 / 0.97 | 0.96 / 0.97 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 0.97 / 0.97 | 1.00 / 1.00 | 1.00 / 1.00 |
| politica | 0.90 / 0.90 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 4 | 9 |
| solo_vectores | 0 | 6 | 10 |
| hibrida | 0 | 7 | 14 |
| hibrida_con_reordenador | 0 | 13 | 316 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | +0.131 | [+0.072, +0.187] |
| solo_vectores menos solo_texto | recall@5 | +0.067 | [+0.016, +0.120] |
| solo_vectores menos solo_texto | recall@10 | +0.054 | [+0.006, +0.104] |
| hibrida menos solo_vectores | MRR | -0.049 | [-0.082, -0.018] |
| hibrida menos solo_vectores | recall@5 | +0.010 | [-0.009, +0.037] |
| hibrida menos solo_vectores | recall@10 | +0.020 | [+0.001, +0.045] |
| hibrida_con_reordenador menos hibrida | MRR | +0.044 | [+0.019, +0.074] |
| hibrida_con_reordenador menos hibrida | recall@5 | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.000 | [+0.000, +0.000] |
