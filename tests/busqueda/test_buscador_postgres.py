"""Búsqueda contra PostgreSQL con los datos reales y embeddings deterministas."""

from collections.abc import Iterator

import psycopg
import pytest
from pgvector.psycopg import register_vector

from busqueda.buscador import (
    HIBRIDA,
    SOLO_TEXTO,
    SOLO_VECTORES,
    buscar_productos,
    consultar_documentos,
)
from busqueda.filtros import Filtros, crear_filtros
from tests.apoyo import EmbeddingsDePrueba, base_de_prueba_cargada

pytestmark = pytest.mark.postgres
MODELO = EmbeddingsDePrueba()


@pytest.fixture(scope="module")
def base() -> Iterator[psycopg.Connection]:
    with psycopg.connect(base_de_prueba_cargada()) as con:
        register_vector(con)
        yield con


class ReordenadorAlReves:
    nombre = "al-reves"

    def puntuar(self, consulta: str, textos: list[str]) -> list[float]:
        return [float(i) for i in range(len(textos))]


def test_encuentra_por_modelo_con_y_sin_errores(base: psycopg.Connection) -> None:
    exacto = buscar_productos(base, "Corvex CX-TV556X", Filtros(), MODELO)
    assert exacto.productos[0].sku == "CC-TEL-007"
    con_error = buscar_productos(base, "corvx CX TV556X", Filtros(), MODELO, SOLO_TEXTO)
    assert con_error.productos[0].sku == "CC-TEL-007"
    assert "trigramas" in con_error.productos[0].posiciones


def test_los_filtros_se_cumplen_y_se_informan(base: psycopg.Connection) -> None:
    filtros = Filtros(categoria="heladeras", precio_max=1200000, ancho_max=70,
                      etiquetas=("no_frost",))  # fmt: skip
    resultado = buscar_productos(base, "silenciosa", filtros, MODELO, HIBRIDA, limite=50)
    assert {p.sku for p in resultado.productos} == {
        "CC-HEL-003", "CC-HEL-005", "CC-HEL-006", "CC-HEL-011", "CC-HEL-012",
    }  # fmt: skip
    assert resultado.condiciones_aplicadas[0] == "categoria: heladeras"
    assert resultado.diagnostico == []


def test_sin_texto_ordena_por_precio(base: psycopg.Connection) -> None:
    resultado = buscar_productos(base, "", Filtros(categoria="accesorios"), MODELO, limite=3)
    precios = [p.datos["precio"] for p in resultado.productos]
    assert precios == sorted(precios) and len(precios) == 3


def test_diagnostica_la_condicion_que_vacia_la_lista(base: psycopg.Connection) -> None:
    filtros = Filtros(categoria="heladeras", precio_max=900000, etiquetas=("no_frost",))
    resultado = buscar_productos(base, "", filtros, MODELO)
    assert resultado.productos == []
    principal = resultado.diagnostico[0]
    assert principal.condicion == "precio_max" and principal.resultados_sin_ella > 0
    assert principal.mas_cercano is not None
    assert principal.mas_cercano["sku"] == "CC-HEL-011"  # la no frost más barata
    assert principal.incumplimientos == ["precio 1.113.999, máximo pedido 900.000"]
    sin_etiqueta = {d.condicion: d for d in resultado.diagnostico}["etiqueta:no_frost"]
    assert sin_etiqueta.resultados_sin_ella == 0


def test_los_sinonimos_y_la_ram_funcionan_como_filtros(base: psycopg.Connection) -> None:
    filtros = crear_filtros({"categoria": "laptop", "ram_min": 32, "marca": "lumexa"}, ["Lumexa"])
    resultado = buscar_productos(base, "", filtros, MODELO, limite=50)
    assert resultado.productos
    assert all(p.datos["atributos"]["ram_gb"] >= 32 for p in resultado.productos)


def test_documentos_acotados_a_un_producto(base: psycopg.Connection) -> None:
    resultado = consultar_documentos(
        base, "¿se le puede agregar más memoria RAM?", MODELO, sku="CC-NOT-001"
    )
    assert resultado.fragmentos
    assert all(f.documento == "ficha:CC-NOT-001" for f in resultado.fragmentos)
    assert any("ampliarse" in f.texto for f in resultado.fragmentos)


def test_documentos_de_politicas(base: psycopg.Connection) -> None:
    resultado = consultar_documentos(
        base, "plazo para pedir una devolución", MODELO, config=SOLO_TEXTO, solo_politicas=True
    )
    assert resultado.fragmentos[0].documento == "politica:devoluciones"
    assert all(f.politica for f in resultado.fragmentos)


def test_el_reordenador_cambia_el_orden(base: psycopg.Connection) -> None:
    sin = consultar_documentos(base, "garantía", MODELO, limite=3, candidatos=10)
    con = consultar_documentos(
        base, "garantía", MODELO, ReordenadorAlReves(), limite=3, candidatos=10
    )
    assert con.fragmentos[0].puntaje_reordenador == 9.0
    assert [f.documento for f in con.fragmentos] != [f.documento for f in sin.fragmentos]


def test_la_busqueda_por_vectores_acotada_no_pierde_resultados(base: psycopg.Connection) -> None:
    total = base.execute(
        "SELECT count(*) FROM fragmentos f JOIN productos p ON p.id = f.producto_id "
        "WHERE p.sku = 'CC-HEL-001'"
    ).fetchone()
    assert total is not None
    resultado = consultar_documentos(
        base, "cualquier cosa", MODELO, config=SOLO_VECTORES, sku="CC-HEL-001",
        limite=50, candidatos=50,
    )  # fmt: skip
    assert len(resultado.fragmentos) == total[0]


def test_el_reordenador_de_productos_solo_actua_en_consultas_descriptivas(
    base: psycopg.Connection,
) -> None:
    from busqueda.buscador import HIBRIDA_CON_REORDENADOR

    descriptiva = "auriculares que aíslen el ruido del colectivo"
    sin = buscar_productos(base, descriptiva, Filtros(), MODELO, HIBRIDA, limite=5)
    con = buscar_productos(
        base, descriptiva, Filtros(), MODELO, HIBRIDA_CON_REORDENADOR, limite=5,
        reordenador=ReordenadorAlReves(),
    )  # fmt: skip
    assert con.productos[0].puntaje_reordenador is not None
    assert [p.sku for p in con.productos] != [p.sku for p in sin.productos]

    codigo = buscar_productos(
        base, "Corvex CX-TV556X", Filtros(), MODELO, HIBRIDA_CON_REORDENADOR,
        reordenador=ReordenadorAlReves(),
    )  # fmt: skip
    assert codigo.productos[0].sku == "CC-TEL-007"
    assert all(p.puntaje_reordenador is None for p in codigo.productos)
    assert codigo.milisegundos_reordenador == 0.0


def test_el_modelo_exacto_sigue_primero_aunque_se_reordene(base: psycopg.Connection) -> None:
    from busqueda.buscador import HIBRIDA_CON_REORDENADOR

    resultado = buscar_productos(
        base, "quiero la tele corvex CX-TV556X para el living", Filtros(), MODELO,
        HIBRIDA_CON_REORDENADOR, reordenador=ReordenadorAlReves(),
    )  # fmt: skip
    assert resultado.productos[0].sku == "CC-TEL-007"


def test_orden_por_precio_en_los_dos_sentidos(base: psycopg.Connection) -> None:
    filtros = Filtros(categoria="televisores")
    todos = buscar_productos(base, "", filtros, MODELO, limite=50).productos
    precios = sorted(p.datos["precio"] for p in todos)
    menor = buscar_productos(base, "", filtros, MODELO, limite=3, orden="precio_menor")
    mayor = buscar_productos(base, "", filtros, MODELO, limite=3, orden="precio_mayor")
    assert [p.datos["precio"] for p in menor.productos] == precios[:3]
    assert [p.datos["precio"] for p in mayor.productos] == precios[::-1][:3]


def test_con_texto_el_orden_por_precio_pone_primero_lo_que_coincide(
    base: psycopg.Connection,
) -> None:
    from busqueda.buscador import HIBRIDA_CON_REORDENADOR

    resultado = buscar_productos(
        base, "auriculares que aíslen el ruido del colectivo", Filtros(), MODELO,
        HIBRIDA_CON_REORDENADOR, limite=60, reordenador=ReordenadorAlReves(),
        orden="precio_menor",
    )  # fmt: skip
    coinciden = [p for p in resultado.productos if p.posiciones]
    assert resultado.productos[: len(coinciden)] == coinciden
    assert [p.datos["precio"] for p in coinciden] == sorted(p.datos["precio"] for p in coinciden)
    assert all(p.puntaje_reordenador is None for p in resultado.productos)
    assert resultado.milisegundos_reordenador == 0.0


def test_la_descripcion_del_orden() -> None:
    from busqueda.buscador import descripcion_del_orden

    assert descripcion_del_orden("", "relevancia") == "del más barato al más caro"
    assert descripcion_del_orden("silenciosa", "relevancia") == "por relevancia para el texto"
    assert descripcion_del_orden("silenciosa", "precio_mayor") == "del más caro al más barato"


def test_solo_texto_con_orden_por_precio_deja_al_final_lo_que_no_coincide(
    base: psycopg.Connection,
) -> None:
    from busqueda.buscador import Configuracion

    palabras = Configuracion("palabras", vectores=False, trigramas=False, reordenar=False)
    resultado = buscar_productos(
        base, "molinillo", Filtros(categoria="cafeteras"), MODELO, palabras,
        limite=50, orden="precio_mayor",
    )  # fmt: skip
    marcas = [bool(p.posiciones) for p in resultado.productos]
    assert True in marcas and False in marcas
    assert marcas == sorted(marcas, reverse=True)


def test_documentos_con_texto_sin_palabras(base: psycopg.Connection) -> None:
    assert consultar_documentos(base, "¿?", MODELO).fragmentos == []


def test_si_el_texto_nombra_un_tipo_de_producto_no_rellena_con_otros(
    base: psycopg.Connection,
) -> None:
    pavas = buscar_productos(base, "pava", Filtros(), MODELO)
    assert {p.datos["tipo"] for p in pavas.productos} == {"Pava eléctrica"}
    assert len(pavas.productos) == 3
    assert pavas.condiciones_aplicadas == ["tipo de producto: pava eléctrica"]

    filtros = Filtros(categoria="cocina", capacidad_min=2, etiquetas=("apto_lavavajillas",))
    licuadoras = buscar_productos(base, "licuadora", filtros, MODELO)
    assert [p.sku for p in licuadoras.productos] == ["CC-COC-013"]


def test_una_descripcion_sin_tipo_busca_como_antes(base: psycopg.Connection) -> None:
    resultado = buscar_productos(base, "algo para calentar agua para el mate", Filtros(), MODELO)
    assert len(resultado.productos) == 10
    assert resultado.condiciones_aplicadas == []


def test_un_tipo_sin_resultados_explica_que_condicion_lo_vacia(base: psycopg.Connection) -> None:
    resultado = buscar_productos(base, "pava", Filtros(precio_max=1000), MODELO)
    assert resultado.productos == []
    assert {d.condicion for d in resultado.diagnostico} == {"precio_max", "tipo"}
