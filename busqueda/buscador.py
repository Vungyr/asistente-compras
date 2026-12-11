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
from dataclasses import dataclass, field, replace
from typing import Any, Literal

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
from busqueda.indexado import texto_del_producto
from busqueda.texto import clave_tipeo, sin_tildes

# Las búsquedas por vectores son exactas: se filtra primero y se ordena por distancia después.
# Un índice aproximado (HNSW) trae los vecinos más cercanos y recién después filtra, así que
# una búsqueda acotada a un producto o a ciertas condiciones puede perder resultados. Con
# unos pocos miles de filas, la búsqueda exacta tarda pocos milisegundos.

Orden = Literal["relevancia", "precio_menor", "precio_mayor"]

K_RRF = 60
LARGO_DE_LISTA = 50
UMBRAL_TRIGRAMAS = 0.35

_COLUMNAS = sql.SQL(
    "p.id, p.sku, p.nombre, p.marca, p.modelo, p.categoria, p.tipo, p.precio, p.stock, "
    "p.ancho_cm, p.alto_cm, p.profundidad_cm, p.capacidad, p.unidad_capacidad, p.pulgadas, "
    "p.potencia_w, p.etiquetas, p.compatible_con, p.atributos, p.caracteristicas, p.descripcion"
)


@dataclass(frozen=True)
class Configuracion:
    """Qué listas se usan y cómo se combinan. La evaluación compara configuraciones.

    En las consultas descriptivas (frases sin códigos de modelo) las listas de texto y de
    trigramas pesan `peso_texto_descriptivo` en la fusión y la de vectores pesa 1: una frase
    larga coincide por palabras con muchos productos que no sirven ("para que la notebook no
    se caliente" trae fundas para notebook). En las consultas con códigos o de una o dos
    palabras, todas las listas pesan lo mismo.
    """

    nombre: str = "hibrida_con_reordenador"
    texto: bool = True
    vectores: bool = True
    trigramas: bool = True
    reordenar: bool = True
    # Queda en 1 (todas las listas pesan igual). Con 0,25 mejoraban las consultas de
    # `consultas.yaml`, pero empeoraban las de validación: el ajuste no generalizaba.
    # Ver 02-DOCS/wiki/sdd/decisions.md.
    peso_texto_descriptivo: float = 1.0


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
    puntaje_reordenador: float | None = None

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
    milisegundos: float = 0.0  # total, incluido el reordenamiento
    milisegundos_reordenador: float = 0.0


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


def fusionar(
    listas: Mapping[str, Sequence[int]],
    k: int = K_RRF,
    pesos: Mapping[str, float] | None = None,
) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: suma de peso / (k + posición) en cada lista (peso 1 si falta)."""
    puntajes: dict[int, float] = {}
    for nombre, ids in listas.items():
        peso = 1.0 if pesos is None else pesos.get(nombre, 1.0)
        for posicion, id_ in enumerate(ids, start=1):
            puntajes[id_] = puntajes.get(id_, 0.0) + peso / (k + posicion)
    return sorted(puntajes.items(), key=lambda par: (-par[1], par[0]))


_CODIGO = re.compile(r"(?=\w*\d)(?=\w*[^\W\d])\w{3,}")


def es_descriptiva(texto: str) -> bool:
    """Frase de tres palabras o más sin códigos de modelo ("heladera con freezer abajo")."""
    palabras = clave_tipeo(texto).split()
    return len(palabras) >= 3 and not any(_CODIGO.fullmatch(p) for p in palabras)


def pesos_de_fusion(texto: str, config: Configuracion) -> dict[str, float]:
    """Pesos de la fusión; solo cambian cuando hay vectores y la consulta es descriptiva."""
    if not config.vectores or not es_descriptiva(texto):
        return {}
    peso = config.peso_texto_descriptivo
    return {"texto": peso, "trigramas": peso, "vectores": 1.0}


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


def _ordenar(
    filas: list[dict[str, Any]],
    listas: dict[str, list[int]],
    pesos: Mapping[str, float] | None = None,
) -> list[ProductoEncontrado]:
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
            for id_, puntaje in fusionar(listas, pesos=pesos)
            if id_ in por_id
        ),
        key=lambda p: p.datos["id"] not in exactos,  # el modelo exacto va primero
    )
    vistos = {p.datos["id"] for p in ordenados}
    ordenados.extend(ProductoEncontrado(f, 0.0, {}) for f in filas if f["id"] not in vistos)
    return ordenados


def _por_precio(productos: list[ProductoEncontrado], orden: Orden) -> list[ProductoEncontrado]:
    """Ordena por precio. Si hubo texto, primero lo que coincide con él y después el resto,
    así "silenciosa" más barata no trae primero algo barato que no es silencioso."""
    descendente = orden == "precio_mayor"

    def clave(p: ProductoEncontrado) -> tuple[bool, float, int]:
        precio = float(p.datos["precio"])
        return (not p.posiciones, -precio if descendente else precio, p.datos["id"])

    return sorted(productos, key=clave)


def descripcion_del_orden(texto: str, orden: Orden) -> str:
    """Cómo quedó ordenada la lista, en palabras, para que el modelo no tenga que verificarlo."""
    if orden == "precio_menor" or (orden == "relevancia" and not texto.strip()):
        return "del más barato al más caro"
    if orden == "precio_mayor":
        return "del más caro al más barato"
    return "por relevancia para el texto"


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


CANDIDATOS_A_REORDENAR = 20


def _reordenar_productos(
    texto: str, productos: list[ProductoEncontrado], reordenador: Reordenador
) -> list[ProductoEncontrado]:
    """Reordena los primeros candidatos que salieron de las listas.

    El modelo exacto queda primero y los productos que solo entraron por los filtros
    quedan al final, como estaban.
    """
    exactos = [p for p in productos if "modelo" in p.posiciones]
    listados = [p for p in productos if p.posiciones and "modelo" not in p.posiciones]
    resto = [p for p in productos if not p.posiciones]
    candidatos, sobrantes = listados[:CANDIDATOS_A_REORDENAR], listados[CANDIDATOS_A_REORDENAR:]
    puntajes = reordenador.puntuar(
        texto,
        [
            texto_del_producto(
                p.datos["nombre"], p.datos["caracteristicas"], p.datos["descripcion"]
            )
            for p in candidatos
        ],
    )
    reordenados = [
        replace(p, puntaje_reordenador=puntaje)
        for p, puntaje in sorted(zip(candidatos, puntajes, strict=True), key=lambda par: -par[1])
    ]
    return [*exactos, *reordenados, *sobrantes, *resto]


def buscar_productos(
    con: psycopg.Connection,
    texto: str,
    filtros: Filtros,
    modelo: ModeloDeEmbeddings | None,
    config: Configuracion = HIBRIDA,
    limite: int = 10,
    reordenador: Reordenador | None = None,
    orden: Orden = "relevancia",
) -> ResultadoDeProductos:
    """Busca productos. El reordenador se usa solo en consultas descriptivas ordenadas por
    relevancia: con un orden por precio, el precio decide.

    Si el texto nombra un tipo de producto ("pava", "funda"), la búsqueda se limita a ese
    tipo: los vectores siempre devuelven los productos más cercanos, aunque no se parezcan,
    y sin este límite la lista se completa con productos de otro tipo."""
    inicio = time.perf_counter()
    filtros = filtros.con_tipo_del_texto(texto)
    filas = _filas(con, filtros)
    listas = _listas_de_productos(con, texto, filtros, modelo, config)
    ordenados = _ordenar(filas, listas, pesos_de_fusion(texto, config))
    if orden != "relevancia":
        ordenados = _por_precio(ordenados, orden)
    reordenamiento = 0.0
    if (
        orden == "relevancia"
        and config.reordenar
        and reordenador is not None
        and es_descriptiva(texto)
        and listas
    ):
        inicio_reordenador = time.perf_counter()
        ordenados = _reordenar_productos(texto, ordenados, reordenador)
        reordenamiento = (time.perf_counter() - inicio_reordenador) * 1000
    productos = ordenados[:limite]
    verificar([p.datos for p in productos], filtros)
    diagnostico = _diagnosticar(con, filtros) if not filas and filtros.activos() else []
    return ResultadoDeProductos(
        productos=productos,
        condiciones_aplicadas=filtros.describir(),
        diagnostico=diagnostico,
        milisegundos=(time.perf_counter() - inicio) * 1000,
        milisegundos_reordenador=reordenamiento,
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
    if not clave_tipeo(texto):
        # Sin palabras no hay nada que comparar: el vector de un texto vacío da distancias
        # sin sentido y devolvería fragmentos cualquiera.
        return ResultadoDeDocumentos([], (time.perf_counter() - inicio) * 1000)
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
    fusionados = fusionar(listas, pesos=pesos_de_fusion(texto, config))[:candidatos]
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
