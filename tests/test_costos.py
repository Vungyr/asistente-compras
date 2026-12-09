import pytest

from asistente.costos import Uso, costo, uso_de_la_respuesta


def test_lee_el_uso_con_la_cache_aparte() -> None:
    uso = uso_de_la_respuesta(
        {
            "input_tokens": 5000,
            "output_tokens": 200,
            "input_token_details": {"cache_read": 4000, "cache_creation": 0},
        }
    )
    assert uso == Uso(entrada=5000, salida=200, lectura_de_cache=4000)
    assert uso_de_la_respuesta(None) == Uso()
    assert uso + uso == Uso(10000, 400, 8000, 0)


def test_costo_con_y_sin_cache() -> None:  # (45)
    uso = Uso(entrada=1_000_000, salida=100_000, lectura_de_cache=800_000)
    assert costo("claude-haiku-5-5", uso, con_cache=False) == pytest.approx(0.10 + 0.05)
    assert costo("claude-haiku-5-5", uso) == pytest.approx(0.02 + 0.008 + 0.05)
    assert costo("modelo-desconocido", uso) is None
