"""Rutas del chat, el carrito, los avisos y el panel del operador, con el guardado en Postgres."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.callbacks import BaseCallbackHandler

from asistente.app import crear_app
from asistente.modelo import ModeloDelChat
from asistente.recursos import abrir_recursos
from asistente.trazas import Trazas
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada, conninfo_de_prueba
from tests.modelo_simulado import ModeloGuionado, llamar, responder, ultimo_json
from tienda import carrito

pytestmark = pytest.mark.postgres

HOY = date(2026, 12, 9)


def _app(modelo: ModeloGuionado | None) -> TestClient:
    conninfo = base_de_prueba_cargada()
    app = crear_app(
        lambda: abrir_recursos(conninfo, EmbeddingsDePrueba(), None, HOY),
        lambda: None if modelo is None else ModeloDelChat(modelo, "claude-haiku-5-5", True),
    )
    return TestClient(app)


@pytest.fixture
def modelo() -> ModeloGuionado:
    return ModeloGuionado()


@pytest.fixture
def cliente(modelo: ModeloGuionado) -> Iterator[TestClient]:
    with _app(modelo) as cliente:
        yield cliente


def entrar(cliente: TestClient, usuario: str) -> None:
    respuesta = cliente.post("/sesion", json={"usuario": usuario, "clave": "casa-corriente"})
    assert respuesta.status_code == 200 and respuesta.json()["chat_habilitado"]


def eventos(respuesta_sse: str) -> list[tuple[str, dict]]:
    lista = []
    for bloque in respuesta_sse.strip().split("\n\n"):
        nombre, datos = bloque.split("\n", 1)
        lista.append((nombre.removeprefix("event: "), json.loads(datos.removeprefix("data: "))))
    return lista


def test_sesion_y_rutas_que_la_piden(cliente: TestClient) -> None:
    assert cliente.post("/mensajes", json={"texto": "hola"}).status_code == 401
    assert cliente.get("/carrito").status_code == 401
    malo = cliente.post("/sesion", json={"usuario": "tomas", "clave": "otra"})
    assert malo.status_code == 401
    entrar(cliente, "tomas")
    assert cliente.get("/carrito").json() == {
        "lineas": [],
        "total": "$ 0",
        "avisos": [],
        "importe": 0,
    }
    assert cliente.delete("/sesion").status_code == 204
    assert cliente.get("/carrito").status_code == 401


def test_mensaje_con_respuesta_por_partes(cliente: TestClient, modelo: ModeloGuionado) -> None:
    # (42)
    entrar(cliente, "tomas")
    modelo.guion.extend(
        [llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad=2), responder("Agregué dos.")]
    )
    respuesta = cliente.post("/mensajes", json={"texto": "agregá dos cables"})
    assert respuesta.headers["content-type"].startswith("text/event-stream")
    lista = eventos(respuesta.text)
    assert [n for n, _ in lista if n == "texto"] == ["texto", "texto"]
    assert lista[-1] == ("fin", {})
    [carrito] = [d for n, d in lista if n == "carrito"]
    assert carrito == cliente.get("/carrito").json()  # (3) el panel muestra el mismo total
    assert carrito["lineas"][0]["cantidad"] == 2


def test_limite_de_mensajes(cliente: TestClient, modelo: ModeloGuionado) -> None:  # (28)
    entrar(cliente, "tomas")
    cliente.app.state.chat.limite.por_minuto = 1  # type: ignore[attr-defined]
    modelo.guion.append(responder("Hola."))
    assert cliente.post("/mensajes", json={"texto": "hola"}).status_code == 200
    respuesta = cliente.post("/mensajes", json={"texto": "hola otra vez"})
    assert respuesta.status_code == 429
    assert "límite" in respuesta.json()["detail"]
    assert len(modelo.vistos) == 1


def test_un_error_a_mitad_de_la_respuesta_llega_como_evento(
    cliente: TestClient, modelo: ModeloGuionado
) -> None:
    entrar(cliente, "tomas")
    chat = cliente.app.state.chat  # type: ignore[attr-defined]

    def turno_que_falla(*_: object) -> Iterator[tuple[str, dict]]:
        yield "texto", {"texto": "Empiezo"}
        raise RuntimeError("se rompió el estado")

    chat.turno = turno_que_falla
    lista = eventos(cliente.post("/mensajes", json={"texto": "hola"}).text)
    assert [n for n, _ in lista] == ["texto", "error", "fin"]
    assert "se rompió" not in lista[1][1]["texto"]


def test_mensaje_vacio_y_sesion_vencida_se_explican(cliente: TestClient) -> None:
    vencida = cliente.post("/mensajes", json={"texto": "hola"})
    assert "Elige un cliente" in vencida.json()["detail"]
    entrar(cliente, "tomas")
    vacio = cliente.post("/mensajes", json={"texto": ""})
    assert vacio.status_code == 422 and vacio.json()["detail"] == "El mensaje está vacío."


def test_sin_credencial_el_chat_queda_deshabilitado_y_el_carrito_no() -> None:
    with _app(None) as cliente:
        respuesta = cliente.post("/sesion", json={"usuario": "tomas", "clave": "casa-corriente"})
        assert respuesta.json()["chat_habilitado"] is False
        deshabilitado = cliente.post("/mensajes", json={"texto": "hola"})
        assert deshabilitado.status_code == 503 and ".env" in deshabilitado.json()["detail"]
        assert cliente.get("/carrito").status_code == 200


def test_panel_del_operador_y_aviso_en_el_chat(cliente: TestClient, modelo: ModeloGuionado) -> None:
    # (17, 18, 19, 36, 37)
    entrar(cliente, "lucia")
    modelo.guion.extend(
        [
            llamar("pasar_a_postventa", motivo="devolución"),
            llamar("proponer_devolucion", numero_pedido="P-10388", sku="CC-CAF-003"),
            responder("¿Confirmás?"),
        ]
    )
    cliente.post("/mensajes", json={"texto": "Quiero devolver la cafetera."})
    modelo.guion.extend(
        [
            lambda m: llamar(
                "confirmar_devolucion",
                propuesta_id=ultimo_json(m, "proponer_devolucion")["propuesta_id"],
            ),
            responder("Quedó pendiente."),
        ]
    )
    cliente.post("/mensajes", json={"texto": "Sí."})
    [solicitud] = cliente.get("/operador/solicitudes").json()
    assert (solicitud["estado"], solicitud["monto"], solicitud["dias_desde_entrega"]) == (
        "pendiente", 154999, 5,
    )  # fmt: skip
    assert solicitud["dentro_del_plazo"] and solicitud["estado_pedido"] == "entregado"
    assert cliente.get("/avisos").json() == []

    ruta = f"/operador/solicitudes/{solicitud['id']}"
    assert cliente.post(ruta, json={"decision": "rechazada"}).status_code == 422
    assert cliente.post(ruta, json={"decision": "rechazada", "motivo": " "}).status_code == 422
    assert cliente.get("/operador/solicitudes").json()[0]["estado"] == "pendiente"

    aprobada = cliente.post(ruta, json={"decision": "aprobada"})
    assert aprobada.status_code == 200
    [aviso] = cliente.get("/avisos").json()
    assert aviso["texto"] == aprobada.json()["aviso"]
    assert cliente.get("/avisos").json() == []
    assert cliente.post(ruta, json={"decision": "aprobada"}).status_code == 409
    assert (
        cliente.post("/operador/solicitudes/999", json={"decision": "aprobada"}).status_code == 404
    )


def test_la_espera_de_aprobacion_sobrevive_a_un_reinicio(modelo: ModeloGuionado) -> None:
    with _app(modelo) as cliente:
        entrar(cliente, "lucia")
        modelo.guion.extend(
            [
                llamar("pasar_a_postventa", motivo="devolución"),
                llamar("proponer_devolucion", numero_pedido="P-10388", sku="CC-CAF-003"),
                responder("¿Confirmás?"),
                lambda m: llamar(
                    "confirmar_devolucion",
                    propuesta_id=ultimo_json(m, "proponer_devolucion")["propuesta_id"],
                ),
                responder("Quedó pendiente."),
            ]
        )
        cliente.post("/mensajes", json={"texto": "Quiero devolver la cafetera."})
        cliente.post("/mensajes", json={"texto": "Sí."})
        [solicitud] = cliente.get("/operador/solicitudes").json()
    # Otra aplicación sobre la misma base, sin borrarla: el hilo sigue esperando.
    app = crear_app(
        lambda: abrir_recursos(conninfo_de_prueba(), EmbeddingsDePrueba(), None, HOY),
        lambda: None,
    )
    with TestClient(app) as otro:
        ruta = f"/operador/solicitudes/{solicitud['id']}"
        respuesta = otro.post(ruta, json={"decision": "rechazada", "motivo": "Tiene golpes"})
        assert respuesta.status_code == 200
        assert respuesta.json()["aviso"].endswith("Motivo: Tiene golpes")


def test_paginas_y_archivos_estaticos(cliente: TestClient) -> None:
    for ruta, titulo in (
        ("/", "Chat del cliente de Casa Corriente"),
        ("/operador", "Panel del operador de Casa Corriente"),
    ):
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 200 and f"<title>{titulo}</title>" in respuesta.text
    for archivo in ("app.css", "tokens.css", "consola.js", "fuentes/Geist-Regular.woff2"):
        assert cliente.get(f"/estaticos/{archivo}").status_code == 200


def test_clientes_de_prueba_y_sesion_actual(cliente: TestClient) -> None:
    clientes = cliente.get("/clientes-de-prueba").json()
    assert [c["usuario"] for c in clientes] == ["tomas", "sofia", "lucia", "martin"]
    assert all(c["descripcion"] and c["sugerencias"] for c in clientes)
    assert cliente.get("/sesion").status_code == 401
    entrar(cliente, "lucia")
    assert cliente.get("/sesion").json() == {
        "usuario": "lucia", "nombre": "Lucía", "chat_habilitado": True,
    }  # fmt: skip


def test_la_conversacion_se_recupera_al_volver(cliente: TestClient, modelo: ModeloGuionado) -> None:
    assert cliente.get("/conversacion").status_code == 401
    entrar(cliente, "tomas")
    assert cliente.get("/conversacion").json() == []
    modelo.guion.extend([llamar("ver_carrito"), responder("Tu carrito está vacío.")])
    cliente.post("/mensajes", json={"texto": "¿Qué tengo en el carrito?"})
    assert cliente.get("/conversacion").json() == [
        {"rol": "cliente", "texto": "¿Qué tengo en el carrito?"},
        {"rol": "asistente", "texto": "Tu carrito está vacío."},
    ]


def test_quitar_desde_el_panel_y_finalizar_la_compra(cliente: TestClient) -> None:
    assert cliente.delete("/carrito/CC-ACC-003").status_code == 401
    assert cliente.post("/compras", json={"total": 0}).status_code == 401
    entrar(cliente, "tomas")
    vacio = cliente.post("/compras", json={"total": 0})
    assert vacio.status_code == 409
    assert vacio.json()["detail"] == "El carrito está vacío. No hay nada para comprar."

    with cliente.app.state.recursos.pool.connection() as con:  # type: ignore[attr-defined]
        tomas = con.execute("SELECT id FROM clientes WHERE usuario = 'tomas'").fetchone()[0]
        carrito.agregar(con, tomas, "CC-ACC-003", 2)
        carrito.agregar(con, tomas, "CC-COC-007")

    sin_el_cable = cliente.delete("/carrito/cc-acc-003")
    assert sin_el_cable.status_code == 200
    assert [linea["sku"] for linea in sin_el_cable.json()["lineas"]] == ["CC-COC-007"]
    otra_vez = cliente.delete("/carrito/CC-ACC-003")
    assert otra_vez.status_code == 404
    assert otra_vez.json()["detail"] == "Ese producto ya no estaba en el carrito."

    importe = sin_el_cable.json()["importe"]
    distinto = cliente.post("/compras", json={"total": importe - 1})
    assert distinto.status_code == 409
    assert distinto.json()["detail"].startswith("El total cambió de")
    assert distinto.json()["carrito"]["importe"] == importe

    compra = cliente.post("/compras", json={"total": importe})
    assert compra.status_code == 200
    datos = compra.json()
    assert datos["numero"] == "P-10403" and datos["unidades"] == 1
    assert datos["carrito"]["lineas"] == [] and cliente.get("/carrito").json()["importe"] == 0

    negativo = cliente.post("/compras", json={"total": -5})
    assert negativo.status_code == 422


def test_el_operador_despacha_y_entrega_desde_el_panel(cliente: TestClient) -> None:
    [martin] = [p for p in cliente.get("/operador/pedidos").json() if p["cliente"] == "Martín"]
    assert martin["estado"] == "en_camino" and martin["productos"] and martin["total"] > 0
    numero = martin["numero"]
    ruta = f"/operador/pedidos/{numero}"
    viejo = cliente.post(ruta, json={"desde": "preparando"})
    assert viejo.status_code == 409 and "ya cambió" in viejo.json()["detail"]
    assert cliente.post(ruta, json={"desde": "entregado"}).status_code == 422
    assert cliente.post("/operador/pedidos/P-99999", json={"desde": "en_camino"}).status_code == 404

    hecho = cliente.post(ruta, json={"desde": "en_camino"})
    assert hecho.status_code == 200 and "fue entregado" in hecho.json()["aviso"]
    assert numero not in {p["numero"] for p in cliente.get("/operador/pedidos").json()}
    entrar(cliente, "martin")
    assert [a["texto"] for a in cliente.get("/avisos").json()] == [hecho.json()["aviso"]]


class _ClienteDeTrazas:
    cerrado = False

    def shutdown(self) -> None:
        self.cerrado = True


class _Manejador(BaseCallbackHandler):
    turnos = 0

    def on_chain_start(self, *args: Any, parent_run_id: Any = None, **kwargs: Any) -> None:
        if parent_run_id is None:
            self.turnos += 1


def test_con_trazas_cada_turno_se_envia_y_se_cierran_al_apagar(modelo: ModeloGuionado) -> None:
    conninfo = base_de_prueba_cargada()
    manejador, cliente_de_trazas = _Manejador(), _ClienteDeTrazas()
    app = crear_app(
        lambda: abrir_recursos(conninfo, EmbeddingsDePrueba(), None, HOY),
        lambda: ModeloDelChat(modelo, "claude-haiku-5-5", True),
        lambda: Trazas(manejador, cliente_de_trazas),
    )
    with TestClient(app) as cliente:
        entrar(cliente, "tomas")
        modelo.guion.append(responder("Hola."))
        assert cliente.post("/mensajes", json={"texto": "hola"}).status_code == 200
        assert manejador.turnos == 1 and not cliente_de_trazas.cerrado
    assert cliente_de_trazas.cerrado
