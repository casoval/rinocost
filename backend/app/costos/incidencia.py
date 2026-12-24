"""Incidencia de cada ítem en su módulo y en el proyecto, y análisis de Pareto (ABC). Puro: solo recibe totales.

Los porcentajes van en PUNTOS (12,5 = 12,5 %) y como texto decimal. Un ítem sin total no tiene incidencia (no se inventa un cero)."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

# Clase A: los ítems más caros que juntos llegan al 80 % del total; B: los siguientes hasta el 95 %; C: el resto.
LIMITE_A, LIMITE_B = Decimal(80), Decimal(95)


def _pct(parte: Decimal, todo: Decimal) -> str:
    return str((parte * 100 / todo).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calcular(modulos: list[list[Optional[Decimal]]]) -> tuple[list[list[dict[str, str]]], list[Optional[str]]]:
    """`modulos`: los totales de los ítems de cada módulo, en orden. Devuelve (análisis por ítem, peso de cada módulo en el proyecto)."""
    totales = [sum((t for t in m if t is not None), Decimal(0)) for m in modulos]
    proyecto = sum(totales, Decimal(0))
    salida: list[list[dict[str, str]]] = [[{} for _ in m] for m in modulos]
    if proyecto <= 0:
        return salida, [None for _ in modulos]
    con_total = []
    for i, m in enumerate(modulos):
        for k, t in enumerate(m):
            if t is None:
                continue
            a = salida[i][k]
            if totales[i] > 0:
                a["inc_modulo"] = _pct(t, totales[i])
            a["inc_proyecto"] = _pct(t, proyecto)
            con_total.append((t, a))
    acumulado = Decimal(0)
    for t, a in sorted(con_total, key=lambda x: -x[0]):  # estable: a igual total, en el orden del presupuesto
        antes = acumulado * 100 / proyecto
        acumulado += t
        a["inc_acumulada"] = _pct(acumulado, proyecto)
        a["abc"] = "A" if antes < LIMITE_A else "B" if antes < LIMITE_B else "C"  # el ítem que cruza el límite queda en la clase que completa
    return salida, [_pct(t, proyecto) for t in totales]
