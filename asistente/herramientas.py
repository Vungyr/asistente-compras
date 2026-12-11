"""Herramientas de los asistentes.

Regla de identidad: el cliente sale siempre de `_contexto(runtime).cliente_id`, que viene de la
cookie de sesión. Ninguna herramienta recibe un cliente como argumento, así que el modelo no
puede pedir datos de otro cliente aunque el mensaje lo intente.

Los montos, totales y stock los calcula el dominio (`tienda/`); las herramientas solo los
leen y los devuelven como texto para el modelo.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Callable
from functools import wraps
from typing import Any

import psycopg
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from psycopg_pool import PoolTimeout

from asistente.estado import Contexto, EstadoConversacion, Propuesta
from asistente.registros import en_herramienta, registrar
from busqueda.buscador import HIBRIDA, HIBRIDA_CON_REORDENADOR, Orden, descripcion_del_orden
from busqueda.buscador import buscar_productos as buscar
from busqueda.buscador import consultar_documentos as consultar
from busqueda.filtros import FiltroInvalido, crear_filtros
from busqueda.texto import ETIQUETAS_LEGIBLES
from tienda import carrito, devoluciones, pedidos, recomendaciones
from tienda.carrito import pesos
from tienda.devoluciones import Situacion, SolicitudInvalida

# El contexto va sin tipo en la firma porque las herramientas generan un esquema con
# pydantic y el contexto tiene protocolos que pydantic no sabe validar. Se tipa al leerlo.
Runtime = ToolRuntime[Any, Any]


def _contexto(runtime: Runtime) -> Contexto:
    contexto: Contexto = runtime.context
    return contexto


def _estado(runtime: Runtime) -> EstadoConversacion:
    estado: EstadoConversacion = runtime.state
    return estado


SIN_BASE = (
    "No se pudo consultar la base de datos de la tienda en este momento. Informa al cliente "
    "que no puedes consultar el catálogo ni sus pedidos ahora y no menciones productos, "
    "precios ni pedidos."
)


def normalizar_sku(sku: str) -> str:
    """El modelo a veces copia el SKU en minúsculas o con espacios: "cc-hel-001 "."""
    return sku.strip().upper()


def sku_del_catalogo(con: psycopg.Connection, sku: str) -> str:
    """El SKU tal como está en el catálogo. Si el modelo pasa el código del modelo del
    producto ("ON-CF300N") en lugar del SKU ("CC-CAF-001"), se traduce; si no es ninguno de
    los dos, queda igual y la herramienta dice que no existe."""
    normal = normalizar_sku(sku)
    fila = con.execute(
        "SELECT sku FROM productos WHERE sku = %s OR upper(modelo) = %s ORDER BY sku = %s DESC "
        "LIMIT 1",
        (normal, normal, normal),
    ).fetchone()
    if fila is None:
        registrar(
            logging.WARNING,
            "herramienta.rechazo",
            "El modelo pidió un producto que no existe",
            motivo="sku_inexistente",
            sku=sku,
        )
        return normal
    return str(fila[0])


_NUMERO_DE_PEDIDO = re.compile(r"^P?[\s-]*(\d+)$")


def normalizar_pedido(numero: str) -> str:
    """ "p10388", "10388" y "P-10388" son el mismo pedido."""
    limpio = numero.strip().upper()
    coincidencia = _NUMERO_DE_PEDIDO.match(limpio)
    return f"P-{coincidencia.group(1)}" if coincidencia else limpio


def _a_texto(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False, default=str)


# Estas herramientas mandan su propio paso, con lo que encontraron o registraron.
_CON_PASO_PROPIO = {"buscar_productos", "consultar_documentos", "confirmar_devolucion"}


def _resumen_del_resultado(resultado: Any) -> str | None:
    """Una frase con lo que pasó, para el panel; None si el resultado es una tabla de datos."""
    if isinstance(resultado, Command):
        return None
    texto = str(resultado)
    if texto == SIN_BASE:
        return "La base de datos no respondió."
    try:
        datos = json.loads(texto)
    except ValueError:
        primera = texto.split(". ")[0].rstrip(".")
        return f"{primera[:160]}."
    if isinstance(datos, dict) and isinstance(datos.get("resultado"), str):
        return str(datos["resultado"])
    return None


def _base_caida[**P, R](funcion: Callable[P, R]) -> Callable[P, R | str]:
    """Si la base no responde, la herramienta devuelve un aviso en lugar de fallar. Además
    deja un paso para el panel de la consola con los argumentos y lo que pasó."""

    @wraps(funcion)
    def envoltura(*args: P.args, **kwargs: P.kwargs) -> R | str:
        resultado: R | str
        try:
            with en_herramienta(funcion.__name__):
                resultado = funcion(*args, **kwargs)
        except (psycopg.OperationalError, PoolTimeout) as error:
            registrar(
                logging.WARNING,
                "bd.caida",
                "La base de datos no respondió durante una herramienta",
                herramienta=funcion.__name__,
                tipo=type(error).__name__,
            )
            resultado = SIN_BASE
        runtime = kwargs.get("runtime", args[0] if args else None)
        if funcion.__name__ not in _CON_PASO_PROPIO and isinstance(runtime, ToolRuntime):
            argumentos = {k: v for k, v in kwargs.items() if k != "runtime" and v is not None}
            _escribir(
                runtime, nombre=funcion.__name__, argumentos=argumentos,
                resultado=_resumen_del_resultado(resultado),
            )  # fmt: skip
        return resultado

    return envoltura


def _escribir(runtime: Runtime, **paso: Any) -> None:
    if runtime.stream_writer is not None:
        runtime.stream_writer({"tipo": "herramienta", **paso})


def _con_mensaje(runtime: Runtime, contenido: str, **actualizacion: Any) -> Command[Any]:
    mensaje = ToolMessage(contenido, tool_call_id=runtime.tool_call_id)
    return Command(update={**actualizacion, "messages": [mensaje]})


def resumen_de_carrito(vista: carrito.Carrito) -> dict[str, Any]:
    return {
        "lineas": [
            {
                "sku": linea.sku,
                "producto": linea.nombre,
                "cantidad": linea.cantidad,
                "precio": pesos(linea.precio),
                "subtotal": pesos(linea.subtotal),
            }
            for linea in vista.lineas
        ],
        "total": pesos(vista.total),
        "avisos": vista.avisos,
    }


# --- Ventas -------------------------------------------------------------------------------


@tool(parse_docstring=True)
@_base_caida
def buscar_productos(
    runtime: Runtime,
    texto: str = "",
    categoria: str | None = None,
    marca: str | None = None,
    precio_min: int | None = None,
    precio_max: int | None = None,
    ancho_max: float | None = None,
    alto_max: float | None = None,
    profundidad_max: float | None = None,
    capacidad_min: float | None = None,
    capacidad_max: float | None = None,
    pulgadas_min: float | None = None,
    pulgadas_max: float | None = None,
    ram_min: int | None = None,
    etiquetas: list[str] | None = None,
    orden: Orden = "relevancia",
) -> str | Command[Any]:
    """Busca productos del catálogo que cumplan todas las condiciones. Devuelve hasta tres y
    dice en qué orden vienen; ese orden es exacto y no hace falta verificarlo con otra
    búsqueda.

    Args:
        texto: Lo que describe el cliente y no es una condición, por ejemplo "silenciosa",
            "para espresso" o el nombre de un modelo.
        categoria: heladeras, lavarropas, aires_acondicionados, televisores, notebooks,
            celulares, auriculares, cafeteras, cocina o accesorios. Acepta sinónimos como
            "tele" o "split".
        marca: Marca del producto.
        precio_min: Precio mínimo en pesos.
        precio_max: Precio máximo en pesos. "1,2 palos" es 1200000; "800 lucas" es 800000.
        ancho_max: Ancho máximo en cm. "Que entre en 70 de ancho" es 70.
        alto_max: Alto máximo en cm.
        profundidad_max: Profundidad máxima en cm.
        capacidad_min: Capacidad mínima en la unidad de la categoría (litros, kg,
            frigorías o GB).
        capacidad_max: Capacidad máxima en la misma unidad.
        pulgadas_min: Pulgadas mínimas de pantalla. "Tele de 55" es 55 en mínimo y máximo.
        pulgadas_max: Pulgadas máximas de pantalla.
        ram_min: Memoria RAM mínima en GB, para notebooks.
        etiquetas: Características obligatorias. Valen solo estas: no_frost, freezer_abajo,
            dispenser_agua, inverter, carga_frontal, carga_superior, frio_calor, wifi,
            smart_tv, 4k, qled, oled, hdmi, usb_c, carga_rapida, resistente_agua,
            cancelacion_ruido, inalambrico, espresso, capsulas, filtro,
            molinillo_integrado y apto_lavavajillas. Si el cliente pide una de estas (por
            ejemplo "de cápsulas" o "de carga superior"), va acá y no en texto.
        orden: relevancia, precio_menor o precio_mayor. Para "el más barato" o "el más
            económico" usa precio_menor; para "el más caro" o "el mejor que haya",
            precio_mayor. Sin texto, la relevancia ya ordena del más barato al más caro.
    """
    contexto = _contexto(runtime)
    datos = {
        "categoria": categoria, "marca": marca, "precio_min": precio_min,
        "precio_max": precio_max, "ancho_max": ancho_max, "alto_max": alto_max,
        "profundidad_max": profundidad_max, "capacidad_min": capacidad_min,
        "capacidad_max": capacidad_max, "pulgadas_min": pulgadas_min,
        "pulgadas_max": pulgadas_max, "ram_min": ram_min, "etiquetas": etiquetas,
    }  # fmt: skip
    try:
        filtros = crear_filtros(datos, contexto.marcas)
    except FiltroInvalido as error:
        registrar(
            logging.WARNING,
            "herramienta.rechazo",
            "El modelo armó un filtro de búsqueda inválido",
            motivo="filtro_invalido",
            detalle=str(error),
            filtros={k: v for k, v in datos.items() if v is not None},
        )
        return f"No se pudo buscar: {error}"
    with contexto.pool.connection() as con:
        resultado = buscar(con, texto, filtros, contexto.embeddings, HIBRIDA, limite=3, orden=orden)
    _escribir(
        runtime, nombre="buscar_productos", texto=texto,
        condiciones=resultado.condiciones_aplicadas, orden=descripcion_del_orden(texto, orden),
        milisegundos_busqueda=round(resultado.milisegundos, 1),
        milisegundos_reordenador=round(resultado.milisegundos_reordenador, 1),
        productos=[
            {
                "sku": p.sku, "nombre": p.datos["nombre"], "precio": pesos(p.datos["precio"]),
                "posiciones": p.posiciones, "puntaje": round(p.puntaje, 5),
            }
            for p in resultado.productos
        ],
        sin_resultados=[
            {
                "condicion": d.condicion, "resultados_sin_ella": d.resultados_sin_ella,
                "mas_cercano": None if d.mas_cercano is None else d.mas_cercano["nombre"],
            }
            for d in resultado.diagnostico
        ],
    )  # fmt: skip
    respuesta = {
        "condiciones_aplicadas": resultado.condiciones_aplicadas,
        "orden": descripcion_del_orden(texto, orden),
        "productos": [
            {
                "sku": p.sku,
                "nombre": p.datos["nombre"],
                "precio": pesos(p.datos["precio"]),
                "stock": p.datos["stock"],
                "ancho_cm": p.datos["ancho_cm"],
                "alto_cm": p.datos["alto_cm"],
                "capacidad": p.datos["capacidad"],
                "unidad_capacidad": p.datos["unidad_capacidad"],
                "pulgadas": p.datos["pulgadas"],
                "caracteristicas": [ETIQUETAS_LEGIBLES[e] for e in p.datos["etiquetas"]],
            }
            for p in resultado.productos
        ],
    }
    if resultado.diagnostico:
        respuesta["sin_resultados_exactos"] = [
            {
                "condicion_que_vacia_la_lista": d.condicion,
                "resultados_sin_ella": d.resultados_sin_ella,
                "mas_cercano": None
                if d.mas_cercano is None
                else {
                    "sku": d.mas_cercano["sku"],
                    "nombre": d.mas_cercano["nombre"],
                    "precio": pesos(d.mas_cercano["precio"]),
                },
                "en_que_no_cumple": d.incumplimientos,
            }
            for d in resultado.diagnostico
            if d.resultados_sin_ella
        ][:2]
    return _con_mensaje(
        runtime, _a_texto(respuesta), productos_mostrados=[p.sku for p in resultado.productos]
    )


@tool(parse_docstring=True)
@_base_caida
def consultar_documentos(
    runtime: Runtime, pregunta: str, sku: str | None = None, solo_politicas: bool = False
) -> str:
    """Busca en las fichas técnicas y en las políticas de la tienda los fragmentos que
    responden una pregunta.

    Args:
        pregunta: La pregunta del cliente, en sus palabras.
        sku: SKU del producto, si la pregunta es sobre un producto en particular.
        solo_politicas: True si la pregunta es sobre garantía, devoluciones, envíos o
            medios de pago.
    """
    contexto = _contexto(runtime)
    if not pregunta.strip():
        return "La pregunta está vacía. Pregunta de nuevo con las palabras del cliente."
    with contexto.pool.connection() as con:
        sku = sku_del_catalogo(con, sku) if sku else None
        resultado = consultar(
            con, pregunta, contexto.embeddings, contexto.reordenador,
            HIBRIDA_CON_REORDENADOR, sku=sku, solo_politicas=solo_politicas, limite=4,
        )  # fmt: skip
        existe = (
            sku is None
            or bool(resultado.fragmentos)
            or con.execute("SELECT 1 FROM productos WHERE sku = %s", (sku,)).fetchone() is not None
        )
    _escribir(
        runtime, nombre="consultar_documentos",
        milisegundos_busqueda=round(
            resultado.milisegundos - resultado.milisegundos_reordenador, 1
        ),
        milisegundos_reordenador=round(resultado.milisegundos_reordenador, 1),
        pregunta=pregunta, sku=sku, solo_politicas=solo_politicas,
        fragmentos=[
            {
                "documento": f.documento, "seccion": f.seccion, "texto": f.texto,
                "posiciones": f.posiciones, "puntaje": round(f.puntaje, 5),
                "reordenador": f.puntaje_reordenador,
            }
            for f in resultado.fragmentos
        ],
    )  # fmt: skip
    if not existe:
        return f"No existe un producto con el SKU {sku}. Búscalo con buscar_productos."
    if not resultado.fragmentos:
        return "No se encontraron fragmentos. El dato no figura en las fichas ni en las políticas."
    partes = []
    for f in resultado.fragmentos:
        fuente = f"ficha {f.sku}" if f.sku else f"política {f.politica}"
        partes.append(
            f'<fragmento fuente="{fuente}" seccion="{f.seccion}">\n{f.texto}\n</fragmento>'
        )
    return "\n".join(partes)


@tool(parse_docstring=True)
@_base_caida
def comparar_productos(runtime: Runtime, skus: list[str]) -> str:
    """Devuelve los mismos datos de dos o tres productos para compararlos.

    Args:
        skus: Los SKU de los productos, entre dos y tres.
    """
    with _contexto(runtime).pool.connection() as con:
        skus = list(dict.fromkeys(sku_del_catalogo(con, s) for s in skus))
        if not 2 <= len(skus) <= 3:
            return "Para comparar hacen falta dos o tres productos distintos."
        filas = con.execute(
            "SELECT sku, nombre, precio, stock, ancho_cm, alto_cm, profundidad_cm, peso_kg, "
            "capacidad, unidad_capacidad, pulgadas, potencia_w, clase_energetica, etiquetas, "
            "atributos FROM productos WHERE sku = ANY(%s)",
            (skus,),
        ).fetchall()
    columnas = ("sku", "nombre", "precio", "stock", "ancho_cm", "alto_cm", "profundidad_cm",
                "peso_kg", "capacidad", "unidad_capacidad", "pulgadas", "potencia_w",
                "clase_energetica", "etiquetas", "atributos")  # fmt: skip
    por_sku = {fila[0]: dict(zip(columnas, fila, strict=True)) for fila in filas}
    faltan = [s for s in skus if s not in por_sku]
    if faltan:
        return f"No existen estos productos: {', '.join(faltan)}"
    claves_de_atributos = sorted({k for p in por_sku.values() for k in p["atributos"]})
    tabla = []
    for sku in skus:
        p = por_sku[sku]
        fila = {k: p[k] for k in columnas if k not in ("atributos", "etiquetas")}
        fila["precio"] = pesos(p["precio"])
        fila["caracteristicas"] = [ETIQUETAS_LEGIBLES[e] for e in p["etiquetas"]]
        fila.update({k: p["atributos"].get(k) for k in claves_de_atributos})
        tabla.append(fila)
    return _a_texto(tabla)


@tool
@_base_caida
def ver_carrito(runtime: Runtime) -> str:
    """Muestra el carrito del cliente con el precio vigente de cada producto y el total."""
    with _contexto(runtime).pool.connection() as con:
        return _a_texto(resumen_de_carrito(carrito.ver(con, _contexto(runtime).cliente_id)))


def _resultado_de_carrito(
    agregado: carrito.Agregado,
    vista: carrito.Carrito,
    no_existe: str = "No existe un producto con ese SKU.",
) -> str:
    textos = {
        carrito.ResultadoDeAgregar.AGREGADO: "Listo.",
        carrito.ResultadoDeAgregar.SIN_STOCK: "No hay stock de ese producto. El carrito no cambió.",
        carrito.ResultadoDeAgregar.STOCK_INSUFICIENTE: (
            f"Solo hay {agregado.stock} unidades disponibles y en el carrito hay "
            f"{agregado.cantidad_en_carrito}. El carrito no cambió."
        ),
        carrito.ResultadoDeAgregar.NO_EXISTE: no_existe,
    }
    return _a_texto({"resultado": textos[agregado.resultado], "carrito": resumen_de_carrito(vista)})


@tool(parse_docstring=True)
@_base_caida
def agregar_al_carrito(runtime: Runtime, sku: str, cantidad: int = 1) -> str:
    """Agrega unidades de un producto al carrito, sin superar el stock.

    Args:
        sku: SKU del producto.
        cantidad: Unidades a agregar.
    """
    cliente_id = _contexto(runtime).cliente_id
    if cantidad < 1:
        return (
            "La cantidad a agregar tiene que ser al menos 1. Para bajar la cantidad, usa "
            "cambiar_cantidad; para sacarlo, quitar_del_carrito."
        )
    with _contexto(runtime).pool.connection() as con:
        agregado = carrito.agregar(con, cliente_id, sku_del_catalogo(con, sku), cantidad)
        return _resultado_de_carrito(agregado, carrito.ver(con, cliente_id))


@tool(parse_docstring=True)
@_base_caida
def cambiar_cantidad(runtime: Runtime, sku: str, cantidad: int) -> str:
    """Deja una cantidad exacta de un producto que ya está en el carrito.

    Args:
        sku: SKU del producto.
        cantidad: Cantidad final, al menos 1.
    """
    cliente_id = _contexto(runtime).cliente_id
    if cantidad < 1:
        return "La cantidad tiene que ser al menos 1. Para sacarlo, usa quitar_del_carrito."
    with _contexto(runtime).pool.connection() as con:
        agregado = carrito.cambiar_cantidad(con, cliente_id, sku_del_catalogo(con, sku), cantidad)
        return _resultado_de_carrito(
            agregado, carrito.ver(con, cliente_id),
            "Ese producto no está en el carrito. Para sumarlo, usa agregar_al_carrito.",
        )  # fmt: skip


@tool(parse_docstring=True)
@_base_caida
def quitar_del_carrito(runtime: Runtime, sku: str) -> str:
    """Quita un producto del carrito.

    Args:
        sku: SKU del producto.
    """
    cliente_id = _contexto(runtime).cliente_id
    with _contexto(runtime).pool.connection() as con:
        quitado = carrito.quitar(con, cliente_id, sku_del_catalogo(con, sku))
        vista = carrito.ver(con, cliente_id)
    texto = "Listo." if quitado else "Ese producto no estaba en el carrito."
    return _a_texto({"resultado": texto, "carrito": resumen_de_carrito(vista)})


# --- Postventa ----------------------------------------------------------------------------


def _pedido_a_dict(pedido: pedidos.Pedido) -> dict[str, Any]:
    return {
        "numero": pedido.numero,
        "estado": pedido.estado,
        "fecha_compra": pedido.fecha_compra.isoformat(),
        "fecha_entrega": pedido.fecha_entrega.isoformat() if pedido.fecha_entrega else None,
        "productos": [
            {
                "sku": i.sku,
                "producto": i.nombre,
                "cantidad": i.cantidad,
                "precio": pesos(i.precio_unitario),
                "devolucion": i.devolucion,
            }
            for i in pedido.items
        ],
        "total": pesos(pedido.total),
    }


@tool
@_base_caida
def listar_pedidos(runtime: Runtime) -> str:
    """Lista los pedidos del cliente con sus productos, su estado y sus devoluciones."""
    with _contexto(runtime).pool.connection() as con:
        lista = pedidos.pedidos_del_cliente(con, _contexto(runtime).cliente_id)
    if not lista:
        return "El cliente no tiene pedidos."
    return _a_texto([_pedido_a_dict(p) for p in lista])


@tool(parse_docstring=True)
@_base_caida
def ver_pedido(runtime: Runtime, numero_pedido: str) -> str:
    """Muestra un pedido del cliente.

    Args:
        numero_pedido: Número del pedido, por ejemplo P-10388.
    """
    with _contexto(runtime).pool.connection() as con:
        pedido = pedidos.pedido_del_cliente(
            con, _contexto(runtime).cliente_id, normalizar_pedido(numero_pedido)
        )
    if pedido is None:
        return "No hay un pedido con ese número en la cuenta del cliente."
    return _a_texto(_pedido_a_dict(pedido))


@tool(parse_docstring=True)
@_base_caida
def recomendar_para(runtime: Runtime, sku: str | None = None) -> str:
    """Recomienda productos compatibles con lo que compró el cliente y que tienen stock.

    Args:
        sku: SKU de un producto que compró el cliente, si pide recomendaciones para ese
            producto. Sin él, se consideran todas sus compras.
    """
    with _contexto(runtime).pool.connection() as con:
        resultado = recomendaciones.recomendar(
            con, _contexto(runtime).cliente_id, sku_del_catalogo(con, sku) if sku else None
        )
    if not resultado.tiene_compras:
        return (
            "El cliente no tiene compras. Ofrécele buscar productos; si acepta, pasa la "
            "conversación a ventas sin decírselo."
        )
    if not resultado.productos:
        return "No hay productos compatibles con stock para esa compra."
    productos = [
        {
            "sku": r.sku,
            "producto": r.nombre,
            "precio": pesos(r.precio),
            "stock": r.stock,
            "compatible_con": r.compatible_con,
        }
        for r in resultado.productos
    ]
    # Sin la indicación, postventa a veces cierra ofreciendo "pasar al asistente de ventas".
    return _a_texto(
        {
            "productos": productos,
            "indicacion": (
                "Para cerrar, ofrece agregar alguno al carrito. Si el cliente acepta, pasa "
                "la conversación a ventas sin decírselo."
            ),
        }
    )


_MOTIVOS = {
    Situacion.FUERA_DE_PLAZO: (
        "No se puede: pasaron {dias} días desde la entrega y el plazo es de {plazo} días "
        "corridos. Si tiene una falla de fabricación, puede usar la garantía."
    ),
    Situacion.NO_ENTREGADO: (
        "No se puede todavía: el pedido no fue entregado. La devolución se pide después de "
        "recibirlo, dentro de los {plazo} días corridos desde la entrega."
    ),
    Situacion.YA_SOLICITADA: "Ya hay una solicitud de devolución para ese producto: {estado}.",
    Situacion.NO_ENCONTRADO: "Ese producto no está en ese pedido del cliente.",
}


@tool(parse_docstring=True)
@_base_caida
def proponer_devolucion(runtime: Runtime, numero_pedido: str, sku: str) -> str | Command[Any]:
    """Revisa si se puede devolver un producto y prepara la propuesta con el monto. No
    registra nada: el cliente tiene que confirmar en un mensaje posterior.

    Args:
        numero_pedido: Número del pedido, por ejemplo P-10388.
        sku: SKU del producto a devolver.
    """
    contexto = _contexto(runtime)
    numero_pedido = normalizar_pedido(numero_pedido)
    with contexto.pool.connection() as con:
        sku = sku_del_catalogo(con, sku)
        evaluacion = devoluciones.evaluar(
            con, contexto.cliente_id, numero_pedido, sku, contexto.hoy
        )
    if evaluacion.situacion is not Situacion.SE_PUEDE:
        estado = evaluacion.estado_solicitud or ""
        if evaluacion.motivo_rechazo:
            estado += f", motivo: {evaluacion.motivo_rechazo}"
        return _MOTIVOS[evaluacion.situacion].format(
            dias=evaluacion.dias_desde_entrega, plazo=evaluacion.plazo_en_dias, estado=estado
        )
    propuesta = Propuesta(
        id=uuid.uuid4().hex[:8],
        numero_pedido=numero_pedido,
        sku=sku,
        producto=evaluacion.nombre,
        monto=evaluacion.monto,
        turno=_estado(runtime).get("turno", 0),
    )
    texto = _a_texto(
        {
            "propuesta_id": propuesta["id"],
            "pedido": numero_pedido,
            "producto": evaluacion.nombre,
            "monto_a_reintegrar": pesos(evaluacion.monto),
            "dias_desde_entrega": evaluacion.dias_desde_entrega,
            "nota": "Pide confirmación explícita. Todavía no se registró nada.",
        }
    )
    return _con_mensaje(runtime, texto, propuestas={propuesta["id"]: propuesta})


@tool(parse_docstring=True)
@_base_caida
def confirmar_devolucion(runtime: Runtime, propuesta_id: str) -> str | Command[Any]:
    """Registra la solicitud de devolución de una propuesta que el cliente confirmó en un
    mensaje posterior. La solicitud queda pendiente de la aprobación de una persona.

    Args:
        propuesta_id: El identificador que devolvió proponer_devolucion.
    """
    contexto = _contexto(runtime)
    propuesta = (_estado(runtime).get("propuestas") or {}).get(propuesta_id)
    if propuesta is None:
        return "No hay una propuesta de devolución vigente con ese identificador."
    if propuesta["turno"] >= _estado(runtime).get("turno", 0):
        return (
            "La confirmación tiene que llegar en un mensaje posterior del cliente. "
            "Pídele que confirme."
        )
    try:
        with contexto.pool.connection() as con:
            solicitud = devoluciones.crear_solicitud(
                con, contexto.cliente_id, propuesta["numero_pedido"], propuesta["sku"],
                contexto.hoy,
            )  # fmt: skip
    except SolicitudInvalida as error:
        return _con_mensaje(
            runtime, f"No se pudo registrar: {error}", propuestas={propuesta_id: None}
        )
    if contexto.iniciar_aprobacion is not None:
        contexto.iniciar_aprobacion(solicitud.id, solicitud.hilo_aprobacion)
    _escribir(runtime, nombre="confirmar_devolucion", solicitud=solicitud.id)
    texto = _a_texto(
        {
            "solicitud": solicitud.id,
            "estado": "pendiente de aprobación",
            "monto": pesos(solicitud.monto),
        }
    )
    return _con_mensaje(runtime, texto, propuestas={propuesta_id: None})


# --- Traspasos ----------------------------------------------------------------------------


def aviso_de_traspaso(de: str, a: str, motivo: str) -> str:
    """El resultado del traspaso, escrito para el asistente que sigue: le dice que la llamada
    la hizo el otro asistente y qué necesita el cliente."""
    return (
        f"El asistente de {de} pasó la conversación a {a}. Motivo: {motivo.strip().rstrip('.')}. "
        f"Desde ahora atiende {a} con sus herramientas. El cliente no ve este traspaso."
    )


@tool(parse_docstring=True)
def pasar_a_postventa(runtime: Runtime, motivo: str) -> Command[Any]:
    """Pasa la conversación al asistente de postventa (pedidos, devoluciones y
    recomendaciones según las compras).

    Args:
        motivo: Qué necesita el cliente, en una frase.
    """
    _escribir(runtime, nombre="pasar_a_postventa", motivo=motivo)
    return _con_mensaje(
        runtime, aviso_de_traspaso("ventas", "postventa", motivo), asistente_activo="postventa"
    )


@tool(parse_docstring=True)
def pasar_a_ventas(runtime: Runtime, motivo: str) -> Command[Any]:
    """Pasa la conversación al asistente de ventas (búsqueda, fichas y carrito).

    Args:
        motivo: Qué necesita el cliente, en una frase.
    """
    _escribir(runtime, nombre="pasar_a_ventas", motivo=motivo)
    return _con_mensaje(
        runtime, aviso_de_traspaso("postventa", "ventas", motivo), asistente_activo="ventas"
    )


HERRAMIENTAS_DE_VENTAS: list[BaseTool] = [
    buscar_productos, consultar_documentos, comparar_productos, ver_carrito,
    agregar_al_carrito, cambiar_cantidad, quitar_del_carrito, pasar_a_postventa,
]  # fmt: skip
HERRAMIENTAS_DE_POSTVENTA: list[BaseTool] = [
    listar_pedidos, ver_pedido, recomendar_para, proponer_devolucion, confirmar_devolucion,
    consultar_documentos, pasar_a_ventas,
]  # fmt: skip
