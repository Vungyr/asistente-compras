from collections.abc import Iterator

import psycopg
import pytest

from busqueda.buscador import HIBRIDA, SOLO_TEXTO
from busqueda.embeddings import EmbeddingsDeterministas
from evals.busqueda.evaluar import correr, resumir
from tests.apoyo import conexion_de_prueba

pytestmark = pytest.mark.postgres


@pytest.fixture
def con() -> Iterator[psycopg.Connection]:
    yield from conexion_de_prueba()


def test_la_evaluacion_corre_sin_modelos_y_respeta_las_condiciones(
    con: psycopg.Connection,
) -> None:
    resultados = correr(con, EmbeddingsDeterministas(), None, (SOLO_TEXTO, HIBRIDA))
    assert len(resultados) == 2 * 130
    tabla = resumir(resultados)
    for config in ("solo_texto", "hibrida"):
        assert tabla[config]["incumplen"] == 0
        assert tabla[config]["tipos"]["sin_resultado"]["mrr"] == 1.0
        assert tabla[config]["tipos"]["condiciones"]["recall5"] == 1.0
        assert tabla[config]["tipos"]["nombre"]["mrr"] == 1.0
