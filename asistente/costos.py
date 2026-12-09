"""Costo estimado de cada llamada al modelo.

Precios en dólares por millón de tokens, de las páginas de precios de Anthropic y OpenAI,
consultadas el 2026-12-09. Para Claude Haiku 5.5 valen los precios de pedidos de hasta
100.000 tokens, que es siempre el caso en esta aplicación.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Precio:
    entrada: float
    salida: float
    lectura_de_cache: float
    escritura_de_cache: float  # caché de 5 minutos


PRECIOS: dict[str, Precio] = {
    "claude-haiku-5-5": Precio(0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-5": Precio(2.00, 10.00, 0.10, 2.50),
    # En OpenAI la caché es automática y escribir en ella no se cobra aparte.
    "gpt-5.4-mini": Precio(0.75, 4.50, 0.075, 0.75),
}


@dataclass(frozen=True)
class Uso:
    entrada: int = 0  # incluye los tokens leídos y escritos en la caché
    salida: int = 0
    lectura_de_cache: int = 0
    escritura_de_cache: int = 0

    def __add__(self, otro: Uso) -> Uso:
        return Uso(
            self.entrada + otro.entrada,
            self.salida + otro.salida,
            self.lectura_de_cache + otro.lectura_de_cache,
            self.escritura_de_cache + otro.escritura_de_cache,
        )


def uso_de_la_respuesta(metadatos: dict[str, Any] | None) -> Uso:
    """Lee `usage_metadata` de un mensaje de LangChain."""
    if not metadatos:
        return Uso()
    detalle = metadatos.get("input_token_details") or {}
    return Uso(
        entrada=int(metadatos.get("input_tokens") or 0),
        salida=int(metadatos.get("output_tokens") or 0),
        lectura_de_cache=int(detalle.get("cache_read") or 0),
        escritura_de_cache=int(detalle.get("cache_creation") or 0),
    )


def costo(modelo: str, uso: Uso, con_cache: bool = True) -> float | None:
    """Costo en dólares. Sin caché, todos los tokens de entrada se cobran al precio normal.

    Devuelve None si el modelo no está en la tabla.
    """
    precio = PRECIOS.get(modelo)
    if precio is None:
        return None
    if not con_cache:
        return (uso.entrada * precio.entrada + uso.salida * precio.salida) / 1_000_000
    sin_cache = uso.entrada - uso.lectura_de_cache - uso.escritura_de_cache
    return (
        sin_cache * precio.entrada
        + uso.lectura_de_cache * precio.lectura_de_cache
        + uso.escritura_de_cache * precio.escritura_de_cache
        + uso.salida * precio.salida
    ) / 1_000_000
