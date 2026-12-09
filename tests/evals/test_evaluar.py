import pytest

from evals.busqueda.evaluar import (
    ResultadoDeConsulta,
    comparar,
    informe,
    intervalo_bootstrap,
    percentil,
    rango_reciproco,
    recall,
    resumir,
)


def test_recall_usa_el_minimo_entre_relevantes_y_k() -> None:
    assert recall(["a", "b", "c"], {"a", "c"}, 5) == 1.0
    assert recall(["a", "x", "y", "z", "w"], {"a", "b", "c", "d", "e", "f", "g"}, 5) == 0.2
    assert recall(["a"], set(), 5) == 0.0


def test_rango_reciproco() -> None:
    assert rango_reciproco(["x", "y", "a"], lambda e: e == "a") == pytest.approx(1 / 3)
    assert rango_reciproco(["x"], lambda e: e == "a") == 0.0


def test_intervalo_bootstrap_contiene_la_media_y_es_reproducible() -> None:
    diferencias = [0.0, 0.5, 1.0, 0.25, 0.75] * 4
    media, bajo, alto = intervalo_bootstrap(diferencias)
    assert bajo <= media <= alto
    assert intervalo_bootstrap(diferencias) == (media, bajo, alto)
    assert intervalo_bootstrap([0.0] * 10) == (0.0, 0.0, 0.0)


def test_percentil() -> None:
    assert percentil([5, 1, 3, 2, 4], 50) == 3
    assert percentil([5, 1, 3, 2, 4], 100) == 5
    assert percentil([], 95) == 0.0


def _r(id_: str, tipo: str, config: str, rr: float, ms: float = 10) -> ResultadoDeConsulta:
    return ResultadoDeConsulta(id_, tipo, config, rr, rr, rr, 0, ms, [])


def test_resumen_informe_y_comparacion() -> None:
    resultados = [
        _r("q1", "nombre", "a", 1.0), _r("q2", "ficha", "a", 0.5),
        _r("q1", "nombre", "b", 0.5), _r("q2", "ficha", "b", 0.5),
    ]  # fmt: skip
    tabla = resumir(resultados)
    assert tabla["a"]["mrr_total"] == 0.75 and tabla["b"]["tipos"]["nombre"]["mrr"] == 0.5
    assert comparar(resultados, "b", "a")[0] == -0.25
    texto = informe(resultados, "modelo-x", None)
    assert texto.startswith("# Evaluación de la búsqueda: modelo-x")
    assert "| nombre | 1.000 | 0.500 |" in texto
    assert "| b menos a | MRR | -0.250 |" in texto
    assert "| b menos a | recall@5 | -0.250 |" in texto
