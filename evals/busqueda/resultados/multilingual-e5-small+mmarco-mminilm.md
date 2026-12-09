# Evaluación de la búsqueda: multilingual-e5-small con mmarco-mminilm

Fecha: 2026-12-09. Consultas: 130.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.000 | 1.000 | 1.000 | 1.000 |
| tipeo | 0.839 | 0.862 | 0.906 | 0.906 |
| descriptiva | 0.512 | 0.682 | 0.604 | 0.604 |
| sinonimo | 0.933 | 1.000 | 1.000 | 1.000 |
| condiciones | 1.000 | 1.000 | 1.000 | 1.000 |
| sin_resultado | 1.000 | 1.000 | 1.000 | 1.000 |
| ficha | 0.582 | 0.608 | 0.759 | 0.883 |
| politica | 0.650 | 0.900 | 0.800 | 0.933 |
| **total** | 0.778 | 0.837 | 0.857 | 0.896 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 0.93 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| descriptiva | 0.53 / 0.73 | 0.61 / 0.76 | 0.60 / 0.76 | 0.60 / 0.76 |
| sinonimo | 0.96 / 0.92 | 0.98 / 0.98 | 0.96 / 0.96 | 0.96 / 0.96 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 0.67 / 0.67 | 0.90 / 0.90 | 0.90 / 0.90 |
| politica | 0.90 / 0.90 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 4 | 8 |
| solo_vectores | 0 | 6 | 10 |
| hibrida | 0 | 8 | 15 |
| hibrida_con_reordenador | 0 | 13 | 276 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | +0.059 | [-0.004, +0.121] |
| solo_vectores menos solo_texto | recall@5 | -0.018 | [-0.075, +0.039] |
| solo_vectores menos solo_texto | recall@10 | -0.014 | [-0.067, +0.039] |
| hibrida menos solo_vectores | MRR | +0.020 | [-0.023, +0.066] |
| hibrida menos solo_vectores | recall@5 | +0.058 | [+0.018, +0.105] |
| hibrida menos solo_vectores | recall@10 | +0.051 | [+0.013, +0.095] |
| hibrida_con_reordenador menos hibrida | MRR | +0.039 | [+0.016, +0.066] |
| hibrida_con_reordenador menos hibrida | recall@5 | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.000 | [+0.000, +0.000] |
