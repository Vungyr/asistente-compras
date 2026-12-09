"""Piezas compartidas por las pruebas: modelo de embeddings determinista y base de prueba."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator, Sequence

import numpy as np
import psycopg
from psycopg import sql

from asistente.configuracion import leer_archivo_env
from busqueda.base import conninfo_de_la_base
from busqueda.texto import clave_tipeo


class EmbeddingsDePrueba:
    """Bolsa de palabras con hashing: determinista, sin descargas y con algo de sentido.

    Dos textos que comparten palabras quedan cerca, así las pruebas de búsqueda pueden
    comprobar el orden sin un modelo real.
    """

    def __init__(self, nombre: str = "prueba", dimension: int = 64) -> None:
        self.nombre = nombre
        self.dimension = dimension
        self.llamadas: list[int] = []

    def _vector(self, texto: str) -> list[float]:
        v = np.zeros(self.dimension, dtype=np.float32)
        for palabra in clave_tipeo(texto).split():
            indice = int.from_bytes(hashlib.sha256(palabra.encode()).digest()[:4], "big")
            v[indice % self.dimension] += 1.0
        norma = float(np.linalg.norm(v))
        return (v / norma if norma else v).tolist()

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        self.llamadas.append(len(textos))
        return [self._vector(t) for t in textos]

    def consulta(self, texto: str) -> list[float]:
        return self._vector(texto)


def conexion_de_prueba() -> Iterator[psycopg.Connection]:
    """Conexión a la base `<POSTGRES_DB>_pruebas`, vacía, creada si no existe.

    Nunca toca la base de desarrollo: trabaja en otra base de la misma instancia.
    """
    entorno = {**leer_archivo_env(), **os.environ}
    principal = entorno.get("POSTGRES_DB") or "tienda"
    nombre = f"{principal}_pruebas"
    with psycopg.connect(conninfo_de_la_base(entorno), autocommit=True) as admin:
        existe = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nombre,))
        if existe.fetchone() is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    con = psycopg.connect(conninfo_de_la_base(entorno, base=nombre))
    con.execute("DROP SCHEMA public CASCADE")
    con.execute("CREATE SCHEMA public")
    con.commit()
    try:
        yield con
    finally:
        con.close()
