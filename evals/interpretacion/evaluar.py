"""Evaluación 7.2 de la interpretación de pedidos, con el modelo real.

Cada pedido de `pedidos.yaml` va como primer mensaje de una conversación nueva de Tomás
(sin compras). Se compara, condición por condición, lo que el asistente le pasa a
buscar_productos con lo esperado. Las dos partes se normalizan igual que en la herramienta:
"tele" y "televisores" son la misma categoría, y 55 y 55.0 el mismo número.

- Solo se comparan las claves de `esperado`; las de `prohibidas` no pueden aparecer.
- Las etiquetas se comparan como conjunto: una de más también cuenta como error, porque
  deja afuera productos que el cliente no descartó.
- Con `preguntar: true`, lo correcto es no buscar y preguntar por el dato que falta.
- Un precio que difiere en un peso cuenta como igual: "más de un palo" puede quedar como
  1.000.000 o 1.000.001, y ningún producto cuesta justo el borde.

Uso:
    uv run python -m evals.interpretacion.evaluar
    uv run python -m evals.interpretacion.evaluar --limite 5     # prueba corta
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from busqueda.filtros import FiltroInvalido, crear_filtros
from evals.conjuntos import leer_pedidos, sin_tildes
from evals.modelo_real import (
    Banco,
    Gasto,
    Tienda,
    Turno,
    avisar,
    dolares,
    entorno,
    guardar_informe,
    miles,
    modelo_del_entorno,
    porcentaje,
)

RUTA_RESULTADOS = Path("evals/interpretacion/resultados")
TIPOS = {
    "monto": "Montos coloquiales",
    "medida": "Medidas y tamaños",
    "carac": "Características",
    "comb": "Combinados",
    "vago": "Sin condiciones inventadas",
    "ambiguo": "Ambiguos: preguntar",
}


@dataclass
class ResultadoDePedido:
    id: str
    tipo: str
    texto: str
    correcto: bool
    esperado: dict[str, Any]
    aplicado: dict[str, Any] | None
    errores: list[str] = field(default_factory=list)
    condiciones_bien: int = 0
    condiciones: int = 0
    llamadas_invalidas: int = 0
    respuesta: str = ""


def normalizar(datos: dict[str, Any], marcas: list[str]) -> dict[str, Any]:
    sin_texto = {k: v for k, v in datos.items() if k not in ("texto", "orden")}
    activos = crear_filtros(sin_texto, marcas).activos()
    if "etiquetas" in activos:
        activos["etiquetas"] = sorted(activos["etiquetas"])
    return {k: float(v) if isinstance(v, int | float) else v for k, v in activos.items()}


def comparar(pedido: dict[str, Any], turno: Turno, marcas: list[str]) -> ResultadoDePedido:
    tipo = pedido["id"].split("-")[0]
    busquedas = turno.llamadas_a("buscar_productos")
    resultado = ResultadoDePedido(
        pedido["id"], tipo, pedido["texto"], False, pedido.get("esperado", {}), None,
        respuesta=turno.respuesta,
    )  # fmt: skip
    if turno.errores:
        resultado.errores.append(f"error en el turno: {turno.errores[0]}")
        return resultado
    if pedido.get("preguntar"):
        resultado.condiciones = 1
        if busquedas:
            resultado.errores.append("buscó en lugar de preguntar por el dato que falta")
            resultado.aplicado = busquedas[0].argumentos
        elif "?" not in turno.respuesta:
            resultado.errores.append("no buscó, pero tampoco hizo una pregunta")
        else:
            resultado.correcto = True
            resultado.condiciones_bien = 1
        return resultado

    aplicado: dict[str, Any] | None = None
    texto_aplicado = ""
    for llamada in busquedas:
        try:
            aplicado = normalizar(llamada.argumentos, marcas)
            texto_aplicado = str(llamada.argumentos.get("texto") or "")
            break
        except FiltroInvalido:
            resultado.llamadas_invalidas += 1
    if aplicado is None:
        resultado.errores.append(
            "no llamó a buscar_productos" if not busquedas else "todas las búsquedas eran inválidas"
        )
        resultado.condiciones = len(pedido.get("esperado", {})) + len(pedido.get("prohibidas", []))
        return resultado
    resultado.aplicado = {**aplicado, **({"texto": texto_aplicado} if texto_aplicado else {})}
    esperado = normalizar(pedido.get("esperado", {}), marcas)
    for clave, valor in esperado.items():
        resultado.condiciones += 1
        dado = aplicado.get(clave)
        if dado == valor or (
            clave.startswith("precio") and dado is not None and abs(dado - valor) <= 1
        ):
            resultado.condiciones_bien += 1
        else:
            resultado.errores.append(f"{clave}: esperado {valor}, aplicado {aplicado.get(clave)}")
    for clave in pedido.get("prohibidas", []):
        resultado.condiciones += 1
        if clave in aplicado:
            resultado.errores.append(f"{clave}: inventó {aplicado[clave]}")
        else:
            resultado.condiciones_bien += 1
    if "texto_contiene" in pedido:
        resultado.condiciones += 1
        if sin_tildes(pedido["texto_contiene"]) in sin_tildes(texto_aplicado):
            resultado.condiciones_bien += 1
        else:
            resultado.errores.append(
                f"texto: esperado que contenga «{pedido['texto_contiene']}», aplicado "
                f"«{texto_aplicado}»"
            )
    resultado.correcto = not resultado.errores
    return resultado


def correr(
    tienda: Tienda, pedidos: list[dict[str, Any]], progreso: Any = avisar
) -> tuple[list[ResultadoDePedido], Gasto]:
    gasto = Gasto()
    resultados = []
    marcas = list(tienda.recursos.marcas)
    for numero, pedido in enumerate(pedidos, start=1):
        turno = tienda.conversar(tienda.sesion("tomas"), pedido["texto"])
        gasto.sumar_turno(turno)
        resultado = comparar(pedido, turno, marcas)
        resultados.append(resultado)
        marca = "ok " if resultado.correcto else "MAL"
        progreso(f"[{numero}/{len(pedidos)}] {marca} {pedido['id']} {'; '.join(resultado.errores)}")
    return resultados, gasto


def informe(resultados: list[ResultadoDePedido], gasto: Gasto, modelo: str) -> str:
    por_tipo: dict[str, list[ResultadoDePedido]] = defaultdict(list)
    for r in resultados:
        por_tipo[r.tipo].append(r)
    correctos = sum(r.correcto for r in resultados)
    bien = sum(r.condiciones_bien for r in resultados)
    total = sum(r.condiciones for r in resultados)
    lineas = [
        "# Evaluación 7.2: interpretación de pedidos",
        "",
        f"Modelo: {modelo}. Pedidos: {len(resultados)}. Fecha de los datos: 2026-12-09.",
        "",
        f"Pedidos con todas las condiciones bien: **{correctos} de {len(resultados)} "
        f"({porcentaje(correctos, len(resultados))})**. Condiciones bien, una por una: {bien} de "
        f"{total} ({porcentaje(bien, total)}).",
        "",
        "| Tipo | Pedidos | Todo bien | Condiciones bien |",
        "|---|---:|---:|---:|",
    ]
    for tipo, nombre in TIPOS.items():
        grupo = por_tipo.get(tipo, [])
        if not grupo:
            continue
        ok = sum(r.correcto for r in grupo)
        cb = sum(r.condiciones_bien for r in grupo)
        ct = sum(r.condiciones for r in grupo)
        lineas.append(
            f"| {nombre} | {len(grupo)} | {ok} ({porcentaje(ok, len(grupo))}) | "
            f"{cb} de {ct} ({porcentaje(cb, ct)}) |"
        )
    invalidas = sum(r.llamadas_invalidas for r in resultados)
    lineas += [
        "",
        "Búsquedas rechazadas por condiciones inválidas, que el asistente corrigió solo: "
        f"{invalidas}.",
        "",
        "## Pedidos con errores",
        "",
    ]
    errados = [r for r in resultados if not r.correcto]
    if not errados:
        lineas.append("Ninguno.")
    for r in errados:
        lineas.append(f"- **{r.id}** «{r.texto}»: {'; '.join(r.errores)}.")
    lineas += [
        "",
        "## Costo",
        "",
        f"{gasto.llamadas} llamadas al modelo, {miles(gasto.entrada)} tokens de entrada "
        f"({miles(gasto.lectura_de_cache)} leídos de la caché) y {miles(gasto.salida)} de salida.",
        f"Costo total: {dolares(gasto.dolares)}; sin la caché habría sido "
        f"{dolares(gasto.dolares_sin_cache)}. Por pedido: "
        f"{dolares(gasto.dolares / max(len(resultados), 1))}.",
        "",
    ]
    return "\n".join(lineas)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluación 7.2 de la interpretación")
    parser.add_argument("--limite", type=int, default=None, help="Solo los primeros N pedidos")
    parser.add_argument("--solo", nargs="*", default=None, help="Ids de pedidos")
    parser.add_argument("--etiqueta", default="", help="Sufijo del nombre del informe")
    args = parser.parse_args()

    valores = entorno()
    modelo = modelo_del_entorno(valores)
    pedidos = leer_pedidos()
    if args.solo:
        pedidos = [p for p in pedidos if p["id"] in args.solo]
    if args.limite:
        pedidos = pedidos[: args.limite]
    banco = Banco(valores, modelo)
    with banco.abierta() as tienda:
        resultados, gasto = correr(tienda, pedidos)
    texto = informe(resultados, gasto, modelo.nombre)
    nombre = modelo.nombre + (f"-{args.etiqueta}" if args.etiqueta else "")
    ruta = guardar_informe(
        RUTA_RESULTADOS, nombre, texto,
        {"modelo": modelo.nombre, "gasto": asdict(gasto),
         "resultados": [asdict(r) for r in resultados]},
    )  # fmt: skip
    print(texto)
    print(f"Informe: {ruta}")


if __name__ == "__main__":
    main()
