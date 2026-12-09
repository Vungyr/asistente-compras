"""Reglas y estados de las solicitudes de devolución.

- Se puede pedir dentro de los 10 días corridos desde la entrega; un pedido sin entregar no
  se puede devolver.
- Cada ítem se puede devolver una sola vez (lo garantiza también la base).
- El monto a reintegrar es lo que se pagó por el ítem, calculado por el código.
- El asistente solo puede evaluar y crear solicitudes. Aprobar o rechazar es `resolver`,
  que usa únicamente el panel del operador; rechazar exige un motivo.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

import psycopg

PLAZO_EN_DIAS = 10


class Situacion(StrEnum):
    SE_PUEDE = "se_puede"
    FUERA_DE_PLAZO = "fuera_de_plazo"
    NO_ENTREGADO = "no_entregado"
    YA_SOLICITADA = "ya_solicitada"
    NO_ENCONTRADO = "no_encontrado"  # no existe o es de otro cliente


@dataclass(frozen=True)
class Evaluacion:
    situacion: Situacion
    numero_pedido: str
    sku: str
    item_id: int | None = None
    nombre: str = ""
    monto: int = 0
    dias_desde_entrega: int | None = None
    estado_solicitud: str | None = None
    motivo_rechazo: str | None = None
    plazo_en_dias: int = PLAZO_EN_DIAS


@dataclass(frozen=True)
class Solicitud:
    id: int
    hilo_aprobacion: str
    monto: int


@dataclass(frozen=True)
class SolicitudParaElPanel:
    id: int
    cliente: str
    numero_pedido: str
    estado_pedido: str
    sku: str
    producto: str
    monto: int
    dias_desde_entrega: int | None
    dentro_del_plazo: bool
    estado: str
    motivo_rechazo: str | None
    creada_en: datetime


class SolicitudInvalida(Exception):
    """La solicitud no se puede crear o resolver; el mensaje dice por qué."""


def evaluar(
    con: psycopg.Connection, cliente_id: int, numero_pedido: str, sku: str, hoy: date
) -> Evaluacion:
    """Dice si el cliente puede devolver ese producto de ese pedido, y por qué no si no puede."""
    fila = con.execute(
        "SELECT i.id, p.nombre, i.precio_unitario * i.cantidad, pe.estado, pe.fecha_entrega, "
        "s.estado, s.motivo_rechazo "
        "FROM pedidos pe JOIN items_pedido i ON i.pedido_id = pe.id "
        "JOIN productos p ON p.id = i.producto_id "
        "LEFT JOIN solicitudes_devolucion s ON s.item_pedido_id = i.id "
        "WHERE pe.cliente_id = %s AND pe.numero = %s AND p.sku = %s",
        (cliente_id, numero_pedido, sku),
    ).fetchone()
    if fila is None:
        return Evaluacion(Situacion.NO_ENCONTRADO, numero_pedido, sku)
    item_id, nombre, monto, estado_pedido, entrega, estado_solicitud, motivo = fila
    dias = None if entrega is None else (hoy - entrega).days
    datos = dict(numero_pedido=numero_pedido, sku=sku, item_id=item_id, nombre=nombre,
                 monto=monto, dias_desde_entrega=dias)  # fmt: skip
    if estado_solicitud is not None:
        return Evaluacion(
            Situacion.YA_SOLICITADA, **datos, estado_solicitud=estado_solicitud,
            motivo_rechazo=motivo,
        )  # fmt: skip
    if estado_pedido != "entregado" or dias is None:
        return Evaluacion(Situacion.NO_ENTREGADO, **datos)
    if dias > PLAZO_EN_DIAS:
        return Evaluacion(Situacion.FUERA_DE_PLAZO, **datos)
    return Evaluacion(Situacion.SE_PUEDE, **datos)


def crear_solicitud(
    con: psycopg.Connection, cliente_id: int, numero_pedido: str, sku: str, hoy: date
) -> Solicitud:
    """Registra la solicitud como pendiente, volviendo a evaluar las reglas en el momento."""
    with con.transaction():
        evaluacion = evaluar(con, cliente_id, numero_pedido, sku, hoy)
        if evaluacion.situacion is not Situacion.SE_PUEDE:
            raise SolicitudInvalida(evaluacion.situacion.value)
        hilo = f"devolucion-{uuid.uuid4()}"
        try:
            fila = con.execute(
                "INSERT INTO solicitudes_devolucion (cliente_id, item_pedido_id, monto, "
                "hilo_aprobacion) VALUES (%s, %s, %s, %s) RETURNING id",
                (cliente_id, evaluacion.item_id, evaluacion.monto, hilo),
            ).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise SolicitudInvalida(Situacion.YA_SOLICITADA.value) from error
    assert fila is not None
    return Solicitud(fila[0], hilo, evaluacion.monto)


def resolver(
    con: psycopg.Connection, solicitud_id: int, aprobar: bool, motivo: str | None = None
) -> str:
    """Aprueba o rechaza una solicitud pendiente y deja el aviso para el cliente.

    Solo la llama el panel del operador. Devuelve el texto del aviso.
    """
    motivo = (motivo or "").strip() or None
    if not aprobar and motivo is None:
        raise SolicitudInvalida("Para rechazar una solicitud hace falta un motivo")
    with con.transaction():
        fila = con.execute(
            "SELECT s.cliente_id, s.estado, s.monto, p.nombre, pe.numero "
            "FROM solicitudes_devolucion s JOIN items_pedido i ON i.id = s.item_pedido_id "
            "JOIN productos p ON p.id = i.producto_id JOIN pedidos pe ON pe.id = i.pedido_id "
            "WHERE s.id = %s FOR UPDATE OF s",
            (solicitud_id,),
        ).fetchone()
        if fila is None:
            raise SolicitudInvalida("La solicitud no existe")
        cliente_id, estado, monto, producto, numero = fila
        if estado != "pendiente":
            raise SolicitudInvalida(f"La solicitud ya está {estado}")
        con.execute(
            "UPDATE solicitudes_devolucion SET estado = %s, motivo_rechazo = %s, "
            "resuelta_en = now() WHERE id = %s",
            ("aprobada" if aprobar else "rechazada", None if aprobar else motivo, solicitud_id),
        )
        monto_texto = "$ " + f"{monto:,}".replace(",", ".")
        if aprobar:
            aviso = (
                f"Se aprobó la devolución de {producto} del pedido {numero}. "
                f"El reintegro de {monto_texto} se hace por el mismo medio de pago."
            )
        else:
            aviso = f"Se rechazó la devolución de {producto} del pedido {numero}. Motivo: {motivo}"
        con.execute(
            "INSERT INTO avisos (cliente_id, solicitud_id, texto) VALUES (%s, %s, %s)",
            (cliente_id, solicitud_id, aviso),
        )
    return aviso


def solicitudes_para_el_panel(con: psycopg.Connection, hoy: date) -> list[SolicitudParaElPanel]:
    """Todas las solicitudes, pendientes primero, con los datos que el operador necesita."""
    filas = con.execute(
        "SELECT s.id, c.nombre, pe.numero, pe.estado, p.sku, p.nombre, s.monto, "
        "pe.fecha_entrega, s.estado, s.motivo_rechazo, s.creada_en "
        "FROM solicitudes_devolucion s JOIN clientes c ON c.id = s.cliente_id "
        "JOIN items_pedido i ON i.id = s.item_pedido_id JOIN pedidos pe ON pe.id = i.pedido_id "
        "JOIN productos p ON p.id = i.producto_id "
        "ORDER BY s.estado <> 'pendiente', s.creada_en DESC, s.id DESC"
    ).fetchall()
    resultado: list[SolicitudParaElPanel] = []
    for fila in filas:
        (id_, cliente, numero, estado_pedido, sku, producto, monto,
         entrega, estado, motivo, creada) = fila  # fmt: skip
        dias = None if entrega is None else (hoy - entrega).days
        resultado.append(
            SolicitudParaElPanel(
                id=id_,
                cliente=cliente,
                numero_pedido=numero,
                estado_pedido=estado_pedido,
                sku=sku,
                producto=producto,
                monto=monto,
                dias_desde_entrega=dias,
                dentro_del_plazo=dias is not None and dias <= PLAZO_EN_DIAS,
                estado=estado,
                motivo_rechazo=motivo,
                creada_en=creada,
            )
        )
    return resultado


def avisos_sin_leer(con: psycopg.Connection, cliente_id: int) -> list[tuple[int, str]]:
    """Avisos nuevos del cliente, y los marca como leídos."""
    with con.transaction():
        filas = con.execute(
            "UPDATE avisos SET leido_en = now() WHERE cliente_id = %s AND leido_en IS NULL "
            "RETURNING id, texto",
            (cliente_id,),
        ).fetchall()
    return sorted((id_, texto) for id_, texto in filas)


def solicitudes_del_cliente(con: psycopg.Connection, cliente_id: int) -> list[str]:
    """Una línea por solicitud del cliente, para que el asistente sepa en qué estado están."""
    filas = con.execute(
        "SELECT pe.numero, p.nombre, s.estado, s.motivo_rechazo "
        "FROM solicitudes_devolucion s JOIN items_pedido i ON i.id = s.item_pedido_id "
        "JOIN pedidos pe ON pe.id = i.pedido_id JOIN productos p ON p.id = i.producto_id "
        "WHERE s.cliente_id = %s ORDER BY s.creada_en, s.id",
        (cliente_id,),
    ).fetchall()
    lineas = []
    for numero, producto, estado, motivo in filas:
        linea = f"{producto}, pedido {numero}: {estado}"
        lineas.append(f"{linea} (motivo: {motivo})" if motivo else linea)
    return lineas
