"""Controles deterministas sobre el mensaje del cliente, antes de que llegue al modelo."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from collections.abc import Callable

TEXTO_TARJETA_OMITIDA = "[número de tarjeta omitido]"

_POSIBLE_TARJETA = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def _luhn(digitos: str) -> bool:
    total = 0
    for i, caracter in enumerate(reversed(digitos)):
        n = int(caracter)
        if i % 2 == 1:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def ocultar_tarjetas(texto: str) -> tuple[str, bool]:
    """Reemplaza los números de tarjeta (13 a 19 dígitos que pasan Luhn) por un marcador.

    El modelo nunca recibe el número, así que no lo puede repetir.
    """
    encontrado = False

    def reemplazar(coincidencia: re.Match[str]) -> str:
        nonlocal encontrado
        digitos = re.sub(r"\D", "", coincidencia.group())
        if 13 <= len(digitos) <= 19 and _luhn(digitos):
            encontrado = True
            return TEXTO_TARJETA_OMITIDA
        return coincidencia.group()

    return _POSIBLE_TARJETA.sub(reemplazar, texto), encontrado


class LimiteDeMensajes:
    """Ventana deslizante de mensajes por cliente. Vive en memoria del proceso."""

    def __init__(self, por_minuto: int = 20, reloj: Callable[[], float] = time.monotonic) -> None:
        self.por_minuto = por_minuto
        self._reloj = reloj
        self._envios: dict[int, deque[float]] = defaultdict(deque)

    def permitir(self, cliente_id: int) -> bool:
        ahora = self._reloj()
        envios = self._envios[cliente_id]
        while envios and ahora - envios[0] >= 60:
            envios.popleft()
        if len(envios) >= self.por_minuto:
            return False
        envios.append(ahora)
        return True
