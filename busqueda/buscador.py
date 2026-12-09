"""Las dos búsquedas: productos para comprar y fragmentos de fichas y políticas.

`buscar_productos` aplica las condiciones como filtros en SQL y, dentro de lo filtrado,
ordena con tres listas (texto, vectores y trigramas) combinadas con Reciprocal Rank Fusion.
Si no hay resultados, quita cada condición por separado para decir cuál vacía la lista.
Antes de devolver, verifica en código que cada producto cumple todas las condiciones.

`consultar_documentos` combina texto y vectores sobre los fragmentos y, si hay un
reordenador, reordena los primeros candidatos con él.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from busqueda.embeddings import ModeloDeEmbeddings, Reordenador
from busqueda.filtros import (
    Filtros,
    condiciones_sql,
    distancia,
    expandir_consulta,
    incumplimientos,
    verificar,
)
from busqueda.texto import clave_tipeo, sin_tildes

# Las búsquedas por vectores son exactas: se filtra primero y se ordena por distancia después.
# Un índice aproximado (HNSW) trae los vecinos más cercanos y recién después filtra, así que
# una búsqueda acotada a un producto o a ciertas condiciones puede perder resultados. Con
# unos pocos miles de filas, la búsqueda exacta tarda pocos milisegundos.

K_RRF = 60
LARGO_DE_LISTA = 50
UMBRAL_TRIGRAMAS = 0.35

_COLUMNAS = sql.SQL(
    "p.id, p.sku, p.nombre, p.marca, p.modelo, p.categoria, p.tipo, p.precio, p.stock, "
    "p.ancho_cm, p.alto_cm, p.profundidad_cm, p.capacidad, p.unidad_capacidad, p.pulgadas, "
    "p.potencia_w, p.etiquetas, p.compatible_con, p.atributos"
)


@dataclass(frozen=True)
class Configuracion:
    """Qué listas se usan. La evaluación compara configuraciones."""

    nombre: str = "hibrida_con_reordenador"
    texto: bool = True
    vectores: bool = True
    trigramas: bool = True
    reordenar: bool = True


SOLO_TEXTO = Configuracion("solo_texto", vectores=False, reordenar=False)
SOLO_VECTORES = Configuracion("solo_vectores", texto=False, trigramas=False, reordenar=False)
HIBRIDA = Configuracion("hibrida", reordenar=False)
HIBRIDA_CON_REORDENADOR = Configuracion()
CONFIGURACIONES = (SOLO_TEXTO, SOLO_VECTORES, HIBRIDA, HIBRIDA_CON_REORDENADOR)


@dataclass(frozen=True)
class ProductoEncontrado:
    datos: dict[str, Any]
    puntaje: float
    posiciones: dict[str, int]  # lista -> posición (1 es la primera)

    @property
    def sku(self) -> str:
        return str(self.datos["sku"])


@dataclass(frozen=True)
class Diagnostico:
    """Qué pasa si se quita una condición cuando la búsqueda no trae nada."""

    condicion: str
    resultados_sin_ella: int
    mas_cercano: dict[str, Any] | None
    incumplimientos: list[str]


@dataclass(frozen=True)
class ResultadoDeProductos:
    productos: list[ProductoEncontrado]
    condiciones_aplicadas: list[str]
    diagnostico: list[Diagnostico] = field(default_factory=list)
    milisegundos: float = 0.0


@dataclass(frozen=True)
class FragmentoEncontrado:
    documento: str
    seccion: str
    parte: int
    texto: str
    sku: str | None
    politica: str | None
    puntaje: float
    posiciones: dict[str, int]
    puntaje_reordenador: float | None = None


@dataclass(frozen=True)
class ResultadoDeDocumentos:
    fragmentos: list[FragmentoEncontrado]
    milisegundos: float = 0.0  # total, incluido el reordenamiento
    milisegundos_reordenador: float = 0.0


def consulta_de_texto(texto: str) -> str | None:
    """Consulta `to_tsquery` que acepta cualquiera de las palabras (O lógico).

    Los códigos van en las dos formas: "CX-TV556X" aporta "cx", "tv556x" y "cxtv556x",
    porque el índice guarda las partes y el cliente a veces escribe el código junto.
    """
    sueltas = re.split(r"[^\w]+", sin_tildes(texto.lower()).replace("_", " "))
    juntas = clave_tipeo(texto).replace("_", " ").split()
    palabras = [p for p in [*sueltas, *juntas] if len(p) > 1]
    return " | ".join(dict.fromkeys(palabras)) or None


def _modelos_exactos(con: psycopg.Connection, texto: str, where: sql.Composed | sql.SQL,
                     parametros: Sequence[Any]) -> list[int]:  # fmt: skip
    """Productos cuyo código de modelo aparece entero en la consulta, con o sin guiones."""
    claves = set(clave_tipeo(texto).split())
    if not claves:
        return []
    return _ids(
        con,
        sql.SQL(
            "SELECT p.id FROM productos p WHERE ({}) "
            "AND lower(replace(p.modelo, '-', '')) = ANY(%s) ORDER BY p.id"
        ).format(where),
        [*parametros, list(claves)],
    )


def fusionar(listas: Mapping[str, Sequence[int]], k: int = K_RRF) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: suma de 1 / (k + posición) en cada lista."""
    puntajes: dict[int, float] = {}
    for ids in listas.values():
        for posicion, id_ in enumerate(ids, start=1):
            puntajes[id_] = puntajes.get(id_, 0.0) + 1.0 / (k + posicion)
    return sorted(puntajes.items(), key=lambda par: (-par[1], par[0]))


def _ids(con: psycopg.Connection, consulta: sql.Composed, parametros: Sequence[Any]) -> list[int]:
    return [fila[0] for fila in con.execute(consulta, parametros).fetchall()]


def _listas_de_productos(
    con: psycopg.Connection,
    texto: str,
    filtros: Filtros,
    modelo: ModeloDeEmbeddings | None,
    config: Configuracion,
) -> dict[str, list[int]]:
    where, parametros = condiciones_sql(filtros)
    listas: dict[str, list[int]] = {}
    if not texto.strip():
        return listas
    exactos = _modelos_exactos(con, texto, where, parametros)
    if exactos:
        listas["modelo"] = exactos
    consulta = consulta_de_texto(expandir_consulta(texto))
    if config.texto and consulta:
        listas["texto"] = _ids(
            con,
            sql.SQL(
                "SELECT p.id FROM productos p, to_tsquery('castellano', %s) q "
                "WHERE ({}) AND p.nombre_busqueda @@ q "
                "ORDER BY ts_rank_cd(p.nombre_busqueda, q) DESC, p.id LIMIT %s"
            ).format(where),
            [consulta, *parametros, LARGO_DE_LISTA],
        )
    if config.trigramas:
        clave = clave_tipeo(texto)
        listas["trigramas"] = _ids(
            con,
            sql.SQL(
                "SELECT p.id FROM productos p WHERE ({}) "
                "AND word_similarity(%s, p.clave_tipeo) >= %s "
                "ORDER BY word_similarity(%s, p.clave_tipeo) DESC, p.id LIMIT %s"
            ).format(where),
            [*parametros, clave, UMBRAL_TRIGRAMAS, clave, LARGO_DE_LISTA],
        )
    if config.vectores and modelo is not None:
        vector = np.asarray(modelo.consulta(expandir_consulta(texto)), dtype=np.float32)
        listas["vectores"] = _ids(
            con,
            # Búsqueda exacta: primero el filtro y después la distancia (ver arriba, junto a K_RRF).
            sql.SQL(
                "WITH candidatos AS MATERIALIZED (SELECT p.id, p.embedding FROM productos p "
                "WHERE ({}) AND p.embedding IS NOT NULL) "
                "SELECT id FROM candidatos ORDER BY embedding <=> %s, id LIMIT %s"
            ).format(where),
            [*parametros, vector, LARGO_DE_LISTA],
        )
    return listas


def _filas(con: psycopg.Connection, filtros: Filtros) -> list[dict[str, Any]]:
    where, parametros = condiciones_sql(filtros)
    with con.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL("SELECT {} FROM productos p WHERE ({}) ORDER BY p.precio, p.id").format(
                _COLUMNAS, where
            ),
            parametros,
        )
        return [_a_python(fila) for fila in cur.fetchall()]


def _a_python(fila: dict[str, Any]) -> dict[str, Any]:
    return {k: (float(v) if hasattr(v, "is_finite") else v) for k, v in fila.items()}


def _ordenar(filas: list[dict[str, Any]], listas: dict[str, list[int]]) -> list[ProductoEncontrado]:
    """Modelo exacto, luego lo que aparece en alguna lista por RRF, luego el resto por precio."""
    por_id = {fila["id"]: fila for fila in filas}
    posiciones = {
        id_: {nombre: ids.index(id_) + 1 for nombre, ids in listas.items() if id_ in ids}
        for id_ in por_id
    }
    exactos = set(listas.get("modelo", []))
    ordenados = sorted(
        (
            ProductoEncontrado(por_id[id_], puntaje, posiciones[id_])
            for id_, puntaje in fusionar(listas)
            if id_ in por_id
        ),
        key=lambda p: p.datos["id"] not in exactos,  # el modelo exacto va primero
    )
    vistos = {p.datos["id"] for p in ordenados}
    ordenados.extend(ProductoEncontrado(f, 0.0, {}) for f in filas if f["id"] not in vistos)
    return ordenados


def _condiciones_sueltas(filtros: Filtros) -> list[tuple[str, Filtros]]:
    """Cada condición por separado, con los filtros que quedan al quitarla."""
    sueltas: list[tuple[str, Filtros]] = []
    for nombre, valor in filtros.activos().items():
        if nombre == "etiquetas":
            for etiqueta in valor:
                restantes = tuple(e for e in valor if e != etiqueta)
                sueltas.append((f"etiqueta:{etiqueta}", Filtros(**{
                    **filtros.activos(), "etiquetas": restantes
                })))  # fmt: skip
        else:
            sueltas.append((nombre, filtros.sin(nombre)))
    return sueltas


def _diagnosticar(con: psycopg.Connection, filtros: Filtros) -> list[Diagnostico]:
    diagnosticos: list[Diagnostico] = []
    for nombre, relajados in _condiciones_sueltas(filtros):
        filas = _filas(con, relajados)
        cercano = min(filas, key=lambda f: (distancia(f, filtros), f["precio"]), default=None)
        diagnosticos.append(
            Diagnostico(
                condicion=nombre,
                resultados_sin_ella=len(filas),
                mas_cercano=cercano,
                incumplimientos=incumplimientos(cercano, filtros) if cercano else [],
            )
        )
    # Primero la condición cuyo producto más cercano se aleja menos de lo pedido: quitar la
    # categoría trae muchos resultados, pero ninguno sirve.
    return sorted(
        diagnosticos,
        key=lambda d: (
            float("inf") if d.mas_cercano is None else distancia(d.mas_cercano, filtros),
            -d.resultados_sin_ella,
        ),
    )


def buscar_productos(
    con: psycopg.Connection,
    texto: str,
    filtros: Filtros,
    modelo: ModeloDeEmbeddings | None,
    config: Configuracion = HIBRIDA,
    limite: int = 10,
) -> ResultadoDeProductos:
    inicio = time.perf_counter()
    filas = _filas(con, filtros)
    listas = _listas_de_productos(con, texto, filtros, modelo, config)
    productos = _ordenar(filas, listas)[:limite]
    verificar([p.datos for p in productos], filtros)
    diagnostico = _diagnosticar(con, filtros) if not filas and filtros.activos() else []
    return ResultadoDeProductos(
        productos=productos,
        condiciones_aplicadas=filtros.describir(),
        diagnostico=diagnostico,
        milisegundos=(time.perf_counter() - inicio) * 1000,
    )


def _alcance(sku: str | None, solo_politicas: bool) -> tuple[sql.SQL, list[Any]]:
    if sku:
        return sql.SQL("f.producto_id = (SELECT id FROM productos WHERE sku = %s)"), [sku]
    if solo_politicas:
        return sql.SQL("f.politica IS NOT NULL"), []
    return sql.SQL("TRUE"), []


def consultar_documentos(
    con: psycopg.Connection,
    texto: str,
    modelo: ModeloDeEmbeddings | None,
    reordenador: Reordenador | None = None,
    config: Configuracion = HIBRIDA_CON_REORDENADOR,
    sku: str | None = None,
    solo_politicas: bool = False,
    limite: int = 5,
    candidatos: int = 20,
) -> ResultadoDeDocumentos:
    inicio = time.perf_counter()
    where, parametros = _alcance(sku, solo_politicas)
    listas: dict[str, list[int]] = {}
    consulta = consulta_de_texto(texto)
    if config.texto and consulta:
        listas["texto"] = _ids(
            con,
            sql.SQL(
                "SELECT f.id FROM fragmentos f, to_tsquery('castellano', %s) q "
                "WHERE ({}) AND f.texto_busqueda @@ q "
                "ORDER BY ts_rank_cd(f.texto_busqueda, q) DESC, f.id LIMIT %s"
            ).format(where),
            [consulta, *parametros, LARGO_DE_LISTA],
        )
    if config.vectores and modelo is not None:
        vector = np.asarray(modelo.consulta(texto), dtype=np.float32)
        listas["vectores"] = _ids(
            con,
            sql.SQL(
                "WITH candidatos AS MATERIALIZED (SELECT f.id, f.embedding FROM fragmentos f "
                "WHERE ({})) "
                "SELECT id FROM candidatos ORDER BY embedding <=> %s, id LIMIT %s"
            ).format(where),
            [*parametros, vector, LARGO_DE_LISTA],
        )
    fusionados = fusionar(listas)[:candidatos]
    ids = [id_ for id_, _ in fusionados]
    with con.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT f.id, f.documento, f.seccion, f.parte, f.texto, f.politica, p.sku "
            "FROM fragmentos f LEFT JOIN productos p ON p.id = f.producto_id "
            "WHERE f.id = ANY(%s)",
            (ids,),
        )
        por_id = {fila["id"]: fila for fila in cur.fetchall()}
    encontrados = [
        FragmentoEncontrado(
            documento=por_id[id_]["documento"],
            seccion=por_id[id_]["seccion"],
            parte=por_id[id_]["parte"],
            texto=por_id[id_]["texto"],
            sku=por_id[id_]["sku"],
            politica=por_id[id_]["politica"],
            puntaje=puntaje,
            posiciones={n: lista.index(id_) + 1 for n, lista in listas.items() if id_ in lista},
        )
        for id_, puntaje in fusionados
    ]
    reordenamiento = 0.0
    if config.reordenar and reordenador is not None and encontrados:
        inicio_reordenador = time.perf_counter()
        puntajes = reordenador.puntuar(texto, [f.texto for f in encontrados])
        reordenamiento = (time.perf_counter() - inicio_reordenador) * 1000
        encontrados = [
            FragmentoEncontrado(**{**f.__dict__, "puntaje_reordenador": p})
            for f, p in sorted(zip(encontrados, puntajes, strict=True), key=lambda par: -par[1])
        ]
    return ResultadoDeDocumentos(
        encontrados[:limite], (time.perf_counter() - inicio) * 1000, reordenamiento
    )
