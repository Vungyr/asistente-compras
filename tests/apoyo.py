"""Piezas compartidas por las pruebas: bases de prueba y modelo de embeddings determinista.

Cada proceso de pytest (uno solo, o uno por trabajador de pytest-xdist) usa su propia base,
así las pruebas pueden correr en paralelo. Las que necesitan el catálogo cargado clonan una
plantilla que se carga una vez por proceso: clonar tarda unos 60 ms y cargar, casi un segundo.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date

import psycopg
from psycopg import sql

from asistente.configuracion import leer_archivo_env
from busqueda.base import conninfo_de_la_base
from busqueda.embeddings import EmbeddingsDeterministas as EmbeddingsDePrueba

__all__ = [
    "HOY_DE_PRUEBA",
    "EmbeddingsDePrueba",
    "base_de_prueba_cargada",
    "conexion_de_prueba",
    "conninfo_de_prueba",
]

HOY_DE_PRUEBA = date(2026, 12, 9)
_plantillas_listas: set[str] = set()


def _entorno() -> dict[str, str]:
    return {**leer_archivo_env(), **os.environ}


def _nombre_de_la_base() -> str:
    """`<POSTGRES_DB>_pruebas`, con el trabajador de pytest-xdist al final si lo hay.

    Nunca es la base de desarrollo: trabaja en otra base de la misma instancia.
    """
    nombre = f"{_entorno().get('POSTGRES_DB') or 'tienda'}_pruebas"
    trabajador = os.environ.get("PYTEST_XDIST_WORKER")
    return f"{nombre}_{trabajador}" if trabajador else nombre


def _administrar() -> psycopg.Connection:
    return psycopg.connect(conninfo_de_la_base(_entorno()), autocommit=True)


def conninfo_de_prueba() -> str:
    """Base de prueba de este proceso, creada si no existe."""
    nombre = _nombre_de_la_base()
    with _administrar() as admin:
        existe = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nombre,))
        if existe.fetchone() is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    return conninfo_de_la_base(_entorno(), base=nombre)


def _preparar_plantilla(nombre: str) -> None:
    # Se importa acá para que las pruebas sin base no carguen el arranque completo.
    from asistente.arranque import preparar_datos
    from busqueda.base import crear_esquema

    with _administrar() as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre))
        )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    with psycopg.connect(conninfo_de_la_base(_entorno(), base=nombre)) as con:
        crear_esquema(con)
        preparar_datos(con, EmbeddingsDePrueba(), HOY_DE_PRUEBA)
        con.commit()


def base_de_prueba_cargada() -> str:
    """Deja la base de prueba como una copia de la plantilla con el catálogo, las fichas,
    el índice (embeddings deterministas) y los clientes cargados al 2026-12-09.

    La plantilla se carga la primera vez que se pide en cada proceso, así refleja los datos
    y el código actuales.
    """
    nombre = _nombre_de_la_base()
    plantilla = f"{nombre}_plantilla"
    if plantilla not in _plantillas_listas:
        _preparar_plantilla(plantilla)
        _plantillas_listas.add(plantilla)
    with _administrar() as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre))
        )
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(nombre), sql.Identifier(plantilla)
            )
        )
    return conninfo_de_la_base(_entorno(), base=nombre)


def conexion_de_prueba() -> Iterator[psycopg.Connection]:
    """Conexión a la base de pruebas, vacía."""
    con = psycopg.connect(conninfo_de_prueba())
    con.execute("DROP SCHEMA public CASCADE")
    con.execute("CREATE SCHEMA public")
    con.commit()
    try:
        yield con
    finally:
        con.close()
