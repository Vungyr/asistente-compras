"""Modelo de chat simulado: devuelve las decisiones de un guion, en orden.

Cada paso del guion es un `AIMessage` o una función que recibe los mensajes que ve el modelo
y devuelve el `AIMessage`. Así un paso puede leer el resultado de una herramienta, como haría
el modelo real ("la primera" sale del orden de la última búsqueda).
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

Paso = AIMessage | Callable[[list[BaseMessage]], AIMessage]
USO = {
    "input_tokens": 3000,
    "output_tokens": 60,
    "total_tokens": 3060,
    "input_token_details": {"cache_read": 2500, "cache_creation": 0},
}


class ModeloGuionado(BaseChatModel):
    guion: list[Any] = Field(default_factory=list)
    vistos: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "guionado"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> ModeloGuionado:  # type: ignore[override]
        return self

    def _siguiente(self, mensajes: list[BaseMessage]) -> AIMessage:
        self.vistos.append(mensajes)
        if not self.guion:
            raise AssertionError("El guion no tiene más pasos")
        paso = self.guion.pop(0)
        mensaje = paso(mensajes) if callable(paso) else paso
        return mensaje.model_copy(update={"usage_metadata": USO})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._siguiente(messages))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        mensaje = self._siguiente(messages)
        texto = mensaje.content if isinstance(mensaje.content, str) else ""
        for parte in re.findall(r"\S+\s*", texto):
            fragmento = ChatGenerationChunk(message=AIMessageChunk(content=parte))
            if run_manager:
                run_manager.on_llm_new_token(parte, chunk=fragmento)
            yield fragmento
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                tool_call_chunks=[
                    {
                        "name": llamada["name"],
                        "args": json.dumps(llamada["args"]),
                        "id": llamada["id"],
                        "index": i,
                        "type": "tool_call_chunk",
                    }
                    for i, llamada in enumerate(mensaje.tool_calls)
                ],
                usage_metadata=mensaje.usage_metadata,
            )
        )


def llamar(herramienta: str, **argumentos: Any) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": herramienta, "args": argumentos, "id": f"llamada-{uuid.uuid4().hex[:8]}"}
        ],
    )


def llamar_juntas(*llamadas: tuple[str, dict[str, Any]]) -> AIMessage:
    """Varias herramientas en un mismo mensaje, como hace el modelo real con pedidos dobles."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": nombre, "args": argumentos, "id": f"llamada-{uuid.uuid4().hex[:8]}"}
            for nombre, argumentos in llamadas
        ],
    )


def responder(texto: str) -> AIMessage:
    return AIMessage(content=texto)


def ultimo_resultado(mensajes: list[BaseMessage], herramienta: str) -> str:
    """Contenido del último resultado de una herramienta."""
    ids = {
        llamada["id"]: llamada["name"]
        for m in mensajes
        if isinstance(m, AIMessage)
        for llamada in m.tool_calls
    }
    for mensaje in reversed(mensajes):
        if isinstance(mensaje, ToolMessage) and ids.get(mensaje.tool_call_id) == herramienta:
            # `text` une los bloques: el último mensaje llega con la marca de caché.
            return mensaje.text
    raise AssertionError(f"No hay resultados de {herramienta}")


def ultimo_json(mensajes: list[BaseMessage], herramienta: str) -> Any:
    return json.loads(ultimo_resultado(mensajes, herramienta))
