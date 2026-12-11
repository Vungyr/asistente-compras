"""Lo que queda registrado cuando algo del modelo falla en un turno real del chat."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import date
from typing import Any
from uuid import UUID

import anthropic
import httpx
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage

from asistente.conversacion import PASOS_POR_MENSAJE, Chat
from asistente.recursos import Recursos, abrir_recursos
from asistente.registros import FormatoJSON
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada
from tests.modelo_simulado import llamar, responder, ultimo_resultado
from tests.test_conversacion_postgres import Prueba

pytestmark = pytest.mark.postgres

HOY = date(2026, 12, 9)


@pytest.fixture
def recursos() -> Iterator[Recursos]:
    recursos = abrir_recursos(base_de_prueba_cargada(), EmbeddingsDePrueba(), None, HOY)
    try:
        yield recursos
    finally:
        recursos.pool.close()


@pytest.fixture
def prueba(recursos: Recursos) -> Prueba:
    return Prueba(recursos)


def lineas(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """Los eventos tal como salen al archivo, con los datos del turno."""
    formato = FormatoJSON()
    return [json.loads(formato.format(r)) for r in caplog.records if hasattr(r, "evento")]


def de(caplog: pytest.LogCaptureFixture, evento: str) -> list[dict[str, Any]]:
    return [linea for linea in lineas(caplog) if linea["evento"] == evento]


def _falla(error: BaseException) -> Any:
    def paso(_mensajes: list[BaseMessage]) -> Any:
        raise error

    return paso


def test_un_turno_normal_deja_su_resumen(prueba: Prueba, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="asistente")
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "hola", responder("Hola, ¿qué buscás?"))
    [fin] = de(caplog, "turno.fin")
    assert fin["nivel"] == "INFO" and fin["resultado"] == "ok"
    assert fin["hilo"] == tomas.hilo and fin["cliente"] == tomas.cliente_id
    assert fin["modelo"] == "claude-haiku-5-5"
    assert fin["llamadas_al_modelo"] == 1 and fin["caracteres_de_respuesta"] > 0
    assert fin["tokens"]["salida"] == 60 and fin["costo_usd"] > 0
    assert len(fin["turno"]) == 12


def test_lo_que_pasa_en_una_herramienta_lleva_el_mismo_turno(
    prueba: Prueba, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="asistente")
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas, "agregá", llamar("agregar_al_carrito", sku="CC-NADA-000"), responder("No existe.")
    )
    [rechazo] = de(caplog, "herramienta.rechazo")
    [fin] = de(caplog, "turno.fin")
    assert rechazo["motivo"] == "sku_inexistente" and rechazo["sku"] == "CC-NADA-000"
    assert rechazo["herramienta"] == "agregar_al_carrito"
    assert rechazo["nodo"] == "herramientas_de_ventas"
    assert rechazo["turno"] == fin["turno"] and rechazo["hilo"] == tomas.hilo
    assert rechazo["cliente"] == tomas.cliente_id


def test_un_filtro_invalido_queda_registrado(
    prueba: Prueba, caplog: pytest.LogCaptureFixture
) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "buscá",
        llamar("buscar_productos", categoria="cohetes"),
        responder("No tengo esa categoría."),
    )
    assert ultimo_resultado(prueba.mensajes(tomas), "buscar_productos").startswith(
        "No se pudo buscar"
    )
    [rechazo] = de(caplog, "herramienta.rechazo")
    assert rechazo["motivo"] == "filtro_invalido"
    assert rechazo["filtros"] == {"categoria": "cohetes"}


def test_argumentos_invalidos(prueba: Prueba, caplog: pytest.LogCaptureFixture) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "agregá",
        llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad="muchas"),
        responder("¿Cuántas?"),
    )
    [linea] = de(caplog, "herramienta.argumentos_invalidos")
    assert linea["nivel"] == "WARNING"
    assert linea["herramienta"] == "agregar_al_carrito"
    assert linea["argumentos"] == {"sku": "CC-ACC-003", "cantidad": "muchas"}
    assert linea["problemas"][0]["campo"] == "cantidad"


def test_una_herramienta_que_falla_registra_cual_y_la_traza(
    prueba: Prueba, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(*_: Any) -> None:
        raise RuntimeError("error inesperado")

    monkeypatch.setattr("asistente.herramientas.resumen_de_carrito", falla)
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "mi carrito", llamar("ver_carrito"), responder("No pude."))
    [linea] = de(caplog, "herramienta.fallo")
    assert linea["nivel"] == "ERROR" and linea["herramienta"] == "ver_carrito"
    assert linea["error"]["tipo"] == "RuntimeError" and "Traceback" in linea["error"]["traza"]
    assert linea["hilo"] == tomas.hilo


def _error_de_api(clase: type[anthropic.APIStatusError], estado: int) -> anthropic.APIStatusError:
    respuesta = httpx.Response(
        estado,
        headers={"request-id": "req_011xyz"},
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    return clase("Overloaded", response=respuesta, body=None)


def test_el_proveedor_saturado_se_registra_como_aviso(
    prueba: Prueba, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="asistente")
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(tomas, "hola", _falla(_error_de_api(anthropic.InternalServerError, 529)))
    assert [n for n, _ in eventos if n == "error"]
    [linea] = de(caplog, "modelo.error_api")
    assert linea["nivel"] == "WARNING"
    assert linea["estado_http"] == 529 and linea["id_del_pedido"] == "req_011xyz"
    assert linea["hilo"] == tomas.hilo and linea["modelo"] == "claude-haiku-5-5"
    [fin] = de(caplog, "turno.fin")
    assert fin["resultado"] == "error" and fin["turno"] == linea["turno"]
    assert not de(caplog, "modelo.respuesta_vacia")


def test_una_credencial_rechazada_es_un_error(
    prueba: Prueba, caplog: pytest.LogCaptureFixture
) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "hola", _falla(_error_de_api(anthropic.AuthenticationError, 401)))
    [linea] = de(caplog, "modelo.error_api")
    assert linea["nivel"] == "ERROR" and linea["tipo"] == "AuthenticationError"


def test_demasiados_pasos(prueba: Prueba, caplog: pytest.LogCaptureFixture) -> None:
    tomas = prueba.sesion("tomas")
    prueba.modelo.guion.extend(llamar("ver_carrito") for _ in range(100))
    list(prueba.chat.turno(tomas, "mirá el carrito"))
    [linea] = de(caplog, "turno.demasiados_pasos")
    assert linea["nivel"] == "ERROR" and linea["limite"] == PASOS_POR_MENSAJE


def test_una_falla_desconocida_del_turno(prueba: Prueba, caplog: pytest.LogCaptureFixture) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "hola", _falla(KeyError("raro")))
    [linea] = de(caplog, "turno.error")
    assert linea["error"]["tipo"] == "KeyError"


def test_una_respuesta_sin_texto(prueba: Prueba, caplog: pytest.LogCaptureFixture) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "hola", responder(""))
    [linea] = de(caplog, "modelo.respuesta_vacia")
    assert linea["nivel"] == "WARNING" and linea["llamadas_al_modelo"] == 1


def test_el_registro_no_guarda_lo_que_escribe_el_cliente(
    prueba: Prueba, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="asistente")
    tomas = prueba.sesion("tomas")
    secreto = "vivo en la calle Falsa 123"
    prueba.turno(
        tomas,
        secreto,
        llamar("agregar_al_carrito", sku="CC-NADA-000"),
        responder("La respuesta privada del modelo."),
    )
    texto = json.dumps(lineas(caplog), ensure_ascii=False)
    assert "Falsa 123" not in texto and "respuesta privada" not in texto


class _Espia(BaseCallbackHandler):
    def __init__(self) -> None:
        self.metadatos: list[dict[str, Any]] = []
        self.modelos = 0

    def on_chain_start(
        self,
        serialized: dict[str, Any] | None,
        inputs: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        if parent_run_id is None:
            self.metadatos.append(metadata or {})

    def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        self.modelos += 1


def test_las_trazas_reciben_el_turno_agrupado_por_conversacion_y_cliente(
    recursos: Recursos,
) -> None:
    prueba = Prueba(recursos)
    espia = _Espia()
    prueba.chat = Chat(
        prueba.grafo, recursos, prueba.aprobaciones, "claude-haiku-5-5", trazas=[espia]
    )
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "agregá", llamar("ver_carrito"), responder("Listo."))
    [metadatos] = espia.metadatos
    assert metadatos["langfuse_session_id"] == tomas.hilo
    assert metadatos["langfuse_user_id"] == str(tomas.cliente_id)
    assert espia.modelos == 2
