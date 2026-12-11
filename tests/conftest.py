from collections.abc import Iterator

import psycopg
import pytest

from tests.apoyo import conexion_de_prueba


@pytest.fixture
def con() -> Iterator[psycopg.Connection]:
    """Base de prueba vacía. Solo para pruebas marcadas con `postgres`."""
    yield from conexion_de_prueba()


@pytest.fixture(autouse=True, scope="session")
def sin_el_env_de_la_maquina() -> Iterator[None]:
    """La aplicación de prueba no lee el .env de quien corre las pruebas: así no manda trazas
    a su cuenta de Langfuse ni escribe en su archivo de registro. Es de sesión porque hay
    aplicaciones de prueba que arrancan en fixtures de módulo, antes que las de función."""
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr("asistente.app.entorno", lambda: {})
        yield
