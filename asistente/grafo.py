"""Grafo de la conversación: controles, ventas y postventa con sus herramientas.

```text
START → controles → ventas ⇄ herramientas_de_ventas
                       │ ▲
             traspaso  ▼ │  traspaso
                    postventa ⇄ herramientas_de_postventa
```

El traspaso lo hace una herramienta que cambia `asistente_activo`; después de cada nodo de
herramientas, el grafo sigue con el asistente que quedó activo.
"""

from __future__ import annotations

import time
from collections.abc import Hashable
from typing import Any

import psycopg
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.messages.utils import trim_messages
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime
from psycopg_pool import PoolTimeout

from asistente.controles import ocultar_tarjetas
from asistente.costos import uso_de_la_respuesta
from asistente.estado import Asistente, Contexto, EstadoConversacion
from asistente.herramientas import HERRAMIENTAS_DE_POSTVENTA, HERRAMIENTAS_DE_VENTAS
from asistente.instrucciones import POSTVENTA, VENTAS, bloque_dinamico
from tienda.devoluciones import solicitudes_del_cliente

MAXIMO_DE_TOKENS_DEL_HISTORIAL = 8000
CACHE = {"type": "ephemeral"}


def recortar_historial(
    mensajes: list[AnyMessage], maximo: int = MAXIMO_DE_TOKENS_DEL_HISTORIAL
) -> list[AnyMessage]:
    """Últimos mensajes que entran en el máximo, empezando siempre por un mensaje del cliente
    para no separar una llamada a herramienta de su resultado."""
    recortado: list[Any] = trim_messages(
        mensajes,
        max_tokens=maximo,
        token_counter="approximate",
        strategy="last",
        start_on="human",
    )
    return recortado or mensajes[-1:]


def instrucciones_del_sistema(fijas: str, dinamicas: str, cachear: bool) -> SystemMessage:
    """La parte fija lleva la marca de caché; las herramientas van antes en el pedido, así
    que quedan dentro de la misma caché."""
    bloque_fijo: dict[str, Any] = {"type": "text", "text": fijas}
    if cachear:
        bloque_fijo["cache_control"] = CACHE
    return SystemMessage(content=[bloque_fijo, {"type": "text", "text": dinamicas}])


def _solicitudes(contexto: Contexto) -> list[str]:
    try:
        with contexto.pool.connection() as con:
            return solicitudes_del_cliente(con, contexto.cliente_id)
    except (psycopg.OperationalError, PoolTimeout):
        return []


def construir_grafo_de_conversacion(
    modelo: BaseChatModel,
    checkpointer: BaseCheckpointSaver[Any] | None,
    nombre_del_modelo: str = "",
    cachear: bool = False,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    # LangGraph pasa el estado y el runtime por nombre: los parámetros se llaman así.
    def controles(state: EstadoConversacion) -> dict[str, Any]:
        """Cuenta el turno y vuelve a ocultar números de tarjeta, por si el mensaje llegó
        sin pasar por la aplicación."""
        actualizacion: dict[str, Any] = {"turno": state.get("turno", 0) + 1}
        ultimo = state["messages"][-1]
        if isinstance(ultimo, HumanMessage) and isinstance(ultimo.content, str):
            texto, encontrado = ocultar_tarjetas(ultimo.content)
            if encontrado:
                actualizacion["messages"] = [HumanMessage(texto, id=ultimo.id)]
        return actualizacion

    def nodo_del_asistente(nombre: Asistente, fijas: str, herramientas: list[BaseTool]) -> Any:
        con_herramientas = modelo.bind_tools(herramientas)

        def asistente(state: EstadoConversacion, runtime: Runtime[Contexto]) -> dict[str, Any]:
            contexto = runtime.context
            sistema = instrucciones_del_sistema(
                fijas,
                bloque_dinamico(
                    contexto.nombre_cliente, contexto.hoy.isoformat(), _solicitudes(contexto)
                ),
                cachear,
            )
            inicio = time.perf_counter()
            respuesta = con_herramientas.invoke([sistema, *recortar_historial(state["messages"])])
            milisegundos = (time.perf_counter() - inicio) * 1000
            if runtime.stream_writer is not None:
                uso = uso_de_la_respuesta(getattr(respuesta, "usage_metadata", None))
                runtime.stream_writer(
                    {
                        "tipo": "modelo",
                        "asistente": nombre,
                        "modelo": nombre_del_modelo,
                        "milisegundos": round(milisegundos, 1),
                        "uso": uso.__dict__,
                    }
                )
            return {"messages": [respuesta]}

        return asistente

    def con_herramientas(state: EstadoConversacion) -> str:
        ultimo = state["messages"][-1]
        return "herramientas" if isinstance(ultimo, AIMessage) and ultimo.tool_calls else END

    def asistente_activo(state: EstadoConversacion) -> str:
        return state.get("asistente_activo", "ventas")

    grafo = StateGraph(EstadoConversacion, context_schema=Contexto)
    grafo.add_node("controles", controles)
    grafo.add_node("ventas", nodo_del_asistente("ventas", VENTAS, HERRAMIENTAS_DE_VENTAS))
    grafo.add_node(
        "postventa", nodo_del_asistente("postventa", POSTVENTA, HERRAMIENTAS_DE_POSTVENTA)
    )
    grafo.add_node("herramientas_de_ventas", ToolNode(HERRAMIENTAS_DE_VENTAS))
    grafo.add_node("herramientas_de_postventa", ToolNode(HERRAMIENTAS_DE_POSTVENTA))

    destinos: dict[Hashable, str] = {"ventas": "ventas", "postventa": "postventa"}
    grafo.add_edge(START, "controles")
    grafo.add_conditional_edges("controles", asistente_activo, destinos)
    hacia_ventas: dict[Hashable, str] = {"herramientas": "herramientas_de_ventas", END: END}
    hacia_postventa: dict[Hashable, str] = {"herramientas": "herramientas_de_postventa", END: END}
    grafo.add_conditional_edges("ventas", con_herramientas, hacia_ventas)
    grafo.add_conditional_edges("postventa", con_herramientas, hacia_postventa)
    grafo.add_conditional_edges("herramientas_de_ventas", asistente_activo, destinos)
    grafo.add_conditional_edges("herramientas_de_postventa", asistente_activo, destinos)
    return grafo.compile(checkpointer=checkpointer)
