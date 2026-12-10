"""Lo que dicen las BIBLIOTECAS DEL USUARIO sobre un rendimiento: mínimo, mediana y máximo de sus propios APU, con las muestras a la vista.

Es el dato más cercano a la práctica local: se muestra junto a cada valor de referencia de otros países para que la persona compare. Solo
lee (no escribe nada) y solo mira APU de bibliotecas, no los de los proyectos. Los APU se buscan por palabras del nombre y se pide que la
unidad del APU coincida; cada línea se pasa a la unidad pedida (bolsas a kg, galones a litros...) y, si no hay equivalencia, se descarta
y se cuenta como descartada: nunca se inventa una conversión.
"""
from __future__ import annotations

import math
import re
import unicodedata
from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Apu, ApuLinea, Biblioteca
from ..matching.estimacion import mediana_rango, normalizar_unidad

D = Decimal
_ALIAS = {
    "bolsa": "bolsa", "bolsas": "bolsa", "bls": "bolsa", "bol": "bolsa", "saco": "bolsa", "sacos": "bolsa",
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "t": "ton", "ton": "ton", "tn": "ton",
    "m3": "m3", "l": "l", "lt": "l", "lts": "l", "litro": "l", "litros": "l", "gal": "gal", "gl": "gal", "galon": "gal", "galones": "gal",
    "pza": "pza", "pz": "pza", "pieza": "pza", "piezas": "pza", "u": "pza", "un": "pza", "und": "pza", "unidad": "pza",
    "pt": "pt", "p2": "pt", "pie2": "pt", "pies": "pt", "pietablar": "pt", "pietabla": "pt", "h": "h", "hr": "h", "hrs": "h", "hora": "h", "horas": "h", "m": "m", "m2": "m2",
}
_DIMENSION = {"kg": "masa", "ton": "masa", "bolsa": "masa", "m3": "volumen", "l": "volumen", "gal": "volumen",
              "pt": "volumen", "pza": "cuenta", "h": "tiempo", "m": "longitud", "m2": "superficie"}
_PALABRAS_VACIAS = {"de", "del", "la", "las", "el", "los", "con", "para", "por", "en", "y", "e", "sin", "tipo", "incluye", "incluido"}


def plano(t: Optional[str]) -> str:
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def canonica(unidad: Optional[str]) -> Optional[str]:
    u = normalizar_unidad(unidad)
    return _ALIAS.get(u, _ALIAS.get(plano(unidad).replace(".", "").replace(" ", ""), None))


def convertir(cantidad: Decimal, de: Optional[str], a: Optional[str], kg_bolsa: Decimal = D(50)) -> Optional[Decimal]:
    """Pasa `cantidad` de la unidad `de` a la unidad `a`; None si no son equivalentes."""
    d, t = canonica(de), canonica(a)
    if d is None or t is None:
        return None
    if d == t:
        return cantidad
    if _DIMENSION[d] != _DIMENSION[t]:
        return None
    if _DIMENSION[d] == "masa":
        a_kg = {"kg": D(1), "ton": D(1000), "bolsa": Decimal(kg_bolsa)}
        return cantidad * a_kg[d] / a_kg[t]
    if _DIMENSION[d] == "volumen":
        a_l = {"l": D(1), "gal": D("3.785411784"), "m3": D(1000), "pt": D("2.359737")}
        return cantidad * a_l[d] / a_l[t]
    return None


def _limpio(v: Decimal) -> str:
    """90.000000 → 90; 0.189270 → 0.18927."""
    return format(Decimal(v).normalize(), "f")


def _estadistica(valores: list, muestras: list, descartadas: int, unidad: str, nota: str = "") -> dict:
    if not valores:
        return {"n": 0, "minimo": None, "mediana": None, "maximo": None, "unidad": unidad, "muestras": [], "descartadas": descartadas, "nota": nota}
    med, lo, hi = mediana_rango(valores)
    muestras = sorted(muestras, key=lambda m: m["valor_num"])
    return {"n": len(valores), "minimo": _limpio(lo), "mediana": _limpio(med), "maximo": _limpio(hi), "unidad": unidad, "descartadas": descartadas, "nota": nota,
            "muestras": [{"apu": m["apu"], "biblioteca": m["biblioteca"], "valor": _limpio(m["valor_num"])} for m in muestras[:10]]}


def consultar(db: Session, *, apu_palabras: Sequence[str], apu_requiere: Sequence[str] = (), apu_excluye: Sequence[str] = (), unidad_apu: Optional[str] = None,
              recurso_palabras: Sequence[str], tipo: Optional[str] = None, unidad_resultado: str, kg_bolsa: Decimal = D(50), min_palabras: int = 1,
              nota: str = "") -> dict:
    """Valor del recurso por unidad del APU en las bibliotecas. `apu_palabras`: el nombre debe contener al menos `min_palabras` de ellas."""
    palabras = [plano(p) for p in apu_palabras]
    requiere = [plano(p) for p in apu_requiere]
    excluye = [plano(p) for p in apu_excluye]
    recursos = [plano(p) for p in recurso_palabras]
    ua = canonica(unidad_apu) if unidad_apu else None
    candidatos = []
    filas = db.execute(select(Apu.id, Apu.nombre, Apu.unidad, Biblioteca.nombre).join(Biblioteca, Apu.biblioteca_id == Biblioteca.id)
                       .where(Apu.biblioteca_id.is_not(None))).all()
    for apu_id, nombre, unidad, bib in filas:
        n = plano(nombre)
        if sum(1 for p in palabras if p in n) < min_palabras or (requiere and not any(p in n for p in requiere)) or any(p in n for p in excluye):
            continue
        if ua and canonica(unidad) != ua:
            continue
        candidatos.append((apu_id, nombre, bib))
    valores, muestras, descartadas = [], [], 0
    if candidatos:
        ids = [c[0] for c in candidatos]
        lineas = db.execute(select(ApuLinea.apu_id, ApuLinea.tipo, ApuLinea.descripcion, ApuLinea.unidad, ApuLinea.cantidad)
                            .where(ApuLinea.apu_id.in_(ids), ApuLinea.cantidad.is_not(None))).all()
        por_apu: dict[int, list] = {}
        for apu_id, tp, desc, un, cant in lineas:
            if cant is None or cant <= 0 or (tipo and tp != tipo) or not any(p in plano(desc) for p in recursos):
                continue
            por_apu.setdefault(apu_id, []).append((un, Decimal(cant)))
        for apu_id, nombre, bib in candidatos:
            total, ok = D(0), False
            for un, cant in por_apu.get(apu_id, []):
                v = convertir(cant, un, unidad_resultado, kg_bolsa)
                if v is None:
                    descartadas += 1
                    continue
                total += v
                ok = True
            if ok:
                valores.append(total)
                muestras.append({"apu": nombre, "biblioteca": bib, "valor_num": total})
    return _estadistica(valores, muestras, descartadas, unidad_resultado, nota)


# ---- consultas predefinidas que usan las calculadoras ----------------------------------------------------------------------------------
_ELEMENTOS_ACERO = {"zapata": ["zapata", "cimentac", "fundac", "plinto"], "columna": ["columna", "pilar"], "viga": ["viga"], "losa": ["losa", "forjado", "entrepiso"], "muro": ["muro", "pared"]}
_HORMIGON = ["hormig", "concreto", "h°", "hº", "h.a", "ha "]
CONSULTAS: dict[str, dict] = {
    **{f"acero_{el}": dict(apu_palabras=pal, apu_requiere=_HORMIGON, apu_excluye=["ciclop", "pobre", "simple", "h°c°", "hºcº", "h°s°", "hºsº"], unidad_apu="m3",
                           recurso_palabras=["fierro", "acero", "barra", "corrug", "armadura"], tipo="material", unidad_resultado="kg",
                           nota=f"kg de acero por m³ en APU de hormigón de {el} de tus bibliotecas")
       for el, pal in _ELEMENTOS_ACERO.items()},
    "cemento_hormigon": dict(apu_palabras=["hormig", "concreto", "h°", "hº"], apu_excluye=["ciclop", "premezcl", "h°c°", "hºcº"], unidad_apu="m3", recurso_palabras=["cemento"], tipo="material",
                             unidad_resultado="kg", nota="kg de cemento por m³ en APU de hormigón de tus bibliotecas"),
    "cemento_mortero": dict(apu_palabras=["mortero", "revoque", "enlucido", "revest"], unidad_apu="m3", recurso_palabras=["cemento"], tipo="material",
                            unidad_resultado="kg", nota="kg de cemento por m³ en APU de mortero de tus bibliotecas"),
    "pintura_litros": dict(apu_palabras=["pintura", "latex", "barniz", "esmalte", "impermeabil"], unidad_apu="m2", recurso_palabras=["pintura", "latex", "barniz", "esmalte", "impermeabil"],
                           tipo="material", unidad_resultado="l", nota="litros de pintura por m² en APU de pintura de tus bibliotecas"),
    "ladrillos_muro": dict(apu_palabras=["muro", "ladrillo", "mamposter", "tabique"], unidad_apu="m2", recurso_palabras=["ladrillo", "bloque"], tipo="material",
                           unidad_resultado="pza", nota="ladrillos por m² en APU de muros de tus bibliotecas"),
    "encofrado_madera": dict(apu_palabras=["encofrado", "molde"], unidad_apu="m2", recurso_palabras=["madera", "tabla", "tablon", "cuarton"], tipo="material",
                             unidad_resultado="m3", nota="m³ de madera por m² en APU de encofrado de tus bibliotecas"),
}


def consulta_predefinida(db: Session, nombre: str, kg_bolsa: Decimal = D(50)) -> dict:
    if nombre not in CONSULTAS:
        raise ValueError(f"Consulta desconocida: {nombre}.")
    c = dict(CONSULTAS[nombre])
    return consultar(db, kg_bolsa=kg_bolsa, **c)


def similares(db: Session, *, descripcion: str, unidad: str, tipo: str = "mano_obra", unidad_resultado: str = "h") -> dict:
    """Horas (u otra magnitud) por unidad en los APU de las bibliotecas CUYO NOMBRE SE PARECE al del ítem y que usan la misma unidad.
    Se piden al menos la mitad de las palabras significativas del nombre (mínimo una). Suma todas las líneas del tipo pedido de cada APU."""
    palabras = [w for w in re.findall(r"[a-z]{4,}", plano(descripcion)) if w not in _PALABRAS_VACIAS]
    if not palabras:
        return _estadistica([], [], 0, unidad_resultado, "El nombre del ítem no tiene palabras para comparar.")
    necesarias = max(1, math.ceil(len(set(palabras)) / 2))
    ua = canonica(unidad)
    candidatos = []
    for apu_id, nombre, un, bib in db.execute(select(Apu.id, Apu.nombre, Apu.unidad, Biblioteca.nombre).join(Biblioteca, Apu.biblioteca_id == Biblioteca.id)
                                              .where(Apu.biblioteca_id.is_not(None))).all():
        n = plano(nombre)
        if ua and canonica(un) != ua:
            continue
        if sum(1 for w in set(palabras) if w in n) >= necesarias:
            candidatos.append((apu_id, nombre, bib))
    valores, muestras, descartadas = [], [], 0
    if candidatos:
        lineas = db.execute(select(ApuLinea.apu_id, ApuLinea.unidad, ApuLinea.cantidad).where(
            ApuLinea.apu_id.in_([c[0] for c in candidatos]), ApuLinea.tipo == tipo, ApuLinea.cantidad.is_not(None))).all()
        suma: dict[int, Decimal] = {}
        for apu_id, un, cant in lineas:
            if cant is None or cant <= 0:
                continue
            v = convertir(Decimal(cant), un, unidad_resultado)
            if v is None:
                descartadas += 1
                continue
            suma[apu_id] = suma.get(apu_id, D(0)) + v
        for apu_id, nombre, bib in candidatos:
            if apu_id in suma:
                valores.append(suma[apu_id])
                muestras.append({"apu": nombre, "biblioteca": bib, "valor_num": suma[apu_id]})
    return _estadistica(valores, muestras, descartadas, unidad_resultado, f"APU de tus bibliotecas parecidos a «{descripcion}» y con la misma unidad")
