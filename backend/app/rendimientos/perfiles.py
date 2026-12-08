"""Peso de acero estructural (planchas, barras, tubos, ángulos, platinas) por metro o por m², a partir de la geometría: área × 7.850 kg/m³.

Son pesos NOMINALES sin radios de esquina ni tolerancias: para un perfil de catálogo (I, U, C, T...) se usa el peso por metro del fabricante.
    plancha  kg/m²  = espesor(mm) × 7,85                      barra redonda   kg/m = π/4 · d² × 7,85e-3
    barra cuadrada   = a² × 7,85e-3                           platina         = b · e × 7,85e-3
    tubo redondo     = π · (D − e) · e × 7,85e-3              tubo rectangular o cuadrado = 2 · e · (a + b − 2e) × 7,85e-3
    ángulo           = e · (a + b − e) × 7,85e-3              (medidas en mm; el resultado en kg/m)
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, aviso, fmt, valor_positivo

D = Decimal
_PI = D("3.14159265358979")
K = D("0.00785")   # kg por metro de un perfil de 1 mm² de sección (7.850 kg/m³)

TIPOS = {
    "plancha": ("Plancha (por m²)", ("e",), "kg/m²", "m²"), "redondo": ("Barra redonda", ("d",), "kg/m", "m"), "cuadrado": ("Barra cuadrada", ("a",), "kg/m", "m"),
    "platina": ("Platina", ("b", "e"), "kg/m", "m"), "tubo_redondo": ("Tubo redondo", ("D", "e"), "kg/m", "m"), "tubo_rectangular": ("Tubo rectangular o cuadrado", ("a", "b", "e"), "kg/m", "m"),
    "angulo": ("Ángulo (L)", ("a", "b", "e"), "kg/m", "m"), "catalogo": ("Perfil de catálogo (peso del fabricante)", ("kg_m",), "kg/m", "m"),
}
DIMS = {"e": "Espesor e (mm)", "d": "Diámetro d (mm)", "a": "Lado a (mm)", "b": "Lado b (mm)", "D": "Diámetro exterior D (mm)", "kg_m": "Peso (kg por metro)"}


def peso_unitario(tipo: str, dims: dict) -> Decimal:
    """kg por metro (kg por m² en la plancha)."""
    if tipo not in TIPOS:
        raise ValueError("Tipo de perfil no válido.")
    v = {k: valor_positivo(dims.get(k), DIMS[k].split(" (")[0].lower()) for k in TIPOS[tipo][1]}
    if tipo == "plancha":
        return v["e"] * D("7.85")
    if tipo == "redondo":
        return _PI / 4 * v["d"] ** 2 * K
    if tipo == "cuadrado":
        return v["a"] ** 2 * K
    if tipo == "platina":
        return v["b"] * v["e"] * K
    if tipo == "tubo_redondo":
        if v["e"] * 2 >= v["D"]:
            raise ValueError("El espesor del tubo no puede ser la mitad del diámetro o más.")
        return _PI * (v["D"] - v["e"]) * v["e"] * K
    if tipo == "tubo_rectangular":
        if v["e"] * 2 >= min(v["a"], v["b"]):
            raise ValueError("El espesor del tubo no puede ser la mitad del lado menor o más.")
        return 2 * v["e"] * (v["a"] + v["b"] - 2 * v["e"]) * K
    if tipo == "angulo":
        if v["e"] >= min(v["a"], v["b"]):
            raise ValueError("El espesor del ángulo debe ser menor que sus lados.")
        return v["e"] * (v["a"] + v["b"] - v["e"]) * K
    return v["kg_m"]


def calcular(*, componentes: list, unidad_item: str, desperdicio_pct=D(0)) -> Calculo:
    """`componentes`: [{tipo, dims, cantidad, descripcion}] con `cantidad` = metros del perfil (o m² de plancha) por unidad del ítem."""
    if not componentes:
        raise ValueError("Agrega al menos un perfil.")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    mult = 1 + Decimal(desperdicio_pct) / 100
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    lineas, total = [], D(0)
    for i, c in enumerate(componentes):
        tipo = c["tipo"]
        w = peso_unitario(tipo, c.get("dims") or {})
        cant = valor_positivo(c.get("cantidad"), f"la cantidad del perfil {i + 1}")
        kg = w * cant * mult
        total += kg
        u = TIPOS[tipo][3]
        nombre = (c.get("descripcion") or "").strip() or TIPOS[tipo][0]
        lineas.append(Linea(f"perfil_{i}", "material", f"Acero: {nombre}", "kg", {"kg": kg}, f"{fmt(w, 4)} {TIPOS[tipo][2]} × {fmt(cant, 4)} {u}{desp} = {fmt(kg, 4)} kg por {unidad_item}"))
    return lineas, [("Acero total por unidad del ítem", f"{fmt(total, 3)} kg")], [aviso("informacion", "nominal", "Pesos nominales, sin radios de esquina ni tolerancias de laminación.")]
