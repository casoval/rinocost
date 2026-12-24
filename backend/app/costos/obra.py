"""Datos de obra de un ítem para las columnas «Horas-hombre» y «Estado del APU». Función pura (solo mira atributos del ítem).

Las horas-hombre se cuentan como en el cronograma (cronograma/puente.py): la suma de las cantidades de mano de obra del APU; una línea
en días cuenta como una jornada de 8 horas (el cronograma usa la jornada que se le indique). Sin APU, sin mano de obra o con alguna
cantidad pendiente no hay dato: nunca se inventa un número."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from ..importers.b1_parser import normalizar_unidad

JORNADA = Decimal(8)
ESTADOS = ("Completo", "Con pendientes", "Sin APU", "Precio directo")


def horas_hombre(item: Any) -> tuple[Optional[str], Optional[str]]:
    """(por unidad del ítem, × cantidad) como texto con 2 decimales."""
    apu = item.apu
    mano = [l for l in apu.lineas if l.tipo == "mano_obra"] if apu is not None else []
    if not mano or any(l.cantidad is None for l in mano):
        return None, None
    unidad = sum((Decimal(l.cantidad) * (JORNADA if normalizar_unidad(l.unidad or "") == "dia" else 1) for l in mano), Decimal(0))
    dos = lambda v: str(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))  # noqa: E731
    return dos(unidad), None if item.cantidad is None else dos(unidad * Decimal(item.cantidad))


def estado_apu(item: Any, estado_del_apu: Optional[str]) -> str:
    """`estado_del_apu`: completo | incompleto | vacio, o None si el ítem no tiene APU."""
    if item.modo_precio == "directo":
        return "Precio directo"
    if estado_del_apu is None:
        return "Sin APU"
    return "Completo" if estado_del_apu == "completo" else "Con pendientes"


def sumar_horas(valores) -> Optional[str]:
    hay = [Decimal(v) for v in valores if v is not None]
    return str(sum(hay, Decimal("0.00"))) if hay else None
