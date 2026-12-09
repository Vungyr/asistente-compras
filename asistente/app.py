"""Aplicación HTTP."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from asistente.recursos import Recursos, recursos_desde_entorno
from asistente.rutas_busqueda import rutas as rutas_busqueda


def crear_app(abrir: Callable[[], Recursos] = recursos_desde_entorno) -> FastAPI:
    """Crea la aplicación. `abrir` prepara la base y los modelos al arrancar."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        app.state.recursos = abrir()
        try:
            yield
        finally:
            app.state.recursos.pool.close()

    app = FastAPI(title="Asistente de compras", lifespan=ciclo_de_vida)

    @app.get("/salud")
    def salud() -> dict[str, str]:
        """Indica que la aplicación está en pie."""
        return {"estado": "ok"}

    app.include_router(rutas_busqueda)
    return app


app = crear_app()
