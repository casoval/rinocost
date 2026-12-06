"""Proyecto de ejemplo para la vista previa del diseño de los formularios (no se guarda en ninguna parte)."""
from __future__ import annotations

from ..costos import obtener_predefinido


def _l(tipo: str, desc: str, unidad: str, cant: str, precio: str) -> dict:
    return {"tipo": tipo, "descripcion": desc, "unidad": unidad, "cantidad": cant, "precio_unitario": precio}


def proyecto_ejemplo() -> dict:
    """Misma forma que la salida JSON de un proyecto: dos módulos, tres ítems con análisis y uno sin precio."""
    contrapiso = {"lineas": [_l("material", "Cemento portland", "kg", "7.5", "1.3"), _l("material", "Arena fina", "m3", "0.05", "120"),
                             _l("mano_obra", "Albañil", "h", "0.8", "18"), _l("mano_obra", "Peón", "h", "0.8", "12"),
                             _l("equipo", "Mezcladora", "h", "0.1", "35")]}
    muro = {"lineas": [_l("material", "Ladrillo 6 huecos", "pza", "40", "1.1"), _l("material", "Cemento portland", "kg", "6", "1.3"),
                       _l("mano_obra", "Albañil", "h", "1.2", "18"), _l("mano_obra", "Peón", "h", "1.2", "12")]}
    items = [
        {"id": 1, "numero": 1, "descripcion": "CONTRAPISO DE HORMIGÓN POBRE E=8 CM", "unidad": "m²", "cantidad": "120.0000",
         "cantidad_texto": "120,00", "precio_unitario": "74.83", "total": "8979.60", "apu": contrapiso},
        {"id": 2, "numero": 2, "descripcion": "MURO DE LADRILLO 6 HUECOS E=12 CM", "unidad": "m²", "cantidad": "85.5000",
         "cantidad_texto": "85,50", "precio_unitario": "98.40", "total": "8413.20", "apu": muro},
        {"id": 3, "numero": 3, "descripcion": "REVOQUE INTERIOR DE YESO", "unidad": "m²", "cantidad": "170", "cantidad_texto": "170,00",
         "precio_unitario": None, "total": None, "apu": None},
    ]
    return {"nombre": "Vivienda unifamiliar (ejemplo)", "total": "17392.80",
            "modelo_costos": obtener_predefinido("bolivia_b2").a_dict(),
            "modulos": [{"id": 1, "codigo": "M01", "nombre": "OBRA GRUESA", "items": items[:2]},
                        {"id": 2, "codigo": "M02", "nombre": "ACABADOS", "items": items[2:]}]}
