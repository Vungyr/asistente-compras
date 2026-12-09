"""Cambio de precio de un producto, para la demostración del aviso en el carrito."""

from __future__ import annotations

import psycopg


def actualizar_precio(con: psycopg.Connection, sku: str, precio: int) -> int:
    """Cambia el precio vigente y devuelve el anterior. El carrito avisa del cambio."""
    if precio <= 0:
        raise ValueError("El precio tiene que ser positivo")
    with con.transaction():
        fila = con.execute(
            "SELECT precio FROM productos WHERE sku = %s FOR UPDATE", (sku,)
        ).fetchone()
        if fila is None:
            raise ValueError(f"No existe el producto {sku}")
        con.execute(
            "UPDATE productos SET precio = %s, actualizado_en = now() WHERE sku = %s",
            (precio, sku),
        )
    anterior: int = fila[0]
    return anterior
