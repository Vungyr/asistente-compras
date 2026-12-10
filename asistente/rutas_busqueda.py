"""Rutas del buscador: la página `/buscar` y su API. Funcionan sin credencial del proveedor."""

from __future__ import annotations

from importlib import resources
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from asistente.recursos import Recursos
from busqueda.buscador import (
    CONFIGURACIONES,
    HIBRIDA,
    HIBRIDA_CON_REORDENADOR,
    Configuracion,
    Orden,
    buscar_productos,
    consultar_documentos,
    descripcion_del_orden,
)
from busqueda.filtros import FiltroInvalido, crear_filtros

rutas = APIRouter()
_POR_NOMBRE = {c.nombre: c for c in CONFIGURACIONES}


def _recursos(request: Request) -> Recursos:
    recursos: Recursos = request.app.state.recursos
    return recursos


def _configuracion(nombre: str | None, por_defecto: Configuracion) -> Configuracion:
    if nombre is None:
        return por_defecto
    if nombre not in _POR_NOMBRE:
        raise HTTPException(422, f"Configuración desconocida. Opciones: {', '.join(_POR_NOMBRE)}")
    return _POR_NOMBRE[nombre]


@rutas.get("/buscar", response_class=HTMLResponse)
def pagina_del_buscador() -> str:
    return resources.files("asistente").joinpath("paginas/buscar.html").read_text("utf-8")


@rutas.get("/api/productos")
def api_productos(
    request: Request,
    texto: str = "",
    categoria: str | None = None,
    marca: str | None = None,
    precio_min: int | None = None,
    precio_max: int | None = None,
    ancho_max: float | None = None,
    alto_max: float | None = None,
    profundidad_max: float | None = None,
    capacidad_min: float | None = None,
    capacidad_max: float | None = None,
    pulgadas_min: float | None = None,
    pulgadas_max: float | None = None,
    ram_min: int | None = None,
    etiquetas: Annotated[list[str] | None, Query()] = None,
    configuracion: str | None = None,
    orden: Orden = "relevancia",
    limite: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict[str, Any]:
    recursos = _recursos(request)
    datos = {
        "categoria": categoria, "marca": marca, "precio_min": precio_min,
        "precio_max": precio_max, "ancho_max": ancho_max, "alto_max": alto_max,
        "profundidad_max": profundidad_max, "capacidad_min": capacidad_min,
        "capacidad_max": capacidad_max, "pulgadas_min": pulgadas_min,
        "pulgadas_max": pulgadas_max, "ram_min": ram_min, "etiquetas": etiquetas,
    }  # fmt: skip
    try:
        filtros = crear_filtros(datos, recursos.marcas)
    except FiltroInvalido as error:
        raise HTTPException(422, str(error)) from error
    with recursos.pool.connection() as con:
        resultado = buscar_productos(
            con, texto, filtros, recursos.embeddings, _configuracion(configuracion, HIBRIDA),
            limite, recursos.reordenador, orden,
        )  # fmt: skip
    return {
        "condiciones_aplicadas": resultado.condiciones_aplicadas,
        "orden": descripcion_del_orden(texto, orden),
        "productos": [
            {
                "sku": p.sku,
                "nombre": p.datos["nombre"],
                "marca": p.datos["marca"],
                "categoria": p.datos["categoria"],
                "precio": p.datos["precio"],
                "stock": p.datos["stock"],
                "puntaje": round(p.puntaje, 5),
                "posiciones": p.posiciones,
            }
            for p in resultado.productos
        ],
        "diagnostico": [
            {
                "condicion": d.condicion,
                "resultados_sin_ella": d.resultados_sin_ella,
                "mas_cercano": None
                if d.mas_cercano is None
                else {k: d.mas_cercano[k] for k in ("sku", "nombre", "precio")},
                "incumplimientos": d.incumplimientos,
            }
            for d in resultado.diagnostico
        ],
        "milisegundos": round(resultado.milisegundos, 1),
    }


@rutas.get("/api/documentos")
def api_documentos(
    request: Request,
    texto: str,
    sku: str | None = None,
    politicas: bool = False,
    configuracion: str | None = None,
    limite: Annotated[int, Query(ge=1, le=20)] = 5,
) -> dict[str, Any]:
    recursos = _recursos(request)
    with recursos.pool.connection() as con:
        resultado = consultar_documentos(
            con,
            texto,
            recursos.embeddings,
            recursos.reordenador,
            _configuracion(configuracion, HIBRIDA_CON_REORDENADOR),
            sku=sku,
            solo_politicas=politicas,
            limite=limite,
        )
    return {
        "fragmentos": [
            {
                "documento": f.documento,
                "seccion": f.seccion,
                "texto": f.texto,
                "puntaje": round(f.puntaje, 5),
                "puntaje_reordenador": f.puntaje_reordenador,
                "posiciones": f.posiciones,
            }
            for f in resultado.fragmentos
        ],
        "reordenador": recursos.reordenador.nombre if recursos.reordenador else None,
        "milisegundos": round(resultado.milisegundos, 1),
        "milisegundos_reordenador": round(resultado.milisegundos_reordenador, 1),
    }
