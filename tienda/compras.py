"""Finalizar la compra: el carrito pasa a ser un pedido nuevo, con pago simulado.

La compra la confirma el cliente con un botón de la consola, nunca el asistente. Todo pasa
en una sola transacción: se revisan el stock y el total que vio el cliente, se crea el
pedido con los precios de hoy, se descuenta el stock y se vacía el carrito. Si algo no
cierra, no cambia nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg

from tienda.carrito import pesos

# Un candado por transacción para numerar los pedidos sin repetir.
_CANDADO_DE_NUMERACION = 41_7301


class CompraInvalida(Exception):
    """La compra no se hizo. El mensaje está escrito para el cliente."""


class CarritoVacio(CompraInvalida):
    pass


class StockInsuficiente(CompraInvalida):
    pass


class TotalDistinto(CompraInvalida):
    """El total cambió desde que el cliente lo vio (un precio o el carrito)."""


@dataclass(frozen=True)
class Compra:
    numero: str
    total: int
    unidades: int


def finalizar(con: psycopg.Connection, cliente_id: int, total_visto: int, hoy: date) -> Compra:
    """Crea el pedido con lo que hay en el carrito, si el total coincide con `total_visto`."""
    with con.transaction():
        lineas = con.execute(
            "SELECT p.id, p.nombre, p.precio, p.stock, c.cantidad "
            "FROM carritos c JOIN productos p ON p.id = c.producto_id "
            "WHERE c.cliente_id = %s ORDER BY p.id FOR UPDATE OF p, c",
            (cliente_id,),
        ).fetchall()
        if not lineas:
            raise CarritoVacio("El carrito está vacío. No hay nada para comprar.")
        faltantes = [
            f"de {nombre} quedan {stock}" if stock else f"{nombre} se quedó sin stock"
            for _, nombre, _, stock, cantidad in lineas
            if cantidad > stock
        ]
        if faltantes:
            raise StockInsuficiente(
                f"No alcanza el stock: {'; '.join(faltantes)}. Ajusta el carrito y vuelve a "
                "intentar."
            )
        total = sum(precio * cantidad for _, _, precio, _, cantidad in lineas)
        if total != total_visto:
            raise TotalDistinto(
                f"El total cambió de {pesos(total_visto)} a {pesos(total)} desde que lo viste. "
                "Revisa el carrito y confirma de nuevo."
            )
        con.execute("SELECT pg_advisory_xact_lock(%s)", (_CANDADO_DE_NUMERACION,))
        ultimo = con.execute(
            "SELECT coalesce(max(substring(numero FROM 3)::int), 10000) FROM pedidos "
            "WHERE numero ~ '^P-[0-9]+$'"
        ).fetchone()
        assert ultimo is not None
        numero = f"P-{ultimo[0] + 1}"
        fila = con.execute(
            "INSERT INTO pedidos (numero, cliente_id, estado, fecha_compra) "
            "VALUES (%s, %s, 'preparando', %s) RETURNING id",
            (numero, cliente_id, hoy),
        ).fetchone()
        assert fila is not None
        with con.cursor() as cur:
            cur.executemany(
                "INSERT INTO items_pedido (pedido_id, producto_id, cantidad, precio_unitario) "
                "VALUES (%s, %s, %s, %s)",
                [
                    (fila[0], producto_id, cantidad, precio)
                    for producto_id, _, precio, _, cantidad in lineas
                ],
            )
            cur.executemany(
                "UPDATE productos SET stock = stock - %s WHERE id = %s",
                [(cantidad, producto_id) for producto_id, _, _, _, cantidad in lineas],
            )
        con.execute("DELETE FROM carritos WHERE cliente_id = %s", (cliente_id,))
    return Compra(numero, total, sum(cantidad for *_, cantidad in lineas))
