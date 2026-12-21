"""Los costos de un ítem para las columnas de costos de la tabla (y de «Mi presupuesto» en Excel), calculados UNA vez y en un solo lugar.

Lo usan el servicio que arma el proyecto (`services/proyectos.py`), la conversión de moneda de los documentos (`exportadores/moneda_doc.py`)
y las pruebas. Es una función pura: recibe el resultado del modelo de costos (`ResultadoCostos`) y no toca la base de datos.

Tres familias de claves, todas por unidad del ítem (y sus parciales = × cantidad):
  * DIRECTOS del APU (los jornales y recursos, sin nada encima): materiales, mano_obra, equipo y su suma, directo.
  * SECCIONES de la hoja B-2, como las imprime: b2_materiales, b2_mano_obra, b2_equipo. La sección «Mano de obra» del B-2 incluye las cargas sociales
    y el IVA de mano de obra; la de «Equipo», el porcentaje de herramientas. Por eso valen más que los directos.
  * INDIRECTOS: gastos_generales, utilidad, impuestos (la sección del mismo nombre del modelo).
Las seis secciones (b2_*, gastos_generales, utilidad, impuestos) suman el precio unitario del APU.

Las secciones solo existen si el precio del ítem viene del APU (`modo_precio == "apu"`): con un precio escrito a mano el modelo no se aplicó y esos números
no explicarían el precio. Si el modelo no tiene una sección (p. ej. «obra privada» no lleva impuestos) la clave no existe: «no aplica» no es «cero».
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from .modelo import ResultadoCostos

DIRECTOS = ("materiales", "mano_obra", "equipo")
INDIRECTOS = ("gastos_generales", "utilidad", "impuestos")
# clave del resultado -> sección del modelo de costos de donde sale
SECCIONES_B2 = {"b2_materiales": "materiales", "b2_mano_obra": "mano_obra", "b2_equipo": "equipo"}
CLAVES = DIRECTOS + ("directo",) + tuple(SECCIONES_B2) + INDIRECTOS


def _q(valor: Decimal, decimales: int) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def _t(valor: Decimal, decimales: int) -> str:
    return f"{valor:.{decimales}f}"


def costos_de_item(cantidad, res: Optional[ResultadoCostos], modo_precio: str = "apu", decimales: int = 2) -> tuple[Optional[dict], Optional[dict]]:
    """(unitarios, parciales) como textos con `decimales` decimales; (None, None) si el ítem no tiene un APU completo.

    El costo directo parcial es la SUMA de los tres parciales directos ya redondeados: lo que se ve en la fila cuadra al centavo. Los demás parciales
    se redondean cada uno (cantidad × el valor por unidad sin redondear). Sin cantidad hay unitarios pero no parciales."""
    if res is None:
        return None, None
    d = res.directos
    unit: dict[str, Decimal] = {"materiales": d["material"], "mano_obra": d["mano_obra"], "equipo": d["equipo"]}
    unit["directo"] = sum(unit.values(), Decimal(0))
    if modo_precio == "apu":
        unit.update({clave: res.secciones[sec] for clave, sec in SECCIONES_B2.items() if sec in res.secciones})
        unit.update({k: res.secciones[k] for k in INDIRECTOS if k in res.secciones})
    unitarios = {k: _t(_q(v, decimales), decimales) for k, v in unit.items()}
    if cantidad is None:
        return unitarios, None
    q = Decimal(cantidad)
    parc = {k: _q(q * v, decimales) for k, v in unit.items() if k != "directo"}
    parc["directo"] = sum((parc[k] for k in DIRECTOS), Decimal(0))
    return unitarios, {k: _t(v, decimales) for k, v in parc.items()}


def sumar(acumulado: dict[str, Decimal], parciales: Optional[dict]) -> None:
    """Suma los parciales de un ítem a los de su módulo (o proyecto). Una clave sin ningún valor no aparece en el resultado."""
    for k, v in (parciales or {}).items():
        acumulado[k] = acumulado.get(k, Decimal(0)) + Decimal(v)
