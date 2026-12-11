"""Registro en JSON, eventos de las respuestas del modelo y trazas de Langfuse."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anthropic
import httpx
import pytest
from langchain_core.messages import AIMessage

from asistente.configuracion import ErrorDeConfiguracion
from asistente.errores import datos_del_error_del_modelo, es_pasajero
from asistente.grafo import MILISEGUNDOS_DE_MODELO_LENTO, revisar_respuesta
from asistente.registros import configurar_registros, en_herramienta, registrar, registro
from asistente.trazas import Trazas, tapar_tarjetas, trazas_desde_entorno


@pytest.fixture(autouse=True)
def sin_manejadores_propios() -> Iterator[None]:
    """Cada prueba deja el registro como estaba."""
    nivel = registro.level
    yield
    for manejador in [m for m in registro.handlers if getattr(m, "del_asistente", False)]:
        registro.removeHandler(manejador)
        manejador.close()
    registro.setLevel(nivel)


def eventos(caplog: pytest.LogCaptureFixture) -> list[tuple[str, dict[str, Any]]]:
    return [
        (r.evento, {**r.datos_del_turno, **r.campos})
        for r in caplog.records
        if hasattr(r, "evento")
    ]


def _lineas(ruta: Path) -> list[dict[str, Any]]:
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]


# --- Salida ---------------------------------------------------------------------------------


def test_cada_evento_es_una_linea_json_en_consola_y_archivo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "logs" / "asistente.log"
    configurar_registros({"ARCHIVO_DE_REGISTRO": str(ruta)})
    registrar(logging.WARNING, "prueba.evento", "Algo pasó", sku="CC-CAF-001", cantidad=2)
    linea = _lineas(ruta)[0]
    assert linea["evento"] == "prueba.evento"
    assert linea["nivel"] == "WARNING"
    assert linea["mensaje"] == "Algo pasó"
    assert linea["sku"] == "CC-CAF-001" and linea["cantidad"] == 2
    assert linea["fecha"].endswith("+00:00")
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == linea


def test_el_error_va_con_su_tipo_y_la_traza(tmp_path: Path) -> None:
    ruta = tmp_path / "asistente.log"
    configurar_registros({"ARCHIVO_DE_REGISTRO": str(ruta)})
    try:
        raise ValueError("sin stock")
    except ValueError as error:
        registrar(logging.ERROR, "prueba.error", "Falló", error=error)
    linea = _lineas(ruta)[0]
    assert linea["error"]["tipo"] == "ValueError"
    assert linea["error"]["detalle"] == "sin stock"
    assert "Traceback" in linea["error"]["traza"]


def test_sin_archivo_solo_escribe_en_consola(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    configurar_registros({})
    registrar(logging.INFO, "prueba.evento", "Hola")
    assert json.loads(capsys.readouterr().out)["evento"] == "prueba.evento"
    assert not list(tmp_path.iterdir())


def test_el_nivel_filtra_y_se_valida(capsys: pytest.CaptureFixture[str]) -> None:
    configurar_registros({"NIVEL_DE_REGISTRO": "warning"})
    registrar(logging.INFO, "prueba.info", "No sale")
    registrar(logging.WARNING, "prueba.aviso", "Sale")
    salida = [json.loads(linea)["evento"] for linea in capsys.readouterr().out.splitlines()]
    assert salida == ["prueba.aviso"]
    with pytest.raises(ErrorDeConfiguracion, match="NIVEL_DE_REGISTRO"):
        configurar_registros({"NIVEL_DE_REGISTRO": "mucho"})


def test_configurar_dos_veces_no_duplica_lineas(capsys: pytest.CaptureFixture[str]) -> None:
    configurar_registros({})
    configurar_registros({})
    registrar(logging.INFO, "prueba.evento", "Una vez")
    assert len(capsys.readouterr().out.splitlines()) == 1


def test_lo_registrado_dentro_de_una_herramienta_lleva_su_nombre(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with en_herramienta("agregar_al_carrito"):
        registrar(logging.WARNING, "prueba.evento", "Adentro")
    registrar(logging.WARNING, "prueba.evento", "Afuera")
    assert [d.get("herramienta") for _, d in eventos(caplog)] == ["agregar_al_carrito", None]


def test_una_herramienta_que_falla_deja_su_nombre_en_el_error() -> None:
    with pytest.raises(RuntimeError) as capturado, en_herramienta("ver_carrito"):
        raise RuntimeError("boom")
    assert capturado.value.herramienta == "ver_carrito"  # type: ignore[attr-defined]


# --- Respuestas del modelo ------------------------------------------------------------------


def _respuesta(final: str | None = None, salida: int = 60) -> AIMessage:
    metadatos = {"normalized_finish_reason": final} if final else {}
    return AIMessage(
        content="Hola",
        response_metadata=metadatos,
        usage_metadata={"input_tokens": 10, "output_tokens": salida, "total_tokens": 10 + salida},
    )


def test_respuesta_normal_y_rapida_no_registra_nada(caplog: pytest.LogCaptureFixture) -> None:
    revisar_respuesta(_respuesta("stop"), "ventas", 1500)
    assert eventos(caplog) == []


@pytest.mark.parametrize(
    ("final", "motivo"),
    [("length", "limite_de_salida"), ("context_exceeded", "ventana_de_contexto")],
)
def test_respuesta_cortada(caplog: pytest.LogCaptureFixture, final: str, motivo: str) -> None:
    revisar_respuesta(_respuesta(final, salida=1024), "postventa", 900)
    [(evento, datos)] = eventos(caplog)
    assert evento == "modelo.respuesta_cortada"
    assert datos["motivo"] == motivo
    assert datos["asistente"] == "postventa" and datos["tokens_de_salida"] == 1024


def test_respuesta_rechazada(caplog: pytest.LogCaptureFixture) -> None:
    revisar_respuesta(_respuesta("refusal"), "ventas", 900)
    assert [e for e, _ in eventos(caplog)] == ["modelo.rechazo"]


def test_llamada_lenta(caplog: pytest.LogCaptureFixture) -> None:
    revisar_respuesta(_respuesta("stop"), "ventas", MILISEGUNDOS_DE_MODELO_LENTO + 1)
    [(evento, datos)] = eventos(caplog)
    assert evento == "modelo.lento" and datos["milisegundos"] == MILISEGUNDOS_DE_MODELO_LENTO + 1


# --- Errores de la API ----------------------------------------------------------------------


def _error_de_api(clase: type[anthropic.APIStatusError], estado: int) -> anthropic.APIStatusError:
    respuesta = httpx.Response(
        estado,
        headers={"request-id": "req_011abc"},
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    return clase("falló", response=respuesta, body=None)


def test_datos_de_un_error_de_la_api() -> None:
    datos = datos_del_error_del_modelo(_error_de_api(anthropic.RateLimitError, 429))
    assert datos == {"tipo": "RateLimitError", "estado_http": 429, "id_del_pedido": "req_011abc"}
    assert es_pasajero(datos)


def test_errores_que_no_se_arreglan_reintentando() -> None:
    for clase, estado in [
        (anthropic.AuthenticationError, 401),
        (anthropic.BadRequestError, 400),
        (anthropic.NotFoundError, 404),
    ]:
        datos = datos_del_error_del_modelo(_error_de_api(clase, estado))
        assert datos is not None and not es_pasajero(datos)


def test_sin_conexion_es_pasajero() -> None:
    error = anthropic.APIConnectionError(
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    )
    datos = datos_del_error_del_modelo(error)
    assert datos == {"tipo": "APIConnectionError"} and es_pasajero(datos)


def test_un_error_que_no_es_de_la_api() -> None:
    assert datos_del_error_del_modelo(ValueError("x")) is None


# --- Trazas ---------------------------------------------------------------------------------


def test_sin_las_dos_claves_no_hay_trazas() -> None:
    assert trazas_desde_entorno({}) is None
    assert trazas_desde_entorno({"LANGFUSE_PUBLIC_KEY": "pk-lf-1"}) is None
    assert (
        trazas_desde_entorno({"LANGFUSE_SECRET_KEY": "sk-lf-1", "LANGFUSE_PUBLIC_KEY": ""}) is None
    )


def test_con_las_claves_hay_un_manejador_para_el_grafo() -> None:
    trazas = trazas_desde_entorno(
        {
            "LANGFUSE_PUBLIC_KEY": "pk-lf-prueba",
            "LANGFUSE_SECRET_KEY": "sk-lf-prueba",
            "LANGFUSE_BASE_URL": "http://127.0.0.1:9",
        }
    )
    assert isinstance(trazas, Trazas)
    from langfuse.langchain import CallbackHandler

    assert isinstance(trazas.manejador, CallbackHandler)
    trazas.cerrar()


def test_las_trazas_tapan_las_tarjetas_en_cualquier_parte() -> None:
    datos = {
        "messages": [{"content": "pago con 4111 1111 1111 1111"}],
        "n": 3,
        "otros": ("5500-0000-0000-0004",),
    }
    tapado = tapar_tarjetas(data=datos)
    texto = json.dumps(tapado)
    assert "4111" not in texto and "5500-0000" not in texto
    assert tapado["n"] == 3
