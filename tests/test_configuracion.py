from pathlib import Path

import pytest

from asistente.configuracion import (
    ErrorDeConfiguracion,
    cargar_configuracion_modelo,
    exigir_credencial,
    leer_archivo_env,
)


def test_sin_proveedor_usa_anthropic_y_su_modelo_por_defecto() -> None:
    config = cargar_configuracion_modelo({"ANTHROPIC_API_KEY": "clave"})

    assert config.proveedor == "anthropic"
    assert config.modelo == "claude-haiku-5-5"
    assert config.tiene_credencial


def test_respeta_proveedor_modelo_y_comillas() -> None:
    config = cargar_configuracion_modelo(
        {"LLM_PROVIDER": " OpenAI ", "LLM_MODEL": '"otro"', "OPENAI_API_KEY": "'clave'"}
    )

    assert config.proveedor == "openai"
    assert config.modelo == "otro"
    assert config.credencial is not None
    assert config.credencial.get_secret_value() == "clave"


def test_un_proveedor_invalido_nombra_la_variable() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion_modelo({"LLM_PROVIDER": "otro"})

    assert error.value.variable == "LLM_PROVIDER"


def test_sin_credencial_carga_igual_y_exigirla_nombra_la_variable() -> None:
    config = cargar_configuracion_modelo({"LLM_PROVIDER": "openai"})

    assert not config.tiene_credencial
    with pytest.raises(ErrorDeConfiguracion) as error:
        exigir_credencial(config)
    assert error.value.variable == "OPENAI_API_KEY"
    assert "OPENAI_API_KEY" in str(error.value)


def test_la_credencial_no_aparece_al_mostrar_la_configuracion() -> None:
    config = cargar_configuracion_modelo({"ANTHROPIC_API_KEY": "secreta-123"})

    assert "secreta-123" not in repr(config)


def test_lee_un_archivo_env_simple(tmp_path: Path) -> None:
    ruta = tmp_path / ".env"
    ruta.write_text("# comentario\nLLM_PROVIDER=openai\nVACIA=\nmal\n", encoding="utf-8")

    assert leer_archivo_env(str(ruta)) == {"LLM_PROVIDER": "openai", "VACIA": ""}
    assert leer_archivo_env(str(tmp_path / "no-existe")) == {}
