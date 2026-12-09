"""Rutas del chat, del carrito, de los avisos y del panel del operador."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from asistente.conversacion import Chat, Sesion, Sesiones
from asistente.herramientas import resumen_de_carrito
from asistente.recursos import Recursos
from tienda import carrito, devoluciones
from tienda.devoluciones import SolicitudInvalida

rutas = APIRouter()
COOKIE = "sesion"
MAXIMO_DE_CARACTERES = 2000


class Credenciales(BaseModel):
    usuario: str
    clave: str


class Mensaje(BaseModel):
    texto: str = Field(min_length=1, max_length=MAXIMO_DE_CARACTERES)


class Decision(BaseModel):
    decision: Literal["aprobada", "rechazada"]
    motivo: str | None = None


def _recursos(request: Request) -> Recursos:
    recursos: Recursos = request.app.state.recursos
    return recursos


def _sesiones(request: Request) -> Sesiones:
    sesiones: Sesiones = request.app.state.sesiones
    return sesiones


def _sesion(request: Request, sesion_id: str | None) -> Sesion:
    sesion = _sesiones(request).buscar(sesion_id)
    if sesion is None:
        raise HTTPException(401, "Hace falta iniciar sesión.")
    return sesion


def _hoy(request: Request) -> date:
    return _recursos(request).hoy or date.today()


@rutas.post("/sesion")
def iniciar_sesion(credenciales: Credenciales, request: Request, response: Response) -> dict:
    """Inicia la sesión de un cliente de prueba. La identidad queda en la cookie."""
    sesion = _sesiones(request).iniciar(
        _recursos(request).pool, credenciales.usuario, credenciales.clave
    )
    if sesion is None:
        raise HTTPException(401, "Usuario o clave incorrectos.")
    response.set_cookie(COOKIE, sesion.id, httponly=True, samesite="strict")
    return {"nombre": sesion.nombre, "chat_habilitado": request.app.state.chat is not None}


@rutas.delete("/sesion", status_code=204)
def cerrar_sesion(request: Request, response: Response, sesion: str | None = Cookie(None)) -> None:
    _sesiones(request).cerrar(sesion)
    response.delete_cookie(COOKIE)


def _sse(eventos: Iterator[tuple[str, dict[str, Any]]]) -> Iterator[str]:
    for nombre, datos in eventos:
        yield f"event: {nombre}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"
    yield "event: fin\ndata: {}\n\n"


@rutas.post("/mensajes")
def enviar_mensaje(
    mensaje: Mensaje, request: Request, sesion: str | None = Cookie(None)
) -> StreamingResponse:
    """Responde con text/event-stream: texto, paso, uso, carrito, error y fin."""
    actual = _sesion(request, sesion)
    chat: Chat | None = request.app.state.chat
    if chat is None:
        raise HTTPException(
            503,
            "El chat está deshabilitado porque falta la credencial del modelo en el archivo "
            ".env. El buscador funciona igual.",
        )
    if not chat.limite.permitir(actual.cliente_id):
        raise HTTPException(429, "Se alcanzó el límite de mensajes por minuto. Esperar un momento.")
    return StreamingResponse(
        _sse(chat.turno(actual, mensaje.texto)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@rutas.get("/avisos")
def avisos(request: Request, sesion: str | None = Cookie(None)) -> list[dict]:
    """Avisos nuevos del cliente de la sesión. Cada aviso se entrega una sola vez."""
    actual = _sesion(request, sesion)
    with _recursos(request).pool.connection() as con:
        nuevos = devoluciones.avisos_sin_leer(con, actual.cliente_id)
    return [{"id": id_, "texto": texto} for id_, texto in nuevos]


@rutas.get("/carrito")
def ver_carrito(request: Request, sesion: str | None = Cookie(None)) -> dict:
    actual = _sesion(request, sesion)
    with _recursos(request).pool.connection() as con:
        return resumen_de_carrito(carrito.ver(con, actual.cliente_id))


@rutas.get("/operador/solicitudes")
def solicitudes(request: Request) -> list[dict]:
    """Solicitudes para el panel del operador, pendientes primero. Los días, el plazo y el
    monto los calcula el sistema."""
    with _recursos(request).pool.connection() as con:
        filas = devoluciones.solicitudes_para_el_panel(con, _hoy(request))
    return [
        {**fila.__dict__, "creada_en": fila.creada_en.isoformat(), "monto": fila.monto}
        for fila in filas
    ]


@rutas.post("/operador/solicitudes/{solicitud_id}")
def resolver_solicitud(solicitud_id: int, decision: Decision, request: Request) -> dict:
    """Aprueba o rechaza. Sin motivo, un rechazo devuelve 422 y no se registra."""
    aprobar = decision.decision == "aprobada"
    if not aprobar and not (decision.motivo or "").strip():
        raise HTTPException(422, "Para rechazar una solicitud hace falta un motivo.")
    with _recursos(request).pool.connection() as con:
        fila = con.execute(
            "SELECT hilo_aprobacion FROM solicitudes_devolucion WHERE id = %s", (solicitud_id,)
        ).fetchone()
    if fila is None:
        raise HTTPException(404, "La solicitud no existe.")
    try:
        aviso = request.app.state.aprobaciones.resolver(
            solicitud_id, fila[0], aprobar, decision.motivo
        )
    except SolicitudInvalida as error:
        raise HTTPException(409, str(error)) from error
    return {"aviso": aviso}
