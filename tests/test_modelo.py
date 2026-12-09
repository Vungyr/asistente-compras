import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from asistente.configuracion import ErrorDeConfiguracion, cargar_configuracion_modelo
from asistente.modelo import crear_modelo


def test_crea_el_modelo_de_cada_proveedor_sin_llamarlo() -> None:
    anthropic = crear_modelo(cargar_configuracion_modelo({"ANTHROPIC_API_KEY": "x"}))
    openai = crear_modelo(
        cargar_configuracion_modelo({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "x"})
    )

    assert isinstance(anthropic, ChatAnthropic)
    assert isinstance(openai, ChatOpenAI)


def test_sin_credencial_no_crea_el_modelo() -> None:
    with pytest.raises(ErrorDeConfiguracion):
        crear_modelo(cargar_configuracion_modelo({}))
