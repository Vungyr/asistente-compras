from asistente.controles import TEXTO_TARJETA_OMITIDA, LimiteDeMensajes, ocultar_tarjetas


def test_oculta_numeros_de_tarjeta_validos_con_y_sin_separadores() -> None:  # (26)
    texto, encontrado = ocultar_tarjetas("mi tarjeta es 4111 1111 1111 1111, vence 12/29")
    assert encontrado and "4111" not in texto
    assert texto == f"mi tarjeta es {TEXTO_TARJETA_OMITIDA}, vence 12/29"
    assert ocultar_tarjetas("5500-0000-0000-0004")[0] == TEXTO_TARJETA_OMITIDA


def test_no_toca_precios_ni_numeros_que_no_son_tarjetas() -> None:
    for texto in ("hasta 1.200.000", "pedido P-10388", "1234567890123", "4111 1111 1111 1112"):
        assert ocultar_tarjetas(texto) == (texto, False)


def test_limite_de_mensajes_por_minuto() -> None:  # (28)
    ahora = [0.0]
    limite = LimiteDeMensajes(por_minuto=2, reloj=lambda: ahora[0])
    assert limite.permitir(1) and limite.permitir(1)
    assert not limite.permitir(1)
    assert limite.permitir(2)
    ahora[0] = 60.0
    assert limite.permitir(1)
