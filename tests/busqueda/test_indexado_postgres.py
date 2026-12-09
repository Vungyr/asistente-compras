import psycopg
import pytest

from busqueda.base import crear_esquema
from busqueda.fragmentos import Fragmento
from busqueda.indexado import indexar
from tests.apoyo import EmbeddingsDePrueba

pytestmark = pytest.mark.postgres


def test_rechaza_claves_repetidas(con: psycopg.Connection) -> None:
    crear_esquema(con)
    repetido = Fragmento("politica:x", "Plazos", 1, "texto", politica="x")
    with pytest.raises(ValueError, match="misma clave"):
        indexar(con, [repetido, repetido], EmbeddingsDePrueba())


def test_rechaza_fragmentos_de_productos_no_cargados(con: psycopg.Connection) -> None:
    crear_esquema(con)
    huerfano = Fragmento("ficha:CC-XXX-001", "Garantía", 1, "texto", sku="CC-XXX-001")
    with pytest.raises(ValueError, match="no están cargados"):
        indexar(con, [huerfano], EmbeddingsDePrueba())
