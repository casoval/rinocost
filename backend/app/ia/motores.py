"""Conecta al agente con los motores que la app ya tiene: emparejador de APU, búsqueda de recursos, calculadoras y ajuste.

La IA elige qué consultar y explica; los números los calcula el mismo código de las pantallas. Ninguna función de aquí guarda nada.
"""
from decimal import Decimal
from types import SimpleNamespace
from typing import Optional

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from ..db.models import Item, Modulo
from ..matching.estimacion import normalizar_unidad
from ..services import apu as apu_srv, busqueda, equivalencias as equivalencias_srv

CALCULADORAS = ("mezcla", "cobertura", "piezas", "muro", "lineal", "acero_cuantia", "acero_planilla")


def _txt(v) -> Optional[str]:
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def candidatos_de_items(db, proyecto_id: int, desde: int, limite: int) -> dict:
    """Ítems sin APU y sin precio, con sus mejores candidatos según el emparejador (unidad, equivalencias y completitud)."""
    q = (select(Item).join(Modulo, Item.modulo_id == Modulo.id)
         .where(Modulo.proyecto_id == proyecto_id, Item.apu_id.is_(None), Item.precio_unitario.is_(None))
         .order_by(Modulo.orden, Item.orden))
    items = db.scalars(q).all()
    filas = []
    for it in items[desde:desde + limite]:
        cands = apu_srv.candidatos_para_item(db, it, maximo=3)
        filas.append(dict(item_id=it.id, numero=it.numero, descripcion=it.descripcion[:150], unidad=it.unidad, candidatos=[
            dict(apu_id=c.apu_id, nombre=c.nombre[:150], unidad=c.unidad_normalizada, confianza=c.confianza,
                 compatible_unidad=c.compatible_unidad, completitud=round(c.completitud, 2)) for c in cands]))
    fin = desde + len(filas)
    return {"total": len(items), "hay_mas": fin < len(items), "siguiente_desde": fin if fin < len(items) else None, "items": filas}


def recursos_de_biblioteca(db, texto: str, tipo: Optional[str], item: Optional[Item], limite: int) -> list[dict]:
    """La búsqueda de la pantalla (tolera tildes y variantes). Con un ítem, trae además la cantidad típica para su unidad."""
    ref = item if item is not None else SimpleNamespace(apu=None, unidad="", unidad_normalizada="")
    filas = busqueda.buscar_recursos(db, ref, texto, tipo, limite=limite)
    return [dict(recurso_id=r.recurso_id, nombre=r.nombre[:150], tipo=r.tipo, unidad=r.unidad, precio_referencia=None if r.precio is None else f"{Decimal(r.precio):.4f}", biblioteca=r.biblioteca,
                 cantidad_tipica=r.cantidad_tipica, cantidad_minima=r.cantidad_minima, cantidad_maxima=r.cantidad_maxima, muestras=r.muestras) for r in filas]


def precios_sugeridos(db, proyecto, desde: int, limite: int) -> dict:
    """Recursos sin precio o con varios, con la línea de la biblioteca que la app usaría para unificarlos."""
    pendientes = [r for r in apu_srv.recursos_del_proyecto(proyecto) if r.estado in ("sin_precio", "varios")]
    cat = apu_srv._catalogo(db, None)
    equivalencias = equivalencias_srv.indice(db)
    filas = []
    for r in pendientes[desde:desde + limite]:
        c = apu_srv._canonico_del_catalogo(r.nombre, r.tipo, cat, equivalencias)
        fila = dict(clave=r.clave, nombre=r.nombre[:120], unidad=r.unidad, estado=r.estado, sugerencia=None)
        if c is not None and c[0].precio is not None:
            rec, clase, nota = c
            fila["sugerencia"] = dict(recurso_id=rec.id, nombre=rec.nombre[:120], unidad=rec.unidad, precio=_txt(rec.precio), biblioteca=rec.biblioteca,
                                      coincidencia=clase, nota=(nota or "")[:200],
                                      misma_unidad=normalizar_unidad(rec.unidad) == normalizar_unidad(r.unidad))
        filas.append(fila)
    fin = desde + len(filas)
    return {"total": len(pendientes), "hay_mas": fin < len(pendientes), "siguiente_desde": fin if fin < len(pendientes) else None, "recursos": filas}


def calcular(calculadora: str, datos: dict) -> dict:
    """Ejecuta una calculadora de la app (las mismas funciones de la API). Lanza ValueError con un mensaje claro."""
    from ..api import rendimientos as r  # aquí para no cargar la capa web al importar el agente

    if calculadora not in CALCULADORAS:
        raise ValueError(f"Calculadora desconocida. Usa una de: {', '.join(CALCULADORAS)}.")
    if not isinstance(datos, dict):
        raise ValueError("«datos» debe ser un objeto.")
    modelo, fn = {"mezcla": (r.MezclaIn, r.mezcla), "cobertura": (r.CoberturaIn, r.cobertura), "piezas": (r.PiezasIn, r.piezas),
                  "muro": (r.MuroIn, r.muro), "lineal": (r.LinealIn, r.lineal), "acero_cuantia": (r.CuantiaIn, r.desde_cuantia),
                  "acero_planilla": (r.PlanillaIn, r.planilla)}[calculadora]
    sobran = [k for k in datos if k not in modelo.model_fields]
    if sobran:
        raise ValueError(f"Datos no reconocidos: {', '.join(map(str, sobran))}. Se admiten: {', '.join(modelo.model_fields)}.")
    datos = {k: v for k, v in datos.items() if k != "origenes"}  # el origen de cada dato no lo decide la IA
    try:
        return fn(modelo(**datos))
    except ValidationError as e:
        raise ValueError("Datos no válidos: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:4])) from None
    except HTTPException as e:
        raise ValueError(str(e.detail)) from None


def cantidad_para_linea(calculo: dict, unidad_linea: str, item: Optional[Item] = None) -> dict:
    """La cantidad que la calculadora da para una línea de APU, con su origen, fórmula y (si usó supuestos) su rango."""
    if not isinstance(calculo, dict):
        raise ValueError("«calculo» debe ser {calculadora, datos, resultado}.")
    nombre, datos = calculo.get("calculadora"), calculo.get("datos")
    if item is not None and isinstance(datos, dict):  # la unidad y la cantidad del ítem salen del presupuesto, no de la IA
        if nombre in ("mezcla", "cobertura", "acero_cuantia", "acero_planilla"):
            datos = {**datos, "unidad_item": item.unidad}
        if nombre == "acero_planilla":
            datos = {**datos, "cantidad_item": None if item.cantidad is None else str(item.cantidad)}
    res = calcular(nombre, datos)
    u = normalizar_unidad(unidad_linea)
    if "lineas" not in res:  # acero: una sola cantidad, en kg
        if u != "kg":
            raise ValueError(f"El acero se calcula en kg y la línea está en «{unidad_linea}».")
        p = res.get("propuesta") if nombre == "acero_planilla" else res
        if not p:
            raise ValueError("La planilla no dio una cantidad por unidad del ítem.")
        return _estimado(p["cantidad"], p["cantidad"], p["cantidad"], p["formula"])
    claves = [x["clave"] for x in res["lineas"]]
    linea = next((x for x in res["lineas"] if x["clave"] == calculo.get("resultado")), None)
    if linea is None:
        raise ValueError(f"«resultado» debe ser una de: {', '.join(claves)}.")
    unidad = next((k for k in linea["valores"] if normalizar_unidad(k) == u), None)
    if unidad is None:
        raise ValueError(f"La calculadora da {', '.join(linea['valores'])} y la línea está en «{unidad_linea}».")
    cant = linea["valores"][unidad]
    minimo, maximo = linea["rango"][unidad] if linea["rango"] else (cant, cant)
    return _estimado(cant, minimo, maximo, linea["formula"])


def _estimado(cantidad: str, minimo: str, maximo: str, formula: str) -> dict:
    """Los datos de entrada los eligió la IA: queda como estimación hasta que la persona la confirme."""
    return dict(cantidad=cantidad, origen="referencial", formula=formula,
                estimacion=dict(minimo=minimo, maximo=maximo, nota="Calculadora con datos elegidos por la IA: revísalos"))
