"""La aplicación con la base de prueba y embeddings deterministas."""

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
    app = crear_app(lambda: abrir_recursos(conninfo, EmbeddingsDePrueba(), None, date(2026, 12, 9)))
    with TestClient(app) as cliente:
        yield cliente


def test_la_pagina_del_buscador(cliente: TestClient) -> None:
    respuesta = cliente.get("/buscar")
    assert respuesta.status_code == 200
    assert "<title>Inspector RAG de Casa Corriente</title>" in respuesta.text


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


def test_modelos_desde_el_entorno_sin_descargas() -> None:
    from asistente.recursos import modelos_desde_entorno

    assert modelos_desde_entorno({"EMBEDDINGS": "ninguno", "REORDENADOR": "ninguno"}) == (
        None,
        None,
    )


def test_api_de_productos_con_orden(cliente: TestClient) -> None:
    datos = cliente.get(
        "/api/productos", params={"categoria": "lavarropas", "orden": "precio_mayor", "limite": 3}
    ).json()
    precios = [p["precio"] for p in datos["productos"]]
    assert precios == sorted(precios, reverse=True)
    assert datos["orden"] == "del más caro al más barato"
    invalido = cliente.get("/api/productos", params={"orden": "barato"})
    assert invalido.status_code == 422
    assert "relevancia" in invalido.json()["detail"]


class _ReordenadorAlReves:
    nombre = "al-reves"

    def puntuar(self, consulta: str, textos: list[str]) -> list[float]:
        return [float(i) for i in range(len(textos))]


def test_el_inspector_usa_el_reordenador_de_productos_si_se_elige() -> None:
    conninfo = base_de_prueba_cargada()
    app = crear_app(
        lambda: abrir_recursos(
            conninfo, EmbeddingsDePrueba(), _ReordenadorAlReves(), date(2026, 12, 9)
        )
    )
    texto = "auriculares que aíslen el ruido del colectivo"
    with TestClient(app) as cliente:
        sin = cliente.get("/api/productos", params={"texto": texto}).json()
        con = cliente.get(
            "/api/productos", params={"texto": texto, "configuracion": "hibrida_con_reordenador"}
        ).json()
    assert [p["sku"] for p in con["productos"]] != [p["sku"] for p in sin["productos"]]
