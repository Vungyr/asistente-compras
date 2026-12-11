"""Mensajes de error que ve la persona y manejadores de errores de la aplicación.

Cada mensaje dice qué pasó y qué hacer. Ninguno copia el detalle de la excepción: puede traer
datos del pedido o de la configuración. El detalle queda en la consola del servidor.
"""

from __future__ import annotations

import logging
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from asistente.registros import registrar
from busqueda.filtros import nombre_del_campo

BASE_CAIDA = (
    "La base de datos no responde. Revisa que el contenedor de Postgres esté en marcha "
    "(docker compose up -d db) y vuelve a intentarlo."
)
FALLA_INTERNA = (
    "La aplicación falló al procesar el pedido. El detalle quedó en la consola del servidor."
)


def _nombres(error: BaseException) -> set[str]:
    """Nombres de la clase del error y de sus padres, para no depender del SDK instalado."""
    return {clase.__name__ for clase in type(error).__mro__}


_ERRORES_DE_API = {"APIError", "APIStatusError", "APIConnectionError", "APITimeoutError"}
_ESTADOS_PASAJEROS = {408, 409, 429, 500, 502, 503, 504, 529}


def datos_del_error_del_modelo(error: BaseException) -> dict[str, Any] | None:
    """Tipo, estado HTTP e id del pedido de un error del proveedor del modelo, o None si el
    error no viene de su API. El id del pedido es lo que pide el soporte del proveedor."""
    if not _nombres(error) & _ERRORES_DE_API:
        return None
    datos: dict[str, Any] = {"tipo": type(error).__name__}
    if estado := getattr(error, "status_code", None):
        datos["estado_http"] = estado
    if pedido := getattr(error, "request_id", None):
        datos["id_del_pedido"] = pedido
    return datos


def es_pasajero(datos: dict[str, Any]) -> bool:
    """Saturación, límite de pedidos, caída momentánea o falta de conexión: reintentar
    alcanza. El resto (credencial, modelo inexistente, saldo, pedido mal armado) no."""
    estado = datos.get("estado_http")
    return estado in _ESTADOS_PASAJEROS or (
        estado is None and datos["tipo"] in ("APIConnectionError", "APITimeoutError")
    )


def mensaje_para_el_chat(error: BaseException) -> str:
    """Texto para el chat cuando un turno falla."""
    nombres = _nombres(error)
    if isinstance(error, (psycopg.OperationalError, PoolTimeout)):
        return BASE_CAIDA
    if nombres & {"AuthenticationError", "PermissionDeniedError"}:
        return (
            "El proveedor del modelo rechazó la credencial. Revisa ANTHROPIC_API_KEY u "
            "OPENAI_API_KEY en el archivo .env y reinicia la aplicación."
        )
    if nombres & {"RateLimitError", "OverloadedError"} or getattr(error, "status_code", 0) == 529:
        return (
            "El proveedor del modelo está saturado. Espera unos segundos y vuelve a enviar el "
            "mensaje."
        )
    if nombres & {"APITimeoutError", "APIConnectionError"}:
        return (
            "No hubo conexión con el proveedor del modelo. Revisa la conexión a internet y "
            "vuelve a enviar el mensaje."
        )
    if "NotFoundError" in nombres:
        return (
            "El proveedor no reconoce el modelo configurado. Revisa LLM_MODEL en el archivo .env "
            "y reinicia la aplicación."
        )
    if "BadRequestError" in nombres and "credit" in str(error).lower():
        return (
            "La cuenta del proveedor del modelo se quedó sin saldo. Carga crédito y vuelve a "
            "enviar el mensaje."
        )
    if "GraphRecursionError" in nombres:
        return (
            "El asistente encadenó demasiados pasos sin llegar a una respuesta. Divide el pedido "
            "en mensajes más cortos."
        )
    return (
        "El asistente falló al armar la respuesta. Vuelve a enviar el mensaje; si se repite, "
        "sal y entra de nuevo para empezar otra conversación."
    )


_CAMPOS = {
    "texto": "el mensaje",
    "usuario": "el usuario",
    "clave": "la clave",
    "motivo": "el motivo",
    "limite": "el límite",
    "total": "el total",
    "desde": "el estado del pedido",
}


def _mensaje_de_validacion(problema: dict[str, Any]) -> str:
    """Pasa un error de validación de Pydantic (en inglés) a una frase en castellano."""
    ubicacion = [str(p) for p in problema.get("loc", ()) if p not in ("body", "query", "path")]
    clave = ubicacion[-1] if ubicacion else ""
    campo = _CAMPOS.get(clave) or nombre_del_campo(clave) if clave else "el pedido"
    tipo = problema.get("type", "")
    contexto = problema.get("ctx") or {}
    if tipo == "missing":
        return f"Falta {campo}."
    if tipo == "string_too_short":
        return f"{campo.capitalize()} está vacío."
    if tipo == "string_too_long":
        return f"{campo.capitalize()} supera los {contexto.get('max_length')} caracteres."
    if tipo in ("int_parsing", "float_parsing", "int_from_float"):
        return f"{campo.capitalize()} tiene que ser un número."
    if tipo == "greater_than_equal":
        return f"{campo.capitalize()} tiene que ser {contexto.get('ge')} o más."
    if tipo == "less_than_equal":
        return f"{campo.capitalize()} tiene que ser {contexto.get('le')} o menos."
    if tipo in ("literal_error", "enum"):
        opciones = str(contexto.get("expected", "")).replace("'", "").replace(" or ", " o ")
        return f"{campo.capitalize()} tiene que ser {opciones}."
    if tipo == "json_invalid":
        return "El pedido no trae un JSON válido."
    return f"{campo.capitalize()} no tiene un valor válido."


def registrar_manejadores(app: FastAPI) -> None:
    """Toda respuesta de error sale como JSON con `detail`, también las inesperadas."""

    @app.exception_handler(RequestValidationError)
    async def validacion(_request: Request, error: RequestValidationError) -> JSONResponse:
        frases = dict.fromkeys(_mensaje_de_validacion(p) for p in error.errors())
        return JSONResponse({"detail": " ".join(frases)}, status_code=422)

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolTimeout)
    async def base_caida(_request: Request, error: Exception) -> JSONResponse:
        registrar(
            logging.WARNING, "bd.caida", "La base de datos no respondió", tipo=type(error).__name__
        )
        return JSONResponse({"detail": BASE_CAIDA}, status_code=503)

    @app.exception_handler(Exception)
    async def inesperado(_request: Request, error: Exception) -> JSONResponse:
        registrar(logging.ERROR, "app.error_sin_manejar", "Error sin manejar", error=error)
        return JSONResponse({"detail": FALLA_INTERNA}, status_code=500)
