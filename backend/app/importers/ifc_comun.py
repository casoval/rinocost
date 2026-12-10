"""Piezas comunes a los dos caminos de importación de un IFC (lector del servidor y lotes del navegador).

Lo que no se comparte no puede divergir: la conversión de unidades con Decimal y los avisos salen de aquí en ambos casos.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping, Optional

# tipo de cantidad -> unidad SI en la que se guarda siempre
UNIDAD_POR_TIPO = {"longitud": "m", "area": "m2", "volumen": "m3", "peso": "kg", "conteo": "u"}
_CUATRO_DECIMALES = Decimal("0.0001")


def redondear(x: Decimal) -> float:
    """4 decimales, half-up (igual que el resto de la app)."""
    return float(x.quantize(_CUATRO_DECIMALES, rounding=ROUND_HALF_UP))


def convertir(valor: float, factor: float) -> float:
    """valor crudo del IFC × factor a SI, con Decimal (nunca con float: 0,1 × 3 no debe dar 0,30000000000000004)."""
    return redondear(Decimal(str(valor)) * Decimal(str(factor)))


def construir_avisos(
    total: int, sin_cantidades: Mapping[str, int], sin_nivel: int, repetidos: int, unidad_propia: int = 0,
) -> list[dict]:
    """Avisos del modelo, calculados siempre en el servidor a partir de los conteos (nunca se confía en los del navegador)."""
    avisos: list[dict] = []
    if total == 0:
        avisos.append({"nivel": "error", "mensaje": "El archivo no tiene elementos constructivos (IfcElement). ¿Es un IFC de coordinación vacío?"})
    total_sin = sum(sin_cantidades.values())
    if total_sin:
        por_clase = ", ".join(f"{c}: {n}" for c, n in sorted(sin_cantidades.items(), key=lambda kv: (-kv[1], kv[0]))[:6])
        avisos.append({
            "nivel": "advertencia" if total_sin < total else "error",
            "mensaje": f"{total_sin} de {total} elementos {'no trae' if total_sin == 1 else 'no traen'} cantidades ({por_clase}). "
                       "Pide al proyectista que exporte el IFC con «Base Quantities» activado; la app no las inventa.",
            "cantidad": total_sin,
        })
    if unidad_propia:
        texto = "1 cantidad trae su propia unidad; se convirtió con ella." if unidad_propia == 1 else f"{unidad_propia} cantidades traen su propia unidad; se convirtieron con ella."
        avisos.append({"nivel": "informacion", "mensaje": texto, "cantidad": unidad_propia})
    if sin_nivel:
        texto = "1 elemento no está asignado a ningún nivel." if sin_nivel == 1 else f"{sin_nivel} elementos no están asignados a ningún nivel."
        avisos.append({"nivel": "informacion", "mensaje": texto, "cantidad": sin_nivel})
    if repetidos:
        texto = ("1 elemento repetía un GlobalId ya leído y se ignoró." if repetidos == 1
                 else f"{repetidos} elementos repetían un GlobalId ya leído y se ignoraron.")
        avisos.append({"nivel": "advertencia", "mensaje": texto, "cantidad": repetidos})
    return avisos
