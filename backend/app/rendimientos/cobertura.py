"""Cobertura de productos por capas (pintura, barniz, sellador, impermeabilizante): litros por m² a partir del rendimiento del producto.

    litros por m² = manos ÷ rendimiento (m²/l por mano) × (1 + desperdicio)
Si la etiqueta da el rendimiento TOTAL para todas las manos, se marca `rendimiento_por_mano = False` y no se multiplica por las manos.
El rendimiento verdadero es el de la ficha técnica del producto que se va a usar; los de aquí son típicos de calculadoras y guías.
"""
from __future__ import annotations

from decimal import Decimal

from .comun import Calculo, Linea, Param, fmt, valor_positivo
from ..matching.estimacion import normalizar_unidad

D = Decimal
LITROS_POR_GALON = D("3.785411784")
_HC = "https://hacecuentas.com/calculadora-pintura-litros-m2-manos"
_HG = "https://hacecuentas.com/guia/pintar-casa-materiales-litros"
_HV = "https://hacecuentas.com/calculadora-conversor-litros-pintura-por-metro-cuadrado"
_CU = "https://cursa.app/es/pagina/calculo-de-materiales-rendimientos-y-gestion-del-proceso-en-obra-residencial"

# clave: (nombre, valor típico, mínimo, máximo) en m²/l por mano
TIPOS = {
    "latex_interior": ("Pintura látex interior", D(11), D(10), D(12)),
    "latex_exterior": ("Pintura látex exterior", D(9), D(8), D(10)),
    "esmalte": ("Esmalte sintético", D(11), D(8), D(14)),
    "barniz": ("Barniz para madera", D(10), D(8), D(12)),
    "sellador": ("Sellador o fijador", D(10), D(8), D(12)),
    "impermeabilizante": ("Impermeabilizante", D(6), D(5), D(7)),
}


def definiciones(tipo: str) -> list[Param]:
    """El rendimiento y el desperdicio son supuestos con rango; las manos también (2 a 3). Con tipo «otro» el rendimiento lo da la persona."""
    fuentes = (("Calculadoras de pintura (hacecuentas.com)", _HC), ("Guía de materiales (hacecuentas.com)", _HG))
    if tipo != "otro" and tipo not in TIPOS:
        raise ValueError("Tipo de producto no válido.")
    defs = []
    if tipo in TIPOS:
        n, v, lo, hi = TIPOS[tipo]
        defs.append(Param("rendimiento", f"Rendimiento de {n.lower()}", v, lo, hi, "m²/l por mano",
                          "Es típico, no el de tu producto: usa el de la ficha técnica. En paredes porosas el real puede ser 15–20 % menor.", fuentes))
    defs.append(Param("manos", "Número de manos", D(2), D(2), D(3), "manos",
                      "Las guías piden 2 como mínimo y 3 si el muro es poroso o cambia mucho el color.", fuentes))
    defs.append(Param("desperdicio", "Desperdicio", D(10), D(5), D(20), "%",
                      "Pérdidas por rodillo, bordes y retoques; varias guías suman 10 %.", (("Conversor de litros (hacecuentas.com)", _HV), ("Cálculo en obra residencial", _CU))))
    return defs


def calcular(*, tipo: str, unidad_item: str, p: dict, rendimiento_por_mano: bool = True, rendimiento_propio=None, descripcion: str = "") -> Calculo:
    if normalizar_unidad(unidad_item) != "m2":
        raise ValueError("Este cálculo es para ítems medidos en m².")
    rend = Decimal(p["rendimiento"]) if tipo in TIPOS else valor_positivo(rendimiento_propio, "el rendimiento del producto (m²/l)")
    valor_positivo(rend, "el rendimiento"); manos = valor_positivo(p["manos"], "el número de manos"); d = Decimal(p["desperdicio"])
    if d < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    veces = manos if rendimiento_por_mano else D(1)
    litros = veces / rend * (1 + d / 100)
    galones = litros / LITROS_POR_GALON
    nombre = descripcion.strip() or (TIPOS[tipo][0] if tipo in TIPOS else "Producto de cobertura")
    base = f"{fmt(manos, 0)} manos ÷ {fmt(rend, 1)} m²/l" if rendimiento_por_mano else f"1 ÷ {fmt(rend, 1)} m²/l (rendimiento total)"
    formula = f"{base} × (1 + {fmt(d, 1)} %) = {fmt(litros, 4)} l = {fmt(galones, 4)} gal por m²"
    return ([Linea("producto", "material", nombre, "l", {"l": litros, "gal": galones}, formula)],
            [("Cobertura de 1 litro", f"{fmt(D(1) / litros, 2)} m² con todas las manos y el desperdicio")], [])
