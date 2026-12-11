"""Aplicación HTTP."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from importlib import resources

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from asistente.aprobacion import Aprobaciones, construir_grafo_de_aprobacion
from asistente.configuracion import leer_archivo_env
from asistente.conversacion import Chat, Sesiones
from asistente.errores import registrar_manejadores
from asistente.grafo import construir_grafo_de_conversacion
from asistente.modelo import ModeloDelChat, modelo_desde_entorno
from asistente.recursos import Recursos, recursos_desde_entorno
from asistente.registros import configurar_registros
from asistente.rutas_chat import rutas as rutas_chat
from asistente.trazas import Trazas, trazas_desde_entorno


def entorno() -> Mapping[str, str]:
    """Variables del archivo .env, con las del sistema por encima."""
    return {**leer_archivo_env(), **os.environ}


def crear_app(
    abrir: Callable[[], Recursos] = recursos_desde_entorno,
    crear_modelo: Callable[[], ModeloDelChat | None] = modelo_desde_entorno,
    crear_trazas: Callable[[], Trazas | None] = lambda: trazas_desde_entorno(entorno()),
) -> FastAPI:
    """Crea la aplicación. `abrir` prepara la base y los modelos locales al arrancar;
    `crear_modelo` devuelve el modelo del chat, o None si falta la credencial;
    `crear_trazas` devuelve las trazas de Langfuse, o None si no están configuradas."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        configurar_registros(entorno())
        recursos = abrir()
        trazas = crear_trazas()
        # El guardado de los grafos pide conexiones en modo autocommit y filas como dict.
        pool_de_grafos = ConnectionPool(
            recursos.conninfo,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            min_size=1,
            open=False,
        )
        pool_de_grafos.open(wait=True)
        try:
            guardado = PostgresSaver(pool_de_grafos)  # type: ignore[arg-type]
            guardado.setup()
            aprobaciones = Aprobaciones(construir_grafo_de_aprobacion(recursos.pool, guardado))
            modelo = crear_modelo()
            app.state.recursos = recursos
            app.state.sesiones = Sesiones()
            app.state.aprobaciones = aprobaciones
            app.state.chat = (
                None
                if modelo is None
                else Chat(
                    construir_grafo_de_conversacion(
                        modelo.modelo, guardado, modelo.nombre, modelo.cachear
                    ),
                    recursos,
                    aprobaciones,
                    modelo.nombre,
                    trazas=[trazas.manejador] if trazas else None,
                )
            )
            yield
        finally:
            if trazas is not None:
                trazas.cerrar()
            pool_de_grafos.close()
            recursos.pool.close()

    app = FastAPI(title="Asistente de compras", lifespan=ciclo_de_vida)
    registrar_manejadores(app)

    @app.get("/salud")
    def salud() -> dict[str, str]:
        """Indica que la aplicación está en pie."""
        return {"estado": "ok"}

    app.include_router(rutas_chat)
    estaticos = resources.files("asistente").joinpath("estaticos")
    app.mount("/estaticos", StaticFiles(directory=str(estaticos)), name="estaticos")
    return app


app = crear_app()
