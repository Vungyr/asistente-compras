"""Condiciones de búsqueda: validación, normalización, SQL y verificación final.

Las condiciones que el cliente pide se aplican como filtros en la base y, después, este
módulo comprueba en Python que cada producto devuelto las cumple. Si alguno no las cumple
es un error del sistema, no un resultado: `verificar` lanza una excepción.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from psycopg import sql

from busqueda.texto import ETIQUETAS_LEGIBLES, clave_tipeo
from generacion.catalogo import ETIQUETAS

RUTA_SINONIMOS = Path("datos/sinonimos.yaml")

ETIQUETAS_VALIDAS = frozenset(ETIQUETAS)

# Cómo se nombra cada medida al describir una condición.
_NOMBRES = {
    "precio": "precio",
    "ancho_cm": "ancho (cm)",
    "alto_cm": "alto (cm)",
    "profundidad_cm": "profundidad (cm)",
    "capacidad": "capacidad",
    "pulgadas": "pantalla (pulgadas)",
    "ram_gb": "memoria RAM (GB)",
}

# Nombre del filtro -> (columna o expresión, comparación)
_RANGOS: dict[str, tuple[str, str]] = {
    "precio_min": ("precio", ">="),
    "precio_max": ("precio", "<="),
    "ancho_max": ("ancho_cm", "<="),
    "alto_max": ("alto_cm", "<="),
    "profundidad_max": ("profundidad_cm", "<="),
    "capacidad_min": ("capacidad", ">="),
    "capacidad_max": ("capacidad", "<="),
    "pulgadas_min": ("pulgadas", ">="),
    "pulgadas_max": ("pulgadas", "<="),
    "ram_min": ("ram_gb", ">="),
}


class FiltroInvalido(ValueError):
    """Una condición que no se puede aplicar: categoría, marca o etiqueta desconocida."""


class ProductoFueraDeCondicion(AssertionError):
    """La búsqueda devolvió un producto que no cumple una condición. Es un error del sistema."""


@dataclass(frozen=True)
class Filtros:
    categoria: str | None = None
    tipo: str | None = None  # comienzo del tipo de producto: "Funda", "Pava eléctrica"
    marca: str | None = None
    precio_min: int | None = None
    precio_max: int | None = None
    ancho_max: float | None = None
    alto_max: float | None = None
    profundidad_max: float | None = None
    capacidad_min: float | None = None
    capacidad_max: float | None = None
    pulgadas_min: float | None = None
    pulgadas_max: float | None = None
    ram_min: int | None = None
    etiquetas: tuple[str, ...] = field(default_factory=tuple)

    def activos(self) -> dict[str, Any]:
        """Condiciones con valor, en el orden en que se declaran."""
        return {k: v for k, v in asdict(self).items() if v not in (None, (), [])}

    def sin(self, nombre: str) -> Filtros:
        """Los mismos filtros sin una condición."""
        valor: Any = () if nombre == "etiquetas" else None
        return replace(self, **{nombre: valor})

    def con_tipo_del_texto(self, texto: str) -> Filtros:
        """Suma el tipo de producto que nombra el texto, si no contradice la categoría."""
        if self.tipo is not None:
            return self
        encontrado = tipo_del_texto(texto)
        if encontrado is None or self.categoria not in (None, encontrado[0]):
            return self
        return replace(self, tipo=encontrado[1])

    def describir(self) -> list[str]:
        """Condiciones aplicadas en palabras, para que el asistente las repita."""
        textos: list[str] = []
        for nombre, valor in self.activos().items():
            if nombre == "etiquetas":
                textos.extend(f"con {ETIQUETAS_LEGIBLES[e]}" for e in valor)
            elif nombre in _RANGOS:
                campo, comparacion = _RANGOS[nombre]
                palabra = "como mínimo" if comparacion == ">=" else "como máximo"
                textos.append(f"{_NOMBRES[campo]} {palabra} {_numero(valor)}")
            elif nombre == "tipo":
                textos.append(f"tipo de producto: {valor.lower()}")
            else:
                textos.append(f"{nombre}: {valor}")
        return textos


def _numero(valor: float) -> str:
    entero = int(valor)
    if entero == valor:
        return f"{entero:,}".replace(",", ".")
    return f"{valor:g}".replace(".", ",")


@cache
def _sinonimos(ruta: Path = RUTA_SINONIMOS) -> dict[str, Any]:
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return datos


def categorias() -> list[str]:
    return list(_sinonimos()["categorias"])


def normalizar_categoria(texto: str) -> str:
    """Categoría del catálogo para un nombre o sinónimo ("tele" -> "televisores")."""
    buscado = clave_tipeo(texto)
    for categoria, nombres in _sinonimos()["categorias"].items():
        if buscado in {clave_tipeo(categoria), *(clave_tipeo(n) for n in nombres)}:
            return str(categoria)
    raise FiltroInvalido(
        f"No hay una categoría llamada «{texto}». Las categorías son {', '.join(categorias())}."
    )


@cache
def _palabras_de_tipo() -> dict[str, tuple[str, str]]:
    """Palabra normalizada -> (categoría, tipo)."""
    return {
        clave_tipeo(palabra): (str(categoria), str(tipo))
        for categoria, tipos in _sinonimos()["tipos"].items()
        for tipo, palabras in tipos.items()
        for palabra in palabras
    }


@cache
def _nombres_de_categoria() -> tuple[tuple[str, ...], ...]:
    """Nombres con los que se pide una categoría entera, cada uno como sus palabras."""
    nombres = [n for nombres in _sinonimos()["categorias"].values() for n in nombres]
    claves = {clave_tipeo(n) for n in [*nombres, *_sinonimos()["categorias"]]}
    return tuple(tuple(c.split()) for c in claves if c not in _palabras_de_tipo())


def _nombra_una_categoria(palabras: Sequence[str]) -> bool:
    return any(
        tuple(palabras[i : i + len(nombre)]) == nombre
        for nombre in _nombres_de_categoria()
        for i in range(len(palabras))
    )


def tipo_del_texto(texto: str) -> tuple[str, str] | None:
    """Categoría y tipo de producto que nombra el texto: "pava barata" es una pava eléctrica.

    Decide lo primero que nombra un producto. En "notebook con funda" es la notebook, que es
    una categoría entera, así que no hay tipo. Si el texto nombra dos tipos distintos
    ("licuadora o batidora") tampoco: no se puede elegir uno.
    """
    palabras = clave_tipeo(texto).split()
    tipos = _palabras_de_tipo()
    primero = next((i for i, p in enumerate(palabras) if p in tipos), None)
    if primero is None or _nombra_una_categoria(palabras[:primero]):
        return None
    if {tipos[p] for p in palabras if p in tipos} != {tipos[palabras[primero]]}:
        return None
    return tipos[palabras[primero]]


def expandir_consulta(texto: str) -> str:
    """Agrega al texto las formas del catálogo de los términos coloquiales."""
    palabras = clave_tipeo(texto).split()
    extra = [v for k, v in _sinonimos()["expansiones"].items() if clave_tipeo(k) in palabras]
    return " ".join([texto, *extra]).strip()


_NOMBRES_DE_RANGOS = {
    "precio_min": "el precio mínimo",
    "precio_max": "el precio máximo",
    "ancho_max": "el ancho máximo",
    "alto_max": "el alto máximo",
    "profundidad_max": "la profundidad máxima",
    "capacidad_min": "la capacidad mínima",
    "capacidad_max": "la capacidad máxima",
    "pulgadas_min": "el mínimo de pulgadas",
    "pulgadas_max": "el máximo de pulgadas",
    "ram_min": "la RAM mínima",
}


def nombre_del_campo(campo: str) -> str:
    """ "precio_max" pasa a "el precio máximo"; lo que no es un rango queda igual."""
    return _NOMBRES_DE_RANGOS.get(campo, campo)


def _lista(valores: Iterable[object]) -> str:
    return ", ".join(sorted(str(v) for v in valores))


def crear_filtros(datos: Mapping[str, Any], marcas: Sequence[str] = ()) -> Filtros:
    """Valida y normaliza las condiciones que llegan de la herramienta o de la página."""
    conocidos = set(Filtros.__dataclass_fields__)
    desconocidos = set(datos) - conocidos
    if desconocidos:
        raise FiltroInvalido(
            f"Estas condiciones no existen: {_lista(desconocidos)}. Las condiciones válidas son "
            f"{_lista(conocidos)}."
        )
    valores = {k: v for k, v in datos.items() if v not in (None, "", [], ())}
    if "categoria" in valores:
        valores["categoria"] = normalizar_categoria(str(valores["categoria"]))
    if "marca" in valores:
        por_clave = {clave_tipeo(m): m for m in marcas}
        marca = por_clave.get(clave_tipeo(str(valores["marca"])))
        if marcas and marca is None:
            raise FiltroInvalido(
                f"La tienda no vende la marca «{valores['marca']}». Las marcas son "
                f"{', '.join(sorted(marcas))}."
            )
        valores["marca"] = marca or valores["marca"]
    if "etiquetas" in valores:
        etiquetas = tuple(dict.fromkeys(str(e) for e in valores["etiquetas"]))
        invalidas = set(etiquetas) - ETIQUETAS_VALIDAS
        if invalidas:
            raise FiltroInvalido(
                f"Estas características no existen: {_lista(invalidas)}. Las características "
                f"son {_lista(ETIQUETAS_VALIDAS)}."
            )
        valores["etiquetas"] = etiquetas
    for nombre in _RANGOS:
        if nombre in valores:
            try:
                numero = float(valores[nombre])
            except (TypeError, ValueError):
                raise FiltroInvalido(
                    f"{nombre_del_campo(nombre).capitalize()} tiene que ser un número."
                ) from None
            # NaN pasa todas las comparaciones de Python como falsas y en Postgres es mayor
            # que cualquier número: el filtro no filtraría nada.
            if not math.isfinite(numero):
                raise FiltroInvalido(
                    f"{nombre_del_campo(nombre).capitalize()} tiene que ser un número finito."
                )
            if numero < 0:
                raise FiltroInvalido(
                    f"{nombre_del_campo(nombre).capitalize()} no puede ser negativo."
                )
            valores[nombre] = int(numero) if nombre in ("precio_min", "precio_max") else numero
    for menor, mayor in (("precio_min", "precio_max"), ("capacidad_min", "capacidad_max"),
                         ("pulgadas_min", "pulgadas_max")):  # fmt: skip
        if menor in valores and mayor in valores and valores[menor] > valores[mayor]:
            primero, segundo = nombre_del_campo(menor), nombre_del_campo(mayor)
            raise FiltroInvalido(
                f"{primero.capitalize()} es mayor que {segundo}; no puede haber resultados."
            )
    return Filtros(**valores)


def _expresion(campo: str) -> sql.Composed | sql.SQL:
    if campo == "ram_gb":
        return sql.SQL("(p.atributos->>'ram_gb')::numeric")
    return sql.SQL("p.{}").format(sql.Identifier(campo))


def condiciones_sql(filtros: Filtros) -> tuple[sql.Composed | sql.SQL, list[Any]]:
    """Cláusula WHERE (sobre la tabla `productos p`) y sus parámetros."""
    partes: list[sql.Composed | sql.SQL] = []
    parametros: list[Any] = []
    for nombre, valor in filtros.activos().items():
        if nombre == "categoria":
            partes.append(sql.SQL("p.categoria = %s"))
            parametros.append(valor)
        elif nombre == "tipo":
            partes.append(sql.SQL("starts_with(lower(p.tipo), lower(%s))"))
            parametros.append(valor)
        elif nombre == "marca":
            partes.append(sql.SQL("p.marca = %s"))
            parametros.append(valor)
        elif nombre == "etiquetas":
            partes.append(sql.SQL("p.etiquetas @> %s::text[]"))
            parametros.append(list(valor))
        else:
            campo, comparacion = _RANGOS[nombre]
            partes.append(sql.SQL("{} {} %s").format(_expresion(campo), sql.SQL(comparacion)))
            parametros.append(valor)
    if not partes:
        return sql.SQL("TRUE"), []
    return sql.SQL(" AND ").join(partes), parametros


def _valor(producto: Mapping[str, Any], campo: str) -> float | None:
    if campo == "ram_gb":
        crudo = (producto.get("atributos") or {}).get("ram_gb")
    else:
        crudo = producto.get(campo)
    if crudo is None:
        return None
    return float(crudo) if isinstance(crudo, int | float | Decimal) else None


def _es_del_tipo(producto: Mapping[str, Any], tipo: str) -> bool:
    return str(producto.get("tipo") or "").lower().startswith(tipo.lower())


def incumplimientos(producto: Mapping[str, Any], filtros: Filtros) -> list[str]:
    """Condiciones que el producto no cumple, en palabras. Vacía si cumple todas."""
    fallas: list[str] = []
    for nombre, valor in filtros.activos().items():
        if nombre in ("categoria", "marca"):
            if producto.get(nombre) != valor:
                fallas.append(f"{nombre} {producto.get(nombre)}, se pidió {valor}")
        elif nombre == "tipo":
            if not _es_del_tipo(producto, valor):
                fallas.append(f"tipo {producto.get('tipo')}, se pidió {valor}")
        elif nombre == "etiquetas":
            faltan = [e for e in valor if e not in (producto.get("etiquetas") or [])]
            fallas.extend(f"no tiene {ETIQUETAS_LEGIBLES[e]}" for e in faltan)
        else:
            campo, comparacion = _RANGOS[nombre]
            actual = _valor(producto, campo)
            cumple = actual is not None and (
                actual >= valor if comparacion == ">=" else actual <= valor
            )
            if not cumple:
                limite = "mínimo" if comparacion == ">=" else "máximo"
                dato = "sin dato" if actual is None else _numero(actual)
                fallas.append(f"{_NOMBRES[campo]} {dato}, {limite} pedido {_numero(valor)}")
    return fallas


def distancia(producto: Mapping[str, Any], filtros: Filtros) -> float:
    """Cuánto se aleja un producto de las condiciones: 0 si las cumple todas.

    Cada condición de categoría, marca o característica que falla suma 1; cada rango que
    falla suma la diferencia en proporción del límite (un 10 % más caro suma 0,1).
    """
    total = 0.0
    for nombre, valor in filtros.activos().items():
        if nombre in ("categoria", "marca"):
            total += float(producto.get(nombre) != valor)
        elif nombre == "tipo":
            total += float(not _es_del_tipo(producto, valor))
        elif nombre == "etiquetas":
            total += sum(e not in (producto.get("etiquetas") or []) for e in valor)
        else:
            campo, comparacion = _RANGOS[nombre]
            actual = _valor(producto, campo)
            if actual is None:
                total += 1.0
            elif comparacion == "<=" and actual > valor:
                total += (actual - valor) / max(valor, 1)
            elif comparacion == ">=" and actual < valor:
                total += (valor - actual) / max(valor, 1)
    return total


def verificar(productos: Sequence[Mapping[str, Any]], filtros: Filtros) -> None:
    """Falla si algún producto devuelto no cumple las condiciones."""
    for producto in productos:
        fallas = incumplimientos(producto, filtros)
        if fallas:
            raise ProductoFueraDeCondicion(f"{producto.get('sku')}: {'; '.join(fallas)}")
