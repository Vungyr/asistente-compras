"""Pedidos: los del cliente de la sesión, con el estado de las devoluciones de cada ítem, y
los que el operador despacha y entrega."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg

from tienda.devoluciones import PLAZO_EN_DIAS as PLAZO_DE_DEVOLUCION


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


# Cada pedido avanza un paso por vez y nunca vuelve atrás.
SIGUIENTE = {"preparando": "en_camino", "en_camino": "entregado"}
_LEGIBLE = {"preparando": "en preparación", "en_camino": "en camino", "entregado": "entregado"}


class CambioInvalido(Exception):
    """El pedido no se pudo avanzar. El mensaje está escrito para el operador."""


class PedidoInexistente(CambioInvalido):
    pass


@dataclass(frozen=True)
class PedidoParaDespachar:
    numero: str
    cliente: str
    estado: str
    fecha_compra: date
    productos: list[tuple[int, str]]  # cantidad y nombre
    total: int


def pedidos_para_despachar(con: psycopg.Connection) -> list[PedidoParaDespachar]:
    """Pedidos sin entregar de todos los clientes: primero los que hay que preparar."""
    filas = con.execute(
        "SELECT pe.numero, cl.nombre, pe.estado, pe.fecha_compra, i.cantidad, p.nombre, "
        "i.precio_unitario FROM pedidos pe JOIN clientes cl ON cl.id = pe.cliente_id "
        "JOIN items_pedido i ON i.pedido_id = pe.id JOIN productos p ON p.id = i.producto_id "
        "WHERE pe.estado <> 'entregado' "
        "ORDER BY pe.estado = 'en_camino', pe.fecha_compra, pe.numero, i.id"
    ).fetchall()
    pedidos: dict[str, PedidoParaDespachar] = {}
    for numero, cliente, estado, compra, cantidad, producto, precio in filas:
        anterior = pedidos.get(numero) or PedidoParaDespachar(
            numero, cliente, estado, compra, [], 0
        )
        pedidos[numero] = PedidoParaDespachar(
            numero, cliente, estado, compra,
            [*anterior.productos, (cantidad, producto)], anterior.total + precio * cantidad,
        )  # fmt: skip
    return list(pedidos.values())


def avanzar(con: psycopg.Connection, numero: str, desde: str, hoy: date) -> str:
    """Pasa el pedido al estado siguiente si sigue en `desde` (el estado que vio el operador)
    y le deja un aviso al cliente. Al entregarlo, la fecha de entrega es hoy. Devuelve el
    texto del aviso."""
    with con.transaction():
        fila = con.execute(
            "SELECT id, cliente_id, estado FROM pedidos WHERE numero = %s FOR UPDATE", (numero,)
        ).fetchone()
        if fila is None:
            raise PedidoInexistente(f"El pedido {numero} no existe. Actualiza la lista.")
        pedido_id, cliente_id, estado = fila
        if estado != desde:
            raise CambioInvalido(
                f"El pedido {numero} ya cambió: ahora está {_LEGIBLE[estado]}. Actualiza la lista."
            )
        if desde not in SIGUIENTE:
            raise CambioInvalido(f"El pedido {numero} ya fue entregado.")
        nuevo = SIGUIENTE[desde]
        con.execute(
            "UPDATE pedidos SET estado = %s, fecha_entrega = %s WHERE id = %s",
            (nuevo, hoy if nuevo == "entregado" else None, pedido_id),
        )
        if nuevo == "en_camino":
            aviso = f"Tu pedido {numero} está en camino."
        else:
            aviso = (
                f"Tu pedido {numero} fue entregado. Si algo no te convence, tienes "
                f"{PLAZO_DE_DEVOLUCION} días para pedir la devolución."
            )
        con.execute(
            "INSERT INTO avisos (cliente_id, pedido_id, texto) VALUES (%s, %s, %s)",
            (cliente_id, pedido_id, aviso),
        )
    return aviso
