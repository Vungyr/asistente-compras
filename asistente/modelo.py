"""Fábrica del modelo de lenguaje. Es el único módulo que conoce a los proveedores."""

from __future__ import annotations

import os
from dataclasses import dataclass

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from asistente.configuracion import (
    ConfiguracionModelo,
    cargar_configuracion_modelo,
    exigir_credencial,
    leer_archivo_env,
)

MAXIMO_DE_TOKENS_DE_SALIDA = 1024


def crear_modelo(config: ConfiguracionModelo) -> BaseChatModel:
    """Crea el modelo del proveedor configurado. Falla si no hay credencial."""
    credencial = exigir_credencial(config)
    # Sin `temperature`: los modelos actuales de Anthropic rechazan el pedido si se envía.
    if config.proveedor == "openai":
        return ChatOpenAI(
            model=config.modelo,
            api_key=credencial,
            max_completion_tokens=MAXIMO_DE_TOKENS_DE_SALIDA,
            stream_usage=True,
        )
    return ChatAnthropic(
        model_name=config.modelo,
        api_key=credencial,
        max_tokens_to_sample=MAXIMO_DE_TOKENS_DE_SALIDA,
        timeout=None,
        stop=None,
    )


@dataclass(frozen=True)
class ModeloDelChat:
    modelo: BaseChatModel
    nombre: str
    cachear: bool  # marcar las instrucciones para la caché del proveedor (solo Anthropic)


def modelo_desde_entorno() -> ModeloDelChat | None:
    """El modelo del chat, o None si falta la credencial: el chat queda deshabilitado y el
    resto de la aplicación sigue funcionando."""
    config = cargar_configuracion_modelo({**leer_archivo_env(), **os.environ})
    if not config.tiene_credencial:
        return None
    return ModeloDelChat(crear_modelo(config), config.modelo, config.proveedor == "anthropic")
