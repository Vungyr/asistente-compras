"""Evaluación 7.1 de la búsqueda: funciona sin credencial del proveedor.

Corre las 140 consultas de `consultas.yaml` con cada configuración (solo texto, solo
vectores, híbrida e híbrida con reordenador) y calcula por tipo recall@5, recall@10, MRR,
productos que incumplen condiciones y latencia. Las diferencias entre configuraciones se
informan con intervalos de confianza al 95 % por bootstrap sobre las consultas.

Recall@k se calcula sobre min(relevantes, k): una consulta con 12 productos relevantes
tiene recall@5 = 1 si los cinco primeros son relevantes.

Uso:
    uv run python -m evals.busqueda.evaluar --embeddings multilingual-e5-small \\
        --reordenador mmarco-mminilm
    uv run python -m evals.busqueda.evaluar --embeddings ninguno   # sin descargar modelos
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from asistente.arranque import preparar_datos
from asistente.configuracion import leer_archivo_env
from busqueda.base import conninfo_de_la_base, crear_esquema
from busqueda.buscador import (
    CONFIGURACIONES,
    Configuracion,
    buscar_productos,
    consultar_documentos,
)
from busqueda.embeddings import ModeloDeEmbeddings, Reordenador
from busqueda.filtros import ProductoFueraDeCondicion, crear_filtros
from evals.conjuntos import (
    RUTA_CONSULTAS,
    RUTA_VALIDACION,
    leer_consultas,
    relevantes,
    sin_tildes,
)
from generacion.catalogo import Producto, leer_catalogo

RUTA_RESULTADOS = Path("evals/busqueda/resultados")
TIPOS_DE_PRODUCTO = ("nombre", "tipeo", "descriptiva", "sinonimo", "clase", "condiciones")


@dataclass(frozen=True)
class ResultadoDeConsulta:
    id: str
    tipo: str
    configuracion: str
    recall5: float
    recall10: float
    rr: float
    incumplen: int
    milisegundos: float
    devueltos: list[str]


def recall(ranking: Sequence[str], relevantes_: set[str], k: int) -> float:
    if not relevantes_:
        return 0.0
    return len(set(ranking[:k]) & relevantes_) / min(len(relevantes_), k)


def rango_reciproco(ranking: Sequence[str], es_relevante: Any) -> float:
    for posicion, elemento in enumerate(ranking, start=1):
        if es_relevante(elemento):
            return 1.0 / posicion
    return 0.0


def evaluar_consulta(
    con: psycopg.Connection,
    consulta: dict[str, Any],
    config: Configuracion,
    modelo: ModeloDeEmbeddings | None,
    reordenador: Reordenador | None,
    productos: list[Producto],
    marcas: Sequence[str],
) -> ResultadoDeConsulta:
    tipo = consulta["tipo"]
    if tipo in ("ficha", "politica"):
        documento = (
            f"ficha:{consulta['producto']}"
            if tipo == "ficha"
            else f"politica:{consulta['documento']}"
        )
        marca = sin_tildes(consulta["contiene"])
        resultado = consultar_documentos(
            con,
            consulta["texto"],
            modelo,
            reordenador,
            config,
            sku=consulta["producto"] if tipo == "ficha" and consulta["acotar"] else None,
            solo_politicas=tipo == "politica",
            limite=10,
        )
        claves = [f"{f.documento}#{f.seccion}#{f.parte}" for f in resultado.fragmentos]
        aciertos = {
            f"{f.documento}#{f.seccion}#{f.parte}"
            for f in resultado.fragmentos
            if f.documento == documento and marca in sin_tildes(f.texto)
        }
        rr = rango_reciproco(claves, lambda c: c in aciertos)
        acierto5 = float(rr >= 1 / 5)
        return ResultadoDeConsulta(
            consulta["id"], tipo, config.nombre, acierto5, float(rr >= 1 / 10), rr, 0,
            resultado.milisegundos, claves,
        )  # fmt: skip

    filtros = crear_filtros(consulta.get("filtros") or {}, marcas)
    try:
        resultado_p = buscar_productos(
            con, consulta["texto"], filtros, modelo, config, limite=10, reordenador=reordenador
        )
    except ProductoFueraDeCondicion:
        return ResultadoDeConsulta(consulta["id"], tipo, config.nombre, 0.0, 0.0, 0.0, 1, 0.0, [])
    devueltos = [p.sku for p in resultado_p.productos]
    if tipo == "sin_resultado":
        condiciones = {d.condicion for d in resultado_p.diagnostico if d.resultados_sin_ella}
        exito = float(not devueltos and consulta["falla"] in condiciones)
        return ResultadoDeConsulta(
            consulta["id"], tipo, config.nombre, exito, exito, exito, len(devueltos),
            resultado_p.milisegundos, devueltos,
        )  # fmt: skip
    esperados = relevantes(consulta, productos)
    return ResultadoDeConsulta(
        consulta["id"],
        tipo,
        config.nombre,
        recall(devueltos, esperados, 5),
        recall(devueltos, esperados, 10),
        rango_reciproco(devueltos, lambda s: s in esperados),
        # Si el texto nombra un tipo de producto, lo que se devuelve de otro tipo es relleno.
        sum(s not in esperados for s in devueltos) if tipo == "clase" else 0,
        resultado_p.milisegundos,
        devueltos,
    )


def intervalo_bootstrap(
    diferencias: Sequence[float], repeticiones: int = 2000, semilla: int = 0
) -> tuple[float, float, float]:
    """Media de las diferencias e intervalo de confianza al 95 % por percentiles."""
    azar = random.Random(semilla)
    n = len(diferencias)
    medias = sorted(statistics.fmean(azar.choices(diferencias, k=n)) for _ in range(repeticiones))
    return (
        statistics.fmean(diferencias),
        medias[int(0.025 * repeticiones)],
        medias[int(0.975 * repeticiones) - 1],
    )


def percentil(valores: Sequence[float], p: float) -> float:
    ordenados = sorted(valores)
    if not ordenados:
        return 0.0
    indice = min(len(ordenados) - 1, max(0, round(p / 100 * (len(ordenados) - 1))))
    return ordenados[indice]


def resumir(resultados: Sequence[ResultadoDeConsulta]) -> dict[str, Any]:
    por_config: dict[str, list[ResultadoDeConsulta]] = defaultdict(list)
    for r in resultados:
        por_config[r.configuracion].append(r)
    tabla: dict[str, Any] = {}
    for config, filas in por_config.items():
        por_tipo: dict[str, list[ResultadoDeConsulta]] = defaultdict(list)
        for r in filas:
            por_tipo[r.tipo].append(r)
        tabla[config] = {
            "tipos": {
                tipo: {
                    "consultas": len(rs),
                    "recall5": statistics.fmean(r.recall5 for r in rs),
                    "recall10": statistics.fmean(r.recall10 for r in rs),
                    "mrr": statistics.fmean(r.rr for r in rs),
                }
                for tipo, rs in por_tipo.items()
            },
            "mrr_total": statistics.fmean(r.rr for r in filas),
            "incumplen": sum(r.incumplen for r in filas if r.tipo != "sin_resultado"),
            "p50_ms": percentil([r.milisegundos for r in filas], 50),
            "p95_ms": percentil([r.milisegundos for r in filas], 95),
        }
    return tabla


def comparar(
    resultados: Sequence[ResultadoDeConsulta], a: str, b: str, metrica: str = "rr"
) -> tuple[float, float, float]:
    """Diferencia de una métrica (a menos b) por consulta, con su intervalo."""
    valor = {(r.configuracion, r.id): getattr(r, metrica) for r in resultados}
    ids = sorted({r.id for r in resultados})
    return intervalo_bootstrap([valor[(a, i)] - valor[(b, i)] for i in ids])


def informe(
    resultados: Sequence[ResultadoDeConsulta], embeddings: str, reordenador: str | None
) -> str:
    tabla = resumir(resultados)
    configs = list(tabla)
    tipos = list(dict.fromkeys(r.tipo for r in resultados))
    lineas = [
        f"# Evaluación de la búsqueda: {embeddings}"
        + (f" con {reordenador}" if reordenador else ""),
        "",
        f"Fecha: {date.today().isoformat()}. Consultas: {len({r.id for r in resultados})}.",
        "",
        "## MRR por tipo",
        "",
        "| Tipo | " + " | ".join(configs) + " |",
        "|---|" + "---|" * len(configs),
    ]
    for tipo in tipos:
        valores = [f"{tabla[c]['tipos'][tipo]['mrr']:.3f}" for c in configs]
        lineas.append(f"| {tipo} | " + " | ".join(valores) + " |")
    lineas.append("| **total** | " + " | ".join(f"{tabla[c]['mrr_total']:.3f}" for c in configs))
    lineas[-1] += " |"
    lineas += ["", "## Recall@5 y recall@10 por tipo", ""]
    lineas += ["| Tipo | " + " | ".join(configs) + " |", "|---|" + "---|" * len(configs)]
    for tipo in tipos:
        valores = [
            f"{tabla[c]['tipos'][tipo]['recall5']:.2f} / {tabla[c]['tipos'][tipo]['recall10']:.2f}"
            for c in configs
        ]
        lineas.append(f"| {tipo} | " + " | ".join(valores) + " |")
    lineas += ["", "## Condiciones y latencia", ""]
    lineas += [
        "| Configuración | Productos que incumplen | p50 (ms) | p95 (ms) |",
        "|---|---|---|---|",
    ]
    for c in configs:
        t = tabla[c]
        lineas.append(f"| {c} | {t['incumplen']} | {t['p50_ms']:.0f} | {t['p95_ms']:.0f} |")
    lineas += ["", "## Diferencias entre configuraciones, con intervalo al 95 %", ""]
    lineas += ["| Comparación | Métrica | Diferencia | Intervalo |", "|---|---|---|---|"]
    for a, b in zip(configs[1:], configs[:-1], strict=True):
        for metrica, nombre in (("rr", "MRR"), ("recall5", "recall@5"), ("recall10", "recall@10")):
            media, bajo, alto = comparar(resultados, a, b, metrica)
            lineas.append(
                f"| {a} menos {b} | {nombre} | {media:+.3f} | [{bajo:+.3f}, {alto:+.3f}] |"
            )
    return "\n".join(lineas) + "\n"


def correr(
    con: psycopg.Connection,
    modelo: ModeloDeEmbeddings | None,
    reordenador: Reordenador | None,
    configuraciones: Sequence[Configuracion] = CONFIGURACIONES,
    consultas: Sequence[dict[str, Any]] | None = None,
) -> list[ResultadoDeConsulta]:
    """Sin modelo de embeddings solo tiene sentido la búsqueda por texto y trigramas."""
    if modelo is None:
        configuraciones = [c for c in configuraciones if not c.vectores]
    preparar_datos(con, modelo, date.today())
    productos = leer_catalogo()
    marcas = sorted({p.marca for p in productos})
    consultas = leer_consultas() if consultas is None else consultas
    return [
        evaluar_consulta(con, c, config, modelo, reordenador, productos, marcas)
        for config in configuraciones
        for c in consultas
    ]


def _conexion_de_evaluacion() -> psycopg.Connection:
    """Base `<POSTGRES_DB>_evaluacion`, aparte de la de desarrollo."""
    entorno = {**leer_archivo_env(), **os.environ}
    nombre = f"{entorno.get('POSTGRES_DB') or 'tienda'}_evaluacion"
    with psycopg.connect(conninfo_de_la_base(entorno), autocommit=True) as admin:
        existe = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nombre,))
        if existe.fetchone() is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    con = psycopg.connect(conninfo_de_la_base(entorno, base=nombre))
    crear_esquema(con)
    return con


def main() -> None:
    from busqueda.modelos_locales import EMBEDDINGS, REORDENADORES

    parser = argparse.ArgumentParser(description="Evaluación 7.1 de la búsqueda")
    parser.add_argument("--embeddings", required=True, choices=[*EMBEDDINGS, "ninguno"])
    parser.add_argument("--reordenador", choices=list(REORDENADORES))
    parser.add_argument(
        "--conjunto", choices=["consultas", "validacion"], default="consultas",
        help="validacion: las 15 consultas descriptivas reservadas para medir el resultado final",
    )  # fmt: skip
    parser.add_argument("--etiqueta", default="", help="Sufijo del nombre del informe")
    parser.add_argument(
        "--peso-texto", type=float, default=None,
        help="Peso de texto y trigramas en las consultas descriptivas (por defecto, el del código)",
    )  # fmt: skip
    args = parser.parse_args()

    from busqueda.modelos_locales import EmbeddingsLocales, ReordenadorLocal

    modelo = None if args.embeddings == "ninguno" else EmbeddingsLocales(args.embeddings)
    reordenador = ReordenadorLocal(args.reordenador) if args.reordenador else None
    nombre = args.embeddings + (f"+{args.reordenador}" if args.reordenador else "")
    if args.conjunto == "validacion":
        nombre += "-validacion"
    if args.etiqueta:
        nombre += f"-{args.etiqueta}"
    consultas = leer_consultas(RUTA_VALIDACION if args.conjunto == "validacion" else RUTA_CONSULTAS)

    configuraciones = list(CONFIGURACIONES)
    if args.peso_texto is not None:
        configuraciones = [
            replace(c, peso_texto_descriptivo=args.peso_texto) for c in CONFIGURACIONES
        ]

    with _conexion_de_evaluacion() as con:
        resultados = correr(con, modelo, reordenador, configuraciones, consultas=consultas)
    RUTA_RESULTADOS.mkdir(parents=True, exist_ok=True)
    texto = informe(resultados, args.embeddings, args.reordenador)
    (RUTA_RESULTADOS / f"{nombre}.md").write_text(texto, encoding="utf-8")
    (RUTA_RESULTADOS / f"{nombre}.json").write_text(
        json.dumps([asdict(r) for r in resultados], ensure_ascii=False, indent=1), "utf-8"
    )
    print(texto)


if __name__ == "__main__":
    main()
