"""La aplicación con la base de prueba y embeddings deterministas."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from asistente.app import crear_app
from asistente.recursos import abrir_recursos
from tests.apoyo import EmbeddingsDePrueba, conexion_de_prueba, conninfo_de_prueba

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def cliente() -> Iterator[TestClient]:
    for _ in conexion_de_prueba():  # deja la base vacía
        pass
    app = crear_app(
        lambda: abrir_recursos(conninfo_de_prueba(), EmbeddingsDePrueba(), None, date(2026, 12, 9))
    )
    with TestClient(app) as cliente:
        yield cliente


def test_la_pagina_del_buscador(cliente: TestClient) -> None:
    respuesta = cliente.get("/buscar")
    assert respuesta.status_code == 200
    assert "<title>Buscador de Casa Corriente</title>" in respuesta.text


def test_api_de_productos_con_condiciones(cliente: TestClient) -> None:
    respuesta = cliente.get(
        "/api/productos",
        params={"categoria": "nevera", "precio_max": 1200000, "ancho_max": 70,
                "etiquetas": ["no_frost"], "limite": 50},
    )  # fmt: skip
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["condiciones_aplicadas"][0] == "categoria: heladeras"
    assert len(datos["productos"]) == 5
    assert all(p["precio"] <= 1200000 for p in datos["productos"])


def test_api_de_productos_explica_por_que_no_hay_resultados(cliente: TestClient) -> None:
    datos = cliente.get(
        "/api/productos", params={"categoria": "heladeras", "precio_max": 900000}
    ).json()
    assert datos["productos"] == []
    assert datos["diagnostico"][0]["condicion"] == "precio_max"
    assert datos["diagnostico"][0]["mas_cercano"]["sku"].startswith("CC-HEL")


@pytest.mark.parametrize(
    "params",
    [{"categoria": "bicicletas"}, {"etiquetas": ["turbo"]}, {"configuracion": "magia"}],
)
def test_api_de_productos_rechaza_condiciones_invalidas(cliente: TestClient, params: dict) -> None:
    assert cliente.get("/api/productos", params=params).status_code == 422


def test_api_de_documentos(cliente: TestClient) -> None:
    datos = cliente.get(
        "/api/documentos", params={"texto": "agregar memoria RAM", "sku": "CC-NOT-001"}
    ).json()
    assert datos["reordenador"] is None
    assert datos["fragmentos"]
    assert all(f["documento"] == "ficha:CC-NOT-001" for f in datos["fragmentos"])


def test_modelos_desde_el_entorno() -> None:
    from asistente.recursos import modelos_desde_entorno

    embeddings, reordenador = modelos_desde_entorno({"EMBEDDINGS": "deterministas"})
    assert embeddings.nombre == "deterministas" and reordenador is None
