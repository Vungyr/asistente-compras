"""La aplicación con la base de prueba y embeddings deterministas, sin credencial."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from asistente.app import crear_app
from asistente.recursos import abrir_recursos
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def cliente() -> Iterator[TestClient]:
    conninfo = base_de_prueba_cargada()
    app = crear_app(
        lambda: abrir_recursos(conninfo, EmbeddingsDePrueba(), None, date(2026, 12, 9)),
        lambda: None,
    )
    with TestClient(app) as cliente:
        yield cliente


def test_el_inspector_ya_no_existe(cliente: TestClient) -> None:
    for ruta in ("/buscar", "/api/productos", "/api/documentos"):
        assert cliente.get(ruta).status_code == 404


def test_modelos_desde_el_entorno_sin_descargas() -> None:
    from asistente.recursos import modelos_desde_entorno

    assert modelos_desde_entorno({"EMBEDDINGS": "ninguno", "REORDENADOR": "ninguno"}) == (
        None,
        None,
    )
