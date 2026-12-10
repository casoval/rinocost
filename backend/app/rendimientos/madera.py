"""Madera: metros lineales de una escuadría a volumen en m³ y pies tablares.

    volumen = metros lineales × ancho × espesor (m);   1 pie tablar = 144 pulg³ = 0,002359737 m³ (1 m³ = 423,78 pies tablares)
Las medidas son las REALES de la pieza (no las nominales de «2 × 4»). Las normas de consumo de encofrado ya traen la madera en m³ por m²: esto sirve para
estructuras de madera, cerchas, enlistonados, tabiques y andamios, donde se parte de cuántos metros lineales de una escuadría lleva cada unidad.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, fmt, valor_positivo

D = Decimal
M3_POR_PIE_TABLAR = D("0.002359737")


def calcular(*, ancho_cm, espesor_cm, ml_por_unidad=None, piezas_por_unidad=None, largo_m=None, unidad_item: str = "unidad", desperdicio_pct=D(0), descripcion: str = "") -> Calculo:
    b = valor_positivo(ancho_cm, "el ancho de la escuadría (cm)") / 100
    e = valor_positivo(espesor_cm, "el espesor de la escuadría (cm)") / 100
    if ml_por_unidad is not None:
        ml = valor_positivo(ml_por_unidad, "los metros lineales por unidad")
        origen = f"{fmt(ml, 3)} m lineales"
    elif piezas_por_unidad is not None and largo_m is not None:
        ml = valor_positivo(piezas_por_unidad, "las piezas por unidad") * valor_positivo(largo_m, "el largo de la pieza (m)")
        origen = f"{fmt(piezas_por_unidad, 3)} piezas × {fmt(largo_m, 2)} m"
    else:
        raise ValueError("Indica los metros lineales por unidad, o las piezas por unidad y el largo de cada una.")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    mult = 1 + Decimal(desperdicio_pct) / 100
    m3 = ml * b * e * mult
    pt = m3 / M3_POR_PIE_TABLAR
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    nombre = descripcion.strip() or f"Madera {fmt(b * 100, 1)} × {fmt(e * 100, 1)} cm"
    formula = f"{origen} × {fmt(b * 100, 1)} cm × {fmt(e * 100, 1)} cm{desp} = {fmt(m3, 5)} m³ = {fmt(pt, 3)} pies tablares por {unidad_item}"
    return ([Linea("madera", "material", nombre, "m3", {"m3": m3, "pt": pt, "m": ml * mult}, formula)],
            [("Pies tablares por m lineal", fmt(b * e / M3_POR_PIE_TABLAR, 4)), ("Metros lineales por pie tablar", fmt(M3_POR_PIE_TABLAR / (b * e), 4))], [])
