import pytest

from busqueda.filtros import (
    FiltroInvalido,
    Filtros,
    ProductoFueraDeCondicion,
    condiciones_sql,
    crear_filtros,
    distancia,
    expandir_consulta,
    incumplimientos,
    normalizar_categoria,
    verificar,
)

MARCAS = ["Kelvar", "Ondara", "Calden"]
HELADERA = {
    "sku": "CC-HEL-003",
    "categoria": "heladeras",
    "marca": "Kelvar",
    "precio": 1156999,
    "ancho_cm": 60.0,
    "capacidad": 300.0,
    "etiquetas": ["no_frost", "freezer_abajo"],
    "atributos": {"ram_gb": None},
}


def test_normaliza_sinonimos_de_categoria() -> None:
    assert normalizar_categoria("Tele") == "televisores"
    assert normalizar_categoria("refrigerador") == "heladeras"
    assert normalizar_categoria("aires acondicionados") == "aires_acondicionados"
    with pytest.raises(FiltroInvalido, match="No hay una categoría"):
        normalizar_categoria("bicicletas")


def test_expande_terminos_coloquiales() -> None:
    assert expandir_consulta("airfryer grande") == "airfryer grande freidora de aire"
    assert expandir_consulta("heladera") == "heladera"


def test_crear_filtros_normaliza_y_valida() -> None:
    f = crear_filtros(
        {"categoria": "nevera", "marca": "kelvar", "precio_max": "1200000.0",
         "etiquetas": ["no_frost", "no_frost"], "ancho_max": 70, "pulgadas_min": None},
        MARCAS,
    )  # fmt: skip
    assert f == Filtros(
        categoria="heladeras", marca="Kelvar", precio_max=1200000, ancho_max=70.0,
        etiquetas=("no_frost",),
    )  # fmt: skip


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        ({"color": "rojo"}, "Estas condiciones no existen"),
        ({"marca": "Sony"}, "no vende la marca"),
        ({"etiquetas": ["turbo"]}, "Estas características no existen"),
        ({"precio_max": -1}, "negativo"),
        ({"precio_min": 10, "precio_max": 5}, "mayor que"),
    ],
)
def test_crear_filtros_rechaza_condiciones_invalidas(datos: dict, mensaje: str) -> None:
    with pytest.raises(FiltroInvalido, match=mensaje):
        crear_filtros(datos, MARCAS)


def test_describe_las_condiciones_en_palabras() -> None:
    f = Filtros(categoria="heladeras", precio_max=1200000, ancho_max=70, ram_min=16,
                etiquetas=("no_frost",))  # fmt: skip
    assert f.describir() == [
        "categoria: heladeras",
        "precio como máximo 1.200.000",
        "ancho (cm) como máximo 70",
        "memoria RAM (GB) como mínimo 16",
        "con no frost",
    ]


def test_sin_quita_una_condicion() -> None:
    f = Filtros(categoria="heladeras", etiquetas=("no_frost",))
    assert f.sin("etiquetas") == Filtros(categoria="heladeras")
    assert f.sin("categoria") == Filtros(etiquetas=("no_frost",))


def test_condiciones_sql_tiene_un_parametro_por_condicion() -> None:
    clausula, parametros = condiciones_sql(
        Filtros(categoria="notebooks", ram_min=16, etiquetas=("usb_c",))
    )
    assert parametros == ["notebooks", 16, ["usb_c"]]
    texto = clausula.as_string()
    assert "p.categoria = %s" in texto and "ram_gb" in texto and "@>" in texto
    assert condiciones_sql(Filtros()) == (condiciones_sql(Filtros())[0], [])


def test_incumplimientos_y_verificacion() -> None:
    cumple = Filtros(categoria="heladeras", precio_max=1200000, etiquetas=("no_frost",))
    assert incumplimientos(HELADERA, cumple) == []
    verificar([HELADERA], cumple)

    no_cumple = Filtros(marca="Ondara", precio_max=900000, capacidad_min=400, ram_min=8,
                        etiquetas=("inverter",))  # fmt: skip
    assert incumplimientos(HELADERA, no_cumple) == [
        "marca Kelvar, se pidió Ondara",
        "precio 1.156.999, máximo pedido 900.000",
        "capacidad 300, mínimo pedido 400",
        "memoria RAM (GB) sin dato, mínimo pedido 8",
        "no tiene inverter",
    ]
    with pytest.raises(ProductoFueraDeCondicion, match="CC-HEL-003"):
        verificar([HELADERA], no_cumple)


def test_distancia_es_cero_si_cumple_y_crece_con_el_desvio() -> None:
    assert distancia(HELADERA, Filtros(precio_max=1200000)) == 0
    poco = distancia(HELADERA, Filtros(precio_max=1100000))
    mucho = distancia(HELADERA, Filtros(precio_max=600000))
    assert 0 < poco < mucho
    assert distancia(HELADERA, Filtros(marca="Ondara", etiquetas=("inverter", "wifi"))) == 3
    assert distancia(HELADERA, Filtros(capacidad_min=600, ram_min=8)) == pytest.approx(1.5)
