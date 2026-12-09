from collections.abc import Iterator

import psycopg
import pytest

from tests.apoyo import conexion_de_prueba


@pytest.fixture
def con() -> Iterator[psycopg.Connection]:
    """Base de prueba vacía. Solo para pruebas marcadas con `postgres`."""
    yield from conexion_de_prueba()
