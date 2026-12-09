"""Los clientes de prueba cubren los casos de la demo y son coherentes con el catálogo."""

import json
from pathlib import Path

from generacion.catalogo import leer_catalogo

DATOS = json.loads(Path("datos/clientes.json").read_text(encoding="utf-8"))
SKUS = {p.sku for p in leer_catalogo()}
PEDIDOS = [pedido for cliente in DATOS["clientes"] for pedido in cliente["pedidos"]]


def test_usuarios_y_numeros_de_pedido_unicos() -> None:
    usuarios = [c["usuario"] for c in DATOS["clientes"]]
    assert len(usuarios) == len(set(usuarios))
    assert len({p["numero"] for p in PEDIDOS}) == len(PEDIDOS)


def test_todos_los_items_existen_en_el_catalogo() -> None:
    assert all(item["sku"] in SKUS for p in PEDIDOS for item in p["items"])


def test_fechas_coherentes_con_el_estado() -> None:
    for pedido in PEDIDOS:
        if pedido["estado"] == "entregado":
            assert 0 <= pedido["dias_desde_entrega"] <= pedido["dias_desde_compra"]
        else:
            assert pedido["dias_desde_entrega"] is None


def test_hay_un_pedido_dentro_y_otro_fuera_del_plazo_de_devolucion() -> None:
    entregados = [p["dias_desde_entrega"] for p in PEDIDOS if p["estado"] == "entregado"]
    assert any(d <= 10 for d in entregados)
    assert any(d > 10 for d in entregados)


def test_hay_un_pedido_en_camino_y_un_cliente_sin_pedidos() -> None:
    assert any(p["estado"] == "en_camino" for p in PEDIDOS)
    assert any(not c["pedidos"] for c in DATOS["clientes"])
