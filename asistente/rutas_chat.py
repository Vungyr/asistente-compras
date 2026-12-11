"""Rutas del chat, del carrito, de los avisos y del panel del operador (pedidos y
devoluciones)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import date
from importlib import resources
from typing import Any, Literal

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from asistente.conversacion import Chat, Sesion, Sesiones, carrito_para_el_panel
from asistente.errores import mensaje_para_el_chat
from asistente.grafo import texto_del_cliente
from asistente.herramientas import normalizar_sku
from asistente.recursos import Recursos
from asistente.registros import registrar
from tienda import carrito, compras, devoluciones, pedidos
from tienda.carrito import pesos
from tienda.devoluciones import SolicitudInvalida

rutas = APIRouter()
COOKIE = "sesion"
MAXIMO_DE_CARACTERES = 2000

# Qué conviene probar con cada cliente de prueba (los diálogos de la spec).
CLIENTES_DE_PRUEBA: dict[str, dict[str, Any]] = {
    "tomas": {
        "descripcion": "Sin compras. Busca una heladera para un hueco de 70 cm.",
        "sugerencias": [
            "Busco una heladera no frost que entre en 70 cm de ancho, hasta 1,2 palos",
            "¿Cuánto tarda el envío y desde qué monto es gratis?",
        ],
    },
    "sofia": {
        "descripcion": "Compró una freidora de aire y pregunta por su ficha.",
        "sugerencias": [
            "¿La cesta de la freidora que compré se puede lavar en el lavavajillas?",
            "¿Qué garantía tienen los productos?",
        ],
    },
    "lucia": {
        "descripcion": "Recibió una cafetera hace 5 días y la quiere devolver.",
        "sugerencias": [
            "Quiero devolver la cafetera",
            "¿Qué me sirve para la notebook que compré?",
        ],
    },
    "martin": {
        "descripcion": "Tiene un pedido en camino y un lavarropas de hace casi 4 meses.",
        "sugerencias": ["¿Dónde está mi último pedido?", "Quiero devolver el lavarropas"],
    },
}


def _pagina(nombre: str) -> str:
    return resources.files("asistente").joinpath(f"paginas/{nombre}").read_text("utf-8")


class Credenciales(BaseModel):
    usuario: str = Field(max_length=100)
    clave: str = Field(max_length=200)


class Confirmacion(BaseModel):
    total: int = Field(ge=0, le=10**12)  # en pesos, el importe que mostró el carrito


class Mensaje(BaseModel):
    texto: str = Field(min_length=1, max_length=MAXIMO_DE_CARACTERES)


class Avance(BaseModel):
    desde: Literal["preparando", "en_camino"]  # el estado que vio el operador


class Decision(BaseModel):
    decision: Literal["aprobada", "rechazada"]
    motivo: str | None = Field(None, max_length=500)


def _recursos(request: Request) -> Recursos:
    recursos: Recursos = request.app.state.recursos
    return recursos


def _sesiones(request: Request) -> Sesiones:
    sesiones: Sesiones = request.app.state.sesiones
    return sesiones


def _sesion(request: Request, sesion_id: str | None) -> Sesion:
    sesion = _sesiones(request).buscar(sesion_id)
    if sesion is None:
        raise HTTPException(
            401,
            "La sesión no existe o venció; pasa cuando se reinicia la aplicación. Elige un "
            "cliente para volver a entrar.",
        )
    return sesion


def _hoy(request: Request) -> date:
    return _recursos(request).hoy or date.today()


@rutas.get("/", response_class=HTMLResponse)
def pagina_de_la_consola() -> str:
    return _pagina("consola.html")


@rutas.get("/operador", response_class=HTMLResponse)
def pagina_del_operador() -> str:
    return _pagina("operador.html")


@rutas.get("/clientes-de-prueba")
def clientes_de_prueba(request: Request) -> list[dict]:
    """Clientes de la demostración, con qué conviene probar con cada uno."""
    with _recursos(request).pool.connection() as con:
        filas = con.execute("SELECT usuario, nombre FROM clientes ORDER BY id").fetchall()
    orden = list(CLIENTES_DE_PRUEBA)
    clientes = [
        {"usuario": usuario, "nombre": nombre, **CLIENTES_DE_PRUEBA.get(usuario, {})}
        for usuario, nombre in filas
    ]
    return sorted(
        clientes, key=lambda c: orden.index(c["usuario"]) if c["usuario"] in orden else 99
    )


def _datos_de_sesion(sesion: Sesion, request: Request) -> dict:
    return {
        "usuario": sesion.usuario,
        "nombre": sesion.nombre,
        "chat_habilitado": request.app.state.chat is not None,
    }


@rutas.get("/sesion")
def sesion_actual(request: Request, sesion: str | None = Cookie(None)) -> dict:
    return _datos_de_sesion(_sesion(request, sesion), request)


@rutas.post("/sesion")
def iniciar_sesion(credenciales: Credenciales, request: Request, response: Response) -> dict:
    """Inicia la sesión de un cliente de prueba. La identidad queda en la cookie."""
    sesion = _sesiones(request).iniciar(
        _recursos(request).pool, credenciales.usuario, credenciales.clave
    )
    if sesion is None:
        raise HTTPException(401, "El usuario o la clave no coinciden con un cliente de prueba.")
    response.set_cookie(COOKIE, sesion.id, httponly=True, samesite="strict")
    return _datos_de_sesion(sesion, request)


@rutas.delete("/sesion", status_code=204)
def cerrar_sesion(request: Request, response: Response, sesion: str | None = Cookie(None)) -> None:
    _sesiones(request).cerrar(sesion)
    response.delete_cookie(COOKIE)


def _evento(nombre: str, datos: dict[str, Any]) -> str:
    return f"event: {nombre}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"


def _sse(eventos: Iterator[tuple[str, dict[str, Any]]]) -> Iterator[str]:
    """Pasa los eventos a text/event-stream. Un error a mitad de camino sale como evento: la
    respuesta HTTP ya empezó y cortarla deja al navegador con un error de red sin explicación."""
    try:
        for nombre, datos in eventos:
            yield _evento(nombre, datos)
    except Exception as error:
        registrar(logging.ERROR, "sse.fallo", "Falló el envío de eventos", error=error)
        yield _evento("error", {"texto": mensaje_para_el_chat(error)})
    yield _evento("fin", {})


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
            "El chat está apagado porque falta ANTHROPIC_API_KEY u OPENAI_API_KEY en el archivo "
            ".env. El carrito y el panel del operador funcionan igual.",
        )
    if not chat.limite.permitir(actual.cliente_id):
        raise HTTPException(
            429,
            f"Llegaste al límite de {chat.limite.por_minuto} mensajes por minuto. Espera unos "
            "segundos y vuelve a enviar el mensaje.",
        )
    return StreamingResponse(
        _sse(chat.turno(actual, mensaje.texto)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@rutas.get("/conversacion")
def conversacion(request: Request, sesion: str | None = Cookie(None)) -> list[dict]:
    """Mensajes del cliente y respuestas del asistente de la sesión, para volver a mostrarlos."""
    actual = _sesion(request, sesion)
    chat: Chat | None = request.app.state.chat
    if chat is None:
        return []
    estado = chat.grafo.get_state({"configurable": {"thread_id": actual.hilo}})
    mensajes = []
    for mensaje in estado.values.get("messages", []):
        if isinstance(mensaje, HumanMessage):
            mensajes.append({"rol": "cliente", "texto": texto_del_cliente(mensaje)})
        elif isinstance(mensaje, AIMessage) and mensaje.text:
            mensajes.append({"rol": "asistente", "texto": mensaje.text})
    return mensajes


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
        return carrito_para_el_panel(carrito.ver(con, actual.cliente_id))


@rutas.delete("/carrito/{sku}")
def quitar_del_carrito(sku: str, request: Request, sesion: str | None = Cookie(None)) -> dict:
    """Quita un producto desde el panel del carrito, sin pasar por el chat."""
    actual = _sesion(request, sesion)
    with _recursos(request).pool.connection() as con:
        if not carrito.quitar(con, actual.cliente_id, normalizar_sku(sku)):
            raise HTTPException(404, "Ese producto ya no estaba en el carrito.")
        return carrito_para_el_panel(carrito.ver(con, actual.cliente_id))


@rutas.post("/compras", response_model=None)
def finalizar_compra(
    confirmacion: Confirmacion, request: Request, sesion: str | None = Cookie(None)
) -> dict | JSONResponse:
    """Pago simulado: el carrito pasa a ser un pedido nuevo si el total sigue siendo el que vio
    el cliente. Si no se puede, responde 409 con el motivo y el carrito actual."""
    actual = _sesion(request, sesion)
    with _recursos(request).pool.connection() as con:
        try:
            compra = compras.finalizar(con, actual.cliente_id, confirmacion.total, _hoy(request))
        except compras.CompraInvalida as error:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": str(error),
                    "carrito": carrito_para_el_panel(carrito.ver(con, actual.cliente_id)),
                },
            )
        return {
            "numero": compra.numero,
            "total": pesos(compra.total),
            "unidades": compra.unidades,
            "carrito": carrito_para_el_panel(carrito.ver(con, actual.cliente_id)),
        }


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
        raise HTTPException(404, "Esa solicitud no existe. Actualiza la lista.")
    try:
        aviso = request.app.state.aprobaciones.resolver(
            solicitud_id, fila[0], aprobar, decision.motivo
        )
    except SolicitudInvalida as error:
        raise HTTPException(409, f"{error}. Actualiza la lista para ver su estado.") from error
    return {"aviso": aviso}


@rutas.get("/operador/pedidos")
def pedidos_para_despachar(request: Request) -> list[dict]:
    """Pedidos sin entregar de todos los clientes, para que el operador los despache."""
    with _recursos(request).pool.connection() as con:
        filas = pedidos.pedidos_para_despachar(con)
    return [
        {
            "numero": p.numero,
            "cliente": p.cliente,
            "estado": p.estado,
            "fecha_compra": p.fecha_compra.isoformat(),
            "productos": [{"cantidad": c, "producto": n} for c, n in p.productos],
            "total": p.total,
        }
        for p in filas
    ]


@rutas.post("/operador/pedidos/{numero}")
def avanzar_pedido(numero: str, avance: Avance, request: Request) -> dict:
    """Pasa el pedido al estado siguiente y le avisa al cliente en su chat."""
    with _recursos(request).pool.connection() as con:
        try:
            aviso = pedidos.avanzar(con, numero, avance.desde, _hoy(request))
        except pedidos.PedidoInexistente as error:
            raise HTTPException(404, str(error)) from error
        except pedidos.CambioInvalido as error:
            raise HTTPException(409, str(error)) from error
    return {"aviso": aviso}
