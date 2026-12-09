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


class EstadoConversacion(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    asistente_activo: Asistente
    turno: int
    productos_mostrados: list[str]
    propuesta: Propuesta | None
    avisos_entregados: list[int]


def estado_inicial() -> dict[str, Any]:
    return {
        "asistente_activo": "ventas",
        "turno": 0,
        "productos_mostrados": [],
        "propuesta": None,
        "avisos_entregados": [],
    }
