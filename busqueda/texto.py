"""Normalización de texto compartida por la carga y la búsqueda."""

from __future__ import annotations

import re
import unicodedata

_GUION_ENTRE_ALFANUMERICOS = re.compile(r"(?<=\w)[-./](?=\w)")
_NO_ALFANUMERICO = re.compile(r"[^\w]+")


def sin_tildes(texto: str) -> str:
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c))


def clave_tipeo(texto: str) -> str:
    """Minúsculas, sin tildes, sin guiones dentro de los códigos y con espacios simples.

    "CD-LF1206S" y "cdlf1206s" quedan iguales, y "15,6" se separa como "15 6".
    """
    texto = sin_tildes(texto.lower())
    texto = _GUION_ENTRE_ALFANUMERICOS.sub("", texto)
    return " ".join(_NO_ALFANUMERICO.sub(" ", texto).split())
