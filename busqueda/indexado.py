"""Indexado de productos y fragmentos con embeddings, incremental por hash.

Al arrancar, si el modelo de embeddings configurado no es el que figura en la tabla
`indice`, se reindexa todo y se recrea la columna con la dimensión nueva. Si es el mismo,
solo se calculan los embeddings de los fragmentos nuevos o cuyo texto cambió, y se borran
los que ya no existen. Los productos tienen su propio embedding, sobre el nombre y la
descripción, que se recalcula con el mismo criterio.

Sin modelo (EMBEDDINGS=ninguno) se guardan los fragmentos sin vectores y se quitan las
columnas de embeddings; si después se configura un modelo, se reindexa todo.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import psycopg
from psycopg import sql

from busqueda.embeddings import ModeloDeEmbeddings
from busqueda.fragmentos import Fragmento

TAMANO_DE_LOTE = 32


@dataclass(frozen=True)
class ResumenDelIndexado:
    completo: bool
    nuevos: int
    actualizados: int
    borrados: int
    sin_cambios: int
    productos_actualizados: int

    @property
    def embeddings_calculados(self) -> int:
        return self.nuevos + self.actualizados + self.productos_actualizados


def texto_del_producto(nombre: str, descripcion: str) -> str:
    """Texto con el que se calcula el embedding de un producto."""
    return f"{nombre}. {descripcion}".strip()


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _indexar_productos(con: psycopg.Connection, modelo: ModeloDeEmbeddings) -> int:
    pendientes: list[tuple[int, str, str]] = []
    for id_, nombre, descripcion, hash_guardado in con.execute(
        "SELECT id, nombre, descripcion, hash_embedding FROM productos ORDER BY id"
    ).fetchall():
        texto = texto_del_producto(nombre, descripcion)
        if _hash(texto) != hash_guardado:
            pendientes.append((id_, texto, _hash(texto)))
    vectores = _embeddings(modelo, [texto for _, texto, _ in pendientes])
    with con.cursor() as cur:
        for (id_, _, hash_nuevo), vector in zip(pendientes, vectores, strict=True):
            cur.execute(
                "UPDATE productos SET embedding = %s, hash_embedding = %s WHERE id = %s",
                (vector, hash_nuevo, id_),
            )
    return len(pendientes)


def modelo_indexado(con: psycopg.Connection) -> tuple[str, int] | None:
    fila = con.execute("SELECT modelo_embeddings, dimension FROM indice").fetchone()
    return (fila[0], fila[1]) if fila else None


def _recrear_columnas(con: psycopg.Connection, dimension: int) -> None:
    for tabla in ("productos", "fragmentos"):
        indice = sql.Identifier(f"{tabla}_embedding")
        con.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(indice))
        con.execute(
            sql.SQL("ALTER TABLE {} DROP COLUMN IF EXISTS embedding").format(sql.Identifier(tabla))
        )
        con.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN embedding vector({})").format(
                sql.Identifier(tabla), sql.Literal(dimension)
            )
        )
        con.execute(
            sql.SQL("CREATE INDEX {} ON {} USING hnsw (embedding vector_cosine_ops)").format(
                indice, sql.Identifier(tabla)
            )
        )
    con.execute("UPDATE productos SET hash_embedding = NULL")


def _embeddings(modelo: ModeloDeEmbeddings, textos: Sequence[str]) -> list[np.ndarray]:
    vectores: list[np.ndarray] = []
    for inicio in range(0, len(textos), TAMANO_DE_LOTE):
        lote = modelo.documentos(textos[inicio : inicio + TAMANO_DE_LOTE])
        vectores.extend(np.asarray(v, dtype=np.float32) for v in lote)
    return vectores


def _ids_de_productos(con: psycopg.Connection) -> dict[str, int]:
    return dict(con.execute("SELECT sku, id FROM productos").fetchall())


def _quitar_columnas(con: psycopg.Connection) -> None:
    for tabla in ("productos", "fragmentos"):
        con.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(sql.Identifier(f"{tabla}_embedding")))
        con.execute(
            sql.SQL("ALTER TABLE {} DROP COLUMN IF EXISTS embedding").format(sql.Identifier(tabla))
        )
    con.execute("UPDATE productos SET hash_embedding = NULL")
    con.execute("DELETE FROM indice")


_ACTUALIZAR = (
    "ON CONFLICT (documento, seccion, parte) DO UPDATE SET "
    "producto_id = EXCLUDED.producto_id, politica = EXCLUDED.politica, "
    "texto = EXCLUDED.texto, hash_texto = EXCLUDED.hash_texto"
)
_INSERTAR_SIN_VECTOR = (
    "INSERT INTO fragmentos (producto_id, politica, documento, seccion, parte, texto, "
    "hash_texto) VALUES (%s, %s, %s, %s, %s, %s, %s) " + _ACTUALIZAR
)
_INSERTAR_CON_VECTOR = (
    "INSERT INTO fragmentos (producto_id, politica, documento, seccion, parte, texto, "
    "hash_texto, embedding) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
    + _ACTUALIZAR
    + ", embedding = EXCLUDED.embedding"
)


def indexar(
    con: psycopg.Connection,
    fragmentos: Sequence[Fragmento],
    modelo: ModeloDeEmbeddings | None,
) -> ResumenDelIndexado:
    """Deja la tabla de fragmentos igual a `fragmentos`, con sus embeddings al día."""
    claves = [f.clave for f in fragmentos]
    if len(set(claves)) != len(claves):
        raise ValueError("Hay fragmentos con la misma clave (documento, sección, parte)")

    productos = _ids_de_productos(con)
    faltantes = {f.sku for f in fragmentos if f.sku and f.sku not in productos}
    if faltantes:
        raise ValueError(f"Fragmentos de productos que no están cargados: {sorted(faltantes)}")

    anterior = modelo_indexado(con)
    if modelo is None:
        completo = anterior is not None
        if completo:
            _quitar_columnas(con)
    else:
        completo = anterior != (modelo.nombre, modelo.dimension)
    if modelo is not None and completo:
        con.execute("DELETE FROM fragmentos")
        _recrear_columnas(con, modelo.dimension)
        con.execute(
            "INSERT INTO indice (modelo_embeddings, dimension) VALUES (%s, %s) "
            "ON CONFLICT (unico) DO UPDATE SET modelo_embeddings = EXCLUDED.modelo_embeddings, "
            "dimension = EXCLUDED.dimension, creado_en = now()",
            (modelo.nombre, modelo.dimension),
        )

    existentes: dict[tuple[str, str, int], tuple[int, str]] = {
        (documento, seccion, parte): (id_, hash_texto)
        for id_, documento, seccion, parte, hash_texto in con.execute(
            "SELECT id, documento, seccion, parte, hash_texto FROM fragmentos"
        ).fetchall()
    }

    nuevos = [f for f in fragmentos if f.clave not in existentes]
    cambiados = [
        f for f in fragmentos if f.clave in existentes and existentes[f.clave][1] != f.hash_texto
    ]
    vigentes = set(claves)
    sobrantes = [id_ for clave, (id_, _) in existentes.items() if clave not in vigentes]

    pendientes = nuevos + cambiados
    vectores: list[np.ndarray | None] = (
        [None] * len(pendientes)
        if modelo is None
        else list(_embeddings(modelo, [f.texto for f in pendientes]))
    )

    if sobrantes:
        con.execute("DELETE FROM fragmentos WHERE id = ANY(%s)", (sobrantes,))
    with con.cursor() as cur:
        for fragmento, vector in zip(pendientes, vectores, strict=True):
            producto_id = productos[fragmento.sku] if fragmento.sku else None
            valores = [
                producto_id,
                fragmento.politica,
                fragmento.documento,
                fragmento.seccion,
                fragmento.parte,
                fragmento.texto,
                fragmento.hash_texto,
            ]
            if modelo is None:
                cur.execute(_INSERTAR_SIN_VECTOR, valores)
            else:
                cur.execute(_INSERTAR_CON_VECTOR, [*valores, vector])
    productos_actualizados = 0 if modelo is None else _indexar_productos(con, modelo)
    con.commit()
    return ResumenDelIndexado(
        completo=completo,
        nuevos=len(nuevos),
        actualizados=len(cambiados),
        borrados=len(sobrantes),
        sin_cambios=len(fragmentos) - len(pendientes),
        productos_actualizados=productos_actualizados,
    )
