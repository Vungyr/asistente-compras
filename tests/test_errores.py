"""Mensajes de error del chat y respuestas de error de la aplicación."""

from __future__ import annotations

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.errors import GraphRecursionError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field

from asistente.errores import BASE_CAIDA, FALLA_INTERNA, mensaje_para_el_chat, registrar_manejadores


def _error(nombre: str, padre: type[Exception] = Exception, **atributos: object) -> Exception:
    clase = type(nombre, (padre,), {})
    error = clase("detalle interno")
    for clave, valor in atributos.items():
        setattr(error, clave, valor)
    return error


@pytest.mark.parametrize(
    ("error", "fragmento"),
    [
        (psycopg.OperationalError("caída"), "base de datos"),
        (PoolTimeout("sin conexiones"), "base de datos"),
        (_error("AuthenticationError"), "ANTHROPIC_API_KEY"),
        (_error("PermissionDeniedError"), "credencial"),
        (_error("RateLimitError"), "saturado"),
        (_error("InternalServerError", status_code=529), "saturado"),
        (_error("APIConnectionError"), "conexión a internet"),
        (_error("APITimeoutError", _error("APIConnectionError").__class__), "conexión a internet"),
        (_error("NotFoundError"), "LLM_MODEL"),
        (type("BadRequestError", (Exception,), {})("Your credit balance is too low"), "saldo"),
        (GraphRecursionError("vueltas"), "demasiados pasos"),
        (ValueError("otra cosa"), "sal y entra de nuevo"),
    ],
)
def test_cada_falla_tiene_su_mensaje(error: Exception, fragmento: str) -> None:
    mensaje = mensaje_para_el_chat(error)
    assert fragmento in mensaje
    assert "detalle interno" not in mensaje and "vueltas" not in mensaje


class Cuerpo(BaseModel):
    texto: str = Field(min_length=1, max_length=5)


def _cliente() -> TestClient:
    app = FastAPI()
    registrar_manejadores(app)

    @app.post("/eco")
    def eco(cuerpo: Cuerpo, limite: int = 1) -> dict[str, str]:
        return {"texto": cuerpo.texto}

    @app.get("/base")
    def base() -> None:
        raise psycopg.OperationalError("sin base")

    @app.get("/falla")
    def falla() -> None:
        raise RuntimeError("secreto")

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("pedido", "detalle"),
    [
        ({"json": {"texto": ""}}, "El mensaje está vacío."),
        ({"json": {"texto": "demasiado"}}, "El mensaje supera los 5 caracteres."),
        ({"json": {}}, "Falta el mensaje."),
        (
            {"json": {"texto": "hola"}, "params": {"limite": "x"}},
            "El límite tiene que ser un número.",
        ),
        ({"content": "{", "headers": {"Content-Type": "application/json"}}, "JSON válido"),
    ],
)
def test_la_validacion_responde_en_castellano(pedido: dict, detalle: str) -> None:
    respuesta = _cliente().post("/eco", **pedido)
    assert respuesta.status_code == 422
    assert detalle in respuesta.json()["detail"]


def test_base_caida_y_falla_interna_responden_json() -> None:
    cliente = _cliente()
    base = cliente.get("/base")
    assert base.status_code == 503 and base.json() == {"detail": BASE_CAIDA}
    falla = cliente.get("/falla")
    assert falla.status_code == 500 and falla.json() == {"detail": FALLA_INTERNA}
