"""Registro de la aplicación: una línea JSON por evento.

Cada línea lleva un nombre de evento fijo (`modelo.error_api`, `herramienta.fallo`, ...) para
poder filtrar, y los datos del turno en el que pasó: el id del turno, el hilo, el cliente, el
modelo y el nodo del grafo. Dentro del grafo esos datos salen de la configuración del turno,
así que una herramienta que registra algo no tiene que conocerlos.

La salida principal es la consola, que es lo que recoge un contenedor en producción. Con
`ARCHIVO_DE_REGISTRO` se escribe además a un archivo que rota a los 5 MB y guarda cinco
anteriores. Nunca se registra el texto del cliente ni la respuesta del modelo, solo su largo, y
las credenciales no pasan por acá.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from langgraph.config import get_config

from asistente.configuracion import ErrorDeConfiguracion, valor_de_entorno

registro = logging.getLogger("asistente")

BYTES_POR_ARCHIVO = 5 * 1024 * 1024
ARCHIVOS_ANTERIORES = 5
_NIVELES = ("DEBUG", "INFO", "WARNING", "ERROR")
_METADATOS_DEL_TURNO = ("turno", "cliente", "modelo")
_herramienta: ContextVar[str | None] = ContextVar("herramienta", default=None)


@contextmanager
def en_herramienta(nombre: str) -> Iterator[None]:
    """Marca la herramienta en curso: lo que se registre adentro lleva su nombre. Si falla,
    el nombre queda en el error para quien lo registre afuera."""
    marca = _herramienta.set(nombre)
    try:
        yield
    except Exception as error:
        with suppress(AttributeError):
            error.herramienta = nombre  # type: ignore[attr-defined]
        raise
    finally:
        _herramienta.reset(marca)


def datos_del_turno() -> dict[str, Any]:
    """Turno, hilo, cliente, modelo, nodo y herramienta en curso, o nada fuera del grafo."""
    datos: dict[str, Any] = {}
    try:
        config = get_config()
    except RuntimeError:
        config = None
    if config is not None:
        metadatos = config.get("metadata") or {}
        datos.update({c: metadatos[c] for c in _METADATOS_DEL_TURNO if c in metadatos})
        if hilo := (config.get("configurable") or {}).get("thread_id"):
            datos["hilo"] = hilo
        if nodo := metadatos.get("langgraph_node"):
            datos["nodo"] = nodo
    if herramienta := _herramienta.get():
        datos["herramienta"] = herramienta
    return datos


class _Consola(logging.StreamHandler):
    """Escribe en la salida estándar vigente al momento de registrar, no en la de cuando se
    configuró: así sigue andando si alguien la reemplaza (las pruebas lo hacen)."""

    @property
    def stream(self) -> Any:
        return sys.stdout

    @stream.setter
    def stream(self, _valor: Any) -> None:
        pass


class FormatoJSON(logging.Formatter):
    """Una línea JSON por registro. Los datos explícitos del evento pisan los del turno."""

    def format(self, record: logging.LogRecord) -> str:
        linea: dict[str, Any] = {
            "fecha": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "evento": getattr(record, "evento", None) or record.name,
            "mensaje": record.getMessage(),
        }
        linea.update(getattr(record, "datos_del_turno", None) or {})
        linea.update(getattr(record, "campos", None) or {})
        if record.exc_info and record.exc_info[1] is not None:
            error = record.exc_info[1]
            linea["error"] = {
                "tipo": type(error).__name__,
                "detalle": str(error)[:500],
                "traza": self.formatException(record.exc_info),
            }
        return json.dumps(linea, ensure_ascii=False, default=str)


def _con_datos_del_turno(record: logging.LogRecord) -> bool:
    """Toma los datos del turno al registrar, en el hilo que registra: después ya no están."""
    record.datos_del_turno = datos_del_turno()
    return True


registro.addFilter(_con_datos_del_turno)


def registrar(
    nivel: int, evento: str, mensaje: str, *, error: BaseException | None = None, **campos: Any
) -> None:
    """Registra un evento con nombre fijo y sus datos."""
    registro.log(
        nivel, mensaje, exc_info=error, extra={"evento": evento, "campos": campos}, stacklevel=2
    )


def configurar_registros(entorno: Mapping[str, str]) -> None:
    """Prepara la salida del registro. Se puede llamar más de una vez: reemplaza la anterior.

    `NIVEL_DE_REGISTRO` (DEBUG, INFO, WARNING o ERROR; por defecto INFO) y
    `ARCHIVO_DE_REGISTRO` (opcional, ruta del archivo).
    """
    nivel = valor_de_entorno(entorno, "NIVEL_DE_REGISTRO").upper() or "INFO"
    if nivel not in _NIVELES:
        raise ErrorDeConfiguracion(
            "NIVEL_DE_REGISTRO",
            "La variable NIVEL_DE_REGISTRO solo admite DEBUG, INFO, WARNING o ERROR.",
        )
    manejadores: list[logging.Handler] = [_Consola()]
    if archivo := valor_de_entorno(entorno, "ARCHIVO_DE_REGISTRO"):
        ruta = Path(archivo)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        manejadores.append(
            RotatingFileHandler(
                ruta, maxBytes=BYTES_POR_ARCHIVO, backupCount=ARCHIVOS_ANTERIORES, encoding="utf-8"
            )
        )
    for anterior in [m for m in registro.handlers if getattr(m, "del_asistente", False)]:
        registro.removeHandler(anterior)
        anterior.close()
    for manejador in manejadores:
        manejador.setFormatter(FormatoJSON())
        manejador.del_asistente = True  # type: ignore[attr-defined]
        registro.addHandler(manejador)
    registro.setLevel(nivel)
