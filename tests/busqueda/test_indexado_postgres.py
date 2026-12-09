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


def test_sin_modelo_indexa_solo_texto_y_al_activarlo_reindexa_todo(
    con: psycopg.Connection,
) -> None:
    from datetime import date

    from asistente.arranque import preparar_datos

    sin = preparar_datos(con, None, date(2026, 12, 9))
    assert not sin.indexado.completo and sin.indexado.productos_actualizados == 0
    columnas = con.execute(
        "SELECT count(*) FROM information_schema.columns WHERE column_name = 'embedding'"
    ).fetchone()
    assert columnas == (0,)
    total = con.execute("SELECT count(*) FROM fragmentos").fetchone()
    assert total is not None and total[0] == sin.indexado.nuevos > 0

    con_modelo = preparar_datos(con, EmbeddingsDePrueba(), date(2026, 12, 9))
    assert con_modelo.indexado.completo
    assert con_modelo.indexado.nuevos == sin.indexado.nuevos

    de_vuelta = preparar_datos(con, None, date(2026, 12, 9))
    assert de_vuelta.indexado.completo and de_vuelta.indexado.embeddings_calculados == 0
    assert con.execute("SELECT count(*) FROM indice").fetchone() == (0,)


def test_sin_modelo_busca_por_texto_y_trigramas(con: psycopg.Connection) -> None:
    from datetime import date

    from asistente.arranque import preparar_datos
    from busqueda.buscador import buscar_productos, consultar_documentos
    from busqueda.filtros import Filtros

    preparar_datos(con, None, date(2026, 12, 9))
    resultado = buscar_productos(con, "corvx CX TV556X", Filtros(), None)
    assert resultado.productos[0].sku == "CC-TEL-007"
    assert "vectores" not in resultado.productos[0].posiciones
    documentos = consultar_documentos(con, "garantía", None, sku="CC-NOT-001")
    assert documentos.fragmentos
