"""Grafo de aprobación de devoluciones.

Cada solicitud corre en su propio hilo (`devolucion-<uuid>`), separado de la conversación.
El grafo se detiene en `interrupt()` hasta que una persona del equipo decide desde el
panel; el panel lo retoma con `Command(resume=...)`. Como el estado queda en Postgres, la
espera sobrevive a un reinicio del servidor y el cliente puede seguir conversando mientras
tanto.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from psycopg_pool import ConnectionPool

from tienda import devoluciones


class Decision(TypedDict):
    aprobar: bool
    motivo: str | None


class EstadoAprobacion(TypedDict, total=False):
    solicitud_id: int
    decision: Decision
    aviso: str


def construir_grafo_de_aprobacion(
    pool: ConnectionPool, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[EstadoAprobacion, None, EstadoAprobacion, EstadoAprobacion]:
    # LangGraph pasa el estado por nombre: el parámetro tiene que llamarse `state`.
    def esperar_decision(state: EstadoAprobacion) -> dict[str, Any]:
        decision: Decision = interrupt({"solicitud_id": state["solicitud_id"]})
        return {"decision": decision}

    def registrar(state: EstadoAprobacion) -> dict[str, Any]:
        decision = state["decision"]
        with pool.connection() as con:
            aviso = devoluciones.resolver(
                con, state["solicitud_id"], decision["aprobar"], decision["motivo"]
            )
        return {"aviso": aviso}

    grafo = StateGraph(EstadoAprobacion)
    grafo.add_node("esperar_decision", esperar_decision)
    grafo.add_node("registrar", registrar)
    grafo.add_edge(START, "esperar_decision")
    grafo.add_edge("esperar_decision", "registrar")
    grafo.add_edge("registrar", END)
    return grafo.compile(checkpointer=checkpointer)


class Aprobaciones:
    """Inicia y retoma los hilos de aprobación."""

    def __init__(self, grafo: CompiledStateGraph[Any, Any, Any, Any]) -> None:
        self._grafo = grafo

    def iniciar(self, solicitud_id: int, hilo: str) -> None:
        self._grafo.invoke({"solicitud_id": solicitud_id}, _config(hilo))

    def esperando(self, hilo: str) -> bool:
        return bool(self._grafo.get_state(_config(hilo)).interrupts)

    def resolver(self, solicitud_id: int, hilo: str, aprobar: bool, motivo: str | None) -> str:
        """Valida antes de retomar: una decisión inválida no consume la espera.

        Si el hilo no existe (por ejemplo, la solicitud se creó fuera del chat), lo inicia
        antes de retomarlo, así toda decisión pasa por el grafo.
        """
        motivo = (motivo or "").strip() or None
        if not aprobar and motivo is None:
            raise devoluciones.SolicitudInvalida("Para rechazar una solicitud hace falta un motivo")
        decision = Decision(aprobar=aprobar, motivo=motivo)
        estado = self._grafo.get_state(_config(hilo))
        if estado.interrupts:
            resultado = self._grafo.invoke(Command(resume=decision), _config(hilo))
        elif estado.next == ("registrar",):
            # Un intento anterior tomó la decisión pero falló al registrarla (por ejemplo, se
            # cayó la base). La solicitud sigue pendiente: se registra esta decisión.
            self._grafo.update_state(
                _config(hilo), {"decision": decision}, as_node="esperar_decision"
            )
            resultado = self._grafo.invoke(None, _config(hilo))
        elif estado.values:
            raise devoluciones.SolicitudInvalida("La solicitud ya fue resuelta")
        else:
            self.iniciar(solicitud_id, hilo)
            resultado = self._grafo.invoke(Command(resume=decision), _config(hilo))
        aviso: str = resultado["aviso"]
        return aviso


def _config(hilo: str) -> RunnableConfig:
    return {"configurable": {"thread_id": hilo}}
