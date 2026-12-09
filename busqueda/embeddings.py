"""Interfaces de los modelos locales: embeddings y reordenador.

La aplicación usa modelos locales en CPU (`busqueda/modelos_locales.py`). Las pruebas y el
modo sin descargas usan `EmbeddingsDeterministas`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Protocol

import numpy as np

from busqueda.texto import clave_tipeo


class ModeloDeEmbeddings(Protocol):
    nombre: str
    dimension: int

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        """Embeddings de fragmentos o descripciones para guardar en la base."""
        ...

    def consulta(self, texto: str) -> list[float]:
        """Embedding de una consulta del cliente."""
        ...


class Reordenador(Protocol):
    nombre: str

    def puntuar(self, consulta: str, textos: Sequence[str]) -> list[float]:
        """Puntaje de relevancia de cada texto para la consulta; más alto es mejor."""
        ...


class EmbeddingsDeterministas:
    """Bolsa de palabras con hashing: determinista, sin descargas y con algo de sentido.

    Dos textos que comparten palabras quedan cerca. Lo usan las pruebas y el modo sin
    modelos descargados; no reemplaza a un modelo real en calidad.
    """

    def __init__(self, nombre: str = "deterministas", dimension: int = 64) -> None:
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
