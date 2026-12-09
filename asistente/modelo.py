"""Fábrica del modelo de lenguaje. Es el único módulo que conoce a los proveedores."""

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from asistente.configuracion import ConfiguracionModelo, exigir_credencial


def crear_modelo(config: ConfiguracionModelo) -> BaseChatModel:
    """Crea el modelo del proveedor configurado. Falla si no hay credencial."""
    credencial = exigir_credencial(config)
    # Sin `temperature`: los modelos actuales de Anthropic rechazan el pedido si se envía.
    if config.proveedor == "openai":
        return ChatOpenAI(model=config.modelo, api_key=credencial)
    return ChatAnthropic(model_name=config.modelo, api_key=credencial, timeout=None, stop=None)
