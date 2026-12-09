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
