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

import logging
import time
from collections.abc import Hashable
from typing import Any

import psycopg
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_core.messages.utils import trim_messages
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolInvocationError
from langgraph.runtime import Runtime
from psycopg_pool import PoolTimeout

from asistente.controles import ocultar_tarjetas
from asistente.costos import uso_de_la_respuesta
from asistente.estado import Asistente, Contexto, EstadoConversacion
from asistente.herramientas import HERRAMIENTAS_DE_POSTVENTA, HERRAMIENTAS_DE_VENTAS
from asistente.instrucciones import POSTVENTA, VENTAS, bloque_dinamico
from asistente.registros import registrar
from tienda.devoluciones import solicitudes_del_cliente

MAXIMO_DE_TOKENS_DEL_HISTORIAL = 8000
HERRAMIENTA_FALLIDA = (
    "La acción falló por un error interno y no se completó. Dile al cliente que no se pudo "
    "hacer en este momento; no inventes el resultado."
)
CACHE = {"type": "ephemeral"}
# Una llamada al modelo que tarda más que esto queda registrada como lenta.
MILISEGUNDOS_DE_MODELO_LENTO = 20_000


APERTURA_DE_DATOS = "<datos_de_la_sesion>"
CIERRE_DE_DATOS = "</datos_de_la_sesion>"
_RAZONAMIENTO = ("thinking", "redacted_thinking")


def texto_del_cliente(mensaje: BaseMessage) -> str:
    """Lo que escribió el cliente, sin el bloque de datos de la sesión que agrega el sistema."""
    if isinstance(mensaje.content, str):
        return mensaje.content
    return "\n".join(
        bloque["text"]
        for bloque in mensaje.content
        if isinstance(bloque, dict)
        and bloque.get("type") == "text"
        and not str(bloque.get("text", "")).startswith(APERTURA_DE_DATOS)
    )


def con_datos_de_la_sesion(texto: str, datos: str, id_: str | None) -> HumanMessage:
    """Mensaje del cliente con los datos de la sesión al principio.

    Los datos van en el mensaje y se guardan con él: así nada de lo que ya se mandó cambia
    después (las instrucciones del sistema quedan fijas). El cliente no puede imitar el
    bloque porque sus etiquetas se quitan de lo que escribe.
    """
    limpio = texto.replace(APERTURA_DE_DATOS, "").replace(CIERRE_DE_DATOS, "")
    return HumanMessage(
        content=[
            {"type": "text", "text": f"{APERTURA_DE_DATOS}\n{datos}\n{CIERRE_DE_DATOS}"},
            {"type": "text", "text": limpio},
        ],
        id=id_,
    )


def _sin_razonamiento(mensaje: AnyMessage) -> AnyMessage:
    if not isinstance(mensaje, AIMessage) or isinstance(mensaje.content, str):
        return mensaje
    bloques = [
        b for b in mensaje.content if not (isinstance(b, dict) and b.get("type") in _RAZONAMIENTO)
    ]
    if len(bloques) == len(mensaje.content):
        return mensaje
    return mensaje.model_copy(update={"content": bloques})


def recortar_historial(
    mensajes: list[AnyMessage],
    maximo: int = MAXIMO_DE_TOKENS_DEL_HISTORIAL,
    asistente: str | None = None,
) -> list[AnyMessage]:
    """Lo que ve el modelo: los turnos anteriores que entran en el máximo y el turno actual
    entero, desde el último mensaje del cliente.

    El modelo piensa antes de responder, y cada razonamiento queda atado a todo lo que había
    antes de él: si eso cambia, la API rechaza el pedido. Recortar turnos viejos y pasar de
    ventas a postventa (otras instrucciones, otras herramientas) cambian eso. Por eso solo
    vuelve el razonamiento del turno actual que produjo este mismo asistente desde el último
    traspaso; el resto se manda sin razonamiento, siempre de la misma forma. Como el recorte
    mira solo los turnos anteriores, no se mueve durante un turno.
    """
    inicio = next(
        (i for i in range(len(mensajes) - 1, -1, -1) if isinstance(mensajes[i], HumanMessage)),
        0,
    )
    anteriores: list[Any] = [_sin_razonamiento(m) for m in mensajes[:inicio]]
    if anteriores:
        anteriores = trim_messages(
            anteriores,
            max_tokens=maximo,
            token_counter="approximate",
            strategy="last",
            start_on="human",
        )
    actual = list(mensajes[inicio:])
    corte = 0
    for posicion, mensaje in enumerate(actual):
        if isinstance(mensaje, AIMessage) and (asistente is None or mensaje.name != asistente):
            corte = posicion + 1
    actual = [_sin_razonamiento(m) if p < corte else m for p, m in enumerate(actual)]
    return [*anteriores, *actual]


def marcar_para_la_cache(mensajes: list[AnyMessage]) -> list[AnyMessage]:
    """Copia de los mensajes con la marca de caché en el último.

    Así la segunda llamada al modelo de un turno, y la primera del turno siguiente, leen de
    la caché todo lo anterior en lugar de pagarlo entero. Lo guardado no cambia.
    """
    if not mensajes or isinstance(mensajes[-1], AIMessage):
        return mensajes
    ultimo = mensajes[-1]
    if isinstance(ultimo.content, str):
        bloques: list[Any] = [{"type": "text", "text": ultimo.content}]
    else:
        bloques = [dict(b) if isinstance(b, dict) else b for b in ultimo.content]
    if not bloques or not isinstance(bloques[-1], dict):
        return mensajes
    bloques[-1] = {**bloques[-1], "cache_control": CACHE}
    return [*mensajes[:-1], ultimo.model_copy(update={"content": bloques})]


def error_de_herramienta(error: Exception) -> str:
    """Una herramienta que falla no corta la respuesta: el modelo recibe un aviso y le dice
    al cliente que no se pudo. Los argumentos inválidos vuelven tal cual para que los corrija."""
    if isinstance(error, ToolInvocationError):
        registrar(
            logging.WARNING,
            "herramienta.argumentos_invalidos",
            "El modelo llamó a una herramienta con argumentos inválidos",
            herramienta=error.tool_name,
            argumentos=error.tool_kwargs,
            problemas=[
                {"campo": ".".join(str(p) for p in e["loc"]), "tipo": e["type"]}
                for e in (error.filtered_errors or [])
            ],
        )
        return error.message
    registrar(
        logging.ERROR,
        "herramienta.fallo",
        "Falló una herramienta",
        error=error,
        herramienta=getattr(error, "herramienta", None),
    )
    return HERRAMIENTA_FALLIDA


def revisar_respuesta(respuesta: AIMessage, asistente: str, milisegundos: float) -> None:
    """Registra las respuestas del modelo que salieron mal aunque la API no dio error:
    cortadas por el límite de salida o de contexto, rechazadas, o demasiado lentas."""
    final = respuesta.response_metadata.get("normalized_finish_reason")
    salida = respuesta.usage_metadata["output_tokens"] if respuesta.usage_metadata else None
    if final in ("length", "context_exceeded"):
        registrar(
            logging.WARNING,
            "modelo.respuesta_cortada",
            "La respuesta del modelo quedó cortada",
            asistente=asistente,
            motivo="limite_de_salida" if final == "length" else "ventana_de_contexto",
            tokens_de_salida=salida,
            herramientas_pedidas=len(respuesta.tool_calls),
        )
    elif final in ("refusal", "content_filter"):
        registrar(
            logging.WARNING,
            "modelo.rechazo",
            "El modelo se negó a responder",
            asistente=asistente,
            motivo=final,
        )
    if milisegundos > MILISEGUNDOS_DE_MODELO_LENTO:
        registrar(
            logging.WARNING,
            "modelo.lento",
            "La llamada al modelo tardó más de lo esperado",
            asistente=asistente,
            milisegundos=round(milisegundos),
            tokens_de_salida=salida,
        )


def instrucciones_del_sistema(fijas: str, cachear: bool) -> SystemMessage:
    """Instrucciones fijas de la conversación, marcadas para la caché. Las herramientas van
    antes en el pedido, así que quedan dentro de la misma caché."""
    bloque: dict[str, Any] = {"type": "text", "text": fijas}
    if cachear:
        bloque["cache_control"] = CACHE
    return SystemMessage(content=[bloque])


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
    def controles(state: EstadoConversacion, runtime: Runtime[Contexto]) -> dict[str, Any]:
        """Cuenta el turno, vuelve a ocultar números de tarjeta (por si el mensaje llegó sin
        pasar por la aplicación) y agrega al mensaje los datos de la sesión de este turno."""
        actualizacion: dict[str, Any] = {"turno": state.get("turno", 0) + 1}
        ultimo = state["messages"][-1]
        if isinstance(ultimo, HumanMessage):
            contexto = runtime.context
            texto, _ = ocultar_tarjetas(texto_del_cliente(ultimo))
            datos = bloque_dinamico(
                contexto.nombre_cliente, contexto.hoy.isoformat(), _solicitudes(contexto)
            )
            actualizacion["messages"] = [con_datos_de_la_sesion(texto, datos, ultimo.id)]
        return actualizacion

    def nodo_del_asistente(nombre: Asistente, fijas: str, herramientas: list[BaseTool]) -> Any:
        con_herramientas = modelo.bind_tools(herramientas)
        sistema = instrucciones_del_sistema(fijas, cachear)

        def asistente(state: EstadoConversacion, runtime: Runtime[Contexto]) -> dict[str, Any]:
            inicio = time.perf_counter()
            historial = recortar_historial(state["messages"], asistente=nombre)
            if cachear:
                historial = marcar_para_la_cache(historial)
            respuesta = con_herramientas.invoke([sistema, *historial])
            # El nombre marca qué asistente respondió; no viaja a la API.
            respuesta = respuesta.model_copy(update={"name": nombre})
            milisegundos = (time.perf_counter() - inicio) * 1000
            revisar_respuesta(respuesta, nombre, milisegundos)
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
    grafo.add_node(
        "herramientas_de_ventas",
        ToolNode(HERRAMIENTAS_DE_VENTAS, handle_tool_errors=error_de_herramienta),
    )
    grafo.add_node(
        "herramientas_de_postventa",
        ToolNode(HERRAMIENTAS_DE_POSTVENTA, handle_tool_errors=error_de_herramienta),
    )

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
