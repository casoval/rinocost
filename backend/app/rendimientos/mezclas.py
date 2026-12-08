"""Mezclas por volumen (hormigón, mortero, contrapiso, carpeta, revoque): cemento, arena, grava y agua por unidad del ítem.

Método clásico: se dosifica en volumen SUELTO (1 : 2 : 3 = una parte de cemento, dos de arena, tres de grava) y de esas partes sale 1 m³
de mezcla compactada, que necesita `factor_volumen` m³ de material suelto. Con eso:
    cemento (m³ sueltos) = volumen × factor × partes_cemento / partes_totales      cemento (kg) = m³ × densidad suelta
    arena y grava (m³)   = volumen × factor × partes_del_agregado / partes_totales
    agua (l)             = cemento (kg) × relación agua/cemento     (solo si se da la relación)

El factor y la densidad son supuestos TÍPICOS con rango: las tablas de la región difieren (ver `parametros`). Es un cálculo teórico: no
reemplaza una dosificación de laboratorio ni la tabla del proveedor.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, Param, aviso, fmt, valor_positivo

D = Decimal
TIPOS = {"hormigon": "Hormigón", "mortero": "Mortero"}

_F_UTN = ("Apuntes UTN-FRRO (Argentina)", "https://www.frro.utn.edu.ar/repositorio/catedras/civil/1_anio/civil1/files/IC%20I-Morteros%20y%20hormigones.pdf")
_F_MORTERO = ("Tabla de morteros 1:2 a 1:7", "https://es.scribd.com/document/435726444/iy")
_F_NICARAGUA = ("Tabla de costos de concreto y mortero", "https://es.scribd.com/document/370691974/DOSIFICACIONES")
_RHO = ("Método de volumen absoluto", "https://es.scribd.com/document/962672382/Absolute-volume-method")


def definiciones(tipo: str) -> list[Param]:
    if tipo not in TIPOS:
        raise ValueError("Tipo de mezcla no válido: usa hormigon o mortero.")
    valor = D("1.58") if tipo == "hormigon" else D("1.45")
    return [
        Param("factor_volumen", "Volumen suelto necesario por m³ de mezcla", valor, D("1.40"), D("1.75"), "m³/m³",
              "Las fuentes difieren: el 1:2:4 de los apuntes de la UTN da 1,58; la tabla de morteros da 1,40–1,45; la tabla de costos da 1,74 para el 1:2:3. Depende de la humedad y el esponjamiento de los agregados; un factor mayor da más material.",
              (_F_UTN, _F_MORTERO, _F_NICARAGUA)),
        Param("densidad_cemento", "Densidad suelta del cemento", D(1450), D(1400), D(1500), "kg/m³",
              "Los apuntes de la UTN usan 1.400 kg/m³ y el método de volumen absoluto 1.500. Con bolsas de 50 kg, 1 bolsa ≈ 0,034 m³.", (_F_UTN, _RHO)),
    ]


def parsear_dosificacion(texto: str) -> list[Decimal]:
    """«1:2:3», «1 : 4», «1-3-5» → [1, 2, 3]. Dos partes (cemento:arena) o tres (cemento:arena:grava)."""
    partes = re.split(r"\s*[:\-/]\s*", (texto or "").strip())
    if any(t == "" for t in partes):  # «1:-2», «1::2», «:1:2»: un separador sobra o falta un número
        raise ValueError("La dosificación debe escribirse como 1:2:3 (cemento:arena:grava) o 1:4 (cemento:arena).")
    try:
        v = [Decimal(t.replace(",", ".")) for t in partes]
    except Exception:
        raise ValueError("La dosificación debe escribirse como 1:2:3 (cemento:arena:grava) o 1:4 (cemento:arena).")
    if len(v) not in (2, 3) or any(x <= 0 or x > 1000 for x in v):
        raise ValueError("La dosificación debe tener dos o tres partes, mayores que cero y razonables (1:4 o 1:2:3).")
    return v


def calcular(*, tipo: str, partes: list, volumen: Decimal, u_item: str, p: dict, kg_bolsa: Decimal = D(50),
             relacion_agua_cemento: Optional[Decimal] = None, desperdicio_pct: Decimal = D(0), cemento_minimo_kg_m3: Optional[Decimal] = None,
             etiqueta: str = "", prefijo: str = "", piedra_pct: Optional[Decimal] = None) -> Calculo:
    """`volumen`: m³ de mezcla por unidad del ítem. `etiqueta`/`prefijo` sirven para distinguir una mezcla dentro de un ítem compuesto."""
    F, rho = Decimal(p["factor_volumen"]), Decimal(p["densidad_cemento"])
    valor_positivo(F, "el factor de volumen"); valor_positivo(rho, "la densidad del cemento"); valor_positivo(kg_bolsa, "el peso de la bolsa")
    valor_positivo(volumen, "el volumen de mezcla")
    if desperdicio_pct < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    if relacion_agua_cemento is not None:
        valor_positivo(relacion_agua_cemento, "la relación agua/cemento")
    total = sum(partes, D(0))
    mult = 1 + Decimal(desperdicio_pct) / 100
    piedra_m3 = D(0)
    if piedra_pct is not None:   # hormigón ciclópeo: parte del volumen la ocupa piedra desplazadora y solo el resto lleva mezcla
        if not (D(0) <= Decimal(piedra_pct) < 100):
            raise ValueError("El porcentaje de piedra debe estar entre 0 y 100.")
        piedra_m3 = volumen * Decimal(piedra_pct) / 100
        volumen = volumen - piedra_m3
    suelto = volumen * F
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    sufijo = f" {etiqueta}" if etiqueta else ""

    cem_kg = suelto * partes[0] / total * rho * mult
    bolsas = cem_kg / kg_bolsa
    lineas = [Linea(prefijo + "cemento", "material", "Cemento portland" + sufijo, "bolsa", {"kg": cem_kg, "bolsa": bolsas},
                    f"{fmt(F)} × {fmt(partes[0], 0)}/{fmt(total, 0)} × {fmt(rho, 0)} kg/m³ × {fmt(volumen, 4)} m³{desp} = {fmt(cem_kg)} kg "
                    f"= {fmt(bolsas, 3)} bolsas de {fmt(kg_bolsa, 0)} kg por {u_item}")]
    nombres = ["Arena", "Grava"] if len(partes) == 3 else (["Arena"] if tipo == "mortero" else ["Agregado (hormigón)"])
    claves = ["arena", "grava"]
    for i, nombre in enumerate(nombres):
        m3 = suelto * partes[i + 1] / total * mult
        lineas.append(Linea(prefijo + claves[i], "material", nombre + sufijo, "m3", {"m3": m3},
                            f"{fmt(F)} × {fmt(partes[i + 1], 0)}/{fmt(total, 0)} × {fmt(volumen, 4)} m³{desp} = {fmt(m3, 4)} m³ por {u_item}"))
    if relacion_agua_cemento is not None:
        litros = cem_kg * Decimal(relacion_agua_cemento)
        lineas.append(Linea(prefijo + "agua", "material", "Agua" + sufijo, "l", {"l": litros, "m3": litros / 1000},
                            f"{fmt(cem_kg)} kg de cemento × a/c {fmt(relacion_agua_cemento)} = {fmt(litros, 1)} l por {u_item}"))

    if piedra_pct is not None and piedra_m3 > 0:
        lineas.append(Linea(prefijo + "piedra", "material", "Piedra desplazadora" + sufijo, "m3", {"m3": piedra_m3 * mult},
                            f"{fmt(piedra_pct, 1)} % de piedra × {fmt(piedra_m3 / (Decimal(piedra_pct) / 100), 4)} m³{desp} = {fmt(piedra_m3 * mult, 4)} m³ colocados por {u_item} "
                            f"(la piedra se compra suelta: pide más según su esponjamiento)"))
    cem_m3_mezcla = F * partes[0] / total * rho  # kg de cemento por m³ de mezcla, sin desperdicio
    dosif = ":".join(fmt(x, 0) if x == x.to_integral_value() else fmt(x, 1) for x in partes)
    resumen = ([("Piedra desplazadora", f"{fmt(piedra_pct, 1)} % del volumen")] if piedra_pct is not None and piedra_m3 > 0 else []) + [("Dosificación en volumen", dosif),
               ("Cemento por m³ de mezcla", f"{fmt(cem_m3_mezcla, 1)} kg ({fmt(cem_m3_mezcla / kg_bolsa, 2)} bolsas)"),
               ("Material suelto por m³ de mezcla", f"{fmt(F)} m³")]
    avisos = []
    if cemento_minimo_kg_m3 is not None and cem_m3_mezcla < Decimal(cemento_minimo_kg_m3):
        avisos.append(aviso("advertencia", "bajo_minimo_pliego",
                            f"El cemento calculado ({fmt(cem_m3_mezcla, 1)} kg/m³) está bajo el mínimo del pliego ({fmt(cemento_minimo_kg_m3, 0)} kg/m³). "
                            "Con esa dosificación no se cumple el pliego: revisa la dosificación o el factor de volumen."))
    return lineas, resumen, avisos
