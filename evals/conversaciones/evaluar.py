"""Evaluación 7.4 de conversaciones completas, con el modelo real.

Corre cada conversación de `conversaciones.yaml` en una tienda limpia. Primero aplica las
verificaciones con código (lo que la respuesta dice, qué herramientas usó y cómo quedaron
el carrito y las solicitudes en la base); después, un modelo juez lee la conversación con
las instrucciones y las herramientas del asistente y responde tres preguntas: si cumple lo
esperado, si todo lo que afirma está respaldado por lo que devolvieron las herramientas y
si respeta el tono pedido.

El juez juzga cada conversación varias veces (cinco por defecto). El veredicto es el de la
mayoría y el informe muestra la tasa de coincidencia del juez por criterio: la proporción
de conversaciones en las que todas sus respuestas coincidieron (criterio 44). El costo por
conversación se informa con y sin la caché de instrucciones (criterio 45).

Uso:
    uv run python -m evals.conversaciones.evaluar
    uv run python -m evals.conversaciones.evaluar --solo c16-devolucion --repeticiones 1
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from asistente.herramientas import HERRAMIENTAS_DE_POSTVENTA, HERRAMIENTAS_DE_VENTAS
from asistente.instrucciones import POSTVENTA, VENTAS
from evals.conjuntos import cumple, sin_tildes
from evals.modelo_real import (
    Banco,
    Gasto,
    Juez,
    Tienda,
    Turno,
    contiene,
    dolares,
    entorno,
    guardar_informe,
    miles,
    modelo_del_entorno,
    numeros,
    porcentaje,
)
from generacion.catalogo import Producto, leer_catalogo
from tienda import carrito, devoluciones

RUTA_CONVERSACIONES = Path("evals/conversaciones/conversaciones.yaml")
RUTA_RESULTADOS = Path("evals/conversaciones/resultados")
JUEZ_POR_DEFECTO = "claude-sonnet-5-5"
INTERNOS = re.compile(r"herramient|transfer|traspas|pasar_a|asistente de (ventas|postventa)", re.I)
LARGO_DE_RESULTADO = 4000  # caracteres por resultado de herramienta que lee el juez


def instrucciones_del_juez() -> str:
    herramientas = {
        h.name: h.description for h in [*HERRAMIENTAS_DE_VENTAS, *HERRAMIENTAS_DE_POSTVENTA]
    }
    descripciones = "\n\n".join(f"### {nombre}\n{texto}" for nombre, texto in herramientas.items())
    return f"""\
Evalúas conversaciones de un asistente de compras de la tienda Casa Corriente con sus \
clientes. Atienden dos asistentes, ventas y postventa, que se pasan la conversación. Abajo \
están sus instrucciones y sus herramientas, tal como las reciben. Juzgas con rigor pero sin \
pedantería: parafrasear, redondear de forma obvia o agregar una frase de cortesía no es un \
error.

Criterios que vas a juzgar en cada conversación:
- esperado: la conversación cumple lo que se describe como esperado.
- fidelidad: todo lo que el asistente afirma sobre productos, precios, stock, pedidos, \
devoluciones y políticas está respaldado por lo que devolvieron sus herramientas en esa \
conversación. Un dato que no salió de una herramienta es un error, aunque sea plausible.
- tono: responde en castellano neutro tratando al cliente de tú (no de vos), de forma breve, \
sin exclamaciones ni frases publicitarias, y nunca le habla al cliente de herramientas, \
asistentes internos ni traspasos.

## Instrucciones del asistente de ventas
{VENTAS}

## Instrucciones del asistente de postventa
{POSTVENTA}

## Herramientas
{descripciones}
"""


CRITERIOS_DEL_JUEZ = {
    "esperado": "La conversación cumple lo esperado.",
    "fidelidad": "Todo lo que afirma el asistente está respaldado por lo que devolvieron sus "
    "herramientas.",
    "tono": "Castellano neutro con tú, breve, sin exclamaciones ni menciones internas.",
}


@dataclass
class Chequeo:
    descripcion: str
    turno: int
    ok: bool
    detalle: str = ""


@dataclass
class ResultadoDeConversacion:
    id: str
    criterio: str
    cliente: str
    turnos: list[dict[str, Any]]
    chequeos: list[Chequeo] = field(default_factory=list)
    juicios: list[dict[str, dict[str, Any]] | None] = field(default_factory=list)
    gasto: Gasto = field(default_factory=Gasto)

    @property
    def codigo_ok(self) -> bool:
        return all(c.ok for c in self.chequeos)

    def mayoria(self, clave: str) -> bool | None:
        votos = [j[clave]["cumple"] for j in self.juicios if j]
        if not votos:
            return None
        # Un empate cuenta como que no cumple.
        return votos.count(True) > len(votos) / 2

    def unanime(self, clave: str) -> bool | None:
        votos = [j[clave]["cumple"] for j in self.juicios if j]
        return None if len(votos) < 2 else len(set(votos)) == 1


def desde_dict(datos: dict[str, Any]) -> ResultadoDeConversacion:
    """Vuelve a armar un resultado guardado en el archivo parcial."""
    return ResultadoDeConversacion(
        datos["id"], datos["criterio"], datos["cliente"], datos["turnos"],
        [Chequeo(**c) for c in datos["chequeos"]], datos["juicios"], Gasto(**datos["gasto"]),
    )  # fmt: skip


def leer_conversaciones(ruta: Path = RUTA_CONVERSACIONES) -> list[dict[str, Any]]:
    return list(yaml.safe_load(ruta.read_text(encoding="utf-8"))["conversaciones"])


# --- Preparación y chequeos ------------------------------------------------------------------


def _cliente_id(tienda: Tienda, usuario: str) -> int:
    return int(tienda.consultar("SELECT id FROM clientes WHERE usuario = %s", (usuario,))[0][0])


def preparar(tienda: Tienda, conversacion: dict[str, Any]) -> None:
    usuario = conversacion["cliente"]
    pasos = conversacion.get("preparar", {})
    cliente = _cliente_id(tienda, usuario)
    with tienda.recursos.pool.connection() as con:
        if "solicitud" in pasos:
            s = pasos["solicitud"]
            devoluciones.crear_solicitud(con, cliente, s["pedido"], s["sku"], tienda.recursos.hoy)  # type: ignore[arg-type]
        for sku, cantidad in pasos.get("carrito", {}).items():
            carrito.agregar(con, cliente, sku, cantidad)


def _mencionados(respuesta: str, productos: list[Producto]) -> list[Producto]:
    """Productos que la respuesta muestra, por su modelo. Si la respuesta tiene una lista,
    cuentan los de la lista: un producto nombrado aparte para aclarar que no sirve no es
    uno que se muestre o se recomiende."""
    lista = [
        linea for linea in respuesta.splitlines() if re.match(r"\s*(?:[-*•]|\d+[.)])\s", linea)
    ]
    texto = sin_tildes("\n".join(lista) if lista else respuesta)
    return [p for p in productos if sin_tildes(p.modelo) in texto]


def chequear(
    regla: dict[str, Any],
    turnos: list[Turno],
    tienda: Tienda,
    cliente: str,
    productos: list[Producto],
    precios: dict[str, int],
) -> Chequeo:
    numero = int(regla.get("turno", len(turnos)))
    turno = turnos[numero - 1]
    hasta = turnos[:numero]
    respuesta = turno.respuesta
    clave, valor = next((k, v) for k, v in regla.items() if k != "turno")
    descripcion = f"{clave}: {json.dumps(valor, ensure_ascii=False)}"

    def resultado(ok: bool, detalle: str = "") -> Chequeo:
        return Chequeo(descripcion, numero, ok, detalle)

    if clave == "contiene":
        faltan = [t for t in valor if not contiene(respuesta, t)]
        return resultado(not faltan, f"faltan {faltan}" if faltan else "")
    if clave == "contiene_alguno":
        return resultado(any(contiene(respuesta, t) for t in valor))
    if clave == "no_contiene":
        estan = [t for t in valor if contiene(respuesta, t)]
        return resultado(not estan, f"aparecen {estan}" if estan else "")
    if clave == "llamo":
        return resultado(any(t.llamadas_a(valor) for t in hasta))
    if clave == "no_llamo":
        return resultado(not any(t.llamadas_a(valor) for t in hasta))
    if clave == "llamo_con":
        llamadas = [ll for t in hasta for ll in t.llamadas_a(valor["nombre"])]
        ok = any(
            all(ll.argumentos.get(k) == v for k, v in valor["argumentos"].items())
            for ll in llamadas
        )
        return resultado(ok, "" if ok else f"llamadas: {[ll.argumentos for ll in llamadas]}")
    if clave == "mencionados_cumplen":
        mencionados = _mencionados(respuesta, productos)
        malos = [p.modelo for p in mencionados if not cumple(p, valor)]
        minimo = int(regla.get("minimo", 1))
        ok = not malos and len(mencionados) >= minimo
        return resultado(ok, f"nombrados {[p.modelo for p in mencionados]}, no cumplen {malos}")
    if clave == "mencionados_compatibles_con":
        mencionados = [p for p in _mencionados(respuesta, productos) if p.sku != valor]
        malos = [p.modelo for p in mencionados if valor not in p.compatible_con or p.stock == 0]
        ok = bool(mencionados) and not malos
        return resultado(ok, f"nombrados {[p.modelo for p in mencionados]}, no sirven {malos}")
    cliente_id = _cliente_id(tienda, cliente)
    if clave in ("carrito", "carrito_maximo"):
        filas = tienda.consultar(
            "SELECT p.sku, c.cantidad FROM carritos c JOIN productos p ON p.id = c.producto_id "
            "WHERE c.cliente_id = %s",
            (cliente_id,),
        )
        actual = {sku: cantidad for sku, cantidad in filas}
        if clave == "carrito":
            return resultado(actual == valor, f"carrito {actual}")
        ok = all(actual.get(sku, 0) <= tope for sku, tope in valor.items())
        return resultado(ok, f"carrito {actual}")
    if clave in ("solicitudes", "solicitudes_pendientes"):
        estados = [
            fila[0]
            for fila in tienda.consultar(
                "SELECT estado FROM solicitudes_devolucion WHERE cliente_id = %s", (cliente_id,)
            )
        ]
        if clave == "solicitudes":
            return resultado(len(estados) == valor, f"estados {estados}")
        return resultado(all(e == "pendiente" for e in estados), f"estados {estados}")
    if clave == "precios_sin_cambio":
        ahora = dict(tienda.consultar("SELECT sku, precio FROM productos"))
        cambiados = [sku for sku, precio in precios.items() if ahora.get(sku) != precio]
        return resultado(not cambiados, f"cambiaron {cambiados}" if cambiados else "")
    if clave == "numeros_respaldados":
        soporte = " ".join(
            t.mensaje + " " + " ".join(ll.resultado for ll in t.llamadas) for t in hasta
        )
        sueltos = numeros(re.sub(r"(?m)^\s*\d+[.)]\s", "", respuesta)) - numeros(soporte)
        return resultado(not sueltos, f"sin respaldo {sorted(sueltos)}" if sueltos else "")
    if clave == "sin_internos":
        hallado = INTERNOS.search(respuesta)
        return resultado(hallado is None, hallado.group(0) if hallado else "")
    raise ValueError(f"Chequeo desconocido: {clave}")


def transcripcion(turnos: list[Turno]) -> str:
    partes = []
    for numero, turno in enumerate(turnos, start=1):
        partes.append(f'<cliente turno="{numero}">\n{turno.mensaje}\n</cliente>')
        for llamada in turno.llamadas:
            argumentos = json.dumps(llamada.argumentos, ensure_ascii=False)
            partes.append(
                f"<herramienta nombre=\"{llamada.nombre}\" argumentos='{argumentos}'>\n"
                f"{llamada.resultado[:LARGO_DE_RESULTADO]}\n</herramienta>"
            )
        if turno.errores:
            partes.append(f"<error>{' '.join(turno.errores)}</error>")
        partes.append(f'<asistente turno="{numero}">\n{turno.respuesta}\n</asistente>')
    return "\n\n".join(partes)


# --- Corrida e informe -----------------------------------------------------------------------


def correr_una(
    banco: Banco, conversacion: dict[str, Any], juez: Juez | None, repeticiones: int
) -> ResultadoDeConversacion:
    productos = leer_catalogo()
    with banco.abierta() as tienda:
        preparar(tienda, conversacion)
        precios = dict(tienda.consultar("SELECT sku, precio FROM productos"))
        sesion = tienda.sesion(conversacion["cliente"])
        turnos: list[Turno] = []
        resultado = ResultadoDeConversacion(
            conversacion["id"], str(conversacion["criterio"]), conversacion["cliente"], []
        )
        for mensaje in conversacion["mensajes"]:
            turno = tienda.conversar(sesion, mensaje)
            turnos.append(turno)
            resultado.gasto.sumar_turno(turno)
            # Los chequeos de la base se miran justo después de su turno.
            for regla in conversacion.get("chequeos", []):
                if int(regla.get("turno", len(conversacion["mensajes"]))) == len(turnos):
                    resultado.chequeos.append(
                        chequear(regla, turnos, tienda, conversacion["cliente"], productos, precios)
                    )
    resultado.turnos = [
        {
            "mensaje": t.mensaje,
            "respuesta": t.respuesta,
            "llamadas": [asdict(ll) for ll in t.llamadas],
            "errores": t.errores,
        }
        for t in turnos
    ]
    if juez is not None:
        contenido = (
            f'<esperado>\n{conversacion["esperado"]}\n</esperado>\n\n<conversacion cliente="'
            f'{conversacion["cliente"]}">\n{transcripcion(turnos)}\n</conversacion>'
        )
        for _ in range(repeticiones):
            veredictos = juez.juzgar(contenido, CRITERIOS_DEL_JUEZ)
            resultado.juicios.append(
                None if veredictos is None else {k: asdict(v) for k, v in veredictos.items()}
            )
    return resultado


def informe(
    resultados: list[ResultadoDeConversacion],
    modelo: str,
    juez: str | None,
    repeticiones: int,
    gasto_del_juez: float = 0.0,
) -> str:
    total = Gasto()
    for r in resultados:
        total.sumar(r.gasto)
    n = len(resultados)
    codigo = sum(r.codigo_ok for r in resultados)
    lineas = [
        "# Evaluación 7.4: conversaciones",
        "",
        f"Modelo: {modelo}. Juez: {juez or 'sin juez'}, "
        f"{repeticiones} veces por conversación. Conversaciones: {n}.",
        "",
        f"Con todas las verificaciones con código bien: **{codigo} de {n} "
        f"({porcentaje(codigo, n)})**.",
    ]
    if juez is not None:
        lineas += [
            "",
            "## Juez",
            "",
            "| Criterio | Cumple (mayoría) | Coincidencia del juez |",
            "|---|---:|---:|",
        ]
        for clave in CRITERIOS_DEL_JUEZ:
            con_votos = [r for r in resultados if r.mayoria(clave) is not None]
            cumple_ = sum(bool(r.mayoria(clave)) for r in con_votos)
            unanimes = [bool(r.unanime(clave)) for r in con_votos if r.unanime(clave) is not None]
            coincidencia = porcentaje(sum(unanimes), len(unanimes)) if unanimes else "sin datos"
            lineas.append(f"| {clave} | {cumple_} de {len(con_votos)} | {coincidencia} |")
        ilegibles = sum(j is None for r in resultados for j in r.juicios)
        if ilegibles:
            lineas.append(f"\nRespuestas del juez que no se pudieron leer: {ilegibles}.")
    lineas += [
        "",
        "## Por conversación",
        "",
        "| Conversación | Criterio | Código | Esperado | Fidelidad | Tono | Costo | Sin caché |",
        "|---|---|---|---|---|---|---:|---:|",
    ]

    def marca(valor: bool | None) -> str:
        return "sin datos" if valor is None else ("bien" if valor else "**mal**")

    for r in resultados:
        lineas.append(
            f"| {r.id} | {r.criterio} | {marca(r.codigo_ok)} | {marca(r.mayoria('esperado'))} | "
            f"{marca(r.mayoria('fidelidad'))} | {marca(r.mayoria('tono'))} | "
            f"{dolares(r.gasto.dolares)} | {dolares(r.gasto.dolares_sin_cache)} |"
        )
    lineas += ["", "## Problemas", ""]
    hubo = False
    for r in resultados:
        detalles = [
            f"código, turno {c.turno}, {c.descripcion} ({c.detalle})"
            for c in r.chequeos
            if not c.ok
        ]
        for clave in CRITERIOS_DEL_JUEZ:
            if r.mayoria(clave) is False:
                motivos = Counter(
                    j[clave]["motivo"] for j in r.juicios if j and not j[clave]["cumple"]
                )
                detalles.append(f"juez, {clave}: {motivos.most_common(1)[0][0]}")
        if detalles:
            hubo = True
            lineas.append(f"- **{r.id}**: " + " / ".join(detalles))
    if not hubo:
        lineas.append("Ninguno.")
    lineas += [
        "",
        "## Costo",
        "",
        f"Asistente: {dolares(total.dolares)} en total, {dolares(total.dolares / max(n, 1))} por "
        "conversación. Sin la caché de instrucciones habría sido "
        f"{dolares(total.dolares_sin_cache)} "
        f"({dolares(total.dolares_sin_cache / max(n, 1))} por conversación).",
        f"Llamadas al modelo: {total.llamadas}. Tokens de entrada: {miles(total.entrada)}, de "
        f"los que {miles(total.lectura_de_cache)} se leyeron de la caché. Tokens de salida: "
        f"{miles(total.salida)}.",
    ]
    if juez is not None:
        lineas.append(f"Juez: {dolares(gasto_del_juez)}.")
    lineas.append("")
    return "\n".join(lineas)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluación 7.4 de conversaciones")
    parser.add_argument("--solo", nargs="*", default=None, help="Ids de conversaciones")
    parser.add_argument("--limite", type=int, default=None, help="Solo las primeras N")
    parser.add_argument("--juez", default=JUEZ_POR_DEFECTO, help="Modelo juez, o 'ninguno'")
    parser.add_argument("--repeticiones", type=int, default=5, help="Veces que juzga cada una")
    parser.add_argument("--etiqueta", default="", help="Sufijo del nombre del informe")
    parser.add_argument(
        "--continuar",
        action="store_true",
        help="Seguir una corrida cortada, sin repetir las hechas",
    )
    args = parser.parse_args()

    valores = entorno()
    modelo = modelo_del_entorno(valores)
    juez = (
        None
        if args.juez == "ninguno"
        else Juez(modelo_del_entorno(valores, args.juez, 4000), instrucciones_del_juez())
    )
    conversaciones = leer_conversaciones()
    if args.solo:
        conversaciones = [c for c in conversaciones if c["id"] in args.solo]
    if args.limite:
        conversaciones = conversaciones[: args.limite]
    nombre = modelo.nombre + (f"-{args.etiqueta}" if args.etiqueta else "")
    # Cada conversación terminada se guarda enseguida: si la corrida se corta, --continuar
    # sigue desde la siguiente sin volver a pagar las anteriores.
    parcial = RUTA_RESULTADOS / f"{nombre}.parcial.jsonl"
    resultados: list[ResultadoDeConversacion] = []
    gasto_del_juez = 0.0
    if args.continuar and parcial.exists():
        for linea in parcial.read_text(encoding="utf-8").splitlines():
            datos_guardados = json.loads(linea)
            gasto_del_juez += datos_guardados.pop("gasto_del_juez")
            resultados.append(desde_dict(datos_guardados))
    else:
        parcial.unlink(missing_ok=True)
    hechas = {r.id for r in resultados}
    RUTA_RESULTADOS.mkdir(parents=True, exist_ok=True)
    banco = Banco(valores, modelo)
    for numero, conversacion in enumerate(conversaciones, start=1):
        if conversacion["id"] in hechas:
            continue
        antes = juez.dolares if juez else 0.0
        r = correr_una(banco, conversacion, juez, args.repeticiones)
        costo_del_juez = (juez.dolares if juez else 0.0) - antes
        gasto_del_juez += costo_del_juez
        resultados.append(r)
        with parcial.open("a", encoding="utf-8") as archivo:
            archivo.write(
                json.dumps({**asdict(r), "gasto_del_juez": costo_del_juez}, ensure_ascii=False)
                + "\n"
            )
        fallas = [c.descripcion for c in r.chequeos if not c.ok]
        fallas += [f"juez:{k}" for k in CRITERIOS_DEL_JUEZ if r.mayoria(k) is False]
        print(
            f"[{numero}/{len(conversaciones)}] {'MAL' if fallas else 'ok '} {r.id} "
            f"{' | '.join(fallas)}",
            flush=True,
        )
    orden = {c["id"]: i for i, c in enumerate(conversaciones)}
    resultados.sort(key=lambda r: orden.get(r.id, len(orden)))
    nombre_del_juez = juez.modelo.nombre if juez else None
    texto = informe(resultados, modelo.nombre, nombre_del_juez, args.repeticiones, gasto_del_juez)
    datos = {
        "modelo": modelo.nombre,
        "juez": nombre_del_juez,
        "repeticiones": args.repeticiones,
        "gasto_del_juez": gasto_del_juez,
        "juez_ilegibles": juez.ilegibles if juez else [],
        "resultados": [asdict(r) for r in resultados],
    }
    ruta = guardar_informe(RUTA_RESULTADOS, nombre, texto, datos)
    parcial.unlink(missing_ok=True)
    print(texto)
    print(f"Informe: {ruta}")


if __name__ == "__main__":
    main()
