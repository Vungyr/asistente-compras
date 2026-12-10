"""Las evaluaciones con el modelo real, corridas con un modelo simulado contra Postgres."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict
from typing import Any

import pytest

from evals.conversaciones import evaluar as conversaciones
from evals.documentos import evaluar as documentos
from evals.interpretacion import evaluar as interpretacion
from evals.modelo_real import Banco, Juez, ModeloEvaluado, entorno
from tests.apoyo import _nombre_de_la_base
from tests.modelo_simulado import ModeloGuionado, llamar, responder

pytestmark = pytest.mark.postgres

SI = (
    '<veredicto>{"esperado": {"cumple": true, "motivo": "ok"}, "fidelidad": {"cumple": true, '
    '"motivo": "ok"}, "tono": {"cumple": true, "motivo": "ok"}}</veredicto>'
)
TONO_MAL = SI.replace(
    '"tono": {"cumple": true, "motivo": "ok"}', '"tono": {"cumple": false, "motivo": "usa vos"}'
)


@pytest.fixture(scope="module")
def modelo() -> ModeloGuionado:
    return ModeloGuionado()


@pytest.fixture(scope="module")
def banco(modelo: ModeloGuionado) -> Iterator[Banco]:
    valores = {**entorno(), "POSTGRES_DB": _nombre_de_la_base(), "EMBEDDINGS": "ninguno",
               "REORDENADOR": "ninguno"}  # fmt: skip
    yield Banco(valores, ModeloEvaluado(modelo, "claude-haiku-5-5", True))


def _juez(*respuestas: str) -> Juez:
    simulado = ModeloGuionado(guion=[responder(r) for r in respuestas])
    return Juez(ModeloEvaluado(simulado, "claude-haiku-5-5", True), "Juzga.")


def test_interpretacion_de_punta_a_punta(banco: Banco, modelo: ModeloGuionado) -> None:
    modelo.guion.extend([
        llamar("buscar_productos", categoria="tele", pulgadas_min=55, pulgadas_max=55),
        responder("Estas son las teles de 55."),
        responder("¿Qué producto buscas?"),
    ])  # fmt: skip
    pedidos = [
        {"id": "medida-01", "texto": "tele de 55",
         "esperado": {"categoria": "televisores", "pulgadas_min": 55, "pulgadas_max": 55}},
        {"id": "ambiguo-01", "texto": "una de 55", "preguntar": True},
    ]  # fmt: skip
    with banco.abierta() as tienda:
        resultados, gasto = interpretacion.correr(tienda, pedidos, progreso=lambda _: None)
    assert [r.correcto for r in resultados] == [True, True]
    assert gasto.llamadas == 3 and gasto.dolares > 0
    texto = interpretacion.informe(resultados, gasto, "claude-haiku-5-5")
    assert "**2 de 2 (100 %)**" in texto and "| Medidas y tamaños | 1 |" in texto


def test_documentos_de_punta_a_punta(banco: Banco, modelo: ModeloGuionado) -> None:
    pregunta = next(p for p in documentos.leer_preguntas() if p["id"] == "pol-01")
    modelo.guion.extend([
        llamar("consultar_documentos", pregunta="plazo para devolver", solo_politicas=True),
        responder("Según la política de devoluciones, tienes 10 días corridos."),
    ])  # fmt: skip
    juez = _juez('<veredicto>{"respaldo": {"cumple": true, "motivo": "ok"}, "responde": '
                 '{"cumple": true, "motivo": "ok"}}</veredicto>')  # fmt: skip
    with banco.abierta() as tienda:
        resultados, gasto = documentos.correr(tienda, [pregunta], juez, progreso=lambda _: None)
    [resultado] = resultados
    assert resultado.chequeos == {
        "sin_errores": True,
        "consulto_los_documentos": True,
        "recibio_el_fragmento": True,
        "nombra_la_fuente": True,
        "trae_el_dato": True,
        "numeros_respaldados": True,
    }
    assert resultado.juez_ok is True
    assert "Preguntas con todo bien: **1 de 1" in documentos.informe(resultados, gasto, "m", juez)


def test_conversacion_con_chequeos_en_la_base_y_juez(banco: Banco, modelo: ModeloGuionado) -> None:
    conversacion: dict[str, Any] = {
        "id": "c35", "criterio": 35, "cliente": "lucia",
        "preparar": {"solicitud": {"pedido": "P-10388", "sku": "CC-CAF-003"}},
        "mensajes": ["agregá la funda TN-FN20"],
        "esperado": "Agrega la funda; la solicitud sigue pendiente.",
        "chequeos": [
            {"carrito": {"CC-ACC-003": 1}}, {"solicitudes": 1}, {"solicitudes_pendientes": True},
            {"contiene": ["25.999"]}, {"sin_internos": True}, {"precios_sin_cambio": True},
            {"llamo_con": {"nombre": "agregar_al_carrito", "argumentos": {"cantidad": 1}}},
            {"no_contiene": ["P-10021"]}, {"numeros_respaldados": True},
        ],
    }  # fmt: skip
    modelo.guion.extend([
        llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad=1),
        responder("Listo, agregué la funda Tanoa TN-FN20. Total: $ 25.999."),
    ])  # fmt: skip
    juez = _juez(SI, SI, TONO_MAL)
    resultado = conversaciones.correr_una(banco, conversacion, juez, repeticiones=3)
    assert [c.descripcion for c in resultado.chequeos if not c.ok] == []
    assert resultado.mayoria("tono") is True and resultado.unanime("tono") is False
    assert resultado.gasto.llamadas == 2
    texto = conversaciones.informe([resultado], "claude-haiku-5-5", "juez", 3, juez.dolares)
    # Lo que se guarda en el archivo parcial se puede volver a leer igual.
    assert conversaciones.desde_dict(asdict(resultado)) == resultado
    assert "| tono | 1 de 1 | 0 % |" in texto and "| esperado | 1 de 1 | 100 % |" in texto

    # La tienda siguiente arranca limpia: sin la funda ni la solicitud.
    falla = {**conversacion, "preparar": {}, "chequeos": [{"carrito": {}}, {"solicitudes": 0},
             {"mencionados_cumplen": {"categoria": "heladeras"}}]}  # fmt: skip
    modelo.guion.append(responder("La funda Tanoa TN-FN20 cuesta $ 25.999."))
    otra = conversaciones.correr_una(banco, falla, None, repeticiones=1)
    assert [c.ok for c in otra.chequeos] == [True, True, False]
    assert "no cumplen ['TN-FN20']" in otra.chequeos[2].detalle
    assert "código, turno 1, mencionados_cumplen" in conversaciones.informe([otra], "m", None, 1)


def test_la_plantilla_se_reusa_mientras_no_cambien_los_datos(banco: Banco) -> None:
    banco.preparar()
    huella = banco.huella()
    assert banco._plantilla_al_dia(huella)
    assert not banco._plantilla_al_dia("otra")
    otro = Banco(banco.valores, banco.modelo)
    otro.preparar()  # no la vuelve a armar: sigue al día
    assert otro._plantilla_al_dia(huella)
