# Evaluación de la búsqueda: multilingual-e5-small con mmarco-mminilm

Fecha: 2026-12-09. Consultas: 15.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| descriptiva | 0.654 | 0.615 | 0.758 | 0.720 |
| **total** | 0.654 | 0.615 | 0.758 | 0.720 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| descriptiva | 0.56 / 0.63 | 0.62 / 0.65 | 0.69 / 0.74 | 0.66 / 0.84 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 9 | 11 |
| solo_vectores | 0 | 10 | 11 |
| hibrida | 0 | 15 | 16 |
| hibrida_con_reordenador | 0 | 273 | 320 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | -0.039 | [-0.273, +0.177] |
| solo_vectores menos solo_texto | recall@5 | +0.058 | [-0.209, +0.280] |
| solo_vectores menos solo_texto | recall@10 | +0.028 | [-0.200, +0.226] |
| hibrida menos solo_vectores | MRR | +0.143 | [+0.035, +0.270] |
| hibrida menos solo_vectores | recall@5 | +0.067 | [-0.089, +0.262] |
| hibrida menos solo_vectores | recall@10 | +0.086 | [-0.033, +0.253] |
| hibrida_con_reordenador menos hibrida | MRR | -0.038 | [-0.249, +0.140] |
| hibrida_con_reordenador menos hibrida | recall@5 | -0.027 | [-0.107, +0.058] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.097 | [-0.049, +0.269] |
