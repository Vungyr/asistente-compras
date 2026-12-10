"""Configuración del modelo de lenguaje a partir de las variables de entorno.

Las credenciales solo se leen del entorno (cargado desde `.env`) y nunca se muestran: ni en
errores, ni en registros, ni al imprimir la configuración. Sin credencial, la configuración se
carga igual, porque el carrito, el panel del operador y la evaluación de la búsqueda
funcionan sin el modelo.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from pydantic import SecretStr

Proveedor = Literal["anthropic", "openai"]

VARIABLE_DE_CREDENCIAL: dict[Proveedor, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}
MODELO_POR_DEFECTO: dict[Proveedor, str] = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-5.4-mini",
}


class ErrorDeConfiguracion(Exception):
    """Error de configuración que nombra la variable de entorno a corregir."""

    def __init__(self, variable: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.variable = variable


@dataclass(frozen=True)
class ConfiguracionModelo:
    proveedor: Proveedor
    modelo: str
    credencial: SecretStr | None

    @property
    def variable_credencial(self) -> str:
        return VARIABLE_DE_CREDENCIAL[self.proveedor]

    @property
    def tiene_credencial(self) -> bool:
        return self.credencial is not None


def valor_de_entorno(entorno: Mapping[str, str], variable: str) -> str:
    """Valor sin espacios ni comillas alrededor, como a veces se escribe en un .env."""
    valor = entorno.get(variable, "").strip()
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
        valor = valor[1:-1].strip()
    return valor


def cargar_configuracion_modelo(entorno: Mapping[str, str]) -> ConfiguracionModelo:
    """Lee proveedor, modelo y credencial. Sin `LLM_PROVIDER`, usa Anthropic."""
    texto = valor_de_entorno(entorno, "LLM_PROVIDER").lower() or "anthropic"
    if texto not in VARIABLE_DE_CREDENCIAL:
        raise ErrorDeConfiguracion(
            "LLM_PROVIDER",
            "La variable LLM_PROVIDER solo admite anthropic u openai.",
        )
    proveedor: Proveedor = "openai" if texto == "openai" else "anthropic"
    credencial = valor_de_entorno(entorno, VARIABLE_DE_CREDENCIAL[proveedor])
    return ConfiguracionModelo(
        proveedor=proveedor,
        modelo=valor_de_entorno(entorno, "LLM_MODEL") or MODELO_POR_DEFECTO[proveedor],
        credencial=SecretStr(credencial) if credencial else None,
    )


def exigir_credencial(config: ConfiguracionModelo) -> SecretStr:
    """Devuelve la credencial o un error que nombra la variable faltante."""
    if config.credencial is None:
        raise ErrorDeConfiguracion(
            config.variable_credencial,
            f"Falta la variable {config.variable_credencial} en el archivo .env, "
            f"necesaria con LLM_PROVIDER={config.proveedor}.",
        )
    return config.credencial


def leer_archivo_env(ruta: str = ".env") -> dict[str, str]:
    """Lee un archivo .env simple (VARIABLE=valor por línea). Si no existe, devuelve {}."""
    try:
        with open(ruta, encoding="utf-8") as archivo:
            lineas = archivo.read().splitlines()
    except FileNotFoundError:
        return {}
    entorno: dict[str, str] = {}
    for linea in lineas:
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        entorno[clave.strip()] = valor
    return entorno
