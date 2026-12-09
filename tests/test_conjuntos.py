"""Los conjuntos de evaluación son coherentes con el catálogo, las fichas y las políticas."""

from pathlib import Path

import pytest

from evals.conjuntos import (
    RUTA_VALIDACION,
    cumple,
    leer_consultas,
    leer_pedidos,
    relevantes,
    sin_tildes,
)
from generacion.catalogo import leer_catalogo

PRODUCTOS = leer_catalogo()
SKUS = {p.sku for p in PRODUCTOS}
CONSULTAS = leer_consultas()
PEDIDOS = leer_pedidos()
DE_PRODUCTOS = [c for c in CONSULTAS if c["tipo"] not in ("ficha", "politica", "sin_resultado")]


def test_tamanos_y_ids_unicos() -> None:
    assert len(CONSULTAS) == 130
    assert len(PEDIDOS) == 60
    assert len({c["id"] for c in CONSULTAS}) == len(CONSULTAS)
    assert len({p["id"] for p in PEDIDOS}) == len(PEDIDOS)


@pytest.mark.parametrize("consulta", DE_PRODUCTOS, ids=lambda c: c["id"])
def test_cada_consulta_de_productos_tiene_relevantes_existentes(consulta: dict) -> None:
    encontrados = relevantes(consulta, PRODUCTOS)
    assert encontrados
    assert encontrados <= SKUS


@pytest.mark.parametrize(
    "consulta", [c for c in CONSULTAS if c["tipo"] == "sin_resultado"], ids=lambda c: c["id"]
)
def test_sin_resultado_no_tiene_productos_y_se_destraba_sin_la_condicion(consulta: dict) -> None:
    filtros = consulta["filtros"]
    assert not any(cumple(p, filtros) for p in PRODUCTOS)
    sin_la_que_falla = {k: v for k, v in filtros.items() if k != consulta["falla"]}
    assert any(cumple(p, sin_la_que_falla) for p in PRODUCTOS)


@pytest.mark.parametrize(
    "consulta", [c for c in CONSULTAS if c["tipo"] == "ficha"], ids=lambda c: c["id"]
)
def test_preguntas_de_ficha_apuntan_a_un_producto(consulta: dict) -> None:
    assert consulta["producto"] in SKUS
    assert isinstance(consulta["acotar"], bool)


@pytest.mark.parametrize(
    "consulta", [c for c in CONSULTAS if c["tipo"] == "politica"], ids=lambda c: c["id"]
)
def test_preguntas_de_politica_tienen_respuesta_en_el_documento(consulta: dict) -> None:
    texto = Path(f"datos/politicas/{consulta['documento']}.md").read_text(encoding="utf-8")
    assert sin_tildes(consulta["contiene"]) in sin_tildes(texto)


@pytest.mark.parametrize(
    "pedido", [p for p in PEDIDOS if not p.get("preguntar")], ids=lambda p: p["id"]
)
def test_cada_pedido_tiene_al_menos_un_producto(pedido: dict) -> None:
    assert any(cumple(p, pedido["esperado"]) for p in PRODUCTOS)
    assert not set(pedido.get("prohibidas", [])) & set(pedido["esperado"])


def test_los_pedidos_ambiguos_no_traen_filtros_esperados() -> None:
    ambiguos = [p for p in PEDIDOS if p.get("preguntar")]
    assert len(ambiguos) == 4
    assert all("esperado" not in p for p in ambiguos)


def test_filtro_desconocido_falla() -> None:
    with pytest.raises(ValueError):
        cumple(PRODUCTOS[0], {"color": "rojo"})


@pytest.mark.parametrize(
    "consulta", [c for c in CONSULTAS if c["tipo"] == "ficha"], ids=lambda c: c["id"]
)
def test_preguntas_de_ficha_tienen_respuesta_en_la_ficha(consulta: dict) -> None:
    texto = Path(f"datos/fichas/{consulta['producto']}.md").read_text(encoding="utf-8")
    assert sin_tildes(consulta["contiene"]) in sin_tildes(texto)


VALIDACION = leer_consultas(RUTA_VALIDACION)


def test_validacion_tiene_ids_propios_y_respuestas_en_el_catalogo() -> None:
    assert len(VALIDACION) == 15
    assert not {c["id"] for c in VALIDACION} & {c["id"] for c in CONSULTAS}
    assert not {c["texto"] for c in VALIDACION} & {c["texto"] for c in CONSULTAS}
    for consulta in VALIDACION:
        assert consulta["tipo"] == "descriptiva"
        encontrados = relevantes(consulta, PRODUCTOS)
        assert encontrados and encontrados <= SKUS, consulta["id"]
