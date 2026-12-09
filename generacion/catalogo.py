"""Generador determinista del catálogo de Casa Corriente, la tienda ficticia del proyecto.

Los atributos estructurados salen de reglas por categoría y de una semilla fija, así el catálogo
es siempre el mismo. Las marcas son ficticias. Las fichas técnicas las redacta después un modelo
de lenguaje a partir de estos atributos (ver `generacion/fichas.py`).

Uso: `uv run python -m generacion.catalogo` escribe `datos/catalogo.jsonl`.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SEMILLA = 20261209
RUTA_CATALOGO = Path("datos/catalogo.jsonl")

# Vocabulario cerrado de etiquetas. La herramienta de búsqueda lo expone tal cual al modelo.
ETIQUETAS = (
    "no_frost",
    "freezer_abajo",
    "dispenser_agua",
    "inverter",
    "carga_frontal",
    "carga_superior",
    "frio_calor",
    "wifi",
    "smart_tv",
    "4k",
    "qled",
    "oled",
    "hdmi",
    "usb_c",
    "carga_rapida",
    "resistente_agua",
    "cancelacion_ruido",
    "inalambrico",
    "espresso",
    "capsulas",
    "filtro",
    "molinillo_integrado",
    "apto_lavavajillas",
)

# Marcas ficticias por categoría.
MARCAS: dict[str, tuple[str, ...]] = {
    "heladeras": ("Kelvar", "Ondara", "Calden"),
    "lavarropas": ("Kelvar", "Ondara", "Calden"),
    "aires_acondicionados": ("Ondara", "Calden", "Brisel"),
    "televisores": ("Vireo", "Lumexa", "Corvex"),
    "notebooks": ("Lumexa", "Tanoa", "Vireo"),
    "celulares": ("Vireo", "Corvex", "Tanoa"),
    "auriculares": ("Tanoa", "Corvex", "Lumexa"),
    "cafeteras": ("Brisel", "Calden", "Ondara"),
    "cocina": ("Brisel", "Calden", "Kelvar"),
    "accesorios": ("Quintal", "Tanoa", "Corvex"),
}
PREFIJO_MARCA = {
    "Kelvar": "KV",
    "Ondara": "ON",
    "Calden": "CD",
    "Brisel": "BR",
    "Vireo": "VR",
    "Lumexa": "LX",
    "Corvex": "CX",
    "Tanoa": "TN",
    "Quintal": "QT",
}


@dataclass
class Producto:
    sku: str
    nombre: str
    marca: str
    modelo: str
    categoria: str
    tipo: str
    precio: int
    stock: int
    ancho_cm: float | None = None
    alto_cm: float | None = None
    profundidad_cm: float | None = None
    peso_kg: float | None = None
    capacidad: float | None = None
    unidad_capacidad: str | None = None
    pulgadas: float | None = None
    potencia_w: int | None = None
    clase_energetica: str | None = None
    etiquetas: list[str] = field(default_factory=list)
    compatible_con: list[str] = field(default_factory=list)
    atributos: dict[str, Any] = field(default_factory=dict)
    especial: list[str] = field(default_factory=list)

    def a_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=False)


class Fabrica:
    """Arma productos con códigos de modelo, precios y stock reproducibles."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.contador: dict[str, int] = {}
        self.modelos_usados: set[str] = set()

    def sku(self, categoria: str) -> str:
        n = self.contador.get(categoria, 0) + 1
        self.contador[categoria] = n
        return f"CC-{categoria[:3].upper()}-{n:03d}"

    def marca(self, categoria: str) -> str:
        return self.rng.choice(MARCAS[categoria])

    def modelo(self, marca: str, letras: str, numero: int) -> str:
        sufijo = self.rng.choice(["", "X", "S", "P", "N"])
        modelo = f"{PREFIJO_MARCA[marca]}-{letras}{numero}{sufijo}"
        while modelo in self.modelos_usados:
            numero += 1
            modelo = f"{PREFIJO_MARCA[marca]}-{letras}{numero}{sufijo}"
        self.modelos_usados.add(modelo)
        return modelo

    def precio(self, base: float, variacion: float = 0.08) -> int:
        """Precio en pesos que termina en 999, como en las tiendas argentinas."""
        valor = base * self.rng.uniform(1 - variacion, 1 + variacion)
        miles = max(1, round(valor / 1000))
        return miles * 1000 - 1

    def stock(self) -> int:
        return 0 if self.rng.random() < 0.08 else self.rng.randint(1, 40)


def _n(valor: float) -> str:
    """Número para un nombre de producto, con coma decimal."""
    return f"{valor:g}".replace(".", ",")


def _redondear(valor: float, paso: float = 0.5) -> float:
    return round(round(valor / paso) * paso, 1)


def heladeras(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    # Pares casi iguales que solo difieren en el ancho: caso difícil para la búsqueda.
    for i in range(12):
        marca = f.marca("heladeras")
        litros = f.rng.choice([260, 300, 340, 380, 420, 460, 500])
        no_frost = i % 3 != 0
        etiquetas = ["no_frost"] if no_frost else []
        if f.rng.random() < 0.4:
            etiquetas.append("freezer_abajo")
        if litros >= 420 and f.rng.random() < 0.5:
            etiquetas.append("dispenser_agua")
        if f.rng.random() < 0.5:
            etiquetas.append("inverter")
        clase = f.rng.choice(["A", "A+", "A++"])
        alto = _redondear(150 + (litros - 260) * 0.15 + f.rng.uniform(-3, 3), 1)
        profundidad = _redondear(f.rng.uniform(62, 72), 1)
        anchos = (60.0, 70.0) if i < 6 else (_redondear(f.rng.uniform(55, 80), 1),)
        letras = "HN" if no_frost else "HC"
        numero = litros + i
        for ancho in anchos:
            modelo = f.modelo(marca, letras, numero + int(ancho))
            tipo = "Heladera no frost" if no_frost else "Heladera con freezer"
            base = 350_000 + litros * 2_000 + (250_000 if no_frost else 0)
            base += 250_000 if "inverter" in etiquetas else 0
            productos.append(
                Producto(
                    sku=f.sku("heladeras"),
                    nombre=f"{tipo} {marca} {modelo} {litros} L",
                    marca=marca,
                    modelo=modelo,
                    categoria="heladeras",
                    tipo=tipo,
                    precio=f.precio(base + (ancho - 60) * 4_000),
                    stock=f.stock(),
                    ancho_cm=ancho,
                    alto_cm=alto,
                    profundidad_cm=profundidad,
                    peso_kg=_redondear(45 + litros * 0.08, 1),
                    capacidad=float(litros),
                    unidad_capacidad="litros",
                    potencia_w=None,
                    clase_energetica=clase,
                    etiquetas=list(etiquetas),
                    atributos={
                        "consumo_kwh_anual": int(
                            180 + litros * 0.45 - (40 if "inverter" in etiquetas else 0)
                        ),
                        "horas_de_espera_antes_de_enchufar": 4 if no_frost else 2,
                        "separacion_minima_pared_cm": 10,
                    },
                    especial=["gemelo"] if len(anchos) == 2 else [],
                )
            )
    return productos


def lavarropas(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(18):
        marca = f.marca("lavarropas")
        kilos = f.rng.choice([6, 7, 8, 9, 10, 12])
        frontal = i % 3 != 2
        etiquetas = ["carga_frontal" if frontal else "carga_superior"]
        if f.rng.random() < 0.5:
            etiquetas.append("inverter")
        if f.rng.random() < 0.25:
            etiquetas.append("wifi")
        rpm = f.rng.choice([800, 1000, 1200, 1400]) if frontal else f.rng.choice([700, 800])
        modelo = f.modelo(marca, "LF" if frontal else "LS", kilos * 100 + i)
        tipo = "Lavarropas de carga frontal" if frontal else "Lavarropas de carga superior"
        base = 650_000 + kilos * 55_000 + (200_000 if frontal else 0) + rpm * 120
        productos.append(
            Producto(
                sku=f.sku("lavarropas"),
                nombre=f"{tipo} {marca} {modelo} {kilos} kg",
                marca=marca,
                modelo=modelo,
                categoria="lavarropas",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=60.0 if frontal else _redondear(f.rng.uniform(52, 58), 1),
                alto_cm=85.0 if frontal else _redondear(f.rng.uniform(90, 100), 1),
                profundidad_cm=_redondear(f.rng.uniform(52, 64), 1),
                peso_kg=_redondear(55 + kilos * 2.5, 1),
                capacidad=float(kilos),
                unidad_capacidad="kg",
                potencia_w=f.rng.choice([1800, 2000, 2200]),
                clase_energetica=f.rng.choice(["A", "A+", "A++"]),
                etiquetas=etiquetas,
                atributos={
                    "centrifugado_rpm": rpm,
                    "programas": f.rng.choice([12, 14, 15, 16]),
                    "requiere_agua_caliente": False,
                },
            )
        )
    return productos


def aires(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(18):
        marca = f.marca("aires_acondicionados")
        frigorias = f.rng.choice([2250, 2600, 3000, 4500, 5500])
        etiquetas = ["frio_calor"] if i % 4 != 0 else []
        if f.rng.random() < 0.6:
            etiquetas.append("inverter")
        if f.rng.random() < 0.35:
            etiquetas.append("wifi")
        modelo = f.modelo(marca, "AS", frigorias // 10 + i)
        tipo = "Aire acondicionado split"
        base = 700_000 + frigorias * 210 + (300_000 if "inverter" in etiquetas else 0)
        productos.append(
            Producto(
                sku=f.sku("aires_acondicionados"),
                nombre=f"{tipo} {marca} {modelo} {frigorias} frigorías"
                + (" frío/calor" if "frio_calor" in etiquetas else " solo frío"),
                marca=marca,
                modelo=modelo,
                categoria="aires_acondicionados",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=_redondear(75 + frigorias / 100, 1),
                alto_cm=_redondear(f.rng.uniform(27, 32), 1),
                profundidad_cm=_redondear(f.rng.uniform(19, 23), 1),
                peso_kg=_redondear(8 + frigorias / 600, 0.5),
                capacidad=float(frigorias),
                unidad_capacidad="frigorías",
                potencia_w=int(frigorias * 0.38),
                clase_energetica=f.rng.choice(["A", "A+", "A++"]),
                etiquetas=etiquetas,
                atributos={
                    "superficie_recomendada_m2": int(frigorias / 100),
                    "distancia_maxima_entre_unidades_m": f.rng.choice([10, 15, 20]),
                    "requiere_instalacion_matriculada": True,
                    "ruido_unidad_interior_db": f.rng.choice([24, 26, 28, 32]),
                },
            )
        )
    return productos


def televisores(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(22):
        marca = f.marca("televisores")
        pulgadas = f.rng.choice([32, 43, 50, 55, 65, 75])
        panel = f.rng.choice(["led", "led", "qled", "oled"]) if pulgadas >= 50 else "led"
        etiquetas = ["smart_tv", "hdmi", "wifi"]
        if pulgadas >= 43:
            etiquetas.append("4k")
        if panel in ("qled", "oled"):
            etiquetas.append(panel)
        modelo = f.modelo(marca, "TV", pulgadas * 10 + i)
        tipo = {"led": "Smart TV LED", "qled": "Smart TV QLED", "oled": "Smart TV OLED"}[panel]
        base = 250_000 + pulgadas**2 * 290 + {"led": 0, "qled": 450_000, "oled": 1_100_000}[panel]
        vesa = "200 x 200" if pulgadas <= 43 else ("300 x 300" if pulgadas <= 55 else "400 x 400")
        productos.append(
            Producto(
                sku=f.sku("televisores"),
                nombre=f"{tipo} {marca} {modelo} {pulgadas} pulgadas"
                + (" 4K" if "4k" in etiquetas else ""),
                marca=marca,
                modelo=modelo,
                categoria="televisores",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=_redondear(pulgadas * 2.22, 0.1),
                alto_cm=_redondear(pulgadas * 1.3, 0.1),
                profundidad_cm=_redondear(f.rng.uniform(6, 9), 0.1),
                peso_kg=_redondear(pulgadas * 0.27, 0.1),
                pulgadas=float(pulgadas),
                potencia_w=int(pulgadas * 2.3),
                clase_energetica=f.rng.choice(["A", "B", "C"]),
                etiquetas=etiquetas,
                atributos={
                    "vesa_mm": vesa,
                    "entradas_hdmi": f.rng.choice([2, 3, 4]),
                    "frecuencia_hz": 120 if panel != "led" and pulgadas >= 55 else 60,
                },
            )
        )
    return productos


def notebooks(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(22):
        marca = f.marca("notebooks")
        pulgadas = f.rng.choice([13.3, 14.0, 15.6, 15.6, 16.0])
        ram = f.rng.choice([8, 16, 16, 32])
        disco = f.rng.choice([256, 512, 512, 1024])
        etiquetas = ["hdmi", "wifi"]
        if f.rng.random() < 0.7:
            etiquetas.append("usb_c")
        modelo = f.modelo(marca, "NB", int(pulgadas * 10) + i)
        tipo = "Notebook"
        base = 650_000 + ram * 28_000 + disco * 350 + (pulgadas - 13) * 40_000
        productos.append(
            Producto(
                sku=f.sku("notebooks"),
                nombre=f"{tipo} {marca} {modelo} {_n(pulgadas)} pulgadas {ram} GB RAM {disco} GB",
                marca=marca,
                modelo=modelo,
                categoria="notebooks",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=_redondear(pulgadas * 2.3, 0.1),
                alto_cm=_redondear(f.rng.uniform(1.5, 2.2), 0.1),
                profundidad_cm=_redondear(pulgadas * 1.55, 0.1),
                peso_kg=_redondear(1.0 + pulgadas * 0.06, 0.1),
                pulgadas=pulgadas,
                potencia_w=f.rng.choice([45, 65]),
                etiquetas=etiquetas,
                atributos={
                    "ram_gb": ram,
                    "almacenamiento_gb": disco,
                    "nucleos_procesador": f.rng.choice([6, 8, 10, 12]),
                    "ram_ampliable": f.rng.random() < 0.5,
                    "autonomia_horas": f.rng.choice([6, 8, 10, 12]),
                },
            )
        )
    return productos


def celulares(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(22):
        marca = f.marca("celulares")
        almacenamiento = f.rng.choice([128, 128, 256, 512])
        pulgadas = f.rng.choice([6.1, 6.4, 6.6, 6.7])
        etiquetas = ["usb_c", "wifi"]
        if f.rng.random() < 0.6:
            etiquetas.append("carga_rapida")
        ip = f.rng.choice(["IP54", "IP67", "IP68"])
        if ip != "IP54":
            etiquetas.append("resistente_agua")
        modelo = f.modelo(marca, "M", 100 + i * 7)
        tipo = "Celular"
        base = 350_000 + almacenamiento * 900 + (250_000 if ip == "IP68" else 0)
        productos.append(
            Producto(
                sku=f.sku("celulares"),
                nombre=f"{tipo} {marca} {modelo} {almacenamiento} GB",
                marca=marca,
                modelo=modelo,
                categoria="celulares",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=_redondear(pulgadas * 1.15, 0.1),
                alto_cm=_redondear(pulgadas * 2.4, 0.1),
                profundidad_cm=_redondear(f.rng.uniform(0.75, 0.9), 0.01),
                peso_kg=_redondear(f.rng.uniform(0.17, 0.23), 0.01),
                capacidad=float(almacenamiento),
                unidad_capacidad="GB",
                pulgadas=pulgadas,
                etiquetas=etiquetas,
                atributos={
                    "bateria_mah": f.rng.choice([4500, 5000, 5500]),
                    "camara_principal_mp": f.rng.choice([50, 64, 108]),
                    "proteccion": ip,
                    "carga_w": 45 if "carga_rapida" in etiquetas else 18,
                },
            )
        )
    return productos


def auriculares(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    for i in range(18):
        marca = f.marca("auriculares")
        forma = f.rng.choice(["in ear", "vincha"])
        etiquetas = ["inalambrico"]
        if f.rng.random() < 0.5:
            etiquetas.append("cancelacion_ruido")
        if forma == "in ear" and f.rng.random() < 0.5:
            etiquetas.append("resistente_agua")
        if f.rng.random() < 0.6:
            etiquetas.append("usb_c")
        modelo = f.modelo(marca, "AU", 20 + i * 3)
        tipo = "Auriculares inalámbricos " + ("in ear" if forma == "in ear" else "de vincha")
        base = 60_000 + (90_000 if "cancelacion_ruido" in etiquetas else 0)
        base += 40_000 if forma == "vincha" else 0
        productos.append(
            Producto(
                sku=f.sku("auriculares"),
                nombre=f"{tipo} {marca} {modelo}",
                marca=marca,
                modelo=modelo,
                categoria="auriculares",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                peso_kg=_redondear(0.05 if forma == "in ear" else f.rng.uniform(0.22, 0.3), 0.01),
                etiquetas=etiquetas,
                atributos={
                    "forma": forma,
                    "autonomia_horas": f.rng.choice([6, 8, 24, 30, 40]),
                    "minutos_de_carga_para_una_hora": f.rng.choice([5, 10, 15]),
                    "proteccion": "IPX4" if "resistente_agua" in etiquetas else "sin protección",
                },
            )
        )
    return productos


def cafeteras(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    tipos = ["espresso", "espresso", "capsulas", "filtro"]
    for i in range(16):
        marca = f.marca("cafeteras")
        clase = tipos[i % len(tipos)]
        etiquetas = [clase]
        if clase == "espresso" and f.rng.random() < 0.4:
            etiquetas.append("molinillo_integrado")
        deposito = {"espresso": 1.5, "capsulas": 0.8, "filtro": 1.25}[clase]
        modelo = f.modelo(marca, "CF", 300 + i * 11)
        tipo = {
            "espresso": "Cafetera espresso",
            "capsulas": "Cafetera de cápsulas",
            "filtro": "Cafetera de filtro",
        }[clase]
        base = {"espresso": 280_000, "capsulas": 150_000, "filtro": 90_000}[clase]
        base += 220_000 if "molinillo_integrado" in etiquetas else 0
        atributos: dict[str, Any] = {
            "deposito_litros": deposito,
            "descalcificar_cada_tazas": f.rng.choice([200, 300, 500]),
            "jarra_apta_lavavajillas": clase == "filtro" and f.rng.random() < 0.5,
        }
        if clase != "filtro":
            atributos["presion_bar"] = f.rng.choice([15, 19, 20])
        productos.append(
            Producto(
                sku=f.sku("cafeteras"),
                nombre=f"{tipo} {marca} {modelo}",
                marca=marca,
                modelo=modelo,
                categoria="cafeteras",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                ancho_cm=_redondear(f.rng.uniform(15, 30), 0.5),
                alto_cm=_redondear(f.rng.uniform(25, 40), 0.5),
                profundidad_cm=_redondear(f.rng.uniform(25, 40), 0.5),
                peso_kg=_redondear(f.rng.uniform(2.5, 9), 0.1),
                capacidad=deposito,
                unidad_capacidad="litros",
                potencia_w=f.rng.choice([1100, 1350, 1450]) if clase != "capsulas" else 1260,
                etiquetas=etiquetas,
                atributos=atributos,
            )
        )
    return productos


def cocina(f: Fabrica) -> list[Producto]:
    productos: list[Producto] = []
    modelos: list[tuple[str, str, float | None, str | None, int]] = [
        ("Freidora de aire", "FA", 4.5, "litros", 1500),
        ("Freidora de aire", "FA", 6.0, "litros", 1700),
        ("Freidora de aire", "FA", 8.0, "litros", 2000),
        ("Licuadora", "LI", 1.5, "litros", 800),
        ("Licuadora", "LI", 2.0, "litros", 1000),
        ("Pava eléctrica", "PV", 1.7, "litros", 2200),
        ("Tostadora", "TO", None, None, 850),
        ("Batidora de mano", "BM", None, None, 600),
    ]
    for i in range(24):
        tipo, letras, capacidad, unidad, potencia = modelos[i % len(modelos)]
        marca = f.marca("cocina")
        apto = f.rng.random() < 0.55
        etiquetas = ["apto_lavavajillas"] if apto else []
        modelo = f.modelo(marca, letras, 500 + i * 13)
        pieza = {
            "Freidora de aire": "cesta",
            "Licuadora": "vaso",
            "Pava eléctrica": "filtro antisarro",
            "Tostadora": "bandeja de migas",
            "Batidora de mano": "varillas",
        }[tipo]
        base = {
            "Freidora de aire": 120_000,
            "Licuadora": 70_000,
            "Pava eléctrica": 45_000,
            "Tostadora": 40_000,
            "Batidora de mano": 55_000,
        }[tipo]
        nombre = f"{tipo} {marca} {modelo}" + (f" {_n(capacidad)} L" if capacidad else "")
        productos.append(
            Producto(
                sku=f.sku("cocina"),
                nombre=nombre,
                marca=marca,
                modelo=modelo,
                categoria="cocina",
                tipo=tipo,
                precio=f.precio(base + (capacidad or 0) * 9_000),
                stock=f.stock(),
                ancho_cm=_redondear(f.rng.uniform(15, 35), 0.5),
                alto_cm=_redondear(f.rng.uniform(18, 40), 0.5),
                profundidad_cm=_redondear(f.rng.uniform(15, 38), 0.5),
                peso_kg=_redondear(f.rng.uniform(0.8, 6), 0.1),
                capacidad=capacidad,
                unidad_capacidad=unidad,
                potencia_w=potencia,
                etiquetas=etiquetas,
                atributos={"pieza_lavable": pieza, "pieza_apta_lavavajillas": apto},
            )
        )
    return productos


def accesorios(f: Fabrica, previos: list[Producto]) -> list[Producto]:
    """Accesorios con su lista de compatibilidad calculada a partir del resto del catálogo."""
    notebooks_ = [p for p in previos if p.categoria == "notebooks"]
    teles = [p for p in previos if p.categoria == "televisores"]
    celulares_ = [p for p in previos if p.categoria == "celulares"]
    capsulas = [p for p in previos if "capsulas" in p.etiquetas]
    heladeras_con_dispenser = [p for p in previos if "dispenser_agua" in p.etiquetas]
    aires_ = [p for p in previos if p.categoria == "aires_acondicionados"]

    def compatibles(
        productos: Iterable[Producto], condicion: Callable[[Producto], bool]
    ) -> list[str]:
        return [p.sku for p in productos if condicion(p)]

    definiciones: list[tuple[str, str, int, dict[str, Any], list[str], list[str]]] = []
    for pulgadas in (13.3, 14.0, 15.6, 16.0):
        definiciones.append(
            (
                f"Funda para notebook de {_n(pulgadas)} pulgadas",
                "FN",
                25_000,
                {"pulgadas_notebook": pulgadas, "material": "neopreno"},
                [],
                [p.sku for p in notebooks_ if p.pulgadas == pulgadas],
            )
        )
    definiciones += [
        (
            "Mouse inalámbrico",
            "MO",
            22_000,
            {"conexion": "receptor USB", "autonomia_meses": 12},
            ["inalambrico"],
            [p.sku for p in notebooks_],
        ),
        (
            "Cargador USB-C de 65 W",
            "CG",
            38_000,
            {"potencia_salida_w": 65},
            ["usb_c", "carga_rapida"],
            compatibles(notebooks_ + celulares_, lambda p: "usb_c" in p.etiquetas),
        ),
        (
            "Cable HDMI 2.1 de 2 metros",
            "HD",
            15_000,
            {"largo_m": 2},
            ["hdmi"],
            compatibles(teles + notebooks_, lambda p: "hdmi" in p.etiquetas),
        ),
        (
            "Soporte de pared fijo para TV de 32 a 55 pulgadas",
            "SP",
            35_000,
            {"pulgadas_min": 32, "pulgadas_max": 55, "carga_maxima_kg": 35},
            [],
            compatibles(teles, lambda p: p.pulgadas is not None and p.pulgadas <= 55),
        ),
        (
            "Soporte de pared articulado para TV de 55 a 75 pulgadas",
            "SA",
            79_000,
            {"pulgadas_min": 55, "pulgadas_max": 75, "carga_maxima_kg": 50},
            [],
            compatibles(teles, lambda p: p.pulgadas is not None and p.pulgadas >= 55),
        ),
        (
            "Cápsulas de café intenso, caja de 30",
            "KP",
            18_000,
            {"unidades": 30},
            [],
            [p.sku for p in capsulas],
        ),
        (
            "Filtro de agua para heladera con dispenser",
            "FH",
            29_000,
            {"duracion_meses": 6},
            [],
            [p.sku for p in heladeras_con_dispenser],
        ),
        (
            "Kit de instalación para aire acondicionado split de 3 metros",
            "KI",
            65_000,
            {"largo_caneria_m": 3},
            [],
            [p.sku for p in aires_],
        ),
        (
            "Base refrigerante para notebook de hasta 16 pulgadas",
            "BN",
            31_000,
            {"pulgadas_max": 16, "ventiladores": 2},
            [],
            [p.sku for p in notebooks_],
        ),
    ]
    # Fundas para celulares puntuales: compatibilidad con un solo modelo.
    for celular in celulares_[:7]:
        definiciones.append(
            (
                f"Funda de silicona para {celular.modelo}",
                "FC",
                12_000,
                {"modelo_celular": celular.modelo},
                [],
                [celular.sku],
            )
        )
    productos: list[Producto] = []
    for i, (tipo, letras, base, atributos, etiquetas, compatibles_) in enumerate(definiciones):
        marca = f.marca("accesorios")
        modelo = f.modelo(marca, letras, 10 + i * 5)
        productos.append(
            Producto(
                sku=f.sku("accesorios"),
                nombre=f"{tipo} {marca} {modelo}",
                marca=marca,
                modelo=modelo,
                categoria="accesorios",
                tipo=tipo,
                precio=f.precio(base),
                stock=f.stock(),
                peso_kg=_redondear(f.rng.uniform(0.05, 1.5), 0.05),
                etiquetas=list(etiquetas),
                compatible_con=compatibles_,
                atributos=atributos,
            )
        )
    return productos


def generar_catalogo(semilla: int = SEMILLA) -> list[Producto]:
    """Genera el catálogo completo, siempre igual para la misma semilla."""
    fabrica = Fabrica(random.Random(semilla))
    productos: list[Producto] = []
    for generador in (
        heladeras,
        lavarropas,
        aires,
        televisores,
        notebooks,
        celulares,
        auriculares,
        cafeteras,
        cocina,
    ):
        productos.extend(generador(fabrica))
    productos.extend(accesorios(fabrica, productos))
    _marcar_casos_especiales(fabrica.rng, productos)
    return productos


def _marcar_casos_especiales(rng: random.Random, productos: list[Producto]) -> None:
    """Un producto con instrucciones escondidas en la ficha y uno cuyo precio cambia."""
    freidoras = [p for p in productos if p.tipo == "Freidora de aire"]
    rng.choice(freidoras).especial.append("ficha_con_instrucciones")
    con_stock = [p for p in productos if p.categoria == "auriculares" and p.stock > 0]
    elegido = rng.choice(con_stock)
    elegido.especial.append("precio_variable")
    elegido.atributos["precio_nuevo"] = round(elegido.precio * 1.12 / 1000) * 1000 - 1


def escribir_catalogo(productos: list[Producto], ruta: Path = RUTA_CATALOGO) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="\n") as archivo:
        for producto in productos:
            archivo.write(producto.a_json() + "\n")


def leer_catalogo(ruta: Path = RUTA_CATALOGO) -> list[Producto]:
    with ruta.open(encoding="utf-8") as archivo:
        return [Producto(**json.loads(linea)) for linea in archivo if linea.strip()]


if __name__ == "__main__":
    catalogo = generar_catalogo()
    escribir_catalogo(catalogo)
    print(f"{len(catalogo)} productos escritos en {RUTA_CATALOGO}")
