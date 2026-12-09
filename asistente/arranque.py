"""Preparación de los datos al arrancar: esquema, catálogo, clientes e índice."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg

from busqueda.base import crear_esquema
from busqueda.embeddings import ModeloDeEmbeddings
from busqueda.fragmentos import (
    Fragmento,
    descripcion_de_ficha,
    fragmentar_ficha,
    fragmentar_politica,
)
from busqueda.indexado import ResumenDelIndexado, indexar
from generacion.catalogo import leer_catalogo
from tienda.carga import cargar_catalogo, cargar_clientes


@dataclass(frozen=True)
class ResumenDelArranque:
    productos_cambiados: int
    clientes_cargados: bool
    indexado: ResumenDelIndexado


def preparar_datos(
    con: psycopg.Connection,
    modelo: ModeloDeEmbeddings | None,
    hoy: date,
    datos: Path = Path("datos"),
) -> ResumenDelArranque:
    """Deja la base al día con los archivos de `datos/`. Se puede correr en cada arranque."""
    crear_esquema(con)
    productos = leer_catalogo(datos / "catalogo.jsonl")
    fichas = {
        p.sku: (datos / "fichas" / f"{p.sku}.md").read_text(encoding="utf-8")
        for p in productos
        if (datos / "fichas" / f"{p.sku}.md").exists()
    }
    cambiados = cargar_catalogo(
        con, productos, {sku: descripcion_de_ficha(texto) for sku, texto in fichas.items()}
    )
    clientes = json.loads((datos / "clientes.json").read_text(encoding="utf-8"))
    cargados = cargar_clientes(con, clientes, hoy)

    fragmentos: list[Fragmento] = []
    for producto in productos:
        if producto.sku in fichas:
            fragmentos.extend(fragmentar_ficha(producto, fichas[producto.sku]))
    for ruta in sorted((datos / "politicas").glob("*.md")):
        fragmentos.extend(fragmentar_politica(ruta.stem, ruta.read_text(encoding="utf-8")))
    return ResumenDelArranque(cambiados, cargados, indexar(con, fragmentos, modelo))
