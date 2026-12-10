"""Lector de modelos IFC: elementos constructivos y las cantidades que el archivo trae.

Qué hace y qué NO hace (a propósito):
  * Lee las cantidades que el IFC ya declara (IfcElementQuantity: Qto_WallBaseQuantities, BaseQuantities, etc.) y las pasa a
    unidades SI (m, m², m³, kg, u) según las unidades del propio archivo. Cada cantidad guarda su conjunto de origen.
  * NO calcula cantidades desde la geometría ni inventa las que faltan: un elemento sin cantidades se reporta como aviso.
    (Si el modelo se exportó sin «Base Quantities», lo verás en los avisos y se podrá decidir qué hacer.)
  * Nunca corrige en silencio: todo lo dudoso (unidades propias, elementos sin nivel, tipos genéricos) queda en `avisos`.
Los valores se redondean con Decimal (4 decimales, half-up), igual que el resto de la app.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .ifc_comun import construir_avisos, redondear

# clase de cantidad del IFC -> (campo con el valor, tipo, unidad SI, tipo de unidad del IFC)
_CANTIDADES = {
    "IfcQuantityLength": ("LengthValue", "longitud", "m", "LENGTHUNIT"),
    "IfcQuantityArea": ("AreaValue", "area", "m2", "AREAUNIT"),
    "IfcQuantityVolume": ("VolumeValue", "volumen", "m3", "VOLUMEUNIT"),
    "IfcQuantityWeight": ("WeightValue", "peso", "kg", "MASSUNIT"),
    "IfcQuantityCount": ("CountValue", "conteo", "u", None),
}
# Elementos que no son «obra» a cuantificar: huecos (ya descontados en las cantidades netas) y elementos virtuales.
_EXCLUIDAS = ("IfcOpeningElement", "IfcVirtualElement")


class IfcError(Exception):
    """El archivo no se pudo leer como IFC."""


@dataclass
class CantidadIfc:
    conjunto: str
    nombre: str
    tipo: str  # longitud | area | volumen | peso | conteo
    valor: float
    unidad: str

    def a_dict(self) -> dict:
        return {"conjunto": self.conjunto, "nombre": self.nombre, "tipo": self.tipo, "valor": self.valor, "unidad": self.unidad}


@dataclass
class ElementoIfc:
    global_id: str
    clase: str
    nombre: Optional[str]
    tipo: Optional[str]
    nivel: Optional[str]
    materiales: list[str]
    cantidades: list[CantidadIfc]


@dataclass
class ResultadoIfc:
    esquema: str
    unidad_longitud: str
    elementos: list[ElementoIfc] = field(default_factory=list)
    avisos: list[dict] = field(default_factory=list)  # {nivel: error|advertencia|informacion, mensaje, cantidad?}


def _escalas_proyecto(ifc) -> dict[str, Decimal]:
    """Factor de cada unidad del proyecto a SI. Si el proyecto no declara área o volumen, se deriva de la longitud
    (m² = L², m³ = L³): así lo interpreta cualquier programa y se avisa abajo."""
    import ifcopenshell.util.unit as unidades

    esc = {u: Decimal(str(unidades.calculate_unit_scale(ifc, u))) for u in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "MASSUNIT")}
    declaradas = set()
    proyecto = ifc.by_type("IfcProject")
    if proyecto and proyecto[0].UnitsInContext:
        declaradas = {getattr(u, "UnitType", None) for u in proyecto[0].UnitsInContext.Units}
    # IfcOpenShell expresa la masa respecto al GRAMO (kilogramo = 1000, gramo = 1); la app guarda kg. Sin unidad de masa declarada
    # se asume kg (como cualquier programa).
    esc["MASSUNIT"] = esc["MASSUNIT"] / Decimal(1000) if "MASSUNIT" in declaradas else Decimal(1)
    L = esc["LENGTHUNIT"]
    if "AREAUNIT" not in declaradas:
        esc["AREAUNIT"] = L ** 2
    if "VOLUMEUNIT" not in declaradas:
        esc["VOLUMEUNIT"] = L ** 3
    return esc


def _nombre_unidad_longitud(ifc) -> str:
    import ifcopenshell.util.unit as unidades

    try:
        u = unidades.get_project_unit(ifc, "LENGTHUNIT")
        return unidades.get_full_unit_name(u) if u else "METRE"
    except Exception:  # noqa: BLE001  (solo informativo)
        return "METRE"


def _nivel(elemento) -> Optional[str]:
    import ifcopenshell.util.element as util

    try:
        piso = util.get_container(elemento, ifc_class="IfcBuildingStorey")
        if piso is None:
            piso = util.get_container(elemento)
    except Exception:  # noqa: BLE001
        piso = None
    return (piso.Name or piso.LongName) if piso is not None and (piso.Name or getattr(piso, "LongName", None)) else None


def _tipo(elemento) -> Optional[str]:
    import ifcopenshell.util.element as util

    try:
        t = util.get_type(elemento)
    except Exception:  # noqa: BLE001
        t = None
    if t is not None and t.Name:
        return t.Name
    return getattr(elemento, "ObjectType", None) or None


def _materiales(elemento) -> list[str]:
    import ifcopenshell.util.element as util

    try:
        mats = util.get_materials(elemento)
    except Exception:  # noqa: BLE001
        return []
    vistos: list[str] = []
    for m in mats:
        n = getattr(m, "Name", None)
        if n and n not in vistos:
            vistos.append(n)
    return vistos


def _cantidades(elemento, esc: dict[str, Decimal], contadores: Counter) -> list[CantidadIfc]:
    import ifcopenshell.util.unit as unidades

    salida: list[CantidadIfc] = []
    for rel in getattr(elemento, "IsDefinedBy", None) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        conjunto = rel.RelatingPropertyDefinition
        if conjunto is None or not conjunto.is_a("IfcElementQuantity"):
            continue
        for q in conjunto.Quantities or []:
            info = _CANTIDADES.get(q.is_a())
            if info is None:
                continue  # IfcQuantityTime, IfcPhysicalComplexQuantity…: no son cómputo de obra
            campo, tipo, unidad, tipo_unidad = info
            bruto = getattr(q, campo, None)
            if bruto is None:
                continue
            valor = Decimal(str(bruto))
            if tipo_unidad is not None:
                propia = getattr(q, "Unit", None)
                if propia is not None:
                    contadores["unidad_propia"] += 1
                    factor = Decimal(str(unidades.get_unit_scale(propia)))
                    if tipo_unidad == "MASSUNIT":
                        factor /= Decimal(1000)  # misma razón que en _escalas_proyecto (la escala viene respecto al gramo)
                else:
                    factor = esc[tipo_unidad]
                valor *= factor
            salida.append(CantidadIfc(conjunto.Name or "(sin nombre)", q.Name or "(sin nombre)", tipo, redondear(valor), unidad))
    return salida


def leer_ifc(ruta: str | Path) -> ResultadoIfc:
    """Lee un IFC desde disco. Lanza IfcError si no es un IFC válido."""
    try:
        import ifcopenshell
    except ImportError as e:  # pragma: no cover
        raise IfcError("Falta la librería ifcopenshell (pip install ifcopenshell).") from e
    try:
        ifc = ifcopenshell.open(str(ruta))
    except Exception as e:  # noqa: BLE001
        raise IfcError(f"No se pudo leer el archivo como IFC: {e}") from e

    res = ResultadoIfc(esquema=ifc.schema_identifier, unidad_longitud=_nombre_unidad_longitud(ifc))
    esc = _escalas_proyecto(ifc)
    contadores: Counter = Counter()
    sin_cantidades: Counter = Counter()
    sin_nivel = 0
    vistos: set[str] = set()
    repetidos = 0

    for e in ifc.by_type("IfcElement"):
        if any(e.is_a(x) for x in _EXCLUIDAS):
            continue
        if e.GlobalId in vistos:
            repetidos += 1
            continue
        vistos.add(e.GlobalId)
        cants = _cantidades(e, esc, contadores)
        nivel = _nivel(e)
        if not cants:
            sin_cantidades[e.is_a()] += 1
        if nivel is None:
            sin_nivel += 1
        res.elementos.append(ElementoIfc(e.GlobalId, e.is_a(), e.Name, _tipo(e), nivel, _materiales(e), cants))

    res.avisos = construir_avisos(len(res.elementos), sin_cantidades, sin_nivel, repetidos, contadores["unidad_propia"])
    return res
