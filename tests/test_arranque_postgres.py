"""Esquema, carga e indexado incremental contra PostgreSQL con los datos reales del repo."""

import shutil
from datetime import date
from pathlib import Path

import psycopg
import pytest

from asistente.arranque import preparar_datos
from busqueda.base import crear_esquema
from tests.apoyo import EmbeddingsDePrueba
from tienda.carga import verificar_clave

pytestmark = pytest.mark.postgres

HOY = date(2026, 12, 9)


@pytest.fixture
def datos(tmp_path: Path) -> Path:
    copia = tmp_path / "datos"
    shutil.copytree("datos", copia)
    return copia


def test_el_esquema_se_puede_aplicar_dos_veces(con: psycopg.Connection) -> None:
    crear_esquema(con)
    crear_esquema(con)
    tablas = {
        fila[0]
        for fila in con.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    }
    assert {"productos", "fragmentos", "indice", "clientes", "pedidos", "items_pedido",
            "carritos", "solicitudes_devolucion", "avisos"} <= tablas  # fmt: skip


def test_primer_arranque_carga_todo(con: psycopg.Connection, datos: Path) -> None:
    resumen = preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)

    assert resumen.productos_cambiados == 198
    assert resumen.clientes_cargados
    assert resumen.indexado.completo
    assert resumen.indexado.productos_actualizados == 198
    total = con.execute("SELECT count(*) FROM fragmentos").fetchone()
    assert total is not None and total[0] == resumen.indexado.nuevos
    sin_embedding = con.execute(
        "SELECT (SELECT count(*) FROM fragmentos WHERE embedding IS NULL)"
        " + (SELECT count(*) FROM productos WHERE embedding IS NULL)"
    ).fetchone()
    assert sin_embedding == (0,)

    politicas = con.execute("SELECT DISTINCT politica FROM fragmentos WHERE politica IS NOT NULL")
    assert {f[0] for f in politicas} == {"devoluciones", "envios", "garantia", "medios-de-pago"}


def test_los_pedidos_quedan_con_fechas_relativas_y_precio_del_catalogo(
    con: psycopg.Connection, datos: Path
) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    fila = con.execute(
        "SELECT p.fecha_compra, p.fecha_entrega, i.precio_unitario, pr.precio "
        "FROM pedidos p JOIN items_pedido i ON i.pedido_id = p.id "
        "JOIN productos pr ON pr.id = i.producto_id WHERE p.numero = 'P-10388'"
    ).fetchone()
    assert fila is not None
    compra, entrega, unitario, precio = fila
    assert (HOY - compra).days == 8 and (HOY - entrega).days == 5
    assert unitario == precio
    en_camino = con.execute("SELECT fecha_entrega FROM pedidos WHERE numero = 'P-10402'")
    assert en_camino.fetchone() == (None,)
    clave = con.execute("SELECT clave_hash FROM clientes WHERE usuario = 'lucia'").fetchone()
    assert clave is not None and verificar_clave("casa-corriente", clave[0])


def test_segundo_arranque_no_recalcula_nada(con: psycopg.Connection, datos: Path) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    modelo = EmbeddingsDePrueba()
    resumen = preparar_datos(con, modelo, date(2027, 1, 1), datos)

    assert resumen.productos_cambiados == 0
    assert not resumen.clientes_cargados
    assert not resumen.indexado.completo
    assert resumen.indexado.embeddings_calculados == 0
    assert resumen.indexado.borrados == 0
    assert modelo.llamadas == []


def test_un_cambio_en_una_ficha_solo_reindexa_esa_seccion(
    con: psycopg.Connection, datos: Path
) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    ficha = datos / "fichas" / "CC-LAV-001.md"
    texto = ficha.read_text(encoding="utf-8")
    inicio = texto.index("## Garantía")
    ficha.write_text(texto[:inicio] + "## Garantía\nTiene 6 meses de garantía.\n", "utf-8")

    resumen = preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    assert resumen.indexado.actualizados == 1
    assert resumen.indexado.nuevos == resumen.indexado.borrados == 0
    assert resumen.indexado.productos_actualizados == 0
    guardado = con.execute(
        "SELECT texto FROM fragmentos WHERE documento = 'ficha:CC-LAV-001' AND seccion = 'Garantía'"
    ).fetchone()
    assert guardado is not None and guardado[0].endswith("Tiene 6 meses de garantía.")


def test_una_seccion_que_desaparece_se_borra_y_una_descripcion_nueva_reindexa_el_producto(
    con: psycopg.Connection, datos: Path
) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    ficha = datos / "fichas" / "CC-TEL-001.md"
    texto = ficha.read_text(encoding="utf-8")
    sin_instalacion = texto[: texto.index("## Instalación")] + texto[texto.index("## Uso y") :]
    sin_instalacion = sin_instalacion.replace("## Descripción\n", "## Descripción\nNueva frase. ")
    ficha.write_text(sin_instalacion, "utf-8")

    resumen = preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    assert resumen.indexado.borrados == 1
    assert resumen.indexado.actualizados == 1
    assert resumen.indexado.productos_actualizados == 1
    assert resumen.productos_cambiados == 1


def test_cambiar_el_modelo_reindexa_todo_con_la_dimension_nueva(
    con: psycopg.Connection, datos: Path
) -> None:
    primero = preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    resumen = preparar_datos(con, EmbeddingsDePrueba("otro", dimension=32), HOY, datos)

    assert resumen.indexado.completo
    assert resumen.indexado.nuevos == primero.indexado.nuevos
    assert resumen.indexado.productos_actualizados == 198
    dimension = con.execute(
        "SELECT atttypmod FROM pg_attribute WHERE attrelid = 'fragmentos'::regclass "
        "AND attname = 'embedding'"
    ).fetchone()
    assert dimension == (32,)
    assert con.execute("SELECT modelo_embeddings, dimension FROM indice").fetchone() == (
        "otro",
        32,
    )


def test_la_busqueda_de_texto_ignora_tildes_y_plurales(
    con: psycopg.Connection, datos: Path
) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    consulta = (
        "SELECT count(*) FROM fragmentos WHERE texto_busqueda @@ plainto_tsquery('castellano', %s)"
    )
    con_tilde = con.execute(consulta, ("garantía",)).fetchone()
    sin_tilde = con.execute(consulta, ("garantias",)).fetchone()
    assert con_tilde == sin_tilde and con_tilde is not None and con_tilde[0] > 0


def test_un_cambio_de_precio_en_el_catalogo_se_sincroniza(
    con: psycopg.Connection, datos: Path
) -> None:
    preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    catalogo = datos / "catalogo.jsonl"
    lineas = catalogo.read_text(encoding="utf-8").splitlines()
    lineas[0] = lineas[0].replace('"precio": 1407999', '"precio": 1399999')
    catalogo.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    resumen = preparar_datos(con, EmbeddingsDePrueba(), HOY, datos)
    assert resumen.productos_cambiados == 1
    assert resumen.indexado.productos_actualizados == 0
    precio = con.execute("SELECT precio FROM productos WHERE sku = 'CC-HEL-001'").fetchone()
    assert precio == (1399999,)
