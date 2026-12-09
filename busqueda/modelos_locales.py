"""Modelos locales en CPU: embeddings y reordenador, con sentence-transformers.

Los modelos se descargan de Hugging Face la primera vez y quedan en su caché. La
importación de sentence-transformers es tardía para que el resto del proyecto (y las
pruebas) no dependa de PyTorch.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModeloConocido:
    repositorio: str
    prefijo_consulta: str = ""
    prefijo_documento: str = ""
    licencia: str = ""


EMBEDDINGS: dict[str, ModeloConocido] = {
    # Los modelos e5 se entrenaron con estos prefijos y rinden peor sin ellos.
    "multilingual-e5-small": ModeloConocido(
        "intfloat/multilingual-e5-small", "query: ", "passage: ", "MIT"
    ),
    "multilingual-e5-base": ModeloConocido(
        "intfloat/multilingual-e5-base", "query: ", "passage: ", "MIT"
    ),
    "bge-m3": ModeloConocido("BAAI/bge-m3", licencia="MIT"),
}

REORDENADORES: dict[str, ModeloConocido] = {
    "bge-reranker-v2-m3": ModeloConocido("BAAI/bge-reranker-v2-m3", licencia="Apache-2.0"),
}


def _sentence_transformers() -> Any:
    try:
        return importlib.import_module("sentence_transformers")
    except ModuleNotFoundError as error:  # pragma: no cover - depende de la instalación
        raise RuntimeError(
            "Falta sentence-transformers. Instalarlo con `uv sync --group modelos`."
        ) from error


class EmbeddingsLocales:
    def __init__(self, clave: str, lote: int = 16) -> None:
        if clave not in EMBEDDINGS:
            raise ValueError(f"Modelo de embeddings desconocido: {clave!r}")
        self.nombre = clave
        self._conocido = EMBEDDINGS[clave]
        self._lote = lote
        st = _sentence_transformers()
        self._modelo = st.SentenceTransformer(self._conocido.repositorio, device="cpu")
        self.dimension = int(self._modelo.get_sentence_embedding_dimension())

    def _codificar(self, textos: Sequence[str]) -> list[list[float]]:
        vectores = self._modelo.encode(
            list(textos), batch_size=self._lote, normalize_embeddings=True
        )
        return [list(map(float, v)) for v in vectores]

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        return self._codificar([self._conocido.prefijo_documento + t for t in textos])

    def consulta(self, texto: str) -> list[float]:
        return self._codificar([self._conocido.prefijo_consulta + texto])[0]


class ReordenadorLocal:
    def __init__(self, clave: str, largo_maximo: int = 512) -> None:
        if clave not in REORDENADORES:
            raise ValueError(f"Reordenador desconocido: {clave!r}")
        self.nombre = clave
        st = _sentence_transformers()
        self._modelo = st.CrossEncoder(
            REORDENADORES[clave].repositorio, device="cpu", max_length=largo_maximo
        )

    def puntuar(self, consulta: str, textos: Sequence[str]) -> list[float]:
        puntajes = self._modelo.predict([(consulta, t) for t in textos], batch_size=8)
        return [float(p) for p in puntajes]
