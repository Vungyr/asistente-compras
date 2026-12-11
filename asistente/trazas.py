"""Trazas de cada turno en Langfuse.

Cada turno queda como una traza con sus llamadas al modelo, las herramientas, los tokens, el
costo y los tiempos, agrupada por conversación (el hilo) y por cliente. Es opcional: sin
`LANGFUSE_PUBLIC_KEY` y `LANGFUSE_SECRET_KEY` no se manda nada y la aplicación funciona igual.

A diferencia del registro, la traza guarda el texto del cliente y las respuestas, porque sin
eso no sirve para revisar un turno. Los números de tarjeta se tapan antes de enviarla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from asistente.configuracion import valor_de_entorno
from asistente.controles import ocultar_tarjetas

URL_POR_DEFECTO = "https://us.cloud.langfuse.com"


def tapar_tarjetas(*, data: Any, **_: Any) -> Any:
    """Recorre lo que se va a mandar y tapa los números de tarjeta en cada texto."""
    if isinstance(data, str):
        return ocultar_tarjetas(data)[0]
    if isinstance(data, dict):
        return {clave: tapar_tarjetas(data=valor) for clave, valor in data.items()}
    if isinstance(data, list | tuple):
        return [tapar_tarjetas(data=valor) for valor in data]
    return data


@dataclass(frozen=True)
class Trazas:
    manejador: BaseCallbackHandler
    _cliente: Any

    def cerrar(self) -> None:
        """Manda lo que quedó pendiente. Se llama al apagar la aplicación."""
        self._cliente.shutdown()


def trazas_desde_entorno(entorno: Mapping[str, str]) -> Trazas | None:
    """Trazas de Langfuse si están las dos claves; si no, None."""
    publica = valor_de_entorno(entorno, "LANGFUSE_PUBLIC_KEY")
    secreta = valor_de_entorno(entorno, "LANGFUSE_SECRET_KEY")
    if not (publica and secreta):
        return None
    # Se importa acá para no cargar el SDK ni OpenTelemetry cuando las trazas están apagadas.
    from langfuse import Langfuse
    from langfuse.langchain import CallbackHandler

    cliente = Langfuse(
        public_key=publica,
        secret_key=secreta,
        base_url=valor_de_entorno(entorno, "LANGFUSE_BASE_URL") or URL_POR_DEFECTO,
        environment=valor_de_entorno(entorno, "LANGFUSE_TRACING_ENVIRONMENT") or None,
        mask=tapar_tarjetas,
    )
    return Trazas(CallbackHandler(public_key=publica), cliente)
