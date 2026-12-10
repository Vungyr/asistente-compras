"""Contexto de la sesión y estado de la conversación."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from psycopg_pool import ConnectionPool

from busqueda.embeddings import ModeloDeEmbeddings, Reordenador

Asistente = Literal["ventas", "postventa"]


@dataclass(frozen=True)
class Contexto:
    """Lo que el código sabe de la sesión. El modelo nunca lo ve ni lo puede cambiar.

    El cliente sale de la cookie de sesión, nunca de un argumento que elija el modelo ni
    del texto del mensaje.
    """

    cliente_id: int
    nombre_cliente: str
    pool: ConnectionPool
    embeddings: ModeloDeEmbeddings | None
    reordenador: Reordenador | None
    marcas: tuple[str, ...]
    hoy: date
    iniciar_aprobacion: Callable[[int, str], None] | None = None


class Propuesta(TypedDict):
    id: str
    numero_pedido: str
    sku: str
    producto: str
    monto: int
    turno: int


MAXIMO_DE_PRODUCTOS_MOSTRADOS = 30


def _el_ultimo(_actual: Asistente, nuevo: Asistente) -> Asistente:
    return nuevo


def _sumar_mostrados(actual: list[str] | None, nuevos: list[str]) -> list[str]:
    """Une los productos mostrados sin repetir, en orden, y guarda los últimos."""
    vistos = [sku for sku in (actual or []) if sku not in nuevos] + list(dict.fromkeys(nuevos))
    return vistos[-MAXIMO_DE_PRODUCTOS_MOSTRADOS:]


def _fusionar_propuestas(
    actual: dict[str, Propuesta] | None, cambios: dict[str, Propuesta | None]
) -> dict[str, Propuesta]:
    """Agrega propuestas por id. Un id con valor None la quita."""
    propuestas = dict(actual or {})
    for propuesta_id, propuesta in cambios.items():
        if propuesta is None:
            propuestas.pop(propuesta_id, None)
        else:
            propuestas[propuesta_id] = propuesta
    return propuestas


class EstadoConversacion(TypedDict, total=False):
    """Estado que guarda el checkpointer.

    Las claves que cambian las herramientas llevan un reductor: el modelo puede pedir varias
    herramientas en un mismo mensaje (dos búsquedas, dos devoluciones) y `ToolNode` las corre
    en el mismo paso. Sin reductor, LangGraph rechaza dos valores para la misma clave.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    asistente_activo: Annotated[Asistente, _el_ultimo]
    turno: int
    productos_mostrados: Annotated[list[str], _sumar_mostrados]
    propuestas: Annotated[dict[str, Propuesta], _fusionar_propuestas]
    avisos_entregados: list[int]


def estado_inicial() -> dict[str, Any]:
    return {
        "asistente_activo": "ventas",
        "turno": 0,
        "productos_mostrados": [],
        "propuestas": {},
        "avisos_entregados": [],
    }
