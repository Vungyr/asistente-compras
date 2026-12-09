from busqueda.fragmentos import (
    MAXIMO_DE_PALABRAS,
    descripcion_de_ficha,
    fragmentar_ficha,
    fragmentar_politica,
    partir,
    secciones,
)
from generacion.catalogo import leer_catalogo

PRODUCTO = leer_catalogo()[0]
FICHA = f"""# {PRODUCTO.nombre}

## Descripción
Heladera amplia.

## Medidas y peso
Mide 60 cm de ancho.

## Garantía
6 meses.
"""


def test_secciones_ignora_el_titulo_y_las_secciones_vacias() -> None:
    texto = "# Título\nintro suelta\n## Uno\nA\n## Vacía\n\n## Dos\nB\nC"
    assert secciones(texto) == [("Uno", "A"), ("Dos", "B\nC")]


def test_cada_fragmento_de_ficha_lleva_producto_y_seccion() -> None:
    fragmentos = fragmentar_ficha(PRODUCTO, FICHA)
    assert [f.seccion for f in fragmentos] == ["Descripción", "Medidas y peso", "Garantía"]
    primero = fragmentos[0]
    assert primero.documento == f"ficha:{PRODUCTO.sku}"
    assert primero.sku == PRODUCTO.sku and primero.politica is None
    assert primero.texto.startswith(f"Producto: {PRODUCTO.nombre}. Marca: {PRODUCTO.marca}.")
    assert "Sección: Descripción." in primero.texto
    assert primero.texto.endswith("Heladera amplia.")


def test_el_hash_cambia_solo_si_cambia_el_texto() -> None:
    a = fragmentar_ficha(PRODUCTO, FICHA)
    b = fragmentar_ficha(PRODUCTO, FICHA.replace("6 meses.", "6 meses de garantía."))
    assert a[0].hash_texto == b[0].hash_texto
    assert a[2].hash_texto != b[2].hash_texto


def test_partir_respeta_el_maximo_sin_cortar_oraciones() -> None:
    oracion = "Esta es una oración de prueba con diez palabras exactas. "
    parrafo_largo = oracion * 40  # 400 palabras en un solo párrafo
    cuerpo = f"Párrafo corto inicial.\n\n{parrafo_largo}\n\nCierre."
    trozos = partir(cuerpo)
    assert len(trozos) > 1
    assert all(len(t.split()) <= MAXIMO_DE_PALABRAS for t in trozos)
    assert all(t.rstrip().endswith(".") for t in trozos)
    assert " ".join(" ".join(trozos).split()) == " ".join(cuerpo.split())


def test_partir_no_toca_un_cuerpo_corto() -> None:
    assert partir("uno dos tres") == ["uno dos tres"]


def test_fragmentos_de_politica() -> None:
    texto = "# Política de envíos\n\n## Plazos\nDe 3 a 7 días hábiles.\n"
    [fragmento] = fragmentar_politica("envios", texto)
    assert fragmento.documento == "politica:envios"
    assert fragmento.politica == "envios" and fragmento.sku is None
    assert fragmento.texto == "Política de envíos. Sección: Plazos.\nDe 3 a 7 días hábiles."


def test_descripcion_de_ficha() -> None:
    assert descripcion_de_ficha(FICHA) == "Heladera amplia."
    assert descripcion_de_ficha("# Sin secciones") == ""
