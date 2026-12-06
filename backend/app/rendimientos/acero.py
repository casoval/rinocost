"""Calculadora de acero de refuerzo: planilla de fierros (exacta) y paso de kg/m³ a cantidad por unidad del ítem.

Todo con Decimal. El peso por metro de una barra sale de su geometría: π/4 · d² · 7.850 kg/m³ (12 mm → 0,888 kg/m; las tablas
comerciales lo redondean a 0,89).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Sequence

from ..matching.estimacion import normalizar_unidad

DENSIDAD_ACERO = Decimal("7850")  # kg/m³
DIAMETROS_COMERCIALES = (6, 8, 10, 12, 16, 20, 25, 32)  # mm
_PI = Decimal("3.14159265358979")
_DOS, _TRES, _SEIS = Decimal("0.01"), Decimal("0.001"), Decimal("0.000001")


def _fmt(v: Decimal, dec: int = 2) -> str:
    return f"{Decimal(v).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP):f}".replace(".", ",")


def peso_por_metro(diametro_mm: Decimal) -> Decimal:
    """kg por metro de barra redonda de ese diámetro (mm)."""
    d = Decimal(diametro_mm)
    if d <= 0:
        raise ValueError("El diámetro debe ser mayor que cero.")
    return _PI / 4 * d * d * DENSIDAD_ACERO / 1_000_000


def kg_m3_de_cuantia(cuantia: Decimal) -> Decimal:
    """Cuantía geométrica (As/Ag, como fracción: 0,02 = 2 %) a kg de acero por m³ de hormigón."""
    return Decimal(cuantia) * DENSIDAD_ACERO


@dataclass(frozen=True)
class FilaPlanilla:
    """Una fila de la planilla de fierros: `barras` barras de `diametro_mm` y `longitud_m` cada una (con ganchos y traslapes si
    el plano los cuenta), repetidas en `piezas` elementos iguales."""
    elemento: str
    diametro_mm: Decimal
    barras: int
    longitud_m: Decimal
    piezas: int = 1


def planilla_de_fierros(filas: Sequence[FilaPlanilla], volumen_m3: Optional[Decimal] = None) -> dict:
    """Suma la planilla: kg totales, por diámetro y por elemento; con el volumen de hormigón, la cuantía en kg/m³."""
    if not filas:
        raise ValueError("La planilla está vacía.")
    por_diametro: dict[Decimal, dict] = {}
    por_elemento: dict[str, Decimal] = {}
    total = Decimal(0)
    for f in filas:
        if f.barras < 0 or f.piezas < 0 or Decimal(f.longitud_m) < 0:
            raise ValueError("Barras, piezas y longitud no pueden ser negativas.")
        d = Decimal(f.diametro_mm)
        metros = Decimal(f.barras) * Decimal(f.longitud_m) * Decimal(f.piezas)
        kg = metros * peso_por_metro(d)
        acum = por_diametro.setdefault(d, {"metros": Decimal(0), "kg": Decimal(0)})
        acum["metros"] += metros
        acum["kg"] += kg
        por_elemento[f.elemento or "(sin nombre)"] = por_elemento.get(f.elemento or "(sin nombre)", Decimal(0)) + kg
        total += kg
    out = {
        "kg_total": total.quantize(_DOS, rounding=ROUND_HALF_UP),
        "por_diametro": [{"diametro_mm": d, "peso_m": peso_por_metro(d).quantize(_TRES, rounding=ROUND_HALF_UP),
                          "metros": v["metros"].quantize(_DOS, rounding=ROUND_HALF_UP), "kg": v["kg"].quantize(_DOS, rounding=ROUND_HALF_UP)}
                         for d, v in sorted(por_diametro.items())],
        "por_elemento": [{"elemento": e, "kg": k.quantize(_DOS, rounding=ROUND_HALF_UP)} for e, k in por_elemento.items()],
        "volumen_m3": None, "cuantia_kg_m3": None,
    }
    if volumen_m3 is not None:
        if Decimal(volumen_m3) <= 0:
            raise ValueError("El volumen de hormigón debe ser mayor que cero.")
        out["volumen_m3"] = Decimal(volumen_m3)
        out["cuantia_kg_m3"] = (total / Decimal(volumen_m3)).quantize(_DOS, rounding=ROUND_HALF_UP)
    return out


def cantidad_por_unidad_item(*, unidad_item: str, kg_m3: Optional[Decimal] = None, espesor_m: Optional[Decimal] = None,
                             seccion_m2: Optional[Decimal] = None, kg_total: Optional[Decimal] = None,
                             cantidad_item: Optional[Decimal] = None, desperdicio_pct: Decimal = Decimal(0)) -> tuple[Decimal, str]:
    """kg de acero por UNIDAD DEL ÍTEM (lo que va en la línea del APU) y la fórmula en texto.

    Dos caminos: (a) con una cuantía `kg_m3` y la unidad del ítem (m³: directo; m²: × espesor; m: × sección del elemento);
    (b) con los `kg_total` de la planilla o del cómputo y la `cantidad_item` total en su unidad. Si el ítem se mide en kg (la norma
    recomienda medir las armaduras en kg), la cantidad por unidad es 1 más el desperdicio. El desperdicio es del usuario: por defecto 0.
    """
    desp = Decimal(desperdicio_pct)
    if desp < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    factor = 1 + desp / 100
    u = normalizar_unidad(unidad_item)
    suf = f" × (1 + {_fmt(desp, 1)} %)" if desp else ""
    if u == "kg":
        return (factor.quantize(_SEIS, rounding=ROUND_HALF_UP), f"Ítem medido en kg: 1 kg por kg{suf}")
    if kg_total is not None:
        if cantidad_item is None or Decimal(cantidad_item) <= 0:
            raise ValueError("Con los kg de la planilla indica también la cantidad total del ítem (en su unidad).")
        base = Decimal(kg_total) / Decimal(cantidad_item)
        txt = f"{_fmt(Decimal(kg_total))} kg ÷ {_fmt(Decimal(cantidad_item))} {unidad_item}{suf}"
    else:
        if kg_m3 is None or Decimal(kg_m3) < 0:
            raise ValueError("Indica la cuantía en kg/m³ (no puede ser negativa).")
        k = Decimal(kg_m3)
        if u == "m3":
            base, txt = k, f"{_fmt(k, 1)} kg/m³{suf}"
        elif u == "m2":
            if espesor_m is None or Decimal(espesor_m) <= 0:
                raise ValueError("Para un ítem en m² indica el espesor del elemento (m).")
            base, txt = k * Decimal(espesor_m), f"{_fmt(k, 1)} kg/m³ × {_fmt(Decimal(espesor_m), 3)} m{suf}"
        elif u == "m":
            if seccion_m2 is None or Decimal(seccion_m2) <= 0:
                raise ValueError("Para un ítem en metros indica el área de la sección (m²).")
            base, txt = k * Decimal(seccion_m2), f"{_fmt(k, 1)} kg/m³ × {_fmt(Decimal(seccion_m2), 4)} m²{suf}"
        else:
            raise ValueError(f"La unidad «{unidad_item}» no está soportada: usa m³, m², m o kg.")
    cantidad = (base * factor).quantize(_SEIS, rounding=ROUND_HALF_UP)
    return cantidad, f"{txt} = {_fmt(cantidad, 3)} kg/{unidad_item}"
