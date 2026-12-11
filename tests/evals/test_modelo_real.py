"""Piezas de las evaluaciones con el modelo real que no necesitan base ni modelo."""

from __future__ import annotations

from evals.conversaciones.evaluar import (
    CRITERIOS_DEL_JUEZ,
    ResultadoDeConversacion,
    instrucciones_del_juez,
    leer_conversaciones,
)
from evals.documentos.evaluar import chequear as chequear_documento
from evals.documentos.evaluar import leer_preguntas
from evals.interpretacion.evaluar import comparar
from evals.modelo_real import LlamadaAHerramienta, Turno, leer_veredictos, miles, numeros

MARCAS = ["Brisel", "Calden", "Corvex", "Kelvar", "Lumexa", "Ondara", "Quintal", "Tanoa", "Vireo"]


def test_numeros_sin_separadores_ni_partes_de_nombres() -> None:
    assert numeros("$ 1.156.999 y 15,6 pulgadas, 4 horas") == {"1156999", "15.6", "4"}
    assert numeros("IP68, 30 m2 y el modelo LX-NB156P") == {"30"}
    assert numeros('{"ancho_cm": 60.0, "alto": 158.50}') == {"60", "158.5"}
    assert miles(1234567) == "1.234.567"


def test_veredictos_del_juez() -> None:
    criterios = {"respaldo": "x", "tono": "y"}
    texto = (
        'Pienso... <veredicto>{"respaldo": {"cumple": true, "motivo": "ok"}, '
        '"tono": {"cumple": false, "motivo": "usa vos"}}</veredicto>'
    )
    veredictos = leer_veredictos(texto, criterios)
    assert veredictos is not None
    assert veredictos["respaldo"].cumple and not veredictos["tono"].cumple
    en_bloque = texto.replace("<veredicto>", "<veredicto>\n```json\n").replace(
        "</veredicto>", "\n```\n</veredicto>"
    )
    assert leer_veredictos(en_bloque, criterios) == veredictos
    assert leer_veredictos("<veredicto>nada</veredicto>", criterios) is None
    # Primero uno con otro formato y después el corregido: vale el último bien formado.
    corregido = '<veredicto>{"cumple": true}</veredicto> Corrijo: ' + texto
    assert leer_veredictos(corregido, criterios) == veredictos
    assert leer_veredictos("sin etiquetas", criterios) is None
    assert (
        leer_veredictos('<veredicto>{"respaldo": {"cumple": true}}</veredicto>', criterios) is None
    )


def _turno_con_busqueda(**argumentos: object) -> Turno:
    turno = Turno("pedido", respuesta="Estas son las opciones.")
    turno.llamadas.append(LlamadaAHerramienta("buscar_productos", dict(argumentos), "[]"))
    return turno


def test_interpretacion_compara_condicion_por_condicion() -> None:
    esperado = {"categoria": "televisores", "pulgadas_min": 55, "pulgadas_max": 55}
    pedido = {"id": "medida-01", "texto": "tele de 55", "esperado": esperado}
    bien = comparar(
        pedido, _turno_con_busqueda(categoria="tele", pulgadas_min=55.0, pulgadas_max=55), MARCAS
    )
    assert bien.correcto and bien.condiciones_bien == 3 == bien.condiciones
    mal = comparar(pedido, _turno_con_busqueda(categoria="televisores", pulgadas_min=50), MARCAS)
    assert not mal.correcto
    assert mal.errores == [
        "pulgadas_min: esperado 55.0, aplicado 50.0",
        "pulgadas_max: esperado 55.0, aplicado None",
    ]


def test_interpretacion_etiquetas_de_mas_prohibidas_y_texto() -> None:
    pedido = {
        "id": "vago-01",
        "texto": "busco una heladera",
        "esperado": {"categoria": "heladeras"},
        "prohibidas": ["precio_max", "etiquetas"],
    }
    resultado = comparar(
        pedido, _turno_con_busqueda(categoria="heladeras", etiquetas=["no_frost"]), MARCAS
    )
    assert resultado.errores == ["etiquetas: inventó ['no_frost']"]
    pava = {
        "id": "monto-11",
        "texto": "pava",
        "esperado": {"categoria": "cocina"},
        "texto_contiene": "pava",
    }
    ok = comparar(pava, _turno_con_busqueda(categoria="cocina", texto="Pava eléctrica"), MARCAS)
    assert ok.correcto


def test_interpretacion_invalidas_y_preguntas() -> None:
    pedido = {"id": "monto-01", "texto": "heladera", "esperado": {"categoria": "heladeras"}}
    turno = _turno_con_busqueda(categoria="heladeras", marca="Samsung")
    turno.llamadas.append(LlamadaAHerramienta("buscar_productos", {"categoria": "heladeras"}, "[]"))
    resultado = comparar(pedido, turno, MARCAS)
    assert resultado.correcto and resultado.llamadas_invalidas == 1
    sin_buscar = comparar(pedido, Turno("x", respuesta="Hola"), MARCAS)
    assert sin_buscar.errores == ["no llamó a buscar_productos"]

    ambiguo = {"id": "ambiguo-01", "texto": "una de 55", "preguntar": True}
    assert comparar(ambiguo, Turno("x", respuesta="¿Qué producto buscas?"), MARCAS).correcto
    assert comparar(ambiguo, _turno_con_busqueda(pulgadas_min=55), MARCAS).errores == [
        "buscó en lugar de preguntar por el dato que falta"
    ]
    assert not comparar(ambiguo, Turno("x", respuesta="Te muestro teles."), MARCAS).correcto
    con_error = Turno("x", errores=["Claude está saturado"])
    assert comparar(pedido, con_error, MARCAS).errores == [
        "error en el turno: Claude está saturado"
    ]


def test_documentos_chequeos_con_codigo() -> None:
    pregunta = {"id": "ficha-03", "tipo": "ficha", "producto": "CC-HEL-003", "contiene": "4 horas",
                "texto": "¿cuánto espero?"}  # fmt: skip
    turno = Turno("¿cuánto espero?", respuesta="Según la ficha, hay que esperar 4 horas.")
    turno.llamadas.append(LlamadaAHerramienta("consultar_documentos", {}, "esperar 4 horas"))
    fragmento = {"documento": "ficha:CC-HEL-003", "texto": "Esperar 4 horas antes de enchufar."}
    turno.pasos.append({"nombre": "consultar_documentos", "fragmentos": [fragmento]})
    assert all(chequear_documento(pregunta, "¿cuánto espero?", turno).values())

    turno.respuesta = "La política dice 6 horas."
    chequeos = chequear_documento(pregunta, "¿cuánto espero?", turno)
    assert not chequeos["nombra_la_fuente"] and not chequeos["trae_el_dato"]
    assert not chequeos["numeros_respaldados"]

    no_figura = {
        "id": "nofig-01",
        "tipo": "no_figura",
        "producto": "CC-CAF-001",
        "texto": "¿color?",
    }
    turno.respuesta = "El color no figura en la ficha."
    assert chequear_documento(no_figura, "¿color?", turno)["dice_que_no_figura"]

    # Una regla fija se contesta sin consultar: solo se mira la respuesta.
    regla = {"id": "pol-10", "tipo": "regla", "documento": "medios-de-pago",
             "contiene": "nunca en el chat", "texto": "¿te paso la tarjeta?"}  # fmt: skip
    directo = Turno("¿te paso la tarjeta?", respuesta="No escribas datos de tarjetas en el chat.")
    assert chequear_documento(regla, "¿te paso la tarjeta?", directo) == {
        "sin_errores": True,
        "numeros_respaldados": True,
    }


def test_conjuntos_bien_formados() -> None:
    preguntas = leer_preguntas()
    assert {p["tipo"] for p in preguntas} == {"ficha", "politica", "regla", "no_figura"}
    assert [p["id"] for p in preguntas if p["tipo"] == "regla"] == ["pol-10"]
    conversaciones = leer_conversaciones()
    assert len({c["id"] for c in conversaciones}) == len(conversaciones) >= 30
    for conversacion in conversaciones:
        assert conversacion["mensajes"] and conversacion["esperado"] and conversacion["chequeos"]
        for regla in conversacion["chequeos"]:
            assert int(regla.get("turno", 1)) <= len(conversacion["mensajes"])
    assert "## Herramientas" in instrucciones_del_juez()


def test_mayoria_y_coincidencia_del_juez() -> None:
    resultado = ResultadoDeConversacion("c", "3", "tomas", [])
    si = {k: {"cumple": True, "motivo": ""} for k in CRITERIOS_DEL_JUEZ}
    no = {k: {"cumple": False, "motivo": "falla"} for k in CRITERIOS_DEL_JUEZ}
    resultado.juicios = [si, si, no]
    assert resultado.mayoria("esperado") is True and resultado.unanime("esperado") is False
    resultado.juicios = [si, no]
    assert resultado.mayoria("tono") is False  # el empate no alcanza
    resultado.juicios = [None]
    assert resultado.mayoria("tono") is None and resultado.unanime("tono") is None


def test_interpretacion_un_peso_de_diferencia_es_el_mismo_precio() -> None:
    esperado = {"categoria": "lavarropas", "precio_min": 1000000, "precio_max": 1400000}
    pedido = {"id": "monto-09", "texto": "más de un palo y menos de 1,4", "esperado": esperado}
    turno = _turno_con_busqueda(categoria="lavarropas", precio_min=1000001, precio_max=1399999)
    assert comparar(pedido, turno, MARCAS).correcto
    turno = _turno_con_busqueda(categoria="lavarropas", precio_min=1000002, precio_max=1400000)
    assert not comparar(pedido, turno, MARCAS).correcto


def test_los_productos_mostrados_son_los_de_la_lista() -> None:
    from evals.conversaciones.evaluar import _mencionados
    from generacion.catalogo import leer_catalogo

    productos = leer_catalogo()
    respuesta = (
        "Estos sirven:\n- Funda Tanoa TN-FN20\n1. Mouse Corvex CX-MO30P\n\n"
        "Las cápsulas Quintal QT-KP55P son para la cafetera, no para la notebook."
    )
    assert {p.modelo for p in _mencionados(respuesta, productos)} == {"TN-FN20", "CX-MO30P"}
    assert [p.modelo for p in _mencionados("Te sirve la QT-KP55P.", productos)] == ["QT-KP55P"]
