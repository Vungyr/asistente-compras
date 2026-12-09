"""Carga de los conjuntos de evaluación y filtro de referencia sobre el catálogo.

El filtro de referencia está escrito aparte del código de búsqueda a propósito: el
evaluador no puede depender de la implementación que evalúa.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any

import yaml

from generacion.catalogo import Producto

RUTA_CONSULTAS = Path("evals/busqueda/consultas.yaml")
RUTA_PEDIDOS = Path("evals/interpretacion/pedidos.yaml")
RUTA_VALIDACION = Path("evals/busqueda/validacion.yaml")


def sin_tildes(texto: str) -> str:
    normal = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in normal if not unicodedata.combining(c))


def leer_consultas(ruta: Path = RUTA_CONSULTAS) -> list[dict[str, Any]]:
    return list(yaml.safe_load(ruta.read_text(encoding="utf-8"))["consultas"])


def leer_pedidos(ruta: Path = RUTA_PEDIDOS) -> list[dict[str, Any]]:
    return list(yaml.safe_load(ruta.read_text(encoding="utf-8"))["pedidos"])


def _medida(producto: Producto, clave: str) -> float | None:
    if clave == "ancho":
        return producto.ancho_cm
    if clave == "alto":
        return producto.alto_cm
    if clave == "capacidad":
        return producto.capacidad
    if clave == "pulgadas":
        return producto.pulgadas
    if clave == "precio":
        return float(producto.precio)
    if clave == "ram":
        valor = producto.atributos.get("ram_gb")
        return float(valor) if isinstance(valor, int | float) else None
    raise ValueError(f"Medida desconocida: {clave}")


def cumple(producto: Producto, filtros: dict[str, Any]) -> bool:
    """Indica si el producto cumple todos los filtros de un criterio."""
    for clave, valor in filtros.items():
        if clave == "categoria":
            if producto.categoria != valor:
                return False
        elif clave == "tipo":
            if producto.tipo != valor:
                return False
        elif clave == "marca":
            if producto.marca != valor:
                return False
        elif clave == "etiquetas":
            if not set(valor) <= set(producto.etiquetas):
                return False
        elif clave == "etiquetas_ausentes":
            if set(valor) & set(producto.etiquetas):
                return False
        elif clave == "texto_nombre":
            if sin_tildes(valor) not in sin_tildes(producto.nombre):
                return False
        elif clave.endswith(("_min", "_max")):
            medida = _medida(producto, clave[:-4])
            if medida is None:
                return False
            if clave.endswith("_min") and medida < valor:
                return False
            if clave.endswith("_max") and medida > valor:
                return False
        else:
            raise ValueError(f"Filtro desconocido: {clave}")
    return True


def relevantes(consulta: dict[str, Any], productos: list[Producto]) -> set[str]:
    """SKU relevantes de una consulta de productos según su etiqueta."""
    if "relevantes" in consulta:
        return set(consulta["relevantes"])
    criterio = consulta.get("criterio") or consulta.get("filtros") or {}
    return {p.sku for p in productos if cumple(p, criterio)}
