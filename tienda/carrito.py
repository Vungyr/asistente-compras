"""Carrito: agregar, quitar y ver, con el stock y los precios que dice la base.

El total lo calcula el código con el precio vigente. Si un precio cambió desde que el
producto entró al carrito, el carrito lo muestra con un aviso.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import psycopg


class ResultadoDeAgregar(StrEnum):
    AGREGADO = "agregado"
    SIN_STOCK = "sin_stock"
    STOCK_INSUFICIENTE = "stock_insuficiente"
    NO_EXISTE = "no_existe"


@dataclass(frozen=True)
class Agregado:
    resultado: ResultadoDeAgregar
    sku: str
    cantidad_en_carrito: int
    stock: int


@dataclass(frozen=True)
class LineaDeCarrito:
    sku: str
    nombre: str
    cantidad: int
    precio: int  # vigente
    precio_al_agregar: int
    subtotal: int
    stock: int = 0  # vigente

    @property
    def precio_cambio(self) -> bool:
        return self.precio != self.precio_al_agregar


@dataclass(frozen=True)
class Carrito:
    lineas: list[LineaDeCarrito]
    total: int

    @property
    def avisos(self) -> list[str]:
        avisos = [
            f"El precio de {linea.nombre} cambió de {pesos(linea.precio_al_agregar)} a "
            f"{pesos(linea.precio)}. El total usa el precio vigente."
            for linea in self.lineas
            if linea.precio_cambio
        ]
        # El carrito no reserva stock: otro cliente pudo comprar mientras tanto.
        for linea in self.lineas:
            if linea.stock == 0:
                avisos.append(f"{linea.nombre} se quedó sin stock.")
            elif linea.cantidad > linea.stock:
                avisos.append(
                    f"De {linea.nombre} quedan {linea.stock} unidades y en el carrito hay "
                    f"{linea.cantidad}."
                )
        return avisos


def pesos(monto: int) -> str:
    return "$ " + f"{monto:,}".replace(",", ".")


def agregar(con: psycopg.Connection, cliente_id: int, sku: str, cantidad: int = 1) -> Agregado:
    """Suma unidades al carrito sin superar el stock. Si no alcanza, el carrito no cambia."""
    if cantidad < 1:
        raise ValueError("La cantidad tiene que ser al menos 1")
    with con.transaction():
        producto = con.execute(
            "SELECT id, precio, stock FROM productos WHERE sku = %s FOR UPDATE", (sku,)
        ).fetchone()
        if producto is None:
            return Agregado(ResultadoDeAgregar.NO_EXISTE, sku, 0, 0)
        producto_id, precio, stock = producto
        fila = con.execute(
            "SELECT cantidad FROM carritos WHERE cliente_id = %s AND producto_id = %s",
            (cliente_id, producto_id),
        ).fetchone()
        actual = fila[0] if fila else 0
        if stock == 0:
            return Agregado(ResultadoDeAgregar.SIN_STOCK, sku, actual, 0)
        if actual + cantidad > stock:
            return Agregado(ResultadoDeAgregar.STOCK_INSUFICIENTE, sku, actual, stock)
        con.execute(
            "INSERT INTO carritos (cliente_id, producto_id, cantidad, precio_al_agregar) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (cliente_id, producto_id) "
            "DO UPDATE SET cantidad = carritos.cantidad + EXCLUDED.cantidad",
            (cliente_id, producto_id, cantidad, precio),
        )
    return Agregado(ResultadoDeAgregar.AGREGADO, sku, actual + cantidad, stock)


def cambiar_cantidad(con: psycopg.Connection, cliente_id: int, sku: str, cantidad: int) -> Agregado:
    """Deja una cantidad exacta de un producto que ya está en el carrito, sin superar el stock."""
    if cantidad < 1:
        raise ValueError("La cantidad tiene que ser al menos 1; para sacarlo, usar quitar")
    with con.transaction():
        fila = con.execute(
            "SELECT p.id, p.stock, c.cantidad FROM productos p "
            "LEFT JOIN carritos c ON c.producto_id = p.id AND c.cliente_id = %s "
            "WHERE p.sku = %s FOR UPDATE OF p",
            (cliente_id, sku),
        ).fetchone()
        if fila is None or fila[2] is None:
            return Agregado(ResultadoDeAgregar.NO_EXISTE, sku, 0, 0 if fila is None else fila[1])
        producto_id, stock, actual = fila
        if cantidad > stock:
            resultado = (
                ResultadoDeAgregar.SIN_STOCK
                if stock == 0
                else (ResultadoDeAgregar.STOCK_INSUFICIENTE)
            )
            return Agregado(resultado, sku, actual, stock)
        con.execute(
            "UPDATE carritos SET cantidad = %s WHERE cliente_id = %s AND producto_id = %s",
            (cantidad, cliente_id, producto_id),
        )
    return Agregado(ResultadoDeAgregar.AGREGADO, sku, cantidad, stock)


def quitar(con: psycopg.Connection, cliente_id: int, sku: str) -> bool:
    """Quita el producto del carrito. Devuelve si estaba."""
    with con.transaction():
        cursor = con.execute(
            "DELETE FROM carritos WHERE cliente_id = %s "
            "AND producto_id = (SELECT id FROM productos WHERE sku = %s)",
            (cliente_id, sku),
        )
    return cursor.rowcount > 0


def ver(con: psycopg.Connection, cliente_id: int) -> Carrito:
    filas = con.execute(
        "SELECT p.sku, p.nombre, c.cantidad, p.precio, c.precio_al_agregar, p.stock "
        "FROM carritos c JOIN productos p ON p.id = c.producto_id "
        "WHERE c.cliente_id = %s ORDER BY p.sku",
        (cliente_id,),
    ).fetchall()
    lineas = [
        LineaDeCarrito(sku, nombre, cantidad, precio, al_agregar, precio * cantidad, stock)
        for sku, nombre, cantidad, precio, al_agregar, stock in filas
    ]
    return Carrito(lineas, sum(linea.subtotal for linea in lineas))
