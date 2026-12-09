"""Recursos que la aplicación abre al arrancar: base, modelos locales y datos al día."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from asistente.arranque import preparar_datos
from asistente.configuracion import leer_archivo_env
from busqueda.base import conninfo_de_la_base, crear_esquema
from busqueda.embeddings import ModeloDeEmbeddings, Reordenador

EMBEDDINGS_POR_DEFECTO = "multilingual-e5-small"
REORDENADOR_POR_DEFECTO = "mmarco-mminilm"
NINGUNO = "ninguno"


@dataclass
class Recursos:
    pool: ConnectionPool
    embeddings: ModeloDeEmbeddings | None
    reordenador: Reordenador | None
    marcas: list[str]
    conninfo: str = ""
    hoy: date | None = None  # fija la fecha en pruebas; None es la fecha del día


def modelos_desde_entorno(
    entorno: Mapping[str, str],
) -> tuple[ModeloDeEmbeddings | None, Reordenador | None]:
    """Modelos según EMBEDDINGS y REORDENADOR. Con "ninguno" no se descarga ese modelo."""
    from busqueda.modelos_locales import EmbeddingsLocales, ReordenadorLocal

    clave = entorno.get("EMBEDDINGS") or EMBEDDINGS_POR_DEFECTO
    reordenador = entorno.get("REORDENADOR") or REORDENADOR_POR_DEFECTO
    return (
        None if clave == NINGUNO else EmbeddingsLocales(clave),
        None if reordenador == NINGUNO else ReordenadorLocal(reordenador),
    )


def abrir_recursos(
    conninfo: str,
    embeddings: ModeloDeEmbeddings | None,
    reordenador: Reordenador | None,
    hoy: date | None = None,
) -> Recursos:
    """Prepara el esquema y los datos con una conexión y abre el pool para las consultas."""
    pool = ConnectionPool(conninfo, configure=register_vector, open=False, min_size=1)
    with psycopg.connect(conninfo) as con:
        crear_esquema(con)
        preparar_datos(con, embeddings, hoy or date.today())
        marcas = [fila[0] for fila in con.execute("SELECT DISTINCT marca FROM productos")]
    pool.open(wait=True)
    return Recursos(pool, embeddings, reordenador, sorted(marcas), conninfo, hoy)


def recursos_desde_entorno() -> Recursos:
    entorno = {**leer_archivo_env(), **os.environ}
    embeddings, reordenador = modelos_desde_entorno(entorno)
    return abrir_recursos(conninfo_de_la_base(entorno), embeddings, reordenador)
