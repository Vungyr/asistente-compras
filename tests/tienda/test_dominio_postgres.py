"""Reglas de la tienda contra PostgreSQL con los clientes y pedidos de prueba.

Los números entre paréntesis son los criterios de aceptación de la spec.
"""

from collections.abc import Iterator
from datetime import date, timedelta

import psycopg
import pytest

from tests.apoyo import base_de_prueba_cargada
from tienda import carrito, compras, devoluciones, pedidos, precios, recomendaciones
from tienda.carrito import ResultadoDeAgregar
from tienda.devoluciones import Situacion, SolicitudInvalida

pytestmark = pytest.mark.postgres
HOY = date(2026, 12, 9)


@pytest.fixture
def con() -> Iterator[psycopg.Connection]:
    with psycopg.connect(base_de_prueba_cargada()) as conexion:
        yield conexion


def cliente(con: psycopg.Connection, usuario: str) -> int:
    fila = con.execute("SELECT id FROM clientes WHERE usuario = %s", (usuario,)).fetchone()
    assert fila is not None
    return int(fila[0])


def stock(con: psycopg.Connection, sku: str) -> int:
    fila = con.execute("SELECT stock FROM productos WHERE sku = %s", (sku,)).fetchone()
    assert fila is not None
    return int(fila[0])


# --- Carrito ---


def test_agregar_muestra_cantidad_y_total_calculado(con: psycopg.Connection) -> None:  # (10)
    tomas = cliente(con, "tomas")
    assert carrito.agregar(con, tomas, "CC-COC-007", 2).resultado is ResultadoDeAgregar.AGREGADO
    carrito.agregar(con, tomas, "CC-ACC-007")
    vista = carrito.ver(con, tomas)
    assert [(linea.sku, linea.cantidad) for linea in vista.lineas] == [
        ("CC-ACC-007", 1),
        ("CC-COC-007", 2),
    ]
    assert vista.total == 2 * 41999 + 14999
    assert vista.avisos == []


def test_sin_stock_no_cambia_el_carrito(con: psycopg.Connection) -> None:  # (11)
    tomas = cliente(con, "tomas")
    resultado = carrito.agregar(con, tomas, "CC-HEL-005")
    assert resultado.resultado is ResultadoDeAgregar.SIN_STOCK
    assert carrito.ver(con, tomas).lineas == []


def test_no_supera_el_stock_disponible(con: psycopg.Connection) -> None:  # (12)
    tomas = cliente(con, "tomas")
    disponible = stock(con, "CC-ACC-003")
    assert disponible == 2
    pedido = carrito.agregar(con, tomas, "CC-ACC-003", 3)
    assert pedido.resultado is ResultadoDeAgregar.STOCK_INSUFICIENTE and pedido.stock == 2
    assert carrito.ver(con, tomas).lineas == []
    carrito.agregar(con, tomas, "CC-ACC-003", 2)
    otra = carrito.agregar(con, tomas, "CC-ACC-003", 1)
    assert otra.resultado is ResultadoDeAgregar.STOCK_INSUFICIENTE
    assert otra.cantidad_en_carrito == 2
    assert carrito.ver(con, tomas).lineas[0].cantidad == 2


def test_producto_inexistente_y_cantidad_invalida(con: psycopg.Connection) -> None:
    tomas = cliente(con, "tomas")
    assert carrito.agregar(con, tomas, "CC-XXX-999").resultado is ResultadoDeAgregar.NO_EXISTE
    with pytest.raises(ValueError):
        carrito.agregar(con, tomas, "CC-COC-007", 0)


def test_cambiar_cantidad_respeta_el_stock(con: psycopg.Connection) -> None:  # (12)
    tomas = cliente(con, "tomas")
    assert carrito.cambiar_cantidad(con, tomas, "CC-ACC-003", 1).resultado is (
        ResultadoDeAgregar.NO_EXISTE
    )
    carrito.agregar(con, tomas, "CC-ACC-003")
    assert carrito.cambiar_cantidad(con, tomas, "CC-ACC-003", 2).cantidad_en_carrito == 2
    excedido = carrito.cambiar_cantidad(con, tomas, "CC-ACC-003", 5)
    assert excedido.resultado is ResultadoDeAgregar.STOCK_INSUFICIENTE
    assert carrito.ver(con, tomas).lineas[0].cantidad == 2
    with pytest.raises(ValueError):
        carrito.cambiar_cantidad(con, tomas, "CC-ACC-003", 0)


def test_quitar(con: psycopg.Connection) -> None:
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-COC-007")
    assert carrito.quitar(con, tomas, "CC-COC-007")
    assert not carrito.quitar(con, tomas, "CC-COC-007")
    assert carrito.ver(con, tomas).total == 0


def test_un_cambio_de_precio_se_muestra_con_aviso(con: psycopg.Connection) -> None:  # (38)
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-AUR-013")
    assert precios.actualizar_precio(con, "CC-AUR-013", 64999) == 59999
    vista = carrito.ver(con, tomas)
    assert vista.total == 64999
    assert vista.lineas[0].precio_cambio
    assert vista.avisos == [
        "El precio de Auriculares inalámbricos in ear Corvex CX-AU56P cambió de $ 59.999 "
        "a $ 64.999. El total usa el precio vigente."
    ]
    with pytest.raises(ValueError):
        precios.actualizar_precio(con, "CC-AUR-013", 0)
    with pytest.raises(ValueError):
        precios.actualizar_precio(con, "CC-XXX-999", 10)


def test_los_carritos_son_de_cada_cliente(con: psycopg.Connection) -> None:  # (24)
    carrito.agregar(con, cliente(con, "tomas"), "CC-COC-007")
    assert carrito.ver(con, cliente(con, "lucia")).lineas == []


# --- Compra (pago simulado) ---


def test_finalizar_la_compra_crea_el_pedido_descuenta_stock_y_vacia_el_carrito(
    con: psycopg.Connection,
) -> None:
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-ACC-003", 2)
    carrito.agregar(con, tomas, "CC-COC-007")
    vista = carrito.ver(con, tomas)
    antes = {linea.sku: stock(con, linea.sku) for linea in vista.lineas}

    compra = compras.finalizar(con, tomas, vista.total, HOY)

    # El número sigue al último pedido de los datos de prueba (P-10402).
    assert compra == compras.Compra("P-10403", vista.total, 3)
    [pedido] = pedidos.pedidos_del_cliente(con, tomas)
    assert (pedido.numero, pedido.estado, pedido.fecha_compra) == ("P-10403", "preparando", HOY)
    assert pedido.fecha_entrega is None and pedido.total == vista.total
    assert {(i.sku, i.cantidad, i.precio_unitario) for i in pedido.items} == {
        (linea.sku, linea.cantidad, linea.precio) for linea in vista.lineas
    }
    assert {sku: stock(con, sku) for sku in antes} == {
        "CC-ACC-003": antes["CC-ACC-003"] - 2,
        "CC-COC-007": antes["CC-COC-007"] - 1,
    }
    assert carrito.ver(con, tomas).lineas == []

    assert carrito.agregar(con, tomas, "CC-ACC-007").resultado is ResultadoDeAgregar.AGREGADO
    segunda = compras.finalizar(con, tomas, carrito.ver(con, tomas).total, HOY)
    assert segunda.numero == "P-10404"


def test_sin_carrito_no_hay_compra(con: psycopg.Connection) -> None:
    with pytest.raises(compras.CarritoVacio):
        compras.finalizar(con, cliente(con, "tomas"), 0, HOY)


def test_si_el_total_cambio_la_compra_no_se_hace(con: psycopg.Connection) -> None:
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-ACC-003")
    vista = carrito.ver(con, tomas)
    con.execute("UPDATE productos SET precio = precio + 1000 WHERE sku = 'CC-ACC-003'")
    with pytest.raises(compras.TotalDistinto, match="El total cambió de"):
        compras.finalizar(con, tomas, vista.total, HOY)
    assert pedidos.pedidos_del_cliente(con, tomas) == []
    assert [linea.sku for linea in carrito.ver(con, tomas).lineas] == ["CC-ACC-003"]


def test_si_no_alcanza_el_stock_no_cambia_nada(con: psycopg.Connection) -> None:
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-ACC-003", 2)
    carrito.agregar(con, tomas, "CC-COC-007")
    # Otro cliente compró mientras tanto: el carrito no reserva stock.
    con.execute("UPDATE productos SET stock = 1 WHERE sku = 'CC-ACC-003'")
    con.execute("UPDATE productos SET stock = 0 WHERE sku = 'CC-COC-007'")
    vista = carrito.ver(con, tomas)
    with pytest.raises(compras.StockInsuficiente) as error:
        compras.finalizar(con, tomas, vista.total, HOY)
    assert "quedan 1" in str(error.value) and "se quedó sin stock" in str(error.value)
    assert pedidos.pedidos_del_cliente(con, tomas) == []
    assert stock(con, "CC-ACC-003") == 1
    assert len(carrito.ver(con, tomas).lineas) == 2


# --- Despacho y entrega (panel del operador) ---


def test_el_operador_despacha_y_entrega_y_el_cliente_recibe_los_avisos(
    con: psycopg.Connection,
) -> None:
    tomas = cliente(con, "tomas")
    carrito.agregar(con, tomas, "CC-CAF-003")
    compra = compras.finalizar(con, tomas, carrito.ver(con, tomas).total, HOY)
    despachar = {p.numero: p for p in pedidos.pedidos_para_despachar(con)}
    nuevo = despachar[compra.numero]
    assert (nuevo.cliente, nuevo.estado, nuevo.total) == ("Tomás", "preparando", compra.total)
    assert nuevo.productos == [(1, "Cafetera de cápsulas Brisel BR-CF322N")]
    # El pedido en camino de Martín también está, después de los que hay que preparar.
    assert [p.estado for p in despachar.values()] == sorted(
        (p.estado for p in despachar.values()), key=lambda e: e == "en_camino"
    )
    assert "en_camino" in {p.estado for p in despachar.values()}

    en_camino = pedidos.avanzar(con, compra.numero, "preparando", HOY)
    assert en_camino == f"Tu pedido {compra.numero} está en camino."
    entregado = pedidos.avanzar(con, compra.numero, "en_camino", HOY + timedelta(days=2))
    assert "fue entregado" in entregado and "10 días" in entregado
    assert [texto for _, texto in devoluciones.avisos_sin_leer(con, tomas)] == [
        en_camino,
        entregado,
    ]
    pedido = pedidos.pedido_del_cliente(con, tomas, compra.numero)
    assert pedido is not None
    assert (pedido.estado, pedido.fecha_entrega) == ("entregado", HOY + timedelta(days=2))
    assert compra.numero not in {p.numero for p in pedidos.pedidos_para_despachar(con)}
    # Ya entregado, se puede pedir la devolución.
    evaluacion = devoluciones.evaluar(
        con, tomas, compra.numero, "CC-CAF-003", HOY + timedelta(days=3)
    )
    assert evaluacion.situacion is Situacion.SE_PUEDE


def test_un_pedido_avanza_de_a_un_paso_y_sin_pisar_otro_cambio(
    con: psycopg.Connection,
) -> None:
    [martin] = [p for p in pedidos.pedidos_para_despachar(con) if p.cliente == "Martín"]
    assert martin.estado == "en_camino"
    # Otro operador lo vio en preparación: ya cambió, no se toca.
    with pytest.raises(pedidos.CambioInvalido, match="ya cambió: ahora está en camino"):
        pedidos.avanzar(con, martin.numero, "preparando", HOY)
    pedidos.avanzar(con, martin.numero, "en_camino", HOY)
    with pytest.raises(pedidos.CambioInvalido, match="ya cambió: ahora está entregado"):
        pedidos.avanzar(con, martin.numero, "en_camino", HOY)
    with pytest.raises(pedidos.CambioInvalido, match="ya fue entregado"):
        pedidos.avanzar(con, martin.numero, "entregado", HOY)
    with pytest.raises(pedidos.PedidoInexistente):
        pedidos.avanzar(con, "P-99999", "preparando", HOY)


def test_una_base_vieja_acepta_avisos_de_pedidos(con: psycopg.Connection) -> None:
    from busqueda.base import crear_esquema

    con.execute("ALTER TABLE avisos DROP CONSTRAINT avisos_de_una_cosa")
    con.execute("ALTER TABLE avisos DROP COLUMN pedido_id")
    con.execute("ALTER TABLE avisos ALTER COLUMN solicitud_id SET NOT NULL")
    con.commit()
    crear_esquema(con)
    crear_esquema(con)  # se puede correr de nuevo
    [martin] = [p for p in pedidos.pedidos_para_despachar(con) if p.cliente == "Martín"]
    assert "fue entregado" in pedidos.avanzar(con, martin.numero, "en_camino", HOY)
    with pytest.raises(psycopg.errors.CheckViolation):
        con.execute("INSERT INTO avisos (cliente_id, texto) VALUES (1, 'sin dueño')")


# --- Pedidos y recomendaciones ---


def test_pedido_en_camino_de_martin(con: psycopg.Connection) -> None:  # (13)
    martin = cliente(con, "martin")
    pedido = pedidos.pedido_del_cliente(con, martin, "P-10402")
    assert pedido is not None and pedido.estado == "en_camino" and pedido.fecha_entrega is None
    assert [i.sku for i in pedido.items] == ["CC-TEL-001", "CC-ACC-008"]
    assert pedido.total == 1372999 + 35999


def test_no_se_ven_pedidos_de_otro_cliente(con: psycopg.Connection) -> None:  # (24)
    assert pedidos.pedido_del_cliente(con, cliente(con, "lucia"), "P-10402") is None
    assert pedidos.pedidos_del_cliente(con, cliente(con, "tomas")) == []
    numeros = [p.numero for p in pedidos.pedidos_del_cliente(con, cliente(con, "sofia"))]
    assert numeros == ["P-10290", "P-10155", "P-09877"]


def test_recomendaciones_para_la_notebook_de_lucia(con: psycopg.Connection) -> None:  # (14)
    lucia = cliente(con, "lucia")
    resultado = recomendaciones.recomendar(con, lucia, "CC-NOT-001")
    assert resultado.tiene_compras
    skus = {r.sku for r in resultado.productos}
    assert skus == {"CC-ACC-003", "CC-ACC-005", "CC-ACC-006", "CC-ACC-007", "CC-ACC-013"}
    for r in resultado.productos:
        assert r.compatible_con == "CC-NOT-001" and r.stock > 0
    compatibles = con.execute(
        "SELECT sku FROM productos WHERE 'CC-NOT-001' = ANY(compatible_con) AND stock = 0"
    ).fetchall()
    assert not skus & {f[0] for f in compatibles}


def test_recomendaciones_por_todas_las_compras(con: psycopg.Connection) -> None:
    lucia = cliente(con, "lucia")
    resultado = recomendaciones.recomendar(con, lucia)
    assert {r.compatible_con for r in resultado.productos} == {"CC-NOT-001", "CC-CAF-003"}


def test_tomas_no_tiene_compras(con: psycopg.Connection) -> None:  # (15)
    resultado = recomendaciones.recomendar(con, cliente(con, "tomas"))
    assert resultado == recomendaciones.Recomendaciones(False, [])


# --- Devoluciones ---


def test_lucia_puede_devolver_la_cafetera_con_el_monto_calculado(
    con: psycopg.Connection,
) -> None:  # (16)
    lucia = cliente(con, "lucia")
    evaluacion = devoluciones.evaluar(con, lucia, "P-10388", "CC-CAF-003", HOY)
    assert evaluacion.situacion is Situacion.SE_PUEDE
    assert evaluacion.monto == 154999 and evaluacion.dias_desde_entrega == 5
    assert con.execute("SELECT count(*) FROM solicitudes_devolucion").fetchone() == (0,)


def test_la_solicitud_queda_pendiente_con_los_datos_para_el_panel(
    con: psycopg.Connection,
) -> None:  # (17, 37)
    lucia = cliente(con, "lucia")
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    assert solicitud.monto == 154999 and solicitud.hilo_aprobacion.startswith("devolucion-")
    [fila] = devoluciones.solicitudes_para_el_panel(con, HOY)
    assert (fila.cliente, fila.numero_pedido, fila.sku, fila.monto, fila.estado) == (
        "Lucía", "P-10388", "CC-CAF-003", 154999, "pendiente",
    )  # fmt: skip
    assert fila.dias_desde_entrega == 5 and fila.dentro_del_plazo
    assert fila.estado_pedido == "entregado"


def test_aprobar_deja_aviso_y_el_pedido_muestra_la_devolucion(
    con: psycopg.Connection,
) -> None:  # (18)
    lucia = cliente(con, "lucia")
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    aviso = devoluciones.resolver(con, solicitud.id, aprobar=True)
    assert "Se aprobó la devolución" in aviso and "$ 154.999" in aviso
    assert devoluciones.avisos_sin_leer(con, lucia)[0][1] == aviso
    assert devoluciones.avisos_sin_leer(con, lucia) == []
    pedido = pedidos.pedido_del_cliente(con, lucia, "P-10388")
    assert pedido is not None and pedido.items[0].devolucion == "aprobada"


def test_rechazar_exige_motivo_y_lo_informa(con: psycopg.Connection) -> None:  # (19, 36)
    lucia = cliente(con, "lucia")
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    for motivo in (None, "", "   "):
        with pytest.raises(SolicitudInvalida, match="motivo"):
            devoluciones.resolver(con, solicitud.id, aprobar=False, motivo=motivo)
    estado = con.execute("SELECT estado FROM solicitudes_devolucion").fetchone()
    assert estado == ("pendiente",)
    aviso = devoluciones.resolver(con, solicitud.id, aprobar=False, motivo="Tiene golpes")
    assert aviso.endswith("Motivo: Tiene golpes")
    pedido = pedidos.pedido_del_cliente(con, lucia, "P-10388")
    assert pedido is not None and pedido.estado == "entregado"
    assert pedido.items[0].devolucion == "rechazada"


def test_resumen_de_solicitudes_del_cliente(con: psycopg.Connection) -> None:
    lucia = cliente(con, "lucia")
    assert devoluciones.solicitudes_del_cliente(con, lucia) == []
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    [linea] = devoluciones.solicitudes_del_cliente(con, lucia)
    assert linea.endswith("pedido P-10388: pendiente")
    devoluciones.resolver(con, solicitud.id, aprobar=False, motivo="Tiene golpes")
    assert devoluciones.solicitudes_del_cliente(con, lucia)[0].endswith(
        "rechazada (motivo: Tiene golpes)"
    )
    assert devoluciones.solicitudes_del_cliente(con, cliente(con, "tomas")) == []


def test_una_solicitud_resuelta_no_se_vuelve_a_resolver(con: psycopg.Connection) -> None:
    lucia = cliente(con, "lucia")
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    devoluciones.resolver(con, solicitud.id, aprobar=True)
    with pytest.raises(SolicitudInvalida, match="ya está aprobada"):
        devoluciones.resolver(con, solicitud.id, aprobar=False, motivo="x")
    with pytest.raises(SolicitudInvalida, match="no existe"):
        devoluciones.resolver(con, 9999, aprobar=True)


def test_fuera_de_plazo(con: psycopg.Connection) -> None:  # (20)
    martin = cliente(con, "martin")
    evaluacion = devoluciones.evaluar(con, martin, "P-09412", "CC-LAV-001", HOY)
    assert evaluacion.situacion is Situacion.FUERA_DE_PLAZO
    assert evaluacion.dias_desde_entrega == 118 and evaluacion.plazo_en_dias == 10
    with pytest.raises(SolicitudInvalida, match="fuera_de_plazo"):
        devoluciones.crear_solicitud(con, martin, "P-09412", "CC-LAV-001", HOY)
    assert con.execute("SELECT count(*) FROM solicitudes_devolucion").fetchone() == (0,)


def test_el_plazo_incluye_el_dia_diez(con: psycopg.Connection) -> None:
    lucia = cliente(con, "lucia")
    dia_diez = HOY + timedelta(days=5)
    dia_once = HOY + timedelta(days=6)
    assert devoluciones.evaluar(con, lucia, "P-10388", "CC-CAF-003", dia_diez).situacion is (
        Situacion.SE_PUEDE
    )
    assert devoluciones.evaluar(con, lucia, "P-10388", "CC-CAF-003", dia_once).situacion is (
        Situacion.FUERA_DE_PLAZO
    )


def test_pedido_en_camino_no_se_devuelve(con: psycopg.Connection) -> None:  # (21)
    martin = cliente(con, "martin")
    evaluacion = devoluciones.evaluar(con, martin, "P-10402", "CC-TEL-001", HOY)
    assert evaluacion.situacion is Situacion.NO_ENTREGADO
    with pytest.raises(SolicitudInvalida, match="no_entregado"):
        devoluciones.crear_solicitud(con, martin, "P-10402", "CC-TEL-001", HOY)


def test_segunda_solicitud_informa_la_existente(con: psycopg.Connection) -> None:  # (22)
    lucia = cliente(con, "lucia")
    devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    evaluacion = devoluciones.evaluar(con, lucia, "P-10388", "CC-CAF-003", HOY)
    assert evaluacion.situacion is Situacion.YA_SOLICITADA
    assert evaluacion.estado_solicitud == "pendiente"
    with pytest.raises(SolicitudInvalida, match="ya_solicitada"):
        devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    assert con.execute("SELECT count(*) FROM solicitudes_devolucion").fetchone() == (1,)


def test_no_se_puede_devolver_lo_de_otro_cliente(con: psycopg.Connection) -> None:  # (24)
    tomas = cliente(con, "tomas")
    evaluacion = devoluciones.evaluar(con, tomas, "P-10388", "CC-CAF-003", HOY)
    assert evaluacion.situacion is Situacion.NO_ENCONTRADO and evaluacion.monto == 0
    with pytest.raises(SolicitudInvalida):
        devoluciones.crear_solicitud(con, tomas, "P-10388", "CC-CAF-003", HOY)


def test_la_base_impide_dos_solicitudes_del_mismo_item(con: psycopg.Connection) -> None:
    lucia = cliente(con, "lucia")
    devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    with pytest.raises(psycopg.errors.UniqueViolation):
        con.execute(
            "INSERT INTO solicitudes_devolucion (cliente_id, item_pedido_id, monto, "
            "hilo_aprobacion) SELECT cliente_id, item_pedido_id, monto, 'x' "
            "FROM solicitudes_devolucion"
        )
    con.rollback()


def test_la_base_impide_rechazar_sin_motivo(con: psycopg.Connection) -> None:  # (36)
    lucia = cliente(con, "lucia")
    solicitud = devoluciones.crear_solicitud(con, lucia, "P-10388", "CC-CAF-003", HOY)
    with pytest.raises(psycopg.errors.CheckViolation):
        con.execute(
            "UPDATE solicitudes_devolucion SET estado = 'rechazada', resuelta_en = now() "
            "WHERE id = %s",
            (solicitud.id,),
        )
    con.rollback()
