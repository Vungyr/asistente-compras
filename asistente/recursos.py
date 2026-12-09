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
from busqueda.embeddings import EmbeddingsDeterministas, ModeloDeEmbeddings, Reordenador

EMBEDDINGS_POR_DEFECTO = "multilingual-e5-base"
REORDENADOR_POR_DEFECTO = "bge-reranker-v2-m3"


@dataclass
class Recursos:
    pool: ConnectionPool
    embeddings: ModeloDeEmbeddings
    reordenador: Reordenador | None
    marcas: list[str]


def modelos_desde_entorno(
    entorno: Mapping[str, str],
) -> tuple[ModeloDeEmbeddings, Reordenador | None]:
    """EMBEDDINGS=deterministas evita descargar modelos; REORDENADOR=ninguno lo apaga."""
    clave = entorno.get("EMBEDDINGS") or EMBEDDINGS_POR_DEFECTO
    reordenador = entorno.get("REORDENADOR") or REORDENADOR_POR_DEFECTO
    if clave == "deterministas":
        return EmbeddingsDeterministas(), None
    from busqueda.modelos_locales import EmbeddingsLocales, ReordenadorLocal

    return (
        EmbeddingsLocales(clave),
        None if reordenador == "ninguno" else ReordenadorLocal(reordenador),
    )


def abrir_recursos(
    conninfo: str,
    embeddings: ModeloDeEmbeddings,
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
    return Recursos(pool, embeddings, reordenador, sorted(marcas))


def recursos_desde_entorno() -> Recursos:
    entorno = {**leer_archivo_env(), **os.environ}
    embeddings, reordenador = modelos_desde_entorno(entorno)
    return abrir_recursos(conninfo_de_la_base(entorno), embeddings, reordenador)
