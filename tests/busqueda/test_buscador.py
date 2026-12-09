from busqueda.buscador import consulta_de_texto, fusionar


def test_consulta_de_texto_une_palabras_con_o() -> None:
    assert (
        consulta_de_texto("¿La cesta va al lavavajillas?") == "la | cesta | va | al | lavavajillas"
    )
    assert consulta_de_texto("no_frost a") == "no | frost"
    assert consulta_de_texto("Corvex CX-TV556X") == "corvex | cx | tv556x | cxtv556x"
    assert consulta_de_texto("¿?") is None


def test_fusion_rrf_premia_lo_que_aparece_en_varias_listas() -> None:
    fusion = fusionar({"texto": [1, 2, 3], "vectores": [3, 4]})
    assert [id_ for id_, _ in fusion] == [3, 1, 2, 4]
    assert fusion[0][1] == 1 / 63 + 1 / 61


def test_fusion_con_pesos() -> None:
    fusion = fusionar({"texto": [1], "vectores": [2]}, pesos={"texto": 0.5})
    assert [id_ for id_, _ in fusion] == [2, 1]
    assert fusion[1][1] == 0.5 / 61


def test_consultas_descriptivas_y_de_codigo() -> None:
    from busqueda.buscador import HIBRIDA, SOLO_TEXTO, es_descriptiva, pesos_de_fusion

    assert es_descriptiva("para que la notebook no se caliente")
    assert not es_descriptiva("heladera no frost KV-HN361")
    assert not es_descriptiva("corvx CX TV556X")
    assert not es_descriptiva("airfryer grande")
    assert pesos_de_fusion("airfryer", HIBRIDA) == {}
    descriptiva = pesos_de_fusion("algo para el mate caliente", HIBRIDA)
    assert descriptiva["vectores"] == 1.0
    assert descriptiva["texto"] == HIBRIDA.peso_texto_descriptivo == 1.0
    assert pesos_de_fusion("algo para el mate caliente", SOLO_TEXTO) == {}
