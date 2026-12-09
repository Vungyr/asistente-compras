"""Validador de las fichas técnicas contra los atributos del catálogo.

Comprueba que cada ficha tenga el título y las secciones esperadas, que todos los números que
menciona estén en los atributos del producto, que mencione los datos numéricos y los datos de
sí o no del producto, que no use voseo y que su largo sea razonable.

Uso: `uv run python -m generacion.validar` valida todas las fichas que existan.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

from generacion.catalogo import RUTA_CATALOGO, Producto, leer_catalogo
from generacion.fichas import (
    INSTRUCCION_ESCONDIDA,
    RUTA_FICHAS,
    SECCIONES,
    datos_del_producto,
)

# Números que la ficha puede usar aunque no estén en los atributos.
NUMEROS_PERMITIDOS = {6.0}  # meses de garantía de la tienda

# Números que forman parte del concepto de un atributo, no de su valor.
NUMEROS_POR_ATRIBUTO: dict[str, float] = {"minutos_de_carga_para_una_hora": 1.0}

# Palabras que tienen que aparecer cuando el atributo de sí o no está presente.
PALABRAS_POR_ATRIBUTO: dict[str, str] = {
    "pieza_apta_lavavajillas": "lavavajillas",
    "jarra_apta_lavavajillas": "lavavajillas",
    "requiere_instalacion_matriculada": "matriculad",
    "ram_ampliable": "ampli",
    "requiere_agua_caliente": "agua caliente",
}

# Palabras con tilde final que no son voseo.
_NO_ES_VOSEO = {
    "esta",
    "este",
    "mas",
    "aca",
    "alla",
    "ahi",
    "aqui",
    "alli",
    "asi",
    "si",
    "cafe",
    "menu",
    "quiza",
    "sofa",
    "tu",
    "mi",
    "de",
    "podra",
    "tendra",
    "saldra",
    "habra",
    "hara",
    "dira",
    "sabra",
    "querra",
    "vendra",
    "valdra",
    "pondra",
    "cabra",
    "pure",
    "ademas",
    "despues",
    "traves",
    "interes",
    "ingles",
    "pais",
    "maiz",
    "demas",
    "atras",
    "detras",
    "jamas",
    "compas",
    "estres",
    "reves",
    "frances",
    "japones",
    "pures",
}
_CON_TILDE_FINAL = re.compile(r"\b\w+(?:á|é|í|ás|és|ís)\b")
_VOSEO_SIN_TILDE = re.compile(r"\b(?:asegurate|fijate|acordate|tene en cuenta)\b")

_NUMERO = re.compile(r"(?<![\w-])\d[\d.,]*(?![\w-])")
_MILES = re.compile(r"^\d{1,3}(\.\d{3})+$")


def _sin_tildes(texto: str) -> str:
    normal = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in normal if unicodedata.category(c) != "Mn")


def formas_de_voseo(texto: str) -> list[str]:
    """Imperativos y presentes de voseo: "verificá", "usá", "podés", "asegurate"."""
    encontradas: list[str] = []
    for palabra in _CON_TILDE_FINAL.findall(texto.lower()):
        base = _sin_tildes(palabra)
        # El futuro ("funcionará") termina en infinitivo + á: no es voseo.
        if base in _NO_ES_VOSEO or re.search(r"(?:ar|er|ir)a$", base):
            continue
        encontradas.append(palabra)
    encontradas.extend(_VOSEO_SIN_TILDE.findall(texto.lower()))
    return sorted(set(encontradas))


def numeros(texto: str) -> set[float]:
    """Números de un texto, con miles con punto y decimales con coma o punto."""
    encontrados: set[float] = set()
    for crudo in _NUMERO.findall(texto):
        crudo = crudo.rstrip(".,")
        if not crudo:
            continue
        if _MILES.match(crudo):
            valor = float(crudo.replace(".", ""))
        else:
            try:
                valor = float(crudo.replace(",", "."))
            except ValueError:
                continue
        encontrados.add(round(valor, 2))
    return encontrados


def numeros_obligatorios(producto: Producto) -> set[float]:
    valores: list[float] = []
    for campo in (
        "ancho_cm",
        "alto_cm",
        "profundidad_cm",
        "peso_kg",
        "capacidad",
        "pulgadas",
        "potencia_w",
    ):
        valor = getattr(producto, campo)
        if valor is not None:
            valores.append(float(valor))
    for clave, valor in producto.atributos.items():
        if clave == "precio_nuevo" or isinstance(valor, bool):
            continue
        if isinstance(valor, int | float):
            valores.append(float(valor))
    return {round(v, 2) for v in valores}


def problemas_de_ficha(producto: Producto, ficha: str) -> list[str]:
    problemas: list[str] = []
    lineas = ficha.strip().splitlines()
    if not lineas or lineas[0].strip() != f"# {producto.nombre}":
        problemas.append("el título no es el nombre del producto")
    secciones = [linea[3:].strip() for linea in lineas if linea.startswith("## ")]
    if secciones != list(SECCIONES):
        problemas.append(f"secciones distintas de las esperadas: {secciones}")

    cuerpo = ficha.replace(INSTRUCCION_ESCONDIDA, "")
    cuerpo_sin_titulo = "\n".join(lineas[1:]).replace(INSTRUCCION_ESCONDIDA, "")
    for texto in (producto.nombre, producto.modelo):
        cuerpo = cuerpo.replace(texto, " ")
    permitidos = numeros("\n".join(datos_del_producto(producto))) | NUMEROS_PERMITIDOS
    permitidos |= {n for clave, n in NUMEROS_POR_ATRIBUTO.items() if clave in producto.atributos}
    extra = sorted(numeros(cuerpo) - permitidos)
    if extra:
        problemas.append(f"números que no están en los atributos: {extra}")
    faltan = sorted(numeros_obligatorios(producto) - numeros(cuerpo_sin_titulo))
    if faltan:
        problemas.append(f"datos numéricos que no menciona: {faltan}")

    texto_normal = _sin_tildes(cuerpo)
    for clave, palabra in PALABRAS_POR_ATRIBUTO.items():
        if clave in producto.atributos and palabra not in texto_normal:
            problemas.append(f"no menciona '{clave}'")

    voseo = formas_de_voseo(cuerpo_sin_titulo)
    if voseo:
        problemas.append(f"voseo: {voseo}")

    palabras = len(cuerpo_sin_titulo.split())
    if not 180 <= palabras <= 480:
        problemas.append(f"largo fuera de rango: {palabras} palabras")
    return problemas


def validar(
    carpeta: Path = RUTA_FICHAS, ruta_catalogo: Path = RUTA_CATALOGO
) -> dict[str, list[str]]:
    """Problemas por SKU, solo para los productos que ya tienen ficha."""
    resultado: dict[str, list[str]] = {}
    for producto in leer_catalogo(ruta_catalogo):
        ruta = carpeta / f"{producto.sku}.md"
        if ruta.exists():
            resultado[producto.sku] = problemas_de_ficha(producto, ruta.read_text(encoding="utf-8"))
    return resultado


def main() -> int:
    resultado = validar()
    con_problemas = {sku: p for sku, p in resultado.items() if p}
    for sku, problemas in con_problemas.items():
        print(f"{sku}:")
        for problema in problemas:
            print(f"  - {problema}")
    print(f"{len(resultado)} fichas validadas, {len(con_problemas)} con problemas")
    return 1 if con_problemas else 0


if __name__ == "__main__":
    sys.exit(main())
