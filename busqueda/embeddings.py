"""Interfaz de los modelos de embeddings.

La aplicación usa un modelo local en CPU (se agrega con la evaluación de T6). Las pruebas
usan una versión determinista que no descarga nada.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class ModeloDeEmbeddings(Protocol):
    nombre: str
    dimension: int

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        """Embeddings de fragmentos o descripciones para guardar en la base."""
        ...

    def consulta(self, texto: str) -> list[float]:
        """Embedding de una consulta del cliente."""
        ...
