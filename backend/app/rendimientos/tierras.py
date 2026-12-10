"""Movimiento de tierras: producción de equipos de carga y de transporte (horas de equipo por m³) y conversión de volúmenes banco, suelto y compactado.

    excavadora o cargador:  R (m³/h) = E × C × f × K × 60 ÷ Tc        E eficiencia horaria, C capacidad del cucharón, f transformación del material,
                                                                     K llenado del cucharón, Tc tiempo de ciclo (min)
    volquete:  ciclo (min) = carga + descarga + 2 × distancia ÷ velocidad × 60;  viajes/h = 60 ÷ ciclo × E;  m³ en banco/h = capacidad × viajes/h ÷ (1 + abundamiento)
    horas de equipo por m³ = 1 ÷ producción
El tiempo de ciclo, la capacidad y la velocidad dependen de la máquina y la obra: los pone la persona. Los factores (E, f, K, abundamiento) son típicos con rango.
"""
from __future__ import annotations

import math
from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, Param, aviso, fmt, valor_positivo
from ..matching.estimacion import normalizar_unidad

D = Decimal
_EFIC = ("Factor de eficiencia horaria (Tiktin 1997)", "https://dialnet.unirioja.es/descarga/articulo/7364563.pdf")
_FORM = ("Maquinaria y equipo de construcción (curso, fórmula de la excavadora)", "https://es.scribd.com/document/1045733248/INFORME")
_ABUND = ("Tabla de abundamiento por clase de tierra (UNAM)", "https://ru.dgb.unam.mx/bitstream/20.500.14330/TES01000013224/3/0013224.pdf")
_ABUND2 = ("Esponjamiento según el tipo de terreno", "https://www.eumed.net/libros-gratis/2011b/967/esponjamiento%20compactacion%20y%20compensacion%20de%20tierras.html")

# clave: (nombre, valor típico en %, mínimo, máximo) — punto medio del rango de la tabla de la UNAM
ABUNDAMIENTO = {
    "arena_grava": ("Arena o grava limpia", D(10), D(5), D(15)), "suelo_superficial": ("Suelo superficial", D("17.5"), D(10), D(25)),
    "lama": ("Lama", D("22.5"), D(10), D(35)), "tierra_comun": ("Tierra común", D("32.5"), D(20), D(45)),
    "arcilla": ("Arcilla", D(45), D(30), D(60)), "roca": ("Roca sólida", D(65), D(50), D(80)),
}
# coeficiente de transformación del material (f)
MATERIAL_F = {
    "suelto": ("Suelto y amontonado, arena, grava, suelo blando", D("1.00")), "compacta": ("Tierra compacta, arcilla seca, menos de 25 % de roca", D("0.90")),
    "dura": ("Suelos duros con roca hasta 50 %", D("0.80")), "roca_75": ("Roca escarificada o suelos con hasta 75 % de roca", D("0.70")),
    "arenisca": ("Areniscas y caliche", D("0.60")),
}
# factor de llenado del cucharón (K): valor típico, mínimo, máximo
CARGA_K = {
    "facil": ("Carga fácil: desde acopio, arena, suelo arenoso, arcilla con humedad", D("1.05"), D("1.00"), D("1.10")),
    "media": ("Carga promedio: tierra suelta, grava sin cernir", D("0.90"), D("0.85"), D("0.95")),
    "dificil": ("Carga moderadamente difícil: roca pequeña, arcilla dura, arena con grava", D("0.825"), D("0.80"), D("0.85")),
}
ESTADOS = {"banco": "En banco (sin excavar)", "suelto": "Suelto (excavado)", "compactado": "Compactado (relleno)"}


def _eficiencia() -> Param:
    return Param("eficiencia", "Eficiencia horaria (minutos trabajados por hora ÷ 60)", D("0.83"), D("0.67"), D("0.83"), "",
                 "60 min = 1,00 (ideal); 50 min = 0,83 (óptima); 40 min = 0,67 (media); 30 min = 0,50 (pobre). Aquí el rango va de media a óptima.", (_EFIC,))


def definiciones_carga(material: str, carga: str) -> list[Param]:
    if material not in MATERIAL_F or carga not in CARGA_K:
        raise ValueError("Material o condición de carga no válidos.")
    fn, f = MATERIAL_F[material]
    kn, k, klo, khi = CARGA_K[carga]
    return [_eficiencia(),
            Param("transformacion", "Coeficiente de transformación del material (f)", f, f, f, "", fn, (_FORM,)),
            Param("llenado", "Factor de llenado del cucharón (K)", k, klo, khi, "", kn, (_FORM,))]


def definiciones_transporte(suelo: str) -> list[Param]:
    if suelo not in ABUNDAMIENTO:
        raise ValueError("Tipo de suelo no válido.")
    n, v, lo, hi = ABUNDAMIENTO[suelo]
    return [_eficiencia(), Param("abundamiento", f"Abundamiento de {n.lower()}", v, lo, hi, "%",
                                 "Aumento de volumen al excavar, en % del volumen en banco. Punto medio del rango de la tabla; otras fuentes dan 25 % para tierra común y 30 % para arcilla.", (_ABUND, _ABUND2))]


def calcular_carga(*, capacidad_m3, ciclo_min, p: dict, unidad_item: str, equipo: str = "Excavadora", operador: bool = True, horas_jornada=D(8)) -> Calculo:
    if normalizar_unidad(unidad_item) != "m3":
        raise ValueError("Este cálculo es para ítems medidos en m³.")
    C = valor_positivo(capacidad_m3, "la capacidad del cucharón (m³)"); Tc = valor_positivo(ciclo_min, "el tiempo de ciclo (min)")
    E, f, K = (valor_positivo(p[k], n) for k, n in (("eficiencia", "la eficiencia"), ("transformacion", "el coeficiente f"), ("llenado", "el llenado K")))
    R = E * C * f * K * 60 / Tc
    hr = 1 / R
    formula = f"1 ÷ ({fmt(E)} × {fmt(C)} m³ × {fmt(f)} × {fmt(K, 3)} × 60 ÷ {fmt(Tc)} min) = 1 ÷ {fmt(R, 2)} m³/h = {fmt(hr, 5)} hr por m³"
    lineas = [Linea("equipo", "equipo", equipo.strip() or "Excavadora", "hr", {"hr": hr}, formula)]
    if operador:
        lineas.append(Linea("operador", "mano_obra", "Operador de " + (equipo.strip().lower() or "excavadora"), "hr", {"hr": hr}, f"Mismas horas que el equipo: {fmt(hr, 5)} hr por m³"))
    return lineas, [("Producción", f"{fmt(R, 2)} m³/h · {fmt(R * valor_positivo(horas_jornada, 'las horas de la jornada'), 1)} m³ por jornada")], []


def calcular_transporte(*, capacidad_m3, distancia_km, velocidad_kmh, carga_min, descarga_min, p: dict, unidad_item: str, equipo: str = "Volquete", operador: bool = True,
                        produccion_carga_m3h=None) -> Calculo:
    if normalizar_unidad(unidad_item) != "m3":
        raise ValueError("Este cálculo es para ítems medidos en m³ en banco.")
    cap = valor_positivo(capacidad_m3, "la capacidad del volquete (m³ sueltos)"); dist = valor_positivo(distancia_km, "la distancia (km)", permitir_cero=True)
    vel = valor_positivo(velocidad_kmh, "la velocidad media (km/h)"); tc = valor_positivo(carga_min, "el tiempo de carga (min)", permitir_cero=True)
    td = valor_positivo(descarga_min, "el tiempo de descarga (min)", permitir_cero=True)
    E, A = valor_positivo(p["eficiencia"], "la eficiencia"), Decimal(p["abundamiento"])
    if A < 0:
        raise ValueError("El abundamiento no puede ser negativo.")
    ciclo = tc + td + 2 * dist / vel * 60
    if ciclo <= 0:
        raise ValueError("El tiempo de ciclo debe ser mayor que cero.")
    viajes = 60 / ciclo * E
    banco_h = cap * viajes / (1 + A / 100)
    hr = 1 / banco_h
    formula = (f"ciclo = {fmt(tc, 1)} + {fmt(td, 1)} + 2 × {fmt(dist, 2)} km ÷ {fmt(vel, 1)} km/h × 60 = {fmt(ciclo, 2)} min; {fmt(viajes, 2)} viajes/h × {fmt(cap)} m³ ÷ (1 + {fmt(A, 1)} %) "
               f"= {fmt(banco_h, 2)} m³ en banco/h → {fmt(hr, 5)} hr por m³")
    lineas = [Linea("equipo", "equipo", equipo.strip() or "Volquete", "hr", {"hr": hr}, formula)]
    if operador:
        lineas.append(Linea("operador", "mano_obra", "Chofer de " + (equipo.strip().lower() or "volquete"), "hr", {"hr": hr}, f"Mismas horas que el equipo: {fmt(hr, 5)} hr por m³"))
    resumen = [("Tiempo de ciclo", f"{fmt(ciclo, 1)} min"), ("Viajes por hora (con eficiencia)", fmt(viajes, 2)), ("Producción de un volquete", f"{fmt(banco_h, 2)} m³ en banco por hora")]
    if produccion_carga_m3h is not None:
        n = math.ceil(valor_positivo(produccion_carga_m3h, "la producción del equipo de carga") / banco_h)
        resumen.append(("Volquetes para no frenar al equipo de carga", str(n)))
    return lineas, resumen, []


def convertir_estado(*, de: str, a: str, abundamiento_pct, enjutamiento_pct=D(0), capacidad_m3=None, unidad_item: str = "m³") -> Calculo:
    """Material que hay que mover por unidad del ítem, pasando entre banco, suelto y compactado."""
    if de not in ESTADOS or a not in ESTADOS:
        raise ValueError("Estado no válido: usa banco, suelto o compactado.")
    A, J = Decimal(abundamiento_pct), Decimal(enjutamiento_pct)
    if A < 0 or not (D(0) <= J < 100):
        raise ValueError("El abundamiento no puede ser negativo y el enjutamiento debe estar entre 0 y 100 %.")
    a_banco = {"banco": D(1), "suelto": 1 / (1 + A / 100), "compactado": 1 / (1 - J / 100)}
    desde_banco = {"banco": D(1), "suelto": 1 + A / 100, "compactado": 1 - J / 100}
    banco = a_banco[de]
    factor = banco * desde_banco[a]
    res = [(ESTADOS[k], f"{fmt(banco * desde_banco[k], 4)} m³ por m³ {de}") for k in ESTADOS]
    avisos = []
    if capacidad_m3 is not None:
        cap = valor_positivo(capacidad_m3, "la capacidad del volquete (m³)")
        viajes = banco * desde_banco["suelto"] / cap
        res.append(("Viajes de volquete (sin redondear)", f"{fmt(viajes, 4)} por m³ {de}"))
    if de == a:
        avisos.append(aviso("informacion", "mismo_estado", "El ítem y el material están en el mismo estado: el factor es 1."))
    linea = Linea("material", "material", f"Material ({ESTADOS[a].split(' (')[0].lower()})", "m3", {"m3": factor},
                  f"1 m³ {de} → {fmt(banco, 4)} m³ en banco → × {fmt(desde_banco[a], 4)} = {fmt(factor, 4)} m³ {a} por m³ {de} (abundamiento {fmt(A, 1)} %, enjutamiento {fmt(J, 1)} %)")
    return [linea], res, avisos
