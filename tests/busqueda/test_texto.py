from busqueda.texto import clave_tipeo, sin_tildes


def test_sin_tildes() -> None:
    assert sin_tildes("Cápsulas, ñandú y frío") == "Capsulas, nandu y frio"


def test_clave_tipeo_iguala_codigos_con_y_sin_guion() -> None:
    assert clave_tipeo("Calden CD-LF1206S") == clave_tipeo("calden cdlf1206s") == "calden cdlf1206s"


def test_clave_tipeo_separa_signos_y_quita_tildes() -> None:
    assert clave_tipeo("Aire frío/calor, 15,6 pulgadas!") == "aire friocalor 15 6 pulgadas"
