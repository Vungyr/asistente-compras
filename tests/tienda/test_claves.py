from tienda.carga import hash_de_clave, verificar_clave


def test_la_clave_correcta_verifica_y_la_incorrecta_no() -> None:
    guardada = hash_de_clave("casa-corriente")
    assert guardada.startswith("scrypt$")
    assert verificar_clave("casa-corriente", guardada)
    assert not verificar_clave("otra", guardada)


def test_cada_hash_usa_una_sal_distinta() -> None:
    assert hash_de_clave("x") != hash_de_clave("x")


def test_un_hash_mal_formado_no_verifica() -> None:
    assert not verificar_clave("x", "texto-cualquiera")
    assert not verificar_clave("x", "md5$aa$bb")
