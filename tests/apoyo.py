"""Piezas compartidas por las pruebas: base de prueba y modelo de embeddings determinista."""

from __future__ import annotations

import os
from collections.abc import Iterator

import psycopg
from psycopg import sql

from asistente.configuracion import leer_archivo_env
from busqueda.base import conninfo_de_la_base
from busqueda.embeddings import EmbeddingsDeterministas as EmbeddingsDePrueba

__all__ = ["EmbeddingsDePrueba", "conexion_de_prueba", "conninfo_de_prueba"]


def conninfo_de_prueba() -> str:
    """Base `<POSTGRES_DB>_pruebas`, creada si no existe.

    Nunca es la base de desarrollo: trabaja en otra base de la misma instancia.
    """
    entorno = {**leer_archivo_env(), **os.environ}
    nombre = f"{entorno.get('POSTGRES_DB') or 'tienda'}_pruebas"
    with psycopg.connect(conninfo_de_la_base(entorno), autocommit=True) as admin:
        existe = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nombre,))
        if existe.fetchone() is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    return conninfo_de_la_base(entorno, base=nombre)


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
