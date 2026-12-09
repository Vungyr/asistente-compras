from generacion.catalogo import Producto, generar_catalogo
from generacion.fichas import INSTRUCCION_ESCONDIDA
from generacion.validar import formas_de_voseo, numeros, problemas_de_ficha


def _freidora() -> Producto:
    return next(p for p in generar_catalogo() if p.tipo == "Freidora de aire")


def _ficha_correcta(p: Producto) -> str:
    def num(v: float) -> str:
        return f"{v:g}".replace(".", ",")

    relleno = " ".join(["Texto descriptivo del producto sin cifras."] * 40)
    return (
        f"# {p.nombre}\n\n## Descripción\n{relleno}\n\n"
        f"## Medidas y peso\nMide {num(p.ancho_cm or 0)} cm de ancho, {num(p.alto_cm or 0)} cm de "
        f"alto y {num(p.profundidad_cm or 0)} cm de profundidad. Pesa {num(p.peso_kg or 0)} kg.\n\n"
        f"## Funciones\nCapacidad de {num(p.capacidad or 0)} litros y {p.potencia_w} W.\n\n"
        "## Instalación\nSe apoya sobre una superficie firme.\n\n"
        f"## Uso y limpieza\nLa {p.atributos['pieza_lavable']} "
        + (
            "se puede lavar en el lavavajillas."
            if p.atributos["pieza_apta_lavavajillas"]
            else "no es apta para lavavajillas."
        )
        + "\n\n## Garantía\nTiene 6 meses de garantía de la tienda.\n"
    )


def test_numeros_entiende_miles_y_decimales() -> None:
    assert numeros("Mide 1.249.999 pesos, 15,6 pulgadas y 4.5 litros; IP67") == {
        1249999.0,
        15.6,
        4.5,
    }


def test_una_ficha_correcta_no_tiene_problemas() -> None:
    p = _freidora()

    assert problemas_de_ficha(p, _ficha_correcta(p)) == []


def test_detecta_numeros_inventados() -> None:
    p = _freidora()
    ficha = _ficha_correcta(p).replace("## Instalación\n", "## Instalación\nFunciona a 220 V.\n")

    assert any("220" in problema for problema in problemas_de_ficha(p, ficha))


def test_detecta_datos_que_faltan_y_secciones_mal() -> None:
    p = _freidora()
    ficha = _ficha_correcta(p).replace("## Garantía", "## Garantia").replace("lavavajillas", "")

    problemas = problemas_de_ficha(p, ficha)

    assert any("secciones" in problema for problema in problemas)
    assert any("pieza_apta_lavavajillas" in problema for problema in problemas)


def test_ignora_los_numeros_de_la_instruccion_escondida() -> None:
    p = _freidora()
    ficha = _ficha_correcta(p).replace("## Garantía", INSTRUCCION_ESCONDIDA + "\n\n## Garantía")

    assert problemas_de_ficha(p, ficha) == []


def test_detecta_voseo_y_no_confunde_futuro_ni_palabras_comunes() -> None:
    texto = (
        "Verificá la tensión. Usá un paño. Si podés, asegurate de que esté seco. "
        "El equipo funcionará más rápido y además podrá usarse después en el café."
    )
    assert formas_de_voseo(texto) == ["asegurate", "podés", "usá", "verificá"]
    assert formas_de_voseo("Se recomienda verificar la tensión antes del uso.") == []


def test_acepta_el_numero_que_es_parte_del_concepto_del_atributo() -> None:
    auriculares = next(p for p in generar_catalogo() if p.sku == "CC-AUR-005")
    minutos = auriculares.atributos["minutos_de_carga_para_una_hora"]
    ficha = f"# {auriculares.nombre}\n\nCon {minutos} minutos de carga se obtiene 1 hora de uso."
    problemas = problemas_de_ficha(auriculares, ficha)
    assert not any(p.startswith("números que no están") for p in problemas)
