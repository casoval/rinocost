"""Razón entre recursos: la cantidad de un recurso es un factor de otra cantidad ya conocida (alambre de amarre por kg de fierro, clavos por m²
de encofrado, adhesivo por m² de revestimiento...). El factor lo pone la persona: la app no trae valores típicos que no pueda respaldar."""
from __future__ import annotations

from decimal import Decimal

from .comun import Calculo, Linea, fmt, valor_positivo

D = Decimal


def calcular(*, base_cantidad, base_etiqueta: str, factor, unidad: str, descripcion: str, tipo: str = "material", desperdicio_pct=D(0)) -> Calculo:
    if tipo not in ("material", "mano_obra", "equipo"):
        raise ValueError("Tipo no válido: usa material, mano_obra o equipo.")
    base = valor_positivo(base_cantidad, "la cantidad base", permitir_cero=True)
    f = valor_positivo(factor, "el factor")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    cant = base * f * (1 + Decimal(desperdicio_pct) / 100)
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    unidad = (unidad or "").strip() or "u"
    formula = f"{fmt(base, 4)} ({base_etiqueta.strip() or 'cantidad base'}) × {fmt(f, 4)}{desp} = {fmt(cant, 4)} {unidad}"
    return [Linea("razon", tipo, descripcion.strip() or "Recurso", unidad, {unidad: cant}, formula)], [], []
