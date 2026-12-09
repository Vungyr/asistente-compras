import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from asistente.configuracion import ErrorDeConfiguracion, cargar_configuracion_modelo
from asistente.modelo import crear_modelo, modelo_desde_entorno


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


def test_el_modelo_del_chat_sale_del_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")  # sin .env
    for variable in ("LLM_PROVIDER", "LLM_MODEL", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(variable, raising=False)
    assert modelo_desde_entorno() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    chat = modelo_desde_entorno()
    assert chat is not None and chat.cachear and chat.nombre == "claude-haiku-5-5"
    assert isinstance(chat.modelo, ChatAnthropic) and chat.modelo.max_tokens == 1024
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    chat = modelo_desde_entorno()
    assert chat is not None and not chat.cachear and isinstance(chat.modelo, ChatOpenAI)
