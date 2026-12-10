"""Cemento por m³ según la RESISTENCIA del hormigón, con las referencias que lo respaldan, y qué dosificaciones lo alcanzan.

No es un diseño de mezcla (eso lo hace un laboratorio): es una referencia para que la persona vea si la dosificación que eligió es coherente con
la resistencia que pide el pliego. Las fuentes difieren porque unas son dosificaciones por volumen para obras pequeñas y otras son diseños por
el método ACI; por eso se muestra un rango y no un número.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from . import mezclas
from .comun import fmt

D = Decimal
KGCM2_POR_MPA = D("10.19716")

_UNAM_PEQUENAS = "https://www.ingenieria.unam.mx/luiscr/licenciatura_ic/1444_pcee/1444_material/dosificacion_obras_pequenas.pdf"
_UNAM_ACI = "https://www.ingenieria.unam.mx/luiscr/licenciatura_ic/1444_pcee/1444_material/ejemplos_dosificacion_aci.pdf"
_BOLIVIA_250 = "https://es.scribd.com/document/983135215/DOSIFICACION-GRUPO2"

# fck (kg/cm²) → litros de hormigón que rinde una bolsa de 50 kg con grava de 1½" y con grava de ¾" (UNAM, dosificación para obras pequeñas)
_LITROS_POR_BOLSA = {100: (189, 175), 150: (167, 151), 200: (145, 133), 250: (130, 120), 300: (112, 103)}


def puntos() -> list[dict]:
    """Cada punto de referencia: resistencia, cemento mínimo y máximo en kg/m³ y de dónde sale."""
    pts = []
    for fck, (l1, l2) in _LITROS_POR_BOLSA.items():
        a, b = D(50) / D(l1) * 1000, D(50) / D(l2) * 1000   # kg de cemento por m³ = 50 kg ÷ litros que rinde la bolsa × 1000
        pts.append({"fck": fck, "minimo": min(a, b), "maximo": max(a, b), "fuente": "UNAM, dosificación para obras pequeñas (bolsa de 50 kg)", "url": _UNAM_PEQUENAS})
    pts.append({"fck": 250, "minimo": D("332.25"), "maximo": D("332.25"), "fuente": "UNAM, ejemplo de diseño por el método ACI (a/c 0,617)", "url": _UNAM_ACI})
    pts.append({"fck": 250, "minimo": D("334.477"), "maximo": D("334.477"), "fuente": "Apuntes de Estructuras de H°A° (diseño por el método ACI)", "url": _BOLIVIA_250})
    return pts


def _envolvente() -> dict[int, tuple[Decimal, Decimal]]:
    env: dict[int, tuple[Decimal, Decimal]] = {}
    for p in puntos():
        lo, hi = env.get(p["fck"], (p["minimo"], p["maximo"]))
        env[p["fck"]] = (min(lo, p["minimo"]), max(hi, p["maximo"]))
    return dict(sorted(env.items()))


def cemento_por_resistencia(fck_kgcm2: Decimal) -> tuple[Decimal, Decimal]:
    """Rango de cemento (kg/m³) para esa resistencia, interpolando entre los puntos de referencia. Fuera de 100–300 kg/cm² no hay referencia."""
    f = Decimal(fck_kgcm2)
    env = _envolvente()
    claves = list(env)
    if f < claves[0] or f > claves[-1]:
        raise ValueError(f"Sin referencia para {fmt(f, 0)} kg/cm²: las fuentes cubren de {claves[0]} a {claves[-1]} kg/cm².")
    for a, b in zip(claves, claves[1:]):
        if a <= f <= b:
            t = (f - a) / (b - a)
            return (env[a][0] + (env[b][0] - env[a][0]) * t, env[a][1] + (env[b][1] - env[a][1]) * t)
    return env[claves[-1]]


DOSIFICACIONES_USUALES = ["1:1.5:3", "1:2:3", "1:2:4", "1:2.5:3.5", "1:2.5:4", "1:3:5", "1:3:6", "1:4:8"]


def evaluar(*, fck_kgcm2: Optional[Decimal] = None, fck_mpa: Optional[Decimal] = None, factor_volumen: Decimal = D("1.58"), densidad_cemento: Decimal = D(1450)) -> dict:
    """Rango de cemento para la resistencia pedida y cuáles de las dosificaciones usuales lo alcanzan con ese factor y esa densidad."""
    if fck_kgcm2 is None and fck_mpa is None:
        raise ValueError("Indica la resistencia en kg/cm² o en MPa.")
    f = Decimal(fck_kgcm2) if fck_kgcm2 is not None else Decimal(fck_mpa) * KGCM2_POR_MPA
    if f <= 0:
        raise ValueError("La resistencia debe ser mayor que cero.")
    lo, hi = cemento_por_resistencia(f)
    cand = []
    for d in DOSIFICACIONES_USUALES:
        partes = mezclas.parsear_dosificacion(d)
        kg = Decimal(factor_volumen) * partes[0] / sum(partes, D(0)) * Decimal(densidad_cemento)
        cand.append({"dosificacion": d, "cemento_kg_m3": str(kg.quantize(D("0.1"))), "dentro": lo <= kg <= hi, "bajo": kg < lo})
    return {"fck_kgcm2": str(f.quantize(D("0.1"))), "fck_mpa": str((f / KGCM2_POR_MPA).quantize(D("0.1"))),
            "cemento_minimo": str(lo.quantize(D("0.1"))), "cemento_maximo": str(hi.quantize(D("0.1"))),
            "puntos": [{"fck": p["fck"], "minimo": str(p["minimo"].quantize(D("0.1"))), "maximo": str(p["maximo"].quantize(D("0.1"))), "fuente": p["fuente"], "url": p["url"]} for p in puntos()],
            "candidatas": cand, "factor_volumen": str(factor_volumen), "densidad_cemento": str(densidad_cemento),
            "aviso": "Referencia, no un diseño de mezcla: las fuentes difieren porque unas son dosificaciones por volumen para obras pequeñas y otras diseños ACI. "
                     "La resistencia real la define el laboratorio con tus materiales."}
