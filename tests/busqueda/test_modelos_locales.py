"""Los modelos locales con una sesión de ONNX y un tokenizador falsos: sin descargas."""

from dataclasses import dataclass

import numpy as np
import pytest

from busqueda.modelos_locales import (
    EMBEDDINGS,
    REORDENADORES,
    EmbeddingsLocales,
    ModeloConocido,
    ReordenadorLocal,
)


@dataclass
class _Codificado:
    ids: list[int]
    attention_mask: list[int]
    type_ids: list[int]


class _Tokenizador:
    """Un token por palabra, con relleno hasta el texto más largo del lote."""

    def __init__(self) -> None:
        self.recibidos: list[object] = []

    def encode_batch(self, textos: list[object]) -> list[_Codificado]:
        self.recibidos.extend(textos)
        palabras = [(" ".join(t) if isinstance(t, tuple) else str(t)).split() for t in textos]
        largo = max(len(p) for p in palabras)
        return [
            _Codificado(
                [len(w) for w in p] + [0] * (largo - len(p)),
                [1] * len(p) + [0] * (largo - len(p)),
                [0] * largo,
            )
            for p in palabras
        ]


@dataclass
class _Entrada:
    name: str


class _SesionDeEmbeddings:
    def __init__(self) -> None:
        self.entradas: list[dict[str, np.ndarray]] = []

    def get_inputs(self) -> list[_Entrada]:
        return [_Entrada("input_ids"), _Entrada("attention_mask")]

    def run(self, salidas: object, entradas: dict[str, np.ndarray]) -> list[np.ndarray]:
        self.entradas.append(entradas)
        ids = entradas["input_ids"].astype(np.float32)
        # Cada token es (largo de la palabra, 1, 0): el relleno vale (0, 1, 0).
        return [np.stack([ids, np.ones_like(ids), np.zeros_like(ids)], axis=-1)]


class _SesionDeReordenador:
    def get_inputs(self) -> list[_Entrada]:
        return [_Entrada("input_ids"), _Entrada("attention_mask"), _Entrada("token_type_ids")]

    def run(self, salidas: object, entradas: dict[str, np.ndarray]) -> list[np.ndarray]:
        assert "token_type_ids" in entradas
        return [entradas["attention_mask"].sum(axis=1, keepdims=True).astype(np.float32)]


def test_embeddings_e5_con_prefijos_promedio_sin_relleno_y_normalizados() -> None:
    tokenizador, sesion = _Tokenizador(), _SesionDeEmbeddings()
    cargados: list[ModeloConocido] = []

    def cargar(modelo: ModeloConocido) -> tuple[_SesionDeEmbeddings, _Tokenizador]:
        cargados.append(modelo)
        return sesion, tokenizador

    modelo = EmbeddingsLocales("multilingual-e5-small", lote=2, cargar=cargar)
    assert cargados == [EMBEDDINGS["multilingual-e5-small"]]
    assert modelo.dimension == 3 and modelo.nombre == "multilingual-e5-small"

    vectores = modelo.documentos(["aa", "aa bbbb", "c"])
    # "passage: aa" -> tokens de largo 8 y 2: promedio (5, 1, 0) sin contar el relleno.
    esperado = np.array([5.0, 1.0, 0.0]) / np.linalg.norm([5.0, 1.0, 0.0])
    assert np.allclose(vectores[0], esperado)
    assert all(np.isclose(np.linalg.norm(v), 1.0) for v in vectores)
    assert len(sesion.entradas[-1]["input_ids"]) == 1  # tres textos en lotes de dos
    assert "token_type_ids" not in sesion.entradas[-1]

    modelo.consulta("hola")
    assert tokenizador.recibidos[1:4] == ["passage: aa", "passage: aa bbbb", "passage: c"]
    assert tokenizador.recibidos[-1] == "query: hola"


def test_reordenador_puntua_pares_en_lotes() -> None:
    tokenizador = _Tokenizador()
    reordenador = ReordenadorLocal(
        "mmarco-mminilm", lote=2, cargar=lambda m: (_SesionDeReordenador(), tokenizador)
    )
    puntajes = reordenador.puntuar("q", ["a", "a b c", "a b"])
    assert puntajes == [2.0, 4.0, 3.0]  # tokens de la pregunta más los del texto
    assert tokenizador.recibidos[0] == ("q", "a")


def test_claves_desconocidas() -> None:
    with pytest.raises(ValueError, match="desconocido"):
        EmbeddingsLocales("otro", cargar=lambda m: (_SesionDeEmbeddings(), _Tokenizador()))
    with pytest.raises(ValueError, match="desconocido"):
        ReordenadorLocal("otro", cargar=lambda m: (_SesionDeReordenador(), _Tokenizador()))


def test_los_modelos_declarados_tienen_licencia_y_tamano() -> None:
    for modelo in [*EMBEDDINGS.values(), *REORDENADORES.values()]:
        assert modelo.licencia in ("MIT", "Apache-2.0")
        assert modelo.megabytes > 0
        assert modelo.archivo_onnx.endswith(".onnx")
