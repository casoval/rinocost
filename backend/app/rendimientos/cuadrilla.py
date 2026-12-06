"""Producción de cuadrilla: horas-hombre y horas-equipo por unidad del ítem.

    horas-hombre por unidad (cada oficio) = personas × horas de la jornada ÷ producción de la cuadrilla por jornada
    horas-equipo por unidad               = cantidad de equipos × horas de uso por jornada ÷ producción por jornada
La PRODUCCIÓN (cuántos m², m³ o kg hace la cuadrilla en una jornada) depende de la región, el clima y la obra: la app no la inventa. La da la persona,
el pliego (si declara un rendimiento) o su propia biblioteca.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, aviso, fmt, valor_positivo

D = Decimal


def calcular(*, produccion_por_jornada, unidad_item: str, horas_jornada=D(8), oficios: list, equipos: Optional[list] = None,
             cantidad_item: Optional[Decimal] = None) -> Calculo:
    """`oficios`: [(descripcion, personas)]; `equipos`: [(descripcion, cantidad, horas_por_jornada | None)]."""
    prod = valor_positivo(produccion_por_jornada, "la producción por jornada")
    horas = valor_positivo(horas_jornada, "las horas de la jornada")
    if not oficios and not equipos:
        raise ValueError("Agrega al menos un oficio o un equipo.")
    u = unidad_item or "unidad"
    lineas: list[Linea] = []
    hh_total = D(0)
    for i, (desc, personas) in enumerate(oficios):
        pers = valor_positivo(personas, f"el número de personas de «{desc or 'oficio'}»")
        hh = pers * horas / prod
        hh_total += hh
        lineas.append(Linea(f"mo_{i}", "mano_obra", (desc or "").strip() or f"Oficio {i + 1}", "hr", {"hr": hh},
                            f"{fmt(pers, 2)} persona(s) × {fmt(horas, 1)} h ÷ {fmt(prod, 3)} {u}/jornada = {fmt(hh, 4)} hr por {u}"))
    for i, (desc, cant, h_uso) in enumerate(equipos or []):
        c = valor_positivo(cant, f"la cantidad de «{desc or 'equipo'}»")
        h = valor_positivo(h_uso if h_uso is not None else horas, f"las horas de uso de «{desc or 'equipo'}»")
        he = c * h / prod
        lineas.append(Linea(f"eq_{i}", "equipo", (desc or "").strip() or f"Equipo {i + 1}", "hr", {"hr": he},
                            f"{fmt(c, 2)} equipo(s) × {fmt(h, 1)} h ÷ {fmt(prod, 3)} {u}/jornada = {fmt(he, 4)} hr por {u}"))
    resumen = [("Producción de la cuadrilla", f"{fmt(prod, 2)} {u} por jornada de {fmt(horas, 1)} h"), ("Horas-hombre por unidad", fmt(hh_total, 4))]
    avisos = []
    if cantidad_item is not None:
        cant = valor_positivo(cantidad_item, "la cantidad del ítem")
        resumen.append(("Duración de la cuadrilla", f"{fmt(cant / prod, 2)} jornadas para {fmt(cant, 2)} {u}"))
    if not oficios:
        avisos.append(aviso("informacion", "sin_mano_de_obra", "No agregaste oficios: solo se calcula el equipo."))
    return lineas, resumen, avisos
