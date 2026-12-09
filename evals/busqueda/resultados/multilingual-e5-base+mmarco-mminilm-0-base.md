# Evaluación de la búsqueda: multilingual-e5-base con mmarco-mminilm

Fecha: 2026-12-09. Consultas: 130.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.000 | 1.000 | 1.000 | 1.000 |
| tipeo | 0.839 | 0.967 | 0.922 | 0.922 |
| descriptiva | 0.512 | 0.598 | 0.590 | 0.590 |
| sinonimo | 0.933 | 1.000 | 0.933 | 0.933 |
| condiciones | 1.000 | 1.000 | 1.000 | 1.000 |
| sin_resultado | 1.000 | 1.000 | 1.000 | 1.000 |
| ficha | 0.582 | 0.796 | 0.824 | 0.940 |
| politica | 0.650 | 0.833 | 0.850 | 0.883 |
| **total** | 0.778 | 0.874 | 0.871 | 0.900 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| nombre | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| tipeo | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| descriptiva | 0.53 / 0.73 | 0.53 / 0.64 | 0.58 / 0.76 | 0.58 / 0.76 |
| sinonimo | 0.96 / 0.92 | 0.96 / 0.92 | 0.94 / 0.96 | 0.94 / 0.96 |
| condiciones | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| sin_resultado | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ficha | 0.80 / 0.80 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| politica | 0.90 / 0.90 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 4 | 8 |
| solo_vectores | 0 | 11 | 15 |
| hibrida | 0 | 11 | 19 |
| hibrida_con_reordenador | 0 | 17 | 331 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | +0.097 | [+0.040, +0.151] |
| solo_vectores menos solo_texto | recall@5 | +0.054 | [+0.011, +0.102] |
| solo_vectores menos solo_texto | recall@10 | +0.040 | [-0.005, +0.088] |
| hibrida menos solo_vectores | MRR | -0.004 | [-0.036, +0.031] |
| hibrida menos solo_vectores | recall@5 | +0.005 | [-0.013, +0.025] |
| hibrida menos solo_vectores | recall@10 | +0.021 | [+0.002, +0.043] |
| hibrida_con_reordenador menos hibrida | MRR | +0.029 | [+0.004, +0.058] |
| hibrida_con_reordenador menos hibrida | recall@5 | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.000 | [+0.000, +0.000] |
