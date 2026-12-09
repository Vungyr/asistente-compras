# Evaluación de la búsqueda: multilingual-e5-small con mmarco-mminilm

Fecha: 2026-12-09. Consultas: 15.

## MRR por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| descriptiva | 0.654 | 0.653 | 0.778 | 0.778 |
| **total** | 0.654 | 0.653 | 0.778 | 0.778 |

## Recall@5 y recall@10 por tipo

| Tipo | solo_texto | solo_vectores | hibrida | hibrida_con_reordenador |
|---|---|---|---|---|
| descriptiva | 0.55 / 0.63 | 0.62 / 0.66 | 0.64 / 0.74 | 0.64 / 0.74 |

## Condiciones y latencia

| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |
|---|---|---|---|
| solo_texto | 0 | 9 | 14 |
| solo_vectores | 0 | 11 | 12 |
| hibrida | 0 | 14 | 15 |
| hibrida_con_reordenador | 0 | 13 | 14 |

## Diferencias entre configuraciones, con intervalo al 95 %

| Comparación | Métrica | Diferencia | Intervalo |
|---|---|---|---|
| solo_vectores menos solo_texto | MRR | -0.002 | [-0.224, +0.194] |
| solo_vectores menos solo_texto | recall@5 | +0.071 | [-0.156, +0.271] |
| solo_vectores menos solo_texto | recall@10 | +0.037 | [-0.190, +0.233] |
| hibrida menos solo_vectores | MRR | +0.126 | [+0.005, +0.285] |
| hibrida menos solo_vectores | recall@5 | +0.018 | [-0.107, +0.191] |
| hibrida menos solo_vectores | recall@10 | +0.079 | [-0.047, +0.251] |
| hibrida_con_reordenador menos hibrida | MRR | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@5 | +0.000 | [+0.000, +0.000] |
| hibrida_con_reordenador menos hibrida | recall@10 | +0.000 | [+0.000, +0.000] |
