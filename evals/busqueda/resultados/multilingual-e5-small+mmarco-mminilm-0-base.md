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
| ficha | 0.582 | 0.826 | 0.793 | 0.940 |
| politica | 0.650 | 0.900 | 0.800 | 0.933 |
| **total** | 0.778 | 0.887 | 0.865 | 0.909 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 0.93 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| descriptiva | 0.53 / 0.73 | 0.61 / 0.76 | 0.60 / 0.76 | 0.60 / 0.76 |
| sinonimo | 0.96 / 0.92 | 0.98 / 0.98 | 0.96 / 0.96 | 0.96 / 0.96 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 0.97 / 0.97 | 1.00 / 1.00 | 1.00 / 1.00 |
| politica | 0.90 / 0.90 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 4 | 8 |
| solo_vectores | 0 | 6 | 10 |
| hibrida | 0 | 7 | 14 |
| hibrida_con_reordenador | 0 | 13 | 295 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | +0.110 | [+0.055, +0.163] |
| solo_vectores menos solo_texto | recall@5 | +0.052 | [+0.006, +0.101] |
| solo_vectores menos solo_texto | recall@10 | +0.056 | [+0.015, +0.099] |
| hibrida menos solo_vectores | MRR | -0.022 | [-0.054, +0.007] |
| hibrida menos solo_vectores | recall@5 | +0.012 | [-0.008, +0.039] |
| hibrida menos solo_vectores | recall@10 | +0.005 | [-0.012, +0.027] |
| hibrida_con_reordenador menos hibrida | MRR | +0.044 | [+0.019, +0.074] |
| hibrida_con_reordenador menos hibrida | recall@5 | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.000 | [+0.000, +0.000] |
