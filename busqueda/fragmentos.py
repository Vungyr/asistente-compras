"""Corte de fichas y políticas en fragmentos para la búsqueda sobre documentos.

Cada sección `## ` es un fragmento. Si una sección supera el máximo de palabras, se
parte por párrafos y, si un párrafo solo ya lo supera, por oraciones. Cada fragmento
empieza con una línea que dice de qué producto o política es y qué sección, para que una
sección como "Uso y limpieza" no quede separada de su producto.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from generacion.catalogo import Producto

# Unas 350 piezas del tokenizador equivalen a unas 250 palabras en castellano.
MAXIMO_DE_PALABRAS = 250

_ORACION = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Fragmento:
    documento: str  # "ficha:CC-HEL-001" o "politica:devoluciones"
    seccion: str
    parte: int
    texto: str
    sku: str | None = None
    politica: str | None = None

    @property
    def clave(self) -> tuple[str, str, int]:
        return (self.documento, self.seccion, self.parte)

    @property
    def hash_texto(self) -> str:
        return hashlib.sha256(self.texto.encode("utf-8")).hexdigest()


def secciones(markdown: str) -> list[tuple[str, str]]:
    """Pares (sección, cuerpo) de un documento con secciones `## `."""
    resultado: list[tuple[str, str]] = []
    actual: str | None = None
    lineas: list[str] = []
    for linea in markdown.splitlines():
        if linea.startswith("## "):
            if actual is not None:
                resultado.append((actual, "\n".join(lineas).strip()))
            actual, lineas = linea[3:].strip(), []
        elif actual is not None:
            lineas.append(linea)
    if actual is not None:
        resultado.append((actual, "\n".join(lineas).strip()))
    return [(nombre, cuerpo) for nombre, cuerpo in resultado if cuerpo]


def _palabras(texto: str) -> int:
    return len(texto.split())


def partir(cuerpo: str, maximo: int = MAXIMO_DE_PALABRAS) -> list[str]:
    """Parte un cuerpo en trozos de hasta `maximo` palabras, sin cortar oraciones."""
    if _palabras(cuerpo) <= maximo:
        return [cuerpo]
    unidades: list[str] = []
    for parrafo in re.split(r"\n\s*\n", cuerpo):
        parrafo = parrafo.strip()
        if not parrafo:
            continue
        if _palabras(parrafo) <= maximo:
            unidades.append(parrafo)
        else:
            unidades.extend(o for o in _ORACION.split(parrafo) if o.strip())
    trozos: list[str] = []
    actual: list[str] = []
    for unidad in unidades:
        if actual and _palabras(" ".join([*actual, unidad])) > maximo:
            trozos.append("\n\n".join(actual))
            actual = []
        actual.append(unidad)
    if actual:
        trozos.append("\n\n".join(actual))
    return trozos


def fragmentar_ficha(producto: Producto, markdown: str) -> list[Fragmento]:
    fragmentos: list[Fragmento] = []
    for seccion, cuerpo in secciones(markdown):
        for parte, trozo in enumerate(partir(cuerpo), start=1):
            encabezado = (
                f"Producto: {producto.nombre}. Marca: {producto.marca}. "
                f"Categoría: {producto.categoria}. Sección: {seccion}."
            )
            fragmentos.append(
                Fragmento(
                    documento=f"ficha:{producto.sku}",
                    seccion=seccion,
                    parte=parte,
                    texto=f"{encabezado}\n{trozo}",
                    sku=producto.sku,
                )
            )
    return fragmentos


def fragmentar_politica(nombre: str, markdown: str) -> list[Fragmento]:
    titulo = next(
        (linea[2:].strip() for linea in markdown.splitlines() if linea.startswith("# ")),
        nombre,
    )
    fragmentos: list[Fragmento] = []
    for seccion, cuerpo in secciones(markdown):
        for parte, trozo in enumerate(partir(cuerpo), start=1):
            fragmentos.append(
                Fragmento(
                    documento=f"politica:{nombre}",
                    seccion=seccion,
                    parte=parte,
                    texto=f"{titulo}. Sección: {seccion}.\n{trozo}",
                    politica=nombre,
                )
            )
    return fragmentos


def descripcion_de_ficha(markdown: str) -> str:
    """Cuerpo de la sección Descripción, que se usa para ordenar productos."""
    return next((cuerpo for nombre, cuerpo in secciones(markdown) if nombre == "Descripción"), "")
