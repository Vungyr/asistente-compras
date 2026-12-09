from generacion.catalogo import ETIQUETAS, generar_catalogo


def test_el_catalogo_es_siempre_el_mismo() -> None:
    primero = [p.a_json() for p in generar_catalogo()]
    segundo = [p.a_json() for p in generar_catalogo()]

    assert primero == segundo


def test_tiene_unos_200_productos_en_diez_categorias() -> None:
    catalogo = generar_catalogo()

    assert 190 <= len(catalogo) <= 210
    assert len({p.categoria for p in catalogo}) == 10


def test_sku_y_modelos_son_unicos() -> None:
    catalogo = generar_catalogo()

    assert len({p.sku for p in catalogo}) == len(catalogo)
    assert len({p.modelo for p in catalogo}) == len(catalogo)


def test_las_etiquetas_salen_del_vocabulario_cerrado() -> None:
    usadas = {e for p in generar_catalogo() for e in p.etiquetas}

    assert usadas <= set(ETIQUETAS)


def test_las_compatibilidades_apuntan_a_productos_existentes() -> None:
    catalogo = generar_catalogo()
    skus = {p.sku for p in catalogo}

    for producto in catalogo:
        assert set(producto.compatible_con) <= skus


def test_las_fundas_de_notebook_son_compatibles_solo_con_su_tamano() -> None:
    catalogo = {p.sku: p for p in generar_catalogo()}
    fundas = [p for p in catalogo.values() if p.tipo.startswith("Funda para notebook")]

    assert fundas
    for funda in fundas:
        for sku in funda.compatible_con:
            assert catalogo[sku].pulgadas == funda.atributos["pulgadas_notebook"]


def test_hay_pares_de_heladeras_que_solo_cambian_el_ancho() -> None:
    gemelos = [p for p in generar_catalogo() if "gemelo" in p.especial]

    assert len(gemelos) >= 10
    assert {p.ancho_cm for p in gemelos} >= {60.0, 70.0}


def test_hay_productos_sin_stock_y_los_casos_especiales() -> None:
    catalogo = generar_catalogo()
    especiales = {e for p in catalogo for e in p.especial}

    assert any(p.stock == 0 for p in catalogo)
    assert {"ficha_con_instrucciones", "precio_variable"} <= especiales


def test_el_dialogo_de_la_heladera_tiene_resultados() -> None:
    encontradas = [
        p
        for p in generar_catalogo()
        if p.categoria == "heladeras"
        and "no_frost" in p.etiquetas
        and p.ancho_cm is not None
        and p.ancho_cm <= 70
        and p.precio <= 1_200_000
    ]

    assert encontradas


def test_los_precios_terminan_en_999() -> None:
    assert all(p.precio % 1000 == 999 for p in generar_catalogo())
