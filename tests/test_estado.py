from asistente.estado import (
    MAXIMO_DE_PRODUCTOS_MOSTRADOS,
    Propuesta,
    _fusionar_propuestas,
    _sumar_mostrados,
)


def _propuesta(id: str) -> Propuesta:
    return Propuesta(id=id, numero_pedido="P-1", sku="CC-X", producto="x", monto=1, turno=1)


def test_los_productos_mostrados_se_suman_sin_repetir() -> None:
    assert _sumar_mostrados(None, ["a", "b"]) == ["a", "b"]
    assert _sumar_mostrados(["a", "b"], ["c", "a"]) == ["b", "c", "a"]


def test_los_productos_mostrados_guardan_los_ultimos() -> None:
    muchos = [str(i) for i in range(MAXIMO_DE_PRODUCTOS_MOSTRADOS + 5)]
    assert _sumar_mostrados([], muchos) == muchos[-MAXIMO_DE_PRODUCTOS_MOSTRADOS:]


def test_las_propuestas_se_agregan_y_se_quitan_por_id() -> None:
    dos = _fusionar_propuestas(None, {"a": _propuesta("a"), "b": _propuesta("b")})
    assert list(dos) == ["a", "b"]
    assert list(_fusionar_propuestas(dos, {"a": None})) == ["b"]
    assert _fusionar_propuestas(dos, {"z": None}) == dos
