"""Pedidos del cliente de la sesión, con el estado de las devoluciones de cada ítem."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg


@dataclass(frozen=True)
class ItemDePedido:
    item_id: int
    sku: str
    nombre: str
    cantidad: int
    precio_unitario: int
    devolucion: str | None  # estado de la solicitud, si hay una


@dataclass(frozen=True)
class Pedido:
    numero: str
    estado: str
    fecha_compra: date
    fecha_entrega: date | None
    items: list[ItemDePedido]

    @property
    def total(self) -> int:
        return sum(i.precio_unitario * i.cantidad for i in self.items)


def pedidos_del_cliente(con: psycopg.Connection, cliente_id: int) -> list[Pedido]:
    filas = con.execute(
        "SELECT pe.numero, pe.estado, pe.fecha_compra, pe.fecha_entrega, i.id, p.sku, "
        "p.nombre, i.cantidad, i.precio_unitario, s.estado "
        "FROM pedidos pe JOIN items_pedido i ON i.pedido_id = pe.id "
        "JOIN productos p ON p.id = i.producto_id "
        "LEFT JOIN solicitudes_devolucion s ON s.item_pedido_id = i.id "
        "WHERE pe.cliente_id = %s ORDER BY pe.fecha_compra DESC, pe.numero, i.id",
        (cliente_id,),
    ).fetchall()
    pedidos: dict[str, Pedido] = {}
    for numero, estado, compra, entrega, item_id, sku, nombre, cantidad, precio, dev in filas:
        pedido = pedidos.setdefault(numero, Pedido(numero, estado, compra, entrega, []))
        pedido.items.append(ItemDePedido(item_id, sku, nombre, cantidad, precio, dev))
    return list(pedidos.values())


def pedido_del_cliente(con: psycopg.Connection, cliente_id: int, numero: str) -> Pedido | None:
    """El pedido con ese número, solo si es del cliente. Si es de otro, no existe."""
    return next((p for p in pedidos_del_cliente(con, cliente_id) if p.numero == numero), None)
