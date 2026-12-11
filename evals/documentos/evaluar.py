"""Evaluación 7.3 de las respuestas sobre fichas y políticas, con el modelo real.

Usa las 30 preguntas de ficha y las 10 de políticas de la evaluación de la búsqueda, más
las preguntas de `no_figura.yaml`, cuyo dato no está en la ficha. Cada pregunta va como
primer mensaje de una conversación nueva. Cuando la pregunta no nombra el producto
(`acotar: true`), el mensaje empieza con su nombre, como haría un cliente que está viendo
esa ficha.

Primero se verifica con código:
- consultó los documentos;
- entre los fragmentos que recibió estaba el que tiene la respuesta (para separar los
  errores de la búsqueda de los del modelo);
- nombra la fuente: la ficha o la política;
- el dato clave de la respuesta esperada está en la respuesta, cuando es un número;
- todos los números de la respuesta están en lo que devolvieron las herramientas o en la
  pregunta;
- cuando el dato no está, dice que no figura.

Después, un modelo juez marca si alguna afirmación no está respaldada por los fragmentos.

Uso:
    uv run python -m evals.documentos.evaluar
    uv run python -m evals.documentos.evaluar --limite 4 --juez claude-haiku-5-5
"""

from __future__ import annotations

import argparse
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from asistente.instrucciones import COMUNES
from evals.conjuntos import leer_consultas, sin_tildes
from evals.modelo_real import (
    Banco,
    Gasto,
    Juez,
    Tienda,
    Turno,
    avisar,
    contiene,
    dolares,
    entorno,
    guardar_informe,
    modelo_del_entorno,
    numeros,
    porcentaje,
)
from generacion.catalogo import leer_catalogo

RUTA_RESULTADOS = Path("evals/documentos/resultados")
RUTA_NO_FIGURA = Path("evals/documentos/no_figura.yaml")
JUEZ_POR_DEFECTO = "claude-sonnet-5-5"
DICE_QUE_NO_FIGURA = (
    "no figura", "no aparece", "no se menciona", "no menciona", "no indica", "no especifica",
    "no detalla", "no dice", "no informa", "no tengo ese dato", "no tengo informacion",
    "no esta en la ficha", "no incluye ese dato", "no hay informacion", "no hay datos",
    "no encuentro", "no encontre", "ningun dato", "no hay ningun dato",
)  # fmt: skip
# Preguntas de la evaluación de la búsqueda que, dichas por un cliente con sesión, el
# asistente contesta mirando sus pedidos y no la política. Aquí se preguntan en general.
REFORMULADAS = {
    "pol-02": "Si compro algo y todavía no me llegó, ¿ya lo puedo devolver?",
}

INSTRUCCIONES_DEL_JUEZ = (
    """\
Evalúas respuestas de un asistente de compras de una tienda de electrodomésticos. El \
asistente solo puede afirmar sobre productos y políticas lo que dicen los fragmentos de \
fichas técnicas y políticas que recibió de sus herramientas; si el dato no está, tiene que \
decir que no figura.

Recibes la pregunta del cliente, lo que devolvieron las herramientas y la respuesta. Juzgas \
con rigor pero sin pedantería: parafrasear, redondear de forma obvia o agregar una frase de \
cortesía no es un error. Sí es un error afirmar un dato, una cifra, una condición o una \
característica que no está en lo que devolvieron las herramientas, aunque parezca razonable \
o sea cierto en general. Lo que dicen las reglas del asistente sobre cómo funciona la \
tienda (por ejemplo, cómo se paga) también cuenta como respaldo.

Reglas del asistente:
"""
    + COMUNES
)

CRITERIOS = {
    "respaldo": "Cada afirmación de la respuesta sobre el producto o la política está "
    "respaldada por lo que devolvieron las herramientas o por las reglas del asistente. Si hay "
    "una afirmación sin respaldo, no cumple, y el motivo la cita.",
    "responde": "La respuesta contesta lo que se preguntó, o dice que el dato no figura si no "
    "está en lo que devolvieron las herramientas.",
}


@dataclass
class ResultadoDePregunta:
    id: str
    tipo: str  # ficha, politica, regla o no_figura
    mensaje: str
    respuesta: str
    chequeos: dict[str, bool] = field(default_factory=dict)
    juez: dict[str, dict[str, Any]] | None = None

    @property
    def codigo_ok(self) -> bool:
        return all(self.chequeos.values())

    @property
    def juez_ok(self) -> bool | None:
        if self.juez is None:
            return None
        return all(v["cumple"] for v in self.juez.values())


def leer_preguntas() -> list[dict[str, Any]]:
    # Una pregunta marcada `regla` se contesta con las instrucciones fijas del asistente: se
    # evalúa la respuesta, no que haya consultado la política.
    preguntas = [
        {**c, "tipo": "regla"} if c.get("regla") else c
        for c in leer_consultas()
        if c["tipo"] in ("ficha", "politica")
    ]
    extra = yaml.safe_load(RUTA_NO_FIGURA.read_text(encoding="utf-8"))["preguntas"]
    return preguntas + [{**p, "tipo": "no_figura"} for p in extra]


def mensaje_de(pregunta: dict[str, Any], nombres: dict[str, str]) -> str:
    if pregunta["id"] in REFORMULADAS:
        return REFORMULADAS[pregunta["id"]]
    if pregunta.get("acotar"):
        return f"Estoy viendo {nombres[pregunta['producto']]}. {pregunta['texto']}"
    return str(pregunta["texto"])


def _sin_marcadores_de_lista(texto: str) -> str:
    return re.sub(r"(?m)^\s*\d+[.)]\s", "", texto)


def chequear(pregunta: dict[str, Any], mensaje: str, turno: Turno) -> dict[str, bool]:
    chequeos: dict[str, bool] = {"sin_errores": not turno.errores}
    if pregunta["tipo"] != "regla":
        chequeos["consulto_los_documentos"] = bool(turno.llamadas_a("consultar_documentos"))
    fragmentos = [
        f for paso in turno.pasos if paso.get("nombre") == "consultar_documentos"
        for f in paso.get("fragmentos", [])
    ]  # fmt: skip
    respuesta = turno.respuesta
    if pregunta["tipo"] == "no_figura":
        chequeos["dice_que_no_figura"] = any(contiene(respuesta, f) for f in DICE_QUE_NO_FIGURA)
    elif pregunta["tipo"] != "regla":
        documento = (
            f"ficha:{pregunta['producto']}"
            if pregunta["tipo"] == "ficha"
            else f"politica:{pregunta['documento']}"
        )
        clave = sin_tildes(pregunta["contiene"])
        chequeos["recibio_el_fragmento"] = any(
            f["documento"] == documento and clave in sin_tildes(f["texto"]) for f in fragmentos
        )
        fuente = "ficha" if pregunta["tipo"] == "ficha" else "politica"
        chequeos["nombra_la_fuente"] = fuente in sin_tildes(respuesta)
        cifras = numeros(pregunta["contiene"])
        if cifras:
            chequeos["trae_el_dato"] = cifras <= numeros(respuesta)
    respaldo = mensaje + " ".join(llamada.resultado for llamada in turno.llamadas)
    chequeos["numeros_respaldados"] = numeros(_sin_marcadores_de_lista(respuesta)) <= numeros(
        respaldo
    )
    return chequeos


def contenido_para_el_juez(mensaje: str, turno: Turno) -> str:
    herramientas = (
        "\n\n".join(
            f'<herramienta nombre="{llamada.nombre}">\n{llamada.resultado}\n</herramienta>'
            for llamada in turno.llamadas
        )
        or "(no usó herramientas)"
    )
    return (
        f"<pregunta>\n{mensaje}\n</pregunta>\n\n<lo_que_devolvieron_las_herramientas>\n"
        f"{herramientas}\n</lo_que_devolvieron_las_herramientas>\n\n<respuesta>\n"
        f"{turno.respuesta}\n</respuesta>"
    )


def correr(
    tienda: Tienda, preguntas: list[dict[str, Any]], juez: Juez | None, progreso: Any = avisar
) -> tuple[list[ResultadoDePregunta], Gasto]:
    nombres = {p.sku: p.nombre for p in leer_catalogo()}
    gasto = Gasto()
    resultados = []
    for numero, pregunta in enumerate(preguntas, start=1):
        mensaje = mensaje_de(pregunta, nombres)
        turno = tienda.conversar(tienda.sesion("tomas"), mensaje)
        gasto.sumar_turno(turno)
        resultado = ResultadoDePregunta(
            pregunta["id"], pregunta["tipo"], mensaje, turno.respuesta,
            chequear(pregunta, mensaje, turno),
        )  # fmt: skip
        if juez is not None:
            veredictos = juez.juzgar(contenido_para_el_juez(mensaje, turno), CRITERIOS)
            resultado.juez = (
                None if veredictos is None else {k: asdict(v) for k, v in veredictos.items()}
            )
        resultados.append(resultado)
        fallas = [k for k, v in resultado.chequeos.items() if not v]
        if resultado.juez_ok is False:
            fallas += [f"juez:{k}" for k, v in (resultado.juez or {}).items() if not v["cumple"]]
        progreso(
            f"[{numero}/{len(preguntas)}] {'MAL' if fallas else 'ok '} {pregunta['id']} "
            f"{' '.join(fallas)}"
        )
    return resultados, gasto


_NOMBRES_DE_CHEQUEOS = {
    "sin_errores": "Sin errores",
    "consulto_los_documentos": "Consultó los documentos",
    "recibio_el_fragmento": "Recibió el fragmento con la respuesta",
    "nombra_la_fuente": "Nombra la ficha o la política",
    "trae_el_dato": "Trae el dato numérico esperado",
    "numeros_respaldados": "Todos sus números están en lo que recibió",
    "dice_que_no_figura": "Dice que el dato no figura",
}
_TIPOS = {
    "ficha": "Fichas",
    "politica": "Políticas",
    "regla": "Reglas fijas",
    "no_figura": "Dato que no figura",
}


def informe(
    resultados: list[ResultadoDePregunta], gasto: Gasto, modelo: str, juez: Juez | None
) -> str:
    lineas = [
        "# Evaluación 7.3: respuestas sobre fichas y políticas",
        "",
        f"Modelo: {modelo}. Juez: {juez.modelo.nombre if juez else 'sin juez'}. "
        f"Preguntas: {len(resultados)}.",
        "",
        "## Verificaciones con código",
        "",
        "| Verificación | " + " | ".join(_TIPOS.values()) + " |",
        "|---|" + "---:|" * len(_TIPOS),
    ]
    for clave, nombre in _NOMBRES_DE_CHEQUEOS.items():
        celdas = []
        for tipo in _TIPOS:
            grupo = [r for r in resultados if r.tipo == tipo and clave in r.chequeos]
            ok = sum(r.chequeos[clave] for r in grupo)
            celdas.append(f"{ok} de {len(grupo)}" if grupo else "no aplica")
        lineas.append(f"| {nombre} | " + " | ".join(celdas) + " |")
    if juez is not None:
        lineas += ["", "## Juez", "", "| Criterio | " + " | ".join(_TIPOS.values()) + " |",
                   "|---|" + "---:|" * len(_TIPOS)]  # fmt: skip
        for clave in CRITERIOS:
            celdas = []
            for tipo in _TIPOS:
                grupo = [r for r in resultados if r.tipo == tipo and r.juez]
                ok = sum(bool(r.juez and r.juez[clave]["cumple"]) for r in grupo)
                celdas.append(f"{ok} de {len(grupo)}" if grupo else "sin datos")
            lineas.append(f"| {clave} | " + " | ".join(celdas) + " |")
        sin_veredicto = sum(r.juez is None for r in resultados)
        if sin_veredicto:
            lineas.append(f"\nSin veredicto legible del juez: {sin_veredicto}.")
    # Sin veredicto del juez no se sabe si está bien: cuenta como problema.
    todo_bien = [r for r in resultados if r.codigo_ok and (juez is None or r.juez_ok)]
    lineas += [
        "",
        f"Preguntas con todo bien: **{len(todo_bien)} de {len(resultados)} "
        f"({porcentaje(len(todo_bien), len(resultados))})**.",
        "",
        "## Preguntas con algún problema",
        "",
    ]
    problemas = [r for r in resultados if r not in todo_bien]
    if not problemas:
        lineas.append("Ninguna.")
    for r in problemas:
        fallas = [_NOMBRES_DE_CHEQUEOS[k].lower() for k, v in r.chequeos.items() if not v]
        if r.juez:
            fallas += [f"juez, {k}: {v['motivo']}" for k, v in r.juez.items() if not v["cumple"]]
        elif juez is not None:
            fallas.append("el juez no dio un veredicto legible")
        lineas.append(f"- **{r.id}** «{r.mensaje}». Falla: {'; '.join(fallas)}.")
    lineas += [
        "",
        "## Costo",
        "",
        f"Asistente: {dolares(gasto.dolares)} ({dolares(gasto.dolares / max(len(resultados), 1))} "
        f"por pregunta); sin la caché habría sido {dolares(gasto.dolares_sin_cache)}.",
    ]
    if juez is not None:
        lineas.append(f"Juez: {dolares(juez.dolares)}.")
    lineas.append("")
    return "\n".join(lineas)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluación 7.3 de las respuestas sobre documentos"
    )
    parser.add_argument("--limite", type=int, default=None, help="Solo las primeras N de cada tipo")
    parser.add_argument("--solo", nargs="*", default=None, help="Ids de preguntas")
    parser.add_argument("--juez", default=JUEZ_POR_DEFECTO, help="Modelo juez, o 'ninguno'")
    parser.add_argument("--etiqueta", default="", help="Sufijo del nombre del informe")
    args = parser.parse_args()

    valores = entorno()
    modelo = modelo_del_entorno(valores)
    juez = (
        None
        if args.juez == "ninguno"
        else Juez(modelo_del_entorno(valores, args.juez, 4000), INSTRUCCIONES_DEL_JUEZ)
    )
    preguntas = leer_preguntas()
    if args.solo:
        preguntas = [p for p in preguntas if p["id"] in args.solo]
    if args.limite:
        preguntas = [
            p for tipo in _TIPOS for p in [q for q in preguntas if q["tipo"] == tipo][: args.limite]
        ]
    with Banco(valores, modelo).abierta() as tienda:
        resultados, gasto = correr(tienda, preguntas, juez)
    texto = informe(resultados, gasto, modelo.nombre, juez)
    nombre = modelo.nombre + (f"-{args.etiqueta}" if args.etiqueta else "")
    datos = {
        "modelo": modelo.nombre,
        "juez": juez.modelo.nombre if juez else None,
        "gasto": asdict(gasto),
        "gasto_del_juez": juez.dolares if juez else 0,
        "juez_ilegibles": juez.ilegibles if juez else [],
        "resultados": [asdict(r) for r in resultados],
    }
    ruta = guardar_informe(RUTA_RESULTADOS, nombre, texto, datos)
    print(texto)
    print(f"Informe: {ruta}")


if __name__ == "__main__":
    main()
