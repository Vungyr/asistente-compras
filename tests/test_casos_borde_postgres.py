"""Casos borde del chat, las herramientas, el carrito y las aprobaciones, con la base."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from psycopg_pool import ConnectionPool

from asistente.app import crear_app
from asistente.aprobacion import Aprobaciones, construir_grafo_de_aprobacion
from asistente.conversacion import EN_CURSO, PASOS_POR_MENSAJE
from asistente.grafo import HERRAMIENTA_FALLIDA
from asistente.recursos import Recursos, abrir_recursos
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada
from tests.modelo_simulado import llamar, llamar_juntas, responder, ultimo_resultado
from tests.test_conversacion_postgres import Prueba
from tienda import carrito, devoluciones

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


def _resultados(prueba: Prueba, sesion: Any) -> list[str]:
    return [m.text for m in prueba.mensajes(sesion) if isinstance(m, ToolMessage)]


# --- Costo y concurrencia ----------------------------------------------------------------


def test_un_modelo_en_bucle_se_corta_con_un_tope_de_pasos(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.modelo.guion.extend(llamar("ver_carrito") for _ in range(100))
    eventos = list(prueba.chat.turno(tomas, "mirá el carrito"))
    errores = [d["texto"] for n, d in eventos if n == "error"]
    assert errores and "demasiados pasos" in errores[0]
    llamadas = 100 - len(prueba.modelo.guion)
    assert llamadas <= PASOS_POR_MENSAJE // 2 + 1
    prueba.modelo.guion.clear()


def test_dos_mensajes_a_la_vez_en_la_misma_sesion(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.modelo.guion.append(responder("Hola, ¿qué buscas?"))
    primero = prueba.chat.turno(tomas, "hola")
    next(primero)  # el primer mensaje está a mitad de camino
    segundo = list(prueba.chat.turno(tomas, "¿sigues ahí?"))
    assert segundo == [("error", {"texto": EN_CURSO})]
    list(primero)
    prueba.modelo.guion.append(responder("Sí."))
    assert ("error", {"texto": EN_CURSO}) not in list(prueba.chat.turno(tomas, "¿sigues?"))


def test_la_sesion_vence_por_inactividad(prueba: Prueba) -> None:
    ahora = [1000.0]
    prueba.sesiones.reloj = lambda: ahora[0]
    tomas = prueba.sesion("tomas")
    ahora[0] += 3600
    assert prueba.sesiones.buscar(tomas.id) is tomas
    ahora[0] += prueba.sesiones.vigencia_en_segundos + 1
    assert prueba.sesiones.buscar(tomas.id) is None


# --- Herramientas -------------------------------------------------------------------------


def test_una_herramienta_que_falla_no_corta_la_respuesta(
    prueba: Prueba, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(*_: Any) -> None:
        raise RuntimeError("error inesperado")

    # Solo la herramienta falla; el carrito que el chat manda al final del turno sigue andando.
    monkeypatch.setattr("asistente.herramientas.resumen_de_carrito", falla)
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas, "mi carrito", llamar("ver_carrito"), responder("No pude ver el carrito.")
    )
    assert ultimo_resultado(prueba.mensajes(tomas), "ver_carrito") == HERRAMIENTA_FALLIDA
    assert "No pude ver el carrito." in "".join(d["texto"] for n, d in eventos if n == "texto")


def test_los_argumentos_invalidos_vuelven_al_modelo(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "agregá",
        llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad="muchas"),
        responder("¿Cuántas?"),
    )
    resultado = ultimo_resultado(prueba.mensajes(tomas), "agregar_al_carrito")
    assert resultado != HERRAMIENTA_FALLIDA and "cantidad" in resultado


def test_sku_y_pedido_se_normalizan(prueba: Prueba) -> None:
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "agregá un cable y mirá mi pedido",
        llamar_juntas(
            ("agregar_al_carrito", {"sku": " cc-acc-003 ", "cantidad": 1}),
            ("pasar_a_postventa", {"motivo": "pedido"}),
        ),
        llamar_juntas(
            ("ver_pedido", {"numero_pedido": "10388"}),
            ("proponer_devolucion", {"numero_pedido": "p10388", "sku": "cc-caf-003"}),
        ),
        responder("Listo."),
    )
    mensajes = prueba.mensajes(lucia)
    assert json.loads(ultimo_resultado(mensajes, "agregar_al_carrito"))["resultado"] == "Listo."
    assert json.loads(ultimo_resultado(mensajes, "ver_pedido"))["numero"] == "P-10388"
    propuesta = json.loads(ultimo_resultado(mensajes, "proponer_devolucion"))
    assert propuesta["pedido"] == "P-10388"


def test_agregar_cero_o_menos_no_suma_una_unidad(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "sacá uno",
        llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad=0),
        llamar("agregar_al_carrito", sku="CC-ACC-003", cantidad=-2),
        responder("Para sacar, uso otra herramienta."),
    )
    for resultado in _resultados(prueba, tomas):
        assert resultado.startswith("La cantidad a agregar tiene que ser al menos 1")
    with prueba.recursos.pool.connection() as con:
        assert carrito.ver(con, tomas.cliente_id).lineas == []


def test_mensajes_de_producto_inexistente_segun_la_accion(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "agregá y cambiá",
        llamar("agregar_al_carrito", sku="CC-NADA-000"),
        llamar("cambiar_cantidad", sku="CC-ACC-003", cantidad=2),
        responder("No pude."),
    )
    agregar, cambiar = (json.loads(r)["resultado"] for r in _resultados(prueba, tomas))
    assert agregar == "No existe un producto con ese SKU."
    assert cambiar.startswith("Ese producto no está en el carrito")


def test_comparar_el_mismo_producto_dos_veces(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "compará",
        llamar("comparar_productos", skus=["CC-HEL-001", "cc-hel-001"]),
        responder("Es el mismo."),
    )
    assert _resultados(prueba, tomas) == [
        "Para comparar hacen falta dos o tres productos distintos."
    ]


def test_documentos_con_pregunta_vacia_o_sku_inexistente(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "¿y la garantía?",
        llamar("consultar_documentos", pregunta="  "),
        llamar("consultar_documentos", pregunta="garantía", sku="CC-NADA-000"),
        llamar("consultar_documentos", pregunta="garantía", sku="cc-hel-001"),
        responder("La garantía es de un año."),
    )
    vacia, inexistente, normalizado = _resultados(prueba, tomas)
    assert vacia.startswith("La pregunta está vacía")
    assert inexistente.startswith("No existe un producto con el SKU CC-NADA-000")
    assert normalizado.startswith("<fragmento")


# --- Historial y caché --------------------------------------------------------------------


def test_el_ultimo_mensaje_lleva_la_marca_de_cache_y_lo_guardado_no(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "mi carrito", llamar("ver_carrito"), responder("Vacío."))
    primera, segunda = prueba.modelo.vistos[-2:]
    assert primera[-1].content[-1]["cache_control"] == {"type": "ephemeral"}  # type: ignore[index]
    assert isinstance(segunda[-1], ToolMessage)
    assert segunda[-1].content[-1]["cache_control"] == {"type": "ephemeral"}  # type: ignore[index]
    guardados: list[BaseMessage] = prueba.mensajes(tomas)
    for mensaje in guardados:
        bloques = mensaje.content if isinstance(mensaje.content, list) else []
        assert all("cache_control" not in b for b in bloques if isinstance(b, dict))


# --- Carrito ------------------------------------------------------------------------------


def test_el_carrito_avisa_si_el_stock_bajo_despues_de_agregar(recursos: Recursos) -> None:
    with recursos.pool.connection() as con:
        cliente = con.execute("SELECT id FROM clientes WHERE usuario = 'tomas'").fetchone()[0]
        carrito.agregar(con, cliente, "CC-ACC-003", 2)
        carrito.agregar(con, cliente, "CC-HEL-001", 1)
        con.execute("UPDATE productos SET stock = 1 WHERE sku = 'CC-ACC-003'")
        con.execute("UPDATE productos SET stock = 0 WHERE sku = 'CC-HEL-001'")
        avisos = carrito.ver(con, cliente).avisos
    assert any("quedan 1 unidades y en el carrito hay 2" in a for a in avisos)
    assert any(a.endswith("se quedó sin stock.") for a in avisos)


# --- Aprobaciones -------------------------------------------------------------------------


class _PoolQueFallaUnaVez:
    def __init__(self, pool: ConnectionPool) -> None:
        self.pool = pool
        self.fallas = 1

    def connection(self) -> Any:
        if self.fallas:
            self.fallas -= 1
            raise psycopg.OperationalError("se cayó la base")
        return self.pool.connection()


def test_si_la_base_cae_al_aprobar_se_puede_volver_a_resolver(recursos: Recursos) -> None:
    with recursos.pool.connection() as con:
        cliente = con.execute("SELECT id FROM clientes WHERE usuario = 'lucia'").fetchone()[0]
        solicitud = devoluciones.crear_solicitud(con, cliente, "P-10388", "CC-CAF-003", HOY)
    pool = _PoolQueFallaUnaVez(recursos.pool)
    aprobaciones = Aprobaciones(construir_grafo_de_aprobacion(pool, InMemorySaver()))  # type: ignore[arg-type]
    aprobaciones.iniciar(solicitud.id, solicitud.hilo_aprobacion)
    with pytest.raises(psycopg.OperationalError):
        aprobaciones.resolver(solicitud.id, solicitud.hilo_aprobacion, True, None)
    # El segundo intento registra la decisión nueva, aunque sea distinta de la primera.
    aviso = aprobaciones.resolver(solicitud.id, solicitud.hilo_aprobacion, False, "Está usada")
    assert aviso.endswith("Motivo: Está usada")
    with pytest.raises(devoluciones.SolicitudInvalida, match="ya fue resuelta"):
        aprobaciones.resolver(solicitud.id, solicitud.hilo_aprobacion, True, None)


# --- HTTP ---------------------------------------------------------------------------------


def test_campos_largos_responden_422() -> None:
    app = crear_app(
        lambda: abrir_recursos(base_de_prueba_cargada(), EmbeddingsDePrueba(), None, HOY),
        lambda: None,
    )
    with TestClient(app) as cliente:
        larga = cliente.post("/sesion", json={"usuario": "x" * 101, "clave": "y"})
        assert larga.status_code == 422 and "100" in larga.json()["detail"]
        motivo = cliente.post(
            "/operador/solicitudes/1", json={"decision": "rechazada", "motivo": "m" * 501}
        )
        assert motivo.status_code == 422 and "500" in motivo.json()["detail"]


def test_mensaje_del_modelo_sin_texto_no_rompe_el_recorte() -> None:
    from asistente.grafo import marcar_para_la_cache

    mensajes: list[Any] = [AIMessage("hola")]
    assert marcar_para_la_cache(mensajes) == mensajes
    assert marcar_para_la_cache([]) == []


def test_los_pasos_traen_lo_que_encontro_la_busqueda(prueba: Prueba) -> None:  # (39)
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "heladera silenciosa y la garantía",
        llamar_juntas(
            ("buscar_productos", {"texto": "silenciosa", "categoria": "heladeras"}),
            ("consultar_documentos", {"pregunta": "garantía", "solo_politicas": True}),
        ),
        responder("Estas son."),
    )
    pasos = {d["nombre"]: d for n, d in eventos if n == "paso" and d["tipo"] == "herramienta"}
    busqueda = pasos["buscar_productos"]
    assert busqueda["texto"] == "silenciosa" and busqueda["orden"] == "por relevancia para el texto"
    primero = busqueda["productos"][0]
    assert set(primero) == {"sku", "nombre", "precio", "posiciones", "puntaje"}
    assert primero["precio"].startswith("$ ") and primero["posiciones"]
    documentos = pasos["consultar_documentos"]
    assert documentos["pregunta"] == "garantía" and documentos["solo_politicas"] is True
    fragmento = documentos["fragmentos"][0]
    assert fragmento["texto"] and fragmento["posiciones"] and fragmento["puntaje"] > 0


def test_la_busqueda_sin_resultados_explica_que_condicion_sobra(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "heladera de 10 de ancho",
        llamar("buscar_productos", categoria="heladeras", ancho_max=10),
        responder("No hay."),
    )
    [paso] = [d for n, d in eventos if n == "paso" and d["tipo"] == "herramienta"]
    assert paso["productos"] == []
    assert paso["sin_resultados"][0]["mas_cercano"]


def test_todas_las_herramientas_dejan_su_paso(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "agregá un cable y mostrame el carrito",
        llamar("agregar_al_carrito", sku="cc-acc-003", cantidad=1),
        llamar("ver_carrito"),
        responder("Listo."),
    )
    pasos = [d for n, d in eventos if n == "paso" and d["tipo"] == "herramienta"]
    agregar, ver = pasos
    assert agregar["nombre"] == "agregar_al_carrito"
    assert agregar["argumentos"] == {"sku": "cc-acc-003", "cantidad": 1}
    assert agregar["resultado"] == "Listo."
    assert ver == {
        "tipo": "herramienta",
        "nombre": "ver_carrito",
        "argumentos": {},
        "resultado": None,
    }


def test_el_codigo_del_modelo_sirve_como_sku(prueba: Prueba) -> None:
    # El modelo pasaba "ON-CF300N" (el modelo del producto) donde va el SKU y el carrito
    # respondía que no existía.
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "agregá la cafetera Ondara ON-CF300N",
        llamar("agregar_al_carrito", sku="on-cf300n", cantidad=1),
        llamar("comparar_productos", skus=["ON-CF300N", "CC-CAF-004"]),
        responder("Listo."),
    )
    with prueba.recursos.pool.connection() as con:
        assert [linea.sku for linea in carrito.ver(con, tomas.cliente_id).lineas] == ["CC-CAF-001"]
    comparacion = json.loads(ultimo_resultado(prueba.mensajes(tomas), "comparar_productos"))
    assert {p["sku"] for p in comparacion} == {"CC-CAF-001", "CC-CAF-004"}
