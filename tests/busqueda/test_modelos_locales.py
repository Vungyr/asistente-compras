"""Los modelos locales con un sentence-transformers falso: sin PyTorch ni descargas."""

import sys
import types
from collections.abc import Iterator

import pytest

from busqueda.modelos_locales import EmbeddingsLocales, ReordenadorLocal


class _SentenceTransformerFalso:
    def __init__(self, repositorio: str, device: str) -> None:
        self.repositorio, self.device = repositorio, device
        self.recibidos: list[str] = []

    def get_sentence_embedding_dimension(self) -> int:
        return 3

    def encode(self, textos: list[str], batch_size: int, normalize_embeddings: bool) -> list:
        self.recibidos.extend(textos)
        return [[1.0, 0.0, float(len(t))] for t in textos]


class _CrossEncoderFalso:
    def __init__(self, repositorio: str, device: str, max_length: int) -> None:
        self.repositorio = repositorio

    def predict(self, pares: list[tuple[str, str]], batch_size: int) -> list[float]:
        return [float(len(texto)) for _, texto in pares]


@pytest.fixture
def falso() -> Iterator[None]:
    modulo = types.ModuleType("sentence_transformers")
    modulo.SentenceTransformer = _SentenceTransformerFalso  # type: ignore[attr-defined]
    modulo.CrossEncoder = _CrossEncoderFalso  # type: ignore[attr-defined]
    sys.modules["sentence_transformers"] = modulo
    yield
    del sys.modules["sentence_transformers"]


def test_e5_agrega_los_prefijos_de_consulta_y_documento(falso: None) -> None:
    modelo = EmbeddingsLocales("multilingual-e5-base")
    assert modelo.dimension == 3 and modelo.nombre == "multilingual-e5-base"
    assert modelo.documentos(["hola"]) == [[1.0, 0.0, 13.0]]
    assert modelo.consulta("hola") == [1.0, 0.0, 11.0]
    assert modelo._modelo.recibidos == ["passage: hola", "query: hola"]
    assert modelo._modelo.repositorio == "intfloat/multilingual-e5-base"


def test_bge_m3_no_usa_prefijos(falso: None) -> None:
    modelo = EmbeddingsLocales("bge-m3")
    modelo.consulta("hola")
    assert modelo._modelo.recibidos == ["hola"]


def test_reordenador(falso: None) -> None:
    reordenador = ReordenadorLocal("bge-reranker-v2-m3")
    assert reordenador.puntuar("q", ["a", "abc"]) == [1.0, 3.0]


def test_claves_desconocidas(falso: None) -> None:
    with pytest.raises(ValueError, match="desconocido"):
        EmbeddingsLocales("otro")
    with pytest.raises(ValueError, match="desconocido"):
        ReordenadorLocal("otro")
