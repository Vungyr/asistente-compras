"""Modelos locales en CPU con ONNX Runtime: embeddings y reordenador.

Los archivos ONNX y los tokenizadores se descargan de Hugging Face la primera vez y quedan
en su caché (en Docker, en un volumen). Después no se usa la red: todo corre en la máquina.
No hace falta PyTorch.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

LARGO_MAXIMO = 512


@dataclass(frozen=True)
class ModeloConocido:
    repositorio: str
    archivo_onnx: str
    archivo_tokenizador: str
    prefijo_consulta: str = ""
    prefijo_documento: str = ""
    licencia: str = ""
    megabytes: int = 0


# Variantes cuantizadas a int8: unas cuatro veces más chicas que las de 32 bits.
EMBEDDINGS: dict[str, ModeloConocido] = {
    # Los e5 se entrenaron con estos prefijos y rinden peor sin ellos.
    "multilingual-e5-small": ModeloConocido(
        "intfloat/multilingual-e5-small",
        "onnx/model_qint8_avx512_vnni.onnx",
        "onnx/tokenizer.json",
        "query: ",
        "passage: ",
        "MIT",
        113,
    ),
    "multilingual-e5-base": ModeloConocido(
        "intfloat/multilingual-e5-base",
        "onnx/model_qint8_avx512_vnni.onnx",
        "onnx/tokenizer.json",
        "query: ",
        "passage: ",
        "MIT",
        266,
    ),
}

REORDENADORES: dict[str, ModeloConocido] = {
    "mmarco-mminilm": ModeloConocido(
        "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "onnx/model_quint8_avx2.onnx",
        "tokenizer.json",
        licencia="Apache-2.0",
        megabytes=113,
    ),
}


class Tokenizador(Protocol):
    def encode_batch(self, textos: list[Any]) -> list[Any]: ...


class Sesion(Protocol):
    def get_inputs(self) -> list[Any]: ...

    def run(self, salidas: Any, entradas: dict[str, np.ndarray]) -> list[np.ndarray]: ...


Cargador = Callable[[ModeloConocido], tuple[Sesion, Tokenizador]]


def cargar_de_hugging_face(modelo: ModeloConocido) -> tuple[Sesion, Tokenizador]:
    """Baja (o toma de la caché) el ONNX y el tokenizador, y abre la sesión en CPU."""
    import onnxruntime
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    ruta_onnx = hf_hub_download(modelo.repositorio, modelo.archivo_onnx)
    ruta_tokenizador = hf_hub_download(modelo.repositorio, modelo.archivo_tokenizador)
    tokenizador = Tokenizer.from_file(ruta_tokenizador)
    tokenizador.enable_truncation(LARGO_MAXIMO)
    tokenizador.enable_padding()
    sesion = onnxruntime.InferenceSession(ruta_onnx, providers=["CPUExecutionProvider"])
    return sesion, tokenizador


def _entradas(
    sesion: Sesion, tokenizador: Tokenizador, textos: list[Any]
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    codificados = tokenizador.encode_batch(textos)
    ids = np.array([c.ids for c in codificados], dtype=np.int64)
    mascara = np.array([c.attention_mask for c in codificados], dtype=np.int64)
    disponibles = {
        "input_ids": ids,
        "attention_mask": mascara,
        "token_type_ids": np.array([c.type_ids for c in codificados], dtype=np.int64),
    }
    nombres = {entrada.name for entrada in sesion.get_inputs()}
    return {k: v for k, v in disponibles.items() if k in nombres}, mascara


class EmbeddingsLocales:
    def __init__(
        self, clave: str, lote: int = 16, cargar: Cargador = cargar_de_hugging_face
    ) -> None:
        if clave not in EMBEDDINGS:
            raise ValueError(f"Modelo de embeddings desconocido: {clave!r}")
        self.nombre = clave
        self._conocido = EMBEDDINGS[clave]
        self._lote = lote
        self._sesion, self._tokenizador = cargar(self._conocido)
        self.dimension = len(self._codificar(["dimensión"])[0])

    def _codificar(self, textos: Sequence[str]) -> list[list[float]]:
        vectores: list[list[float]] = []
        for inicio in range(0, len(textos), self._lote):
            lote = list(textos[inicio : inicio + self._lote])
            entradas, mascara = _entradas(self._sesion, self._tokenizador, lote)
            ocultos = self._sesion.run(None, entradas)[0]  # (lote, tokens, dimensión)
            # Promedio de los tokens reales (sin el relleno), como en el entrenamiento de e5.
            peso = mascara[..., None].astype(np.float32)
            promedio = (ocultos * peso).sum(axis=1) / np.clip(peso.sum(axis=1), 1e-9, None)
            normas = np.linalg.norm(promedio, axis=1, keepdims=True)
            vectores.extend((promedio / np.clip(normas, 1e-12, None)).tolist())
        return vectores

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        return self._codificar([self._conocido.prefijo_documento + t for t in textos])

    def consulta(self, texto: str) -> list[float]:
        return self._codificar([self._conocido.prefijo_consulta + texto])[0]


class ReordenadorLocal:
    def __init__(
        self, clave: str, lote: int = 8, cargar: Cargador = cargar_de_hugging_face
    ) -> None:
        if clave not in REORDENADORES:
            raise ValueError(f"Reordenador desconocido: {clave!r}")
        self.nombre = clave
        self._lote = lote
        self._sesion, self._tokenizador = cargar(REORDENADORES[clave])

    def puntuar(self, consulta: str, textos: Sequence[str]) -> list[float]:
        puntajes: list[float] = []
        for inicio in range(0, len(textos), self._lote):
            pares = [(consulta, t) for t in textos[inicio : inicio + self._lote]]
            entradas, _ = _entradas(self._sesion, self._tokenizador, pares)
            logits = self._sesion.run(None, entradas)[0]
            puntajes.extend(float(x) for x in np.asarray(logits).reshape(len(pares), -1)[:, 0])
        return puntajes
