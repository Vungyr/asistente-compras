"""Conexión a PostgreSQL y creación del esquema."""

from __future__ import annotations

from collections.abc import Mapping
from importlib import resources

import psycopg
from pgvector.psycopg import register_vector
from psycopg.conninfo import make_conninfo


def conninfo_de_la_base(entorno: Mapping[str, str], base: str | None = None) -> str:
    """Cadena de conexión a partir de las variables POSTGRES_* del entorno."""
    return make_conninfo(
        # 127.0.0.1 y no "localhost": en Windows "localhost" prueba primero IPv6 (::1), la
        # base publicada por Docker solo escucha en IPv4 y cada conexión espera 2 s el rechazo.
        host=entorno.get("POSTGRES_HOST") or "127.0.0.1",
        port=entorno.get("POSTGRES_PORT") or "5432",
        user=entorno.get("POSTGRES_USER") or "tienda",
        password=entorno.get("POSTGRES_PASSWORD") or "",
        dbname=base or entorno.get("POSTGRES_DB") or "tienda",
    )


def sql_del_esquema() -> str:
    return resources.files("busqueda").joinpath("esquema.sql").read_text(encoding="utf-8")


def crear_esquema(con: psycopg.Connection) -> None:
    """Aplica el esquema (idempotente) y registra el tipo vector en la conexión."""
    con.execute(sql_del_esquema())
    con.commit()
    register_vector(con)


def conectar(conninfo: str) -> psycopg.Connection:
    """Abre una conexión y deja listo el esquema."""
    con = psycopg.connect(conninfo)
    crear_esquema(con)
    return con
