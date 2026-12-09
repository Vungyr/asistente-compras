"""Recomendaciones según las compras: productos compatibles con lo comprado y con stock."""

from __future__ import annotations

from dataclasses import dataclass

import psycopg


@dataclass(frozen=True)
class Recomendacion:
    sku: str
    nombre: str
    precio: int
    stock: int
    compatible_con: str  # SKU comprado que lo justifica


@dataclass(frozen=True)
class Recomendaciones:
    tiene_compras: bool
    productos: list[Recomendacion]


def recomendar(
    con: psycopg.Connection, cliente_id: int, para_sku: str | None = None
) -> Recomendaciones:
    """Compatibles con lo que compró el cliente (o con un producto suyo), con stock y que no
    haya comprado ya."""
    comprados = [
        fila[0]
        for fila in con.execute(
            "SELECT DISTINCT p.sku FROM pedidos pe JOIN items_pedido i ON i.pedido_id = pe.id "
            "JOIN productos p ON p.id = i.producto_id WHERE pe.cliente_id = %s",
            (cliente_id,),
        ).fetchall()
    ]
    if not comprados:
        return Recomendaciones(False, [])
    base = [s for s in comprados if para_sku is None or s == para_sku]
    filas = con.execute(
        "SELECT p.sku, p.nombre, p.precio, p.stock, c.sku_comprado "
        "FROM productos p, unnest(p.compatible_con) AS c(sku_comprado) "
        "WHERE c.sku_comprado = ANY(%s) AND p.stock > 0 AND NOT p.sku = ANY(%s) "
        "ORDER BY c.sku_comprado, p.precio, p.sku",
        (base, comprados),
    ).fetchall()
    return Recomendaciones(True, [Recomendacion(*fila) for fila in filas])
