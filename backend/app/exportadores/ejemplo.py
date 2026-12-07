"""Proyecto de ejemplo para la vista previa del diseño de los formularios (no se guarda en ninguna parte)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS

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


def cronograma_ejemplo() -> tuple[dict, dict]:
    """(proyecto, cronograma) de muestra para la vista previa del diseño del cronograma: 3 módulos y 11 actividades, ~7 semanas."""
    from ..schemas import CronogramaIn
    from ..services.cronograma import calcular_cronograma

    n = [0]

    def item(desc: str, horas: str):
        n[0] += 1
        return NS(id=n[0], numero=n[0], descripcion=desc, cantidad=Decimal(1), datos_tecnicos=[],
                  apu=NS(lineas=[NS(tipo="mano_obra", cantidad=Decimal(horas), unidad="h")]))

    modulos = [
        NS(id=1, codigo="M01", nombre="OBRAS PRELIMINARES", items=[item("LIMPIEZA Y RETIRO DE ESCOMBROS", "24"), item("REPLANTEO Y TRAZADO", "16")]),
        NS(id=2, codigo="M02", nombre="OBRA GRUESA", items=[item("EXCAVACIÓN MANUAL", "80"), item("CIMIENTOS DE HORMIGÓN CICLÓPEO", "120"),
                                                        item("MURO DE LADRILLO 6 HUECOS", "160"), item("LOSA DE HORMIGÓN ARMADO", "140")]),
        NS(id=3, codigo="M03", nombre="ACABADOS", items=[item("REVOQUE INTERIOR DE YESO", "110"), item("CONTRAPISO", "70"),
                                                       item("PINTURA LATEX", "90"), item("INSTALACIÓN ELÉCTRICA", "60")]),
    ]
    nombre = "Vivienda unifamiliar (ejemplo)"
    crono = calcular_cronograma(NS(modulos=modulos, nombre=nombre, entidad=""), CronogramaIn(
        fecha_inicio=date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7), personas_por_defecto=2))
    return {"nombre": nombre, "entidad": ""}, crono.model_dump(mode="json")
