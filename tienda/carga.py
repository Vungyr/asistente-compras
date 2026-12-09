"""Carga del catálogo, los clientes y los pedidos de prueba en la base.

El catálogo se sincroniza en cada arranque por SKU: un cambio en el archivo se refleja en
la base. Los clientes y sus pedidos se cargan una sola vez, cuando la tabla de clientes
está vacía, con fechas relativas a ese día; así las solicitudes que se creen después no
quedan apuntando a pedidos que desaparecen.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from busqueda.texto import caracteristicas, clave_tipeo
from generacion.catalogo import Producto

_N, _R, _P = 2**14, 8, 1


def hash_de_clave(clave: str, sal: bytes | None = None) -> str:
    """Hash scrypt de una clave, con su sal, en un solo texto."""
    sal = sal or secrets.token_bytes(16)
    derivada = hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=_N, r=_R, p=_P)
    return f"scrypt${sal.hex()}${derivada.hex()}"


def verificar_clave(clave: str, guardada: str) -> bool:
    try:
        esquema, sal, derivada = guardada.split("$")
    except ValueError:
        return False
    if esquema != "scrypt":
        return False
    esperada = hash_de_clave(clave, bytes.fromhex(sal)).split("$")[2]
    return hmac.compare_digest(esperada, derivada)


COLUMNAS_DE_PRODUCTO = (
    "sku", "nombre", "marca", "modelo", "categoria", "tipo", "precio", "stock",
    "ancho_cm", "alto_cm", "profundidad_cm", "peso_kg", "capacidad", "unidad_capacidad",
    "pulgadas", "potencia_w", "clase_energetica", "etiquetas", "compatible_con",
    "atributos", "descripcion", "caracteristicas", "clave_tipeo",
)  # fmt: skip


def _sql_de_carga() -> sql.Composed:
    columnas = [sql.Identifier(c) for c in COLUMNAS_DE_PRODUCTO]
    editables = [sql.Identifier(c) for c in COLUMNAS_DE_PRODUCTO if c != "sku"]
    return sql.SQL(
        "INSERT INTO productos ({columnas}) VALUES ({valores}) "
        "ON CONFLICT (sku) DO UPDATE SET {asignaciones}, actualizado_en = now() "
        "WHERE ({actuales}) IS DISTINCT FROM ({nuevos})"
    ).format(
        columnas=sql.SQL(", ").join(columnas),
        valores=sql.SQL(", ").join(sql.Placeholder(c) for c in COLUMNAS_DE_PRODUCTO),
        asignaciones=sql.SQL(", ").join(
            sql.SQL("{} = EXCLUDED.{}").format(c, c) for c in editables
        ),
        actuales=sql.SQL(", ").join(sql.SQL("productos.{}").format(c) for c in editables),
        nuevos=sql.SQL(", ").join(sql.SQL("EXCLUDED.{}").format(c) for c in editables),
    )


def cargar_catalogo(
    con: psycopg.Connection,
    productos: Sequence[Producto],
    descripciones: Mapping[str, str],
) -> int:
    """Inserta o actualiza cada producto por SKU. Devuelve cuántos se insertaron o cambiaron."""
    # executemany manda las filas en modo pipeline, sin esperar la respuesta de cada una;
    # rowcount queda con la suma de las filas insertadas o cambiadas.
    with con.cursor() as cur:
        cur.executemany(
            _sql_de_carga(), [_fila(p, descripciones.get(p.sku, "")) for p in productos]
        )
        cambiados = max(cur.rowcount, 0)
    con.commit()
    return cambiados


def _fila(p: Producto, descripcion: str) -> dict[str, Any]:
    return {
        "sku": p.sku,
        "nombre": p.nombre,
        "marca": p.marca,
        "modelo": p.modelo,
        "categoria": p.categoria,
        "tipo": p.tipo,
        "precio": p.precio,
        "stock": p.stock,
        "ancho_cm": p.ancho_cm,
        "alto_cm": p.alto_cm,
        "profundidad_cm": p.profundidad_cm,
        "peso_kg": p.peso_kg,
        "capacidad": p.capacidad,
        "unidad_capacidad": p.unidad_capacidad,
        "pulgadas": p.pulgadas,
        "potencia_w": p.potencia_w,
        "clase_energetica": p.clase_energetica,
        "etiquetas": list(p.etiquetas),
        "compatible_con": list(p.compatible_con),
        "atributos": Jsonb(json.loads(json.dumps(p.atributos))),
        "descripcion": descripcion,
        "caracteristicas": caracteristicas(
            p.tipo, p.etiquetas, p.capacidad, p.unidad_capacidad, p.pulgadas, p.atributos
        ),
        "clave_tipeo": clave_tipeo(f"{p.marca} {p.modelo} {p.nombre}"),
    }


def cargar_clientes(con: psycopg.Connection, datos: Mapping[str, Any], hoy: date) -> bool:
    """Carga clientes y pedidos si la tabla de clientes está vacía. Devuelve si cargó."""
    if con.execute("SELECT EXISTS (SELECT 1 FROM clientes)").fetchone() == (True,):
        return False
    precios: dict[str, int] = dict(con.execute("SELECT sku, precio FROM productos").fetchall())
    ids: dict[str, int] = dict(con.execute("SELECT sku, id FROM productos").fetchall())
    clave = hash_de_clave(datos["clave_de_prueba"])
    with con.cursor() as cur:
        for cliente in datos["clientes"]:
            cur.execute(
                "INSERT INTO clientes (usuario, nombre, clave_hash) VALUES (%s, %s, %s) "
                "RETURNING id",
                (cliente["usuario"], cliente["nombre"], clave),
            )
            fila = cur.fetchone()
            assert fila is not None
            cliente_id = fila[0]
            for pedido in cliente["pedidos"]:
                entrega = pedido["dias_desde_entrega"]
                cur.execute(
                    "INSERT INTO pedidos (numero, cliente_id, estado, fecha_compra, fecha_entrega)"
                    " VALUES (%s, %s, %s, %s, %s) RETURNING id",
                    (
                        pedido["numero"],
                        cliente_id,
                        pedido["estado"],
                        hoy - timedelta(days=pedido["dias_desde_compra"]),
                        None if entrega is None else hoy - timedelta(days=entrega),
                    ),
                )
                fila = cur.fetchone()
                assert fila is not None
                for item in pedido["items"]:
                    cur.execute(
                        "INSERT INTO items_pedido (pedido_id, producto_id, cantidad, "
                        "precio_unitario) VALUES (%s, %s, %s, %s)",
                        (fila[0], ids[item["sku"]], item["cantidad"], precios[item["sku"]]),
                    )
    con.commit()
    return True
