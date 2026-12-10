"""Sesiones y turnos del chat.

Un turno recibe el texto del cliente, oculta los números de tarjeta antes de guardarlo, corre
el grafo y devuelve eventos para el navegador: fragmentos de texto a medida que se generan,
pasos (herramientas, condiciones, fragmentos y tiempos), el uso del turno con su costo y el
carrito actualizado.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import psycopg
from langchain_core.messages import AIMessageChunk, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from psycopg_pool import PoolTimeout

from asistente.aprobacion import Aprobaciones
from asistente.controles import LimiteDeMensajes, ocultar_tarjetas
from asistente.costos import Uso, costo
from asistente.errores import mensaje_para_el_chat, registro
from asistente.estado import Contexto, estado_inicial
from asistente.herramientas import resumen_de_carrito
from asistente.recursos import Recursos
from tienda import carrito
from tienda.carga import verificar_clave

Evento = tuple[str, dict[str, Any]]
NODOS_DEL_MODELO = {"ventas", "postventa"}


# Pasos del grafo por mensaje. Cada llamada al modelo con herramientas usa dos, así que 25 deja
# unas doce llamadas. Sin este tope, LangGraph permite más de diez mil pasos y un modelo que
# se queda en un bucle puede gastar sin límite en un solo mensaje.
def carrito_para_el_panel(vista: carrito.Carrito) -> dict[str, Any]:
    """El carrito como lo muestra la consola: lo mismo que ve el asistente, más el importe en
    números, que la consola manda de vuelta al confirmar la compra."""
    return {**resumen_de_carrito(vista), "importe": vista.total}


PASOS_POR_MENSAJE = 25
HORAS_DE_SESION = 12
EN_CURSO = (
    "Todavía estoy respondiendo tu mensaje anterior. Espera a que termine y vuelve a enviar este."
)


@dataclass
class Sesion:
    id: str
    cliente_id: int
    usuario: str
    nombre: str
    hilo: str
    primer_turno: bool = True
    ultimo_uso: float = field(default_factory=time.monotonic)


@dataclass
class Sesiones:
    """Sesiones en memoria del proceso. La conversación no sobrevive a un nuevo inicio de
    sesión; el carrito sí, porque está en la base."""

    _por_id: dict[str, Sesion] = field(default_factory=dict)
    vigencia_en_segundos: float = HORAS_DE_SESION * 3600
    reloj: Callable[[], float] = time.monotonic

    def _vencida(self, sesion: Sesion) -> bool:
        return self.reloj() - sesion.ultimo_uso > self.vigencia_en_segundos

    def iniciar(self, pool: Any, usuario: str, clave: str) -> Sesion | None:
        with pool.connection() as con:
            fila = con.execute(
                "SELECT id, nombre, clave_hash FROM clientes WHERE usuario = %s",
                (usuario.strip().lower(),),
            ).fetchone()
        if fila is None or not verificar_clave(clave, fila[2]):
            return None
        sesion = Sesion(
            id=secrets.token_urlsafe(24),
            cliente_id=fila[0],
            usuario=usuario.strip().lower(),
            nombre=fila[1],
            hilo=f"chat-{secrets.token_hex(8)}",
            ultimo_uso=self.reloj(),
        )
        # Las sesiones viven en memoria: al abrir una nueva se descartan las vencidas.
        for vieja in [s for s in self._por_id.values() if self._vencida(s)]:
            self._por_id.pop(vieja.id, None)
        self._por_id[sesion.id] = sesion
        return sesion

    def buscar(self, sesion_id: str | None) -> Sesion | None:
        sesion = self._por_id.get(sesion_id) if sesion_id else None
        if sesion is None:
            return None
        if self._vencida(sesion):
            self._por_id.pop(sesion.id, None)
            return None
        sesion.ultimo_uso = self.reloj()
        return sesion

    def cerrar(self, sesion_id: str | None) -> None:
        if sesion_id:
            self._por_id.pop(sesion_id, None)


@dataclass
class Tiempos:
    busqueda: float = 0.0
    reordenador: float = 0.0
    modelo: float = 0.0

    def sumar(self, paso: dict[str, Any]) -> None:
        if paso.get("tipo") == "modelo":
            self.modelo += paso.get("milisegundos", 0.0)
        else:
            self.busqueda += paso.get("milisegundos_busqueda", 0.0)
            self.reordenador += paso.get("milisegundos_reordenador", 0.0)


class Chat:
    def __init__(
        self,
        grafo: CompiledStateGraph[Any, Any, Any, Any],
        recursos: Recursos,
        aprobaciones: Aprobaciones,
        nombre_del_modelo: str,
        limite: LimiteDeMensajes | None = None,
    ) -> None:
        self.grafo = grafo
        self.recursos = recursos
        self.aprobaciones = aprobaciones
        self.nombre_del_modelo = nombre_del_modelo
        self.limite = limite or LimiteDeMensajes()
        self._candados: dict[str, threading.Lock] = {}

    def contexto(self, sesion: Sesion) -> Contexto:
        return Contexto(
            cliente_id=sesion.cliente_id,
            nombre_cliente=sesion.nombre,
            pool=self.recursos.pool,
            embeddings=self.recursos.embeddings,
            reordenador=self.recursos.reordenador,
            marcas=tuple(self.recursos.marcas),
            hoy=self.recursos.hoy or date.today(),
            iniciar_aprobacion=self.aprobaciones.iniciar,
        )

    def turno(self, sesion: Sesion, texto: str) -> Iterator[Evento]:
        """Un mensaje del cliente. Dos mensajes a la vez en la misma sesión (dos pestañas)
        pisarían el mismo hilo del grafo, así que el segundo se rechaza."""
        candado = self._candados.setdefault(sesion.hilo, threading.Lock())
        if not candado.acquire(blocking=False):
            yield "error", {"texto": EN_CURSO}
            return
        try:
            yield from self._turno(sesion, texto)
        finally:
            candado.release()

    def _turno(self, sesion: Sesion, texto: str) -> Iterator[Evento]:
        texto, habia_tarjeta = ocultar_tarjetas(texto.strip())
        if habia_tarjeta:
            yield "paso", {"tipo": "tarjeta_omitida"}
        entrada: dict[str, Any] = {"messages": [HumanMessage(texto)]}
        if sesion.primer_turno:
            entrada = {**estado_inicial(), **entrada}
            sesion.primer_turno = False
        config: RunnableConfig = {
            "configurable": {"thread_id": sesion.hilo},
            "recursion_limit": PASOS_POR_MENSAJE,
        }
        uso = Uso()
        tiempos = Tiempos()
        llamadas = 0
        try:
            partes: Iterator[tuple[str, Any]] = self.grafo.stream(  # type: ignore[assignment]
                entrada, config, context=self.contexto(sesion), stream_mode=["messages", "custom"]
            )
            for modo, dato in partes:
                if modo == "messages":
                    fragmento, metadatos = dato
                    if (
                        isinstance(fragmento, AIMessageChunk)
                        and metadatos.get("langgraph_node") in NODOS_DEL_MODELO
                        and fragmento.text
                    ):
                        yield "texto", {"texto": fragmento.text}
                else:
                    tiempos.sumar(dato)
                    if dato.get("tipo") == "modelo":
                        llamadas += 1
                        uso = uso + Uso(**dato["uso"])
                    yield "paso", dato
        except Exception as error:  # el proveedor del modelo puede fallar de muchas formas
            registro.error("Falló el turno del hilo %s", sesion.hilo, exc_info=error)
            yield "error", {"texto": mensaje_para_el_chat(error)}
        try:
            activo = self.grafo.get_state(config).values.get("asistente_activo", "ventas")
        except Exception:  # un estado dañado no tiene que cortar la respuesta a medias
            activo = "ventas"
        yield (
            "uso",
            {
                "asistente_activo": activo,
                "llamadas_al_modelo": llamadas,
                "tokens": uso.__dict__,
                "costo_usd": costo(self.nombre_del_modelo, uso),
                "costo_usd_sin_cache": costo(self.nombre_del_modelo, uso, con_cache=False),
                "milisegundos": {
                    "busqueda": round(tiempos.busqueda, 1),
                    "reordenador": round(tiempos.reordenador, 1),
                    "modelo": round(tiempos.modelo, 1),
                },
            },
        )
        try:
            with self.recursos.pool.connection() as con:
                yield "carrito", carrito_para_el_panel(carrito.ver(con, sesion.cliente_id))
        except (psycopg.OperationalError, PoolTimeout):
            pass
