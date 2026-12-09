from busqueda.texto import clave_tipeo, sin_tildes


def test_sin_tildes() -> None:
    assert sin_tildes("Cápsulas, ñandú y frío") == "Capsulas, nandu y frio"


def test_clave_tipeo_iguala_codigos_con_y_sin_guion() -> None:
    assert clave_tipeo("Calden CD-LF1206S") == clave_tipeo("calden cdlf1206s") == "calden cdlf1206s"


def test_clave_tipeo_separa_signos_y_quita_tildes() -> None:
    assert clave_tipeo("Aire frío/calor, 15,6 pulgadas!") == "aire friocalor 15 6 pulgadas"


def test_caracteristicas_en_palabras() -> None:
    from busqueda.texto import ETIQUETAS_LEGIBLES, caracteristicas
    from generacion.catalogo import ETIQUETAS

    assert set(ETIQUETAS_LEGIBLES) == set(ETIQUETAS)
    texto = caracteristicas(
        "Heladera no frost", ["no_frost", "freezer_abajo"], 420.0, "litros", None, {}
    )
    assert texto == (
        "Heladera no frost. Características: no frost, freezer abajo. Medidas y datos: 420 litros."
    )
    auriculares = caracteristicas(
        "Auriculares", [], None, None, None, {"forma": "in ear", "proteccion": "sin protección"}
    )
    assert auriculares == "Auriculares. Medidas y datos: forma: in ear."
    assert caracteristicas("Tostadora", [], None, None, None, {}) == "Tostadora."
    assert "15,6 pulgadas" in caracteristicas("Notebook", [], None, None, 15.6, {})
