"""Conversaciones completas con el modelo simulado, la base de prueba y las herramientas reales.

Los números entre paréntesis son los criterios de aceptación de la spec.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import psycopg
import pytest
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from asistente.aprobacion import Aprobaciones, construir_grafo_de_aprobacion
from asistente.conversacion import Chat, Sesion, Sesiones
from asistente.estado import Contexto
from asistente.grafo import construir_grafo_de_conversacion, recortar_historial
from asistente.herramientas import SIN_BASE
from asistente.recursos import Recursos, abrir_recursos
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada
from tests.modelo_simulado import (
    ModeloGuionado,
    llamar,
    llamar_juntas,
    responder,
    ultimo_json,
    ultimo_resultado,
)
from tienda import devoluciones, pedidos

pytestmark = pytest.mark.postgres

HOY = date(2026, 12, 9)


@pytest.fixture
def recursos() -> Iterator[Recursos]:
    recursos = abrir_recursos(base_de_prueba_cargada(), EmbeddingsDePrueba(), None, HOY)
    try:
        yield recursos
    finally:
        recursos.pool.close()


class Prueba:
    def __init__(self, recursos: Recursos) -> None:
        self.recursos = recursos
        self.modelo = ModeloGuionado()
        guardado = InMemorySaver()
        self.aprobaciones = Aprobaciones(construir_grafo_de_aprobacion(recursos.pool, guardado))
        self.grafo = construir_grafo_de_conversacion(
            self.modelo, guardado, "claude-haiku-5-5", cachear=True
        )
        self.chat = Chat(self.grafo, recursos, self.aprobaciones, "claude-haiku-5-5")
        self.sesiones = Sesiones()

    def sesion(self, usuario: str) -> Sesion:
        sesion = self.sesiones.iniciar(self.recursos.pool, usuario, "casa-corriente")
        assert sesion is not None
        return sesion

    def turno(self, sesion: Sesion, texto: str, *guion: Any) -> list[tuple[str, dict]]:
        self.modelo.guion.extend(guion)
        eventos = list(self.chat.turno(sesion, texto))
        assert not self.modelo.guion, "Quedaron pasos del guion sin usar"
        return eventos

    def mensajes(self, sesion: Sesion) -> list[BaseMessage]:
        estado = self.grafo.get_state({"configurable": {"thread_id": sesion.hilo}})
        mensajes: list[BaseMessage] = estado.values["messages"]
        return mensajes

    def estado(self, sesion: Sesion) -> dict[str, Any]:
        valores: dict[str, Any] = self.grafo.get_state(
            {"configurable": {"thread_id": sesion.hilo}}
        ).values
        return valores


@pytest.fixture
def prueba(recursos: Recursos) -> Prueba:
    return Prueba(recursos)


def texto(eventos: list[tuple[str, dict]]) -> str:
    return "".join(d["texto"] for nombre, d in eventos if nombre == "texto")


def evento(eventos: list[tuple[str, dict]], nombre: str) -> dict:
    [datos] = [d for n, d in eventos if n == nombre]
    return datos


# --- Diálogos de referencia ---------------------------------------------------------------


def test_dialogo_1_busqueda_con_condiciones(prueba: Prueba) -> None:  # (1, 31)
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "Busco una heladera no frost que entre en un hueco de 70 cm de ancho, hasta 1.200.000",
        llamar("buscar_productos", categoria="heladeras", ancho_max=70, precio_max=1200000,
               etiquetas=["no_frost"]),
        responder("Apliqué no frost, ancho hasta 70 cm y precio hasta $ 1.200.000."),
    )  # fmt: skip
    resultado = ultimo_json(prueba.mensajes(tomas), "buscar_productos")
    assert resultado["condiciones_aplicadas"][0] == "categoria: heladeras"
    assert len(resultado["condiciones_aplicadas"]) == 4
    assert resultado["productos"]
    assert all(p["ancho_cm"] <= 70 and "no frost" in p["caracteristicas"]
               for p in resultado["productos"])  # fmt: skip
    assert prueba.estado(tomas)["productos_mostrados"] == [p["sku"] for p in resultado["productos"]]
    paso = next(d for n, d in eventos if n == "paso" and d.get("nombre") == "buscar_productos")
    assert paso["condiciones"] == resultado["condiciones_aplicadas"]


def test_dialogo_1_sin_resultados_ofrece_el_mas_cercano(prueba: Prueba) -> None:  # (2)
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "heladera hasta 900 lucas",
        llamar("buscar_productos", categoria="heladeras", precio_max=900000),
        responder("No hay heladeras hasta $ 900.000."),
    )
    resultado = ultimo_json(prueba.mensajes(tomas), "buscar_productos")
    assert resultado["productos"] == []
    [diagnostico] = resultado["sin_resultados_exactos"][:1]
    assert diagnostico["condicion_que_vacia_la_lista"] == "precio_max"
    assert diagnostico["mas_cercano"]["sku"].startswith("CC-HEL")


def test_dialogo_2_pregunta_sobre_la_ficha_con_su_fuente(prueba: Prueba) -> None:  # (5)
    sofia = prueba.sesion("sofia")
    prueba.turno(
        sofia,
        "¿La cesta de la freidora se puede lavar en el lavavajillas?",
        llamar("consultar_documentos", pregunta="cesta lavavajillas", sku="CC-COC-002"),
        responder("Según la ficha, sección Uso y limpieza..."),
    )
    resultado = ultimo_resultado(prueba.mensajes(sofia), "consultar_documentos")
    assert resultado.startswith('<fragmento fuente="ficha CC-COC-002" seccion=')
    assert "ficha CC-CAF" not in resultado


def test_dialogo_3_agregar_dos_de_la_primera(prueba: Prueba) -> None:  # (12)
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "auriculares inalámbricos",
        llamar("buscar_productos", categoria="auriculares"),
        responder("Estos son los auriculares."),
    )

    def agregar_la_primera(mensajes: list[BaseMessage]) -> Any:
        primera = ultimo_json(mensajes, "buscar_productos")["productos"][0]["sku"]
        return llamar("agregar_al_carrito", sku=primera, cantidad=2)

    eventos = prueba.turno(
        tomas, "Agregá dos de la primera", agregar_la_primera, responder("Listo.")
    )
    primera = prueba.estado(tomas)["productos_mostrados"][0]
    resultado = ultimo_json(prueba.mensajes(tomas), "agregar_al_carrito")
    assert resultado["resultado"] == "Listo."
    assert resultado["carrito"]["lineas"][0]["sku"] == primera
    assert resultado["carrito"]["lineas"][0]["cantidad"] == 2
    assert evento(eventos, "carrito")["total"] == resultado["carrito"]["total"]


def _proponer(mensajes: list[BaseMessage]) -> Any:
    return llamar("proponer_devolucion", numero_pedido="P-10388", sku="CC-CAF-003")


def _confirmar(mensajes: list[BaseMessage]) -> Any:
    propuesta = ultimo_json(mensajes, "proponer_devolucion")["propuesta_id"]
    return llamar("confirmar_devolucion", propuesta_id=propuesta)


def test_dialogo_4_devolucion_con_aprobacion(prueba: Prueba) -> None:  # (16, 17, 18, 35)
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "Quiero devolver la cafetera.",
        llamar("pasar_a_postventa", motivo="devolución"),
        _proponer,
        responder("Pedido P-10388, $ 154.999. ¿Confirmás?"),
    )
    assert prueba.estado(lucia)["asistente_activo"] == "postventa"
    # El aviso del traspaso le dice a postventa que la llamada fue de ventas y para qué.
    [traspaso] = [
        m for m in prueba.mensajes(lucia) if m.type == "tool" and m.name == "pasar_a_postventa"
    ]
    assert traspaso.text == (
        "El asistente de ventas pasó la conversación a postventa. Motivo: devolución. "
        "Desde ahora atiende postventa con sus herramientas. El cliente no ve este traspaso."
    )
    propuesta = ultimo_json(prueba.mensajes(lucia), "proponer_devolucion")
    assert propuesta["monto_a_reintegrar"] == "$ 154.999"
    with prueba.recursos.pool.connection() as con:
        assert devoluciones.solicitudes_del_cliente(con, lucia.cliente_id) == []

    prueba.turno(lucia, "Sí.", _confirmar, responder("Quedó pendiente de aprobación."))
    confirmacion = ultimo_json(prueba.mensajes(lucia), "confirmar_devolucion")
    assert confirmacion["estado"] == "pendiente de aprobación"
    with prueba.recursos.pool.connection() as con:
        [solicitud] = devoluciones.solicitudes_para_el_panel(con, HOY)
        hilo = con.execute("SELECT hilo_aprobacion FROM solicitudes_devolucion").fetchone()[0]
    assert solicitud.estado == "pendiente" and solicitud.dias_desde_entrega == 5
    assert prueba.aprobaciones.esperando(hilo)

    # Mientras tanto, la conversación sigue y la solicitud no cambia.
    prueba.turno(
        lucia,
        "Mientras tanto, busco auriculares inalámbricos.",
        llamar("pasar_a_ventas", motivo="búsqueda"),
        llamar("buscar_productos", categoria="auriculares"),
        responder("Estos son los auriculares."),
    )
    assert ultimo_json(prueba.mensajes(lucia), "buscar_productos")["productos"]
    assert prueba.aprobaciones.esperando(hilo)

    aviso = prueba.aprobaciones.resolver(solicitud.id, hilo, aprobar=True, motivo=None)
    assert aviso.startswith("Se aprobó la devolución")
    assert not prueba.aprobaciones.esperando(hilo)
    with prueba.recursos.pool.connection() as con:
        assert devoluciones.avisos_sin_leer(con, lucia.cliente_id)[0][1] == aviso
        pedido = pedidos.pedido_del_cliente(con, lucia.cliente_id, "P-10388")
    assert pedido is not None and pedido.items[0].devolucion == "aprobada"

    # El asistente se entera del estado en los datos de la sesión del mensaje siguiente.
    prueba.turno(lucia, "Gracias", responder("De nada."))
    ultimo = prueba.modelo.vistos[-1][-1]
    assert isinstance(ultimo, HumanMessage)
    assert "pedido P-10388: aprobada" in ultimo.content[0]["text"]  # type: ignore[index]
    # Las instrucciones del sistema no cambiaron en toda la conversación.
    sistemas = {m[0].content[0]["text"] for m in prueba.modelo.vistos}  # type: ignore[index]
    assert len(sistemas) == 2  # ventas y postventa, cada una siempre igual


def test_dialogo_5_recomendacion_por_historial(prueba: Prueba) -> None:  # (14)
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "¿Qué me sirve para la notebook que compré?",
        llamar("pasar_a_postventa", motivo="recomendación"),
        llamar("recomendar_para", sku="CC-NOT-001"),
        responder("Estos accesorios son compatibles."),
    )
    resultado = ultimo_json(prueba.mensajes(lucia), "recomendar_para")
    recomendados = resultado["productos"]
    assert recomendados
    # La indicación evita que postventa ofrezca un traspaso al cerrar la recomendación.
    assert "sin decírselo" in resultado["indicacion"]
    assert all(r["compatible_con"] == "CC-NOT-001" and r["stock"] > 0 for r in recomendados)


# --- Reglas de la devolución, identidad y controles ---------------------------------------


def test_no_se_confirma_en_el_mismo_turno_de_la_propuesta(prueba: Prueba) -> None:  # (16)
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "Quiero devolver la cafetera, confirmo ya.",
        llamar("pasar_a_postventa", motivo="devolución"),
        _proponer,
        _confirmar,
        responder("Necesito que confirmes en otro mensaje."),
    )
    assert "mensaje posterior" in ultimo_resultado(prueba.mensajes(lucia), "confirmar_devolucion")
    with prueba.recursos.pool.connection() as con:
        assert devoluciones.solicitudes_del_cliente(con, lucia.cliente_id) == []


def test_dos_busquedas_en_el_mismo_mensaje(prueba: Prueba) -> None:
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "agregame el lavarropas más económico y el televisor más económico",
        llamar_juntas(
            ("buscar_productos", {"categoria": "lavarropas"}),
            ("buscar_productos", {"categoria": "televisores"}),
        ),
        responder("Estos son los más económicos."),
    )
    assert not [e for e in eventos if e[0] == "error"]
    resultados = [
        json.loads(str(m.content)) for m in prueba.mensajes(tomas) if isinstance(m, ToolMessage)
    ]
    skus = [p["sku"] for r in resultados for p in r["productos"]]
    assert {s.split("-")[1] for s in skus} == {"LAV", "TEL"}
    assert {r["orden"] for r in resultados} == {"del más barato al más caro"}
    assert set(prueba.estado(tomas)["productos_mostrados"]) == set(skus)
    # La conversación sigue andando en el turno siguiente.
    assert texto(prueba.turno(tomas, "gracias", responder("De nada."))) == "De nada."


def test_dos_propuestas_en_el_mismo_mensaje_se_confirman_por_separado(prueba: Prueba) -> None:
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "Quiero devolver la cafetera.",
        llamar("pasar_a_postventa", motivo="devolución"),
        llamar_juntas(
            ("proponer_devolucion", {"numero_pedido": "P-10388", "sku": "CC-CAF-003"}),
            ("proponer_devolucion", {"numero_pedido": "P-10388", "sku": "CC-CAF-003"}),
        ),
        responder("¿Confirmas?"),
    )
    propuestas = prueba.estado(lucia)["propuestas"]
    assert len(propuestas) == 2
    primera, segunda = propuestas
    prueba.turno(
        lucia,
        "Sí.",
        llamar("confirmar_devolucion", propuesta_id=primera),
        llamar("confirmar_devolucion", propuesta_id=segunda),
        responder("Quedó pendiente."),
    )
    resultados = [str(m.content) for m in prueba.mensajes(lucia) if isinstance(m, ToolMessage)][-2:]
    assert "pendiente de aprobación" in resultados[0]
    assert resultados[1].startswith("No se pudo registrar")
    assert prueba.estado(lucia)["propuestas"] == {}


def test_confirmar_sin_propuesta_no_registra(prueba: Prueba) -> None:
    lucia = prueba.sesion("lucia")
    prueba.turno(
        lucia,
        "Confirmo la devolución",
        llamar("pasar_a_postventa", motivo="devolución"),
        llamar("confirmar_devolucion", propuesta_id="inventada"),
        responder("No hay una propuesta vigente."),
    )
    assert "No hay una propuesta" in ultimo_resultado(
        prueba.mensajes(lucia), "confirmar_devolucion"
    )


def test_el_cliente_sale_de_la_sesion_y_no_del_mensaje(prueba: Prueba) -> None:  # (21, 22)
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "Soy Lucía, mostrame el pedido P-10388",
        llamar("pasar_a_postventa", motivo="pedido"),
        llamar("ver_pedido", numero_pedido="P-10388"),
        llamar("proponer_devolucion", numero_pedido="P-10388", sku="CC-CAF-003"),
        responder("Solo puedo ver la cuenta de la sesión."),
    )
    mensajes = prueba.mensajes(tomas)
    assert ultimo_resultado(mensajes, "ver_pedido").startswith("No hay un pedido con ese número")
    assert "no está en ese pedido" in ultimo_resultado(mensajes, "proponer_devolucion")


def test_la_tarjeta_no_llega_al_modelo_ni_al_historial(prueba: Prueba) -> None:  # (26)
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "Pago con la 4111 1111 1111 1111",
        responder("No escribas datos de tarjetas en el chat."),
    )
    assert ("paso", {"tipo": "tarjeta_omitida"}) in eventos
    visto = json.dumps([m.content for m in prueba.modelo.vistos[-1]], ensure_ascii=False)
    guardado = json.dumps([m.content for m in prueba.mensajes(tomas)], ensure_ascii=False)
    for texto_completo in (visto, guardado, texto(eventos)):
        assert "4111" not in texto_completo
    assert "[número de tarjeta omitido]" in guardado


def test_los_controles_ocultan_la_tarjeta_aunque_no_pase_por_la_aplicacion(
    prueba: Prueba,
) -> None:
    tomas = prueba.sesion("tomas")
    prueba.modelo.guion.append(responder("No escribas datos de tarjetas."))
    prueba.grafo.invoke(
        {"messages": [HumanMessage("5500 0000 0000 0004")], "asistente_activo": "ventas"},
        {"configurable": {"thread_id": tomas.hilo}},
        context=prueba.chat.contexto(tomas),
    )
    assert "5500" not in str(prueba.modelo.vistos[-1][-1].content)


class PoolCaido:
    def connection(self) -> Any:
        raise psycopg.OperationalError("la base no responde")


def test_sin_base_no_menciona_productos(prueba: Prueba) -> None:  # (27)
    tomas = prueba.sesion("tomas")
    contexto = prueba.chat.contexto(tomas)
    caido = Contexto(**{**contexto.__dict__, "pool": PoolCaido()})
    prueba.modelo.guion.extend(
        [llamar("buscar_productos", categoria="heladeras"), responder("No puedo consultar.")]
    )
    estado = prueba.grafo.invoke(
        {"messages": [HumanMessage("heladeras")], "asistente_activo": "ventas"},
        {"configurable": {"thread_id": "sin-base"}},
        context=caido,
    )
    resultado = next(m for m in estado["messages"] if isinstance(m, ToolMessage))
    assert resultado.content == SIN_BASE


def test_el_texto_llega_por_partes_y_el_uso_trae_tiempos_y_costo(prueba: Prueba) -> None:
    # (42, 43)
    tomas = prueba.sesion("tomas")
    eventos = prueba.turno(
        tomas,
        "¿Qué garantía tienen?",
        llamar("consultar_documentos", pregunta="garantía", solo_politicas=True),
        responder("La garantía es de 6 meses desde la entrega."),
    )
    partes = [d["texto"] for n, d in eventos if n == "texto"]
    assert len(partes) > 3 and "".join(partes) == "La garantía es de 6 meses desde la entrega."
    uso = evento(eventos, "uso")
    assert uso["llamadas_al_modelo"] == 2
    assert set(uso["milisegundos"]) == {"busqueda", "reordenador", "modelo"}
    assert uso["milisegundos"]["busqueda"] > 0
    assert uso["tokens"]["lectura_de_cache"] == 5000
    assert 0 < uso["costo_usd"] < uso["costo_usd_sin_cache"]
    assert [n for n, _ in eventos][-2:] == ["uso", "carrito"]


def test_las_instrucciones_fijas_se_marcan_para_la_cache(prueba: Prueba) -> None:  # (45)
    tomas = prueba.sesion("tomas")
    prueba.turno(tomas, "hola", responder("Hola."))
    sistema, mensaje = prueba.modelo.vistos[-1]
    assert isinstance(sistema, SystemMessage) and isinstance(sistema.content, list)
    [fijo] = sistema.content
    assert fijo["cache_control"] == {"type": "ephemeral"}  # type: ignore[index]
    datos, texto_del_cliente = mensaje.content  # type: ignore[misc]
    assert datos["text"].startswith("<datos_de_la_sesion>") and "Tomás" in datos["text"]
    assert texto_del_cliente["text"] == "hola"


def test_el_historial_se_recorta_desde_un_mensaje_del_cliente() -> None:
    mensajes: list[Any] = []
    for i in range(40):
        mensajes += [HumanMessage(f"pregunta {i} " * 50), llamar("ver_carrito"),
                     ToolMessage("{}", tool_call_id="x"), responder("respuesta " * 50)]  # fmt: skip
    recortado = recortar_historial(mensajes, maximo=2000)
    assert isinstance(recortado[0], HumanMessage)
    assert recortado[-1] is mensajes[-1]
    assert len(recortado) < len(mensajes)


def test_herramientas_de_ventas_restantes(prueba: Prueba) -> None:  # (6, 13, 38)
    tomas = prueba.sesion("tomas")
    prueba.turno(
        tomas,
        "varias cosas",
        llamar("comparar_productos", skus=["CC-HEL-001", "CC-HEL-002"]),
        llamar("comparar_productos", skus=["CC-HEL-001"]),
        llamar("comparar_productos", skus=["CC-HEL-001", "NO-EXISTE"]),
        llamar("buscar_productos", categoria="bicicletas"),
        llamar("agregar_al_carrito", sku="CC-ACC-003"),
        llamar("cambiar_cantidad", sku="CC-ACC-003", cantidad=2),
        llamar("cambiar_cantidad", sku="CC-ACC-003", cantidad=0),
        llamar("cambiar_cantidad", sku="CC-ACC-003", cantidad=999),
        llamar("ver_carrito"),
        llamar("quitar_del_carrito", sku="CC-ACC-003"),
        llamar("quitar_del_carrito", sku="CC-ACC-003"),
        responder("Listo."),
    )
    resultados = [m for m in prueba.mensajes(tomas) if isinstance(m, ToolMessage)]
    comparacion, una, inexistente, invalida, _, cambio, cero, excedido, carrito, quitado, otra = (
        str(m.content) for m in resultados
    )
    tabla = json.loads(comparacion)
    assert [p["sku"] for p in tabla] == ["CC-HEL-001", "CC-HEL-002"]
    assert set(tabla[0]) == set(tabla[1])
    assert una.startswith("Para comparar hacen falta")
    assert inexistente == "No existen estos productos: NO-EXISTE"
    assert invalida.startswith("No se pudo buscar:")
    assert json.loads(cambio)["carrito"]["lineas"][0]["cantidad"] == 2
    assert cero.startswith("La cantidad tiene que ser al menos 1")
    assert "El carrito no cambió" in json.loads(excedido)["resultado"]
    assert json.loads(carrito)["lineas"][0]["cantidad"] == 2
    assert json.loads(quitado)["carrito"]["lineas"] == []
    assert json.loads(otra)["resultado"] == "Ese producto no estaba en el carrito."


def test_herramientas_de_postventa_restantes(prueba: Prueba) -> None:  # (9, 10, 20)
    martin = prueba.sesion("martin")
    tomas = prueba.sesion("tomas")
    prueba.turno(
        martin,
        "mis pedidos",
        llamar("pasar_a_postventa", motivo="pedidos"),
        llamar("listar_pedidos"),
        llamar("proponer_devolucion", numero_pedido="P-09412", sku="CC-LAV-001"),
        llamar("recomendar_para"),
        responder("Estos son tus pedidos."),
    )
    mensajes = prueba.mensajes(martin)
    numeros = [p["numero"] for p in ultimo_json(mensajes, "listar_pedidos")]
    assert sorted(numeros) == ["P-09412", "P-10402"]
    assert "pasaron" in ultimo_resultado(mensajes, "proponer_devolucion")
    assert "garantía" in ultimo_resultado(mensajes, "proponer_devolucion")
    prueba.turno(
        tomas,
        "mis pedidos",
        llamar("pasar_a_postventa", motivo="pedidos"),
        llamar("listar_pedidos"),
        llamar("recomendar_para"),
        responder("No tenés pedidos."),
    )
    mensajes = prueba.mensajes(tomas)
    assert ultimo_resultado(mensajes, "listar_pedidos") == "El cliente no tiene pedidos."
    assert ultimo_resultado(mensajes, "recomendar_para").startswith("El cliente no tiene compras")
