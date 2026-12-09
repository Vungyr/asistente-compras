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


# Cómo se dice cada característica del catálogo en palabras.
ETIQUETAS_LEGIBLES: dict[str, str] = {
    "no_frost": "no frost",
    "freezer_abajo": "freezer abajo",
    "dispenser_agua": "dispenser de agua",
    "inverter": "inverter",
    "carga_frontal": "carga frontal",
    "carga_superior": "carga superior",
    "frio_calor": "frío y calor",
    "wifi": "wifi",
    "smart_tv": "smart TV",
    "hdmi": "HDMI",
    "4k": "4K",
    "qled": "QLED",
    "oled": "OLED",
    "usb_c": "USB-C",
    "carga_rapida": "carga rápida",
    "resistente_agua": "resistente al agua",
    "inalambrico": "inalámbrico",
    "cancelacion_ruido": "cancelación de ruido",
    "espresso": "espresso",
    "capsulas": "cápsulas",
    "filtro": "filtro",
    "molinillo_integrado": "molinillo integrado",
    "apto_lavavajillas": "apto para lavavajillas",
}

# Atributos de texto que describen el producto ("forma: in ear", "material: neopreno").
_ATRIBUTOS_DESCRIPTIVOS = ("forma", "material", "proteccion")


def caracteristicas(
    tipo: str,
    etiquetas: list[str] | tuple[str, ...],
    capacidad: float | None,
    unidad_capacidad: str | None,
    pulgadas: float | None,
    atributos: dict[str, object],
) -> str:
    """Texto con el tipo, las características y las medidas principales de un producto.

    Se suma al texto que se indexa, porque la ficha no siempre nombra todas las
    características y el cliente las busca con palabras ("freezer abajo").
    """
    partes = [tipo]
    if etiquetas:
        partes.append(
            "Características: " + ", ".join(ETIQUETAS_LEGIBLES.get(e, e) for e in etiquetas)
        )
    medidas = []
    if capacidad is not None and unidad_capacidad:
        medidas.append(f"{capacidad:g} {unidad_capacidad}".replace(".", ","))
    if pulgadas is not None:
        medidas.append(f"{pulgadas:g} pulgadas".replace(".", ","))
    for clave in _ATRIBUTOS_DESCRIPTIVOS:
        valor = atributos.get(clave)
        if isinstance(valor, str) and valor and valor != "sin protección":
            medidas.append(f"{clave.replace('proteccion', 'protección')}: {valor}")
    if medidas:
        partes.append("Medidas y datos: " + ", ".join(medidas))
    return ". ".join(partes) + "."
