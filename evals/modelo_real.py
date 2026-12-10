"""Piezas comunes de las evaluaciones con el modelo real (7.2, 7.3 y 7.4).

Cada evaluación corre contra una tienda propia: una base aparte, copiada de una plantilla
con el catálogo, las fichas, el índice y los clientes de prueba cargados al día de la
evaluación. Así una conversación que agrega al carrito o pide una devolución no toca la
base de desarrollo ni a la conversación siguiente.

La fecha es fija (HOY) para que los días desde la entrega, y por lo tanto los resultados,
no cambien de un día para otro.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.postgres import PostgresSaver
from pgvector.psycopg import register_vector
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from asistente.aprobacion import Aprobaciones, construir_grafo_de_aprobacion
from asistente.configuracion import cargar_configuracion_modelo, leer_archivo_env
from asistente.conversacion import Chat, Sesion, Sesiones
from asistente.costos import Uso, costo, uso_de_la_respuesta
from asistente.grafo import construir_grafo_de_conversacion, instrucciones_del_sistema
from asistente.modelo import crear_modelo
from asistente.recursos import Recursos, abrir_recursos, modelos_desde_entorno
from busqueda.base import conninfo_de_la_base
from busqueda.embeddings import ModeloDeEmbeddings, Reordenador
from evals.conjuntos import sin_tildes

HOY = date(2026, 12, 9)
CLAVE_DE_PRUEBA = "casa-corriente"


def entorno() -> dict[str, str]:
    return {**leer_archivo_env(), **os.environ}


# --- Tiendas de evaluación -----------------------------------------------------------------


@dataclass
class LlamadaAHerramienta:
    nombre: str
    argumentos: dict[str, Any]
    resultado: str


@dataclass
class Turno:
    mensaje: str
    respuesta: str = ""
    pasos: list[dict[str, Any]] = field(default_factory=list)
    llamadas: list[LlamadaAHerramienta] = field(default_factory=list)
    uso: dict[str, Any] | None = None
    errores: list[str] = field(default_factory=list)

    def llamadas_a(self, nombre: str) -> list[LlamadaAHerramienta]:
        return [llamada for llamada in self.llamadas if llamada.nombre == nombre]


class Tienda:
    """Una base de evaluación con el asistente armado como en la aplicación."""

    def __init__(self, recursos: Recursos, modelo: BaseChatModel, nombre: str, cachear: bool):
        self.recursos = recursos
        self._pool_de_grafos = ConnectionPool(
            recursos.conninfo,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            min_size=1,
            open=False,
        )
        self._pool_de_grafos.open(wait=True)
        guardado = PostgresSaver(self._pool_de_grafos)  # type: ignore[arg-type]
        guardado.setup()
        self.aprobaciones = Aprobaciones(construir_grafo_de_aprobacion(recursos.pool, guardado))
        self.chat = Chat(
            construir_grafo_de_conversacion(modelo, guardado, nombre, cachear),
            recursos,
            self.aprobaciones,
            nombre,
        )
        self._sesiones = Sesiones()

    def sesion(self, usuario: str) -> Sesion:
        sesion = self._sesiones.iniciar(self.recursos.pool, usuario, CLAVE_DE_PRUEBA)
        if sesion is None:
            raise ValueError(f"No existe el cliente de prueba {usuario}")
        return sesion

    def mensajes(self, sesion: Sesion) -> list[BaseMessage]:
        estado = self.chat.grafo.get_state({"configurable": {"thread_id": sesion.hilo}})
        return list(estado.values.get("messages", []))

    def conversar(self, sesion: Sesion, texto: str) -> Turno:
        antes = len(self.mensajes(sesion))
        turno = Turno(texto)
        partes: list[str] = []
        for nombre, datos in self.chat.turno(sesion, texto):
            if nombre == "texto":
                partes.append(datos["texto"])
            elif nombre == "paso":
                turno.pasos.append(datos)
            elif nombre == "uso":
                turno.uso = datos
            elif nombre == "error":
                turno.errores.append(datos["texto"])
        nuevos = self.mensajes(sesion)[antes:]
        resultados = {m.tool_call_id: m.text for m in nuevos if isinstance(m, ToolMessage)}
        for mensaje in nuevos:
            if isinstance(mensaje, AIMessage):
                for llamada in mensaje.tool_calls:
                    turno.llamadas.append(
                        LlamadaAHerramienta(
                            llamada["name"],
                            dict(llamada["args"]),
                            resultados.get(llamada["id"] or "", ""),
                        )
                    )
        # La respuesta es el texto que vio el cliente: el del último mensaje del asistente.
        finales = [m for m in nuevos if isinstance(m, AIMessage) and m.text]
        turno.respuesta = finales[-1].text if finales else "".join(partes)
        return turno

    def consultar(self, consulta: str, parametros: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        with self.recursos.pool.connection() as con:
            return list(con.execute(consulta, parametros).fetchall())

    def ejecutar(self, consulta: str, parametros: tuple[Any, ...] = ()) -> None:
        with self.recursos.pool.connection() as con:
            con.execute(consulta, parametros)

    def cerrar(self) -> None:
        self._pool_de_grafos.close()
        self.recursos.pool.close()


@dataclass(frozen=True)
class ModeloEvaluado:
    modelo: BaseChatModel
    nombre: str
    cachear: bool


def modelo_del_entorno(
    valores: Mapping[str, str], nombre: str | None = None, maximo_de_salida: int | None = None
) -> ModeloEvaluado:
    config = cargar_configuracion_modelo(valores)
    if nombre:
        config = replace(config, modelo=nombre)
    if not config.tiene_credencial:
        raise SystemExit(
            f"Falta {config.variable_credencial} en el archivo .env: esta evaluación usa el "
            "modelo real."
        )
    modelo = crear_modelo(config)
    if maximo_de_salida:
        # El juez piensa antes de responder y el razonamiento cuenta dentro de este máximo.
        modelo = modelo.model_copy(update={"max_tokens": maximo_de_salida})
    return ModeloEvaluado(modelo, config.modelo, config.proveedor == "anthropic")


class Banco:
    """Crea la plantilla una vez por corrida y una copia limpia por cada tienda."""

    def __init__(self, valores: Mapping[str, str], modelo: ModeloEvaluado):
        self.valores = dict(valores)
        self.modelo = modelo
        base = valores.get("POSTGRES_DB") or "tienda"
        self.plantilla = f"{base}_eval_chat_plantilla"
        self.copia = f"{base}_eval_chat"
        self._listo = False
        self.embeddings: ModeloDeEmbeddings | None = None
        self.reordenador: Reordenador | None = None

    def _admin(self) -> psycopg.Connection:
        return psycopg.connect(conninfo_de_la_base(self.valores), autocommit=True)

    def _recrear(self, nombre: str, plantilla: str | None = None) -> None:
        with self._admin() as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre))
            )
            orden = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre))
            if plantilla:
                orden = sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(nombre), sql.Identifier(plantilla)
                )
            admin.execute(orden)

    def huella(self) -> str:
        """Resumen de lo que define la plantilla: datos, esquema y modelo de embeddings."""
        resumen = hashlib.sha256()
        resumen.update(f"{HOY}|{self.valores.get('EMBEDDINGS', '')}".encode())
        archivos = [*sorted(Path("datos").rglob("*")), Path("busqueda/esquema.sql")]
        for ruta in archivos:
            if ruta.is_file():
                resumen.update(ruta.as_posix().encode() + ruta.read_bytes())
        return resumen.hexdigest()

    def _plantilla_al_dia(self, huella: str) -> bool:
        with self._admin() as admin:
            existe = admin.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (self.plantilla,)
            ).fetchone()
        if existe is None:
            return False
        with psycopg.connect(conninfo_de_la_base(self.valores, base=self.plantilla)) as con:
            try:
                fila = con.execute("SELECT huella FROM evaluacion_plantilla").fetchone()
            except psycopg.errors.UndefinedTable:
                return False
        return fila is not None and fila[0] == huella

    def preparar(self) -> None:
        """Arma la plantilla con los datos del repositorio. La primera vez tarda unos minutos
        (indexa las fichas con el modelo de embeddings); después se reusa mientras no cambien
        los datos, el esquema ni el modelo."""
        if self._listo:
            return
        self.embeddings, self.reordenador = modelos_desde_entorno(self.valores)
        huella = self.huella()
        if not self._plantilla_al_dia(huella):
            self._recrear(self.plantilla)
            conninfo = conninfo_de_la_base(self.valores, base=self.plantilla)
            recursos = abrir_recursos(conninfo, self.embeddings, self.reordenador, HOY)
            recursos.pool.close()
            with psycopg.connect(conninfo) as con:
                con.execute("CREATE TABLE evaluacion_plantilla (huella text NOT NULL)")
                con.execute("INSERT INTO evaluacion_plantilla VALUES (%s)", (huella,))
                con.commit()
            # Las tablas del guardado de LangGraph quedan creadas en la plantilla.
            with psycopg.connect(conninfo, autocommit=True) as con:
                PostgresSaver(con).setup()  # type: ignore[arg-type]
        self._listo = True

    def tienda(self) -> Tienda:
        self.preparar()
        self._recrear(self.copia, self.plantilla)
        conninfo = conninfo_de_la_base(self.valores, base=self.copia)
        pool = ConnectionPool(conninfo, configure=register_vector, open=False, min_size=1)
        pool.open(wait=True)
        with pool.connection() as con:
            marcas = sorted(fila[0] for fila in con.execute("SELECT DISTINCT marca FROM productos"))
        recursos = Recursos(pool, self.embeddings, self.reordenador, marcas, conninfo, HOY)
        return Tienda(recursos, self.modelo.modelo, self.modelo.nombre, self.modelo.cachear)

    @contextmanager
    def abierta(self) -> Iterator[Tienda]:
        tienda = self.tienda()
        try:
            yield tienda
        finally:
            tienda.cerrar()


# --- Costo -------------------------------------------------------------------------------


@dataclass
class Gasto:
    """Suma de lo que costaron los turnos de una conversación o de una corrida."""

    llamadas: int = 0
    entrada: int = 0
    salida: int = 0
    lectura_de_cache: int = 0
    escritura_de_cache: int = 0
    dolares: float = 0.0
    dolares_sin_cache: float = 0.0
    milisegundos_del_modelo: float = 0.0

    def sumar_turno(self, turno: Turno) -> None:
        if not turno.uso:
            return
        tokens = turno.uso["tokens"]
        self.llamadas += turno.uso["llamadas_al_modelo"]
        self.entrada += tokens["entrada"]
        self.salida += tokens["salida"]
        self.lectura_de_cache += tokens["lectura_de_cache"]
        self.escritura_de_cache += tokens["escritura_de_cache"]
        self.dolares += turno.uso["costo_usd"] or 0.0
        self.dolares_sin_cache += turno.uso["costo_usd_sin_cache"] or 0.0
        self.milisegundos_del_modelo += turno.uso["milisegundos"]["modelo"]

    def sumar(self, otro: Gasto) -> None:
        for nombre in self.__dataclass_fields__:
            setattr(self, nombre, getattr(self, nombre) + getattr(otro, nombre))


def miles(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def dolares(valor: float) -> str:
    return f"US$ {valor:.4f}"


# --- Juez --------------------------------------------------------------------------------

_VEREDICTO = re.compile(r"<veredicto>(.*?)</veredicto>", re.S)


@dataclass(frozen=True)
class Veredicto:
    cumple: bool
    motivo: str


class Juez:
    """Un modelo que lee una conversación y responde, por cada criterio, si se cumple y por
    qué. Las instrucciones fijas van en la caché; la respuesta, en JSON entre etiquetas."""

    def __init__(self, modelo: ModeloEvaluado, instrucciones: str):
        self.modelo = modelo
        self.sistema = instrucciones_del_sistema(instrucciones, modelo.cachear)
        self.uso = Uso()
        self.ilegibles: list[str] = []  # respuestas que no se pudieron leer, para revisarlas

    @property
    def dolares(self) -> float:
        return costo(self.modelo.nombre, self.uso) or 0.0

    def juzgar(self, contenido: str, criterios: Mapping[str, str]) -> dict[str, Veredicto] | None:
        pedido = (
            f"{contenido}\n\nJuzga estos criterios:\n"
            + "\n".join(f"- {clave}: {texto}" for clave, texto in criterios.items())
            + "\n\nResponde con un solo objeto JSON entre <veredicto> y </veredicto>, con una "
            'clave por criterio y como valor {"cumple": true o false, "motivo": "una frase"}. '
            "Por ejemplo:\n<veredicto>"
            + json.dumps(
                {c: {"cumple": True, "motivo": "..."} for c in criterios}, ensure_ascii=False
            )
            + "</veredicto>"
        )
        for _ in range(2):
            respuesta = self.modelo.modelo.invoke([self.sistema, HumanMessage(pedido)])
            self.uso = self.uso + uso_de_la_respuesta(getattr(respuesta, "usage_metadata", None))
            veredictos = leer_veredictos(respuesta.text, criterios)
            if veredictos is not None:
                return veredictos
            self.ilegibles.append(
                f"{respuesta.response_metadata.get('stop_reason')}: {respuesta.text}"
            )
        return None


def leer_veredictos(texto: str, criterios: Mapping[str, str]) -> dict[str, Veredicto] | None:
    """El último bloque <veredicto> bien formado: a veces el juez escribe uno con otro
    formato, avisa que lo corrige y lo repite bien."""
    for hallado in reversed(_VEREDICTO.findall(texto)):
        veredictos = _veredictos_del_bloque(hallado, criterios)
        if veredictos is not None:
            return veredictos
    return None


def _veredictos_del_bloque(
    cuerpo: str, criterios: Mapping[str, str]
) -> dict[str, Veredicto] | None:
    # A veces el JSON viene dentro de un bloque de código: se toma de la primera llave a la última.
    try:
        datos = json.loads(cuerpo[cuerpo.index("{") : cuerpo.rindex("}") + 1])
    except ValueError:
        return None
    if not isinstance(datos, dict):
        return None
    veredictos: dict[str, Veredicto] = {}
    for clave in criterios:
        valor = datos.get(clave)
        if not isinstance(valor, dict) or not isinstance(valor.get("cumple"), bool):
            return None
        veredictos[clave] = Veredicto(valor["cumple"], str(valor.get("motivo", "")))
    return veredictos


# --- Chequeos de texto ---------------------------------------------------------------------

# Un número pegado a letras ("IP68", "m2", "NB156P") es parte de un nombre o una unidad.
_NUMERO = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*")


def numeros(texto: str) -> set[str]:
    """Números de un texto, sin separadores de miles: "1.156.999" y "1156999" son el mismo,
    y "15,6" queda como "15.6"."""
    salida = set()
    for crudo in _NUMERO.findall(texto):
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", crudo):
            numero = crudo.replace(".", "")
        else:
            numero = crudo.replace(",", ".")
            if "." in numero:  # 60.0 y 60 son el mismo número
                numero = numero.rstrip("0").rstrip(".")
        salida.add(numero)
    return salida


def contiene(texto: str, buscado: str) -> bool:
    return sin_tildes(buscado) in sin_tildes(texto)


def guardar_informe(carpeta: Path, nombre: str, texto: str, datos: Any) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{nombre}.md").write_text(texto, encoding="utf-8")
    (carpeta / f"{nombre}.json").write_text(
        json.dumps(datos, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    return carpeta / f"{nombre}.md"


def porcentaje(parte: int, total: int) -> str:
    return f"{100 * parte / total:.0f} %" if total else "sin datos"


Progreso = Callable[[str], None]


def avisar(texto: str) -> None:
    """Muestra el avance enseguida, también cuando la salida va a un archivo."""
    print(texto, flush=True)
