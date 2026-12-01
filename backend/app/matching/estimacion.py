"""Estimación de lo que falta en una línea de APU (cantidad o precio), SOLO para el modo automático.

Regla del modo automático: nada queda vacío, pero ningún dato estimado se hace pasar por real. Cada estimación lleva su clase
(que el semáforo traduce a color), el rango de donde salió, cuántas muestras tuvo y una nota que explica el cálculo.

Cantidad, de más a menos confiable:
  1. Mediana de ESE recurso en los APU de tu biblioteca con la misma unidad que el ítem        -> estimada (naranja)
  2. Mediana de ese recurso en APU con otra unidad                                              -> por_defecto (rojo)
  3. Mediana de recursos del mismo tipo y unidad (sin datos del recurso)                        -> por_defecto (rojo)
Precio, de más a menos confiable:
  1. Mediana del precio de ESE recurso en las líneas de tus APU                                 -> supuesta (amarillo)
  2. Mediana de los precios del catálogo para recursos del mismo tipo y unidad                  -> por_defecto (rojo)
Si no hay ninguna muestra (biblioteca vacía) no se inventa nada: la línea sigue pendiente.
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Mapping, Optional, Sequence

from .motor import RecursoRef, buscar_recurso
from .texto import preparar

_SEIS, _CUATRO = Decimal("0.000001"), Decimal("0.0001")
_ALIAS = {"hr": "h", "hrs": "h", "hora": "h", "horas": "h", "m²": "m2", "m³": "m3", "mt": "m", "ml": "m", "mts": "m"}


def clave_de_recurso(tipo: str, nombre: str) -> str:
    """Identifica «el mismo recurso» (Albañil = albañil = ALBAÑIL) para recordar lo que la persona confirma."""
    return f"{tipo}|{' '.join(preparar(nombre).tokens) or (nombre or '').strip().lower()}"


def normalizar_unidad(unidad: Optional[str]) -> str:
    t = unicodedata.normalize("NFD", (unidad or "").strip().lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn" or c in "\u00b2\u00b3").replace(".", "").replace(" ", "")
    return _ALIAS.get(t, t)


@dataclass(frozen=True)
class MuestraLinea:
    """Una línea de un APU de la biblioteca: de ahí salen las medianas."""
    tipo: str
    recurso_id: Optional[int]
    unidad: str
    cantidad: Optional[Decimal]
    precio: Optional[Decimal]
    unidad_apu: str  # unidad (normalizada) del APU al que pertenece, o sea, del ítem que cuesta


@dataclass(frozen=True)
class DatoEstimado:
    valor: Decimal
    clase: str  # supuesta | estimada | por_defecto
    minimo: Decimal
    maximo: Decimal
    n: int
    nota: str

    def a_dict(self) -> dict:
        return {"clase": self.clase, "minimo": str(self.minimo), "maximo": str(self.maximo), "n": self.n, "nota": self.nota}


def _mediana(valores: Sequence[Decimal], escala: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    ordenados = sorted(valores)
    m = Decimal(str(median(ordenados))) if len(ordenados) % 2 else (ordenados[len(ordenados) // 2 - 1] + ordenados[len(ordenados) // 2]) / 2
    q = lambda v: Decimal(v).quantize(escala, rounding=ROUND_HALF_UP)  # noqa: E731
    return q(m), q(ordenados[0]), q(ordenados[-1])


def mediana_rango(valores: Sequence[Decimal], escala: Decimal = _SEIS) -> tuple[Decimal, Decimal, Decimal]:
    """(mediana, mínimo, máximo) de una lista no vacía de valores."""
    return _mediana(valores, escala)


def _fmt(v: Decimal) -> str:
    return format(v.normalize(), "f").replace(".", ",")


class Estimador:
    """Estima cantidades y precios a partir de las bibliotecas del usuario. No toca la base: recibe sus datos ya leídos."""

    def __init__(self, catalogo: Sequence, muestras: Sequence[MuestraLinea],
                 equivalencias: Optional[Mapping[tuple[str, str], frozenset[str]]] = None,
                 confirmaciones: Optional[Mapping[tuple[str, str, str], Decimal]] = None, solo_confirmado: bool = False) -> None:
        # confirmaciones: (dato, clave del recurso, contexto) -> valor que la persona confirmó. Con `solo_confirmado` (modos semi
        # y manual) el estimador NO estima: solo devuelve lo que la persona ya confirmó antes.
        self._conf = dict(confirmaciones or {})
        self.solo_confirmado = solo_confirmado
        self._cat = list(catalogo)
        self._cat_refs = [RecursoRef(i, c.tipo, c.nombre) for i, c in enumerate(self._cat)]
        self._equiv = equivalencias
        self._cant_rid: dict[int, list[tuple[Decimal, str]]] = {}
        self._cant_tipo: dict[tuple[str, str], list[tuple[Decimal, str]]] = {}
        self._precio_rid: dict[int, list[Decimal]] = {}
        self._precio_tipo: dict[tuple[str, str], list[Decimal]] = {}
        for m in muestras:
            u = normalizar_unidad(m.unidad)
            ua = normalizar_unidad(m.unidad_apu)
            if m.cantidad is not None and m.cantidad > 0:
                if m.recurso_id is not None:
                    self._cant_rid.setdefault(m.recurso_id, []).append((m.cantidad, ua))
                self._cant_tipo.setdefault((m.tipo, u), []).append((m.cantidad, ua))
            if m.precio is not None and m.precio > 0 and m.recurso_id is not None:
                self._precio_rid.setdefault(m.recurso_id, []).append(m.precio)
        for c in self._cat:
            if c.precio is not None and c.precio > 0:
                self._precio_tipo.setdefault((c.tipo, normalizar_unidad(c.unidad)), []).append(c.precio)

    @property
    def vacio(self) -> bool:
        return not (self._cant_tipo or self._precio_tipo)

    def _recurso(self, tipo: str, nombre: str):
        m = buscar_recurso(nombre, tipo, self._cat_refs, self._equiv)
        return self._cat[m.ref.clave] if m else None

    def _id(self, tipo: str, nombre: str, recurso_id: Optional[int]) -> Optional[int]:
        if recurso_id is not None:
            return recurso_id
        c = self._recurso(tipo, nombre)
        return c.id if c else None

    def unidad_de(self, tipo: str, nombre: str) -> str:
        """Unidad del catálogo para ese recurso, si la biblioteca lo conoce."""
        c = self._recurso(tipo, nombre)
        return c.unidad if c else ""

    def cantidad(self, tipo: str, nombre: str, recurso_id: Optional[int], unidad_linea: str, unidad_item: str,
                 clave_item: str = "") -> Optional[DatoEstimado]:
        c = self._conf.get(("cantidad", clave_de_recurso(tipo, nombre), clave_item)) if clave_item else None
        if c is not None:
            return DatoEstimado(c, "exacta", c, c, 1, "Confirmaste esta cantidad antes para un ítem igual.")
        if self.solo_confirmado:
            return None
        ui = normalizar_unidad(unidad_item)
        rid = self._id(tipo, nombre, recurso_id)
        todas = self._cant_rid.get(rid, []) if rid is not None else []
        mismas = [c for c, u in todas if ui and u == ui]
        if mismas:
            v, lo, hi = _mediana(mismas, _SEIS)
            return DatoEstimado(v, "estimada", lo, hi, len(mismas),
                                f"Mediana de {len(mismas)} APU de tu biblioteca que usan «{nombre}» con la misma unidad ({unidad_item}); "
                                f"rango {_fmt(lo)} a {_fmt(hi)}.")
        if todas:
            v, lo, hi = _mediana([c for c, _ in todas], _SEIS)
            return DatoEstimado(v, "por_defecto", lo, hi, len(todas),
                                f"«{nombre}» aparece en {len(todas)} APU de tu biblioteca, pero con otra unidad que este ítem "
                                f"({unidad_item or 'sin unidad'}): valor poco fiable; rango {_fmt(lo)} a {_fmt(hi)}.")
        ul = normalizar_unidad(unidad_linea) or ("h" if tipo in ("mano_obra", "equipo") else normalizar_unidad(self.unidad_de(tipo, nombre)))
        if not ul:
            return None
        grupo = self._cant_tipo.get((tipo, ul), [])
        del_item = [c for c, u in grupo if ui and u == ui] or [c for c, _ in grupo]
        if not del_item:
            return None
        v, lo, hi = _mediana(del_item, _SEIS)
        return DatoEstimado(v, "por_defecto", lo, hi, len(del_item),
                            f"Tu biblioteca no tiene datos de «{nombre}»: se usó la mediana de {len(del_item)} líneas del mismo tipo y "
                            f"unidad ({ul}); rango {_fmt(lo)} a {_fmt(hi)}. Es solo una referencia general.")

    def precio(self, tipo: str, nombre: str, recurso_id: Optional[int], unidad_linea: str) -> Optional[DatoEstimado]:
        c = self._conf.get(("precio", clave_de_recurso(tipo, nombre), ""))
        if c is not None:
            return DatoEstimado(c, "exacta", c, c, 1, "Confirmaste este precio antes.")
        if self.solo_confirmado:
            return None
        rid = self._id(tipo, nombre, recurso_id)
        propios = self._precio_rid.get(rid, []) if rid is not None else []
        if propios:
            v, lo, hi = _mediana(propios, _CUATRO)
            return DatoEstimado(v, "supuesta", lo, hi, len(propios),
                                f"Precio de «{nombre}» tomado de {len(propios)} líneas de tus APU (mediana); rango {_fmt(lo)} a {_fmt(hi)}.")
        ul = normalizar_unidad(unidad_linea) or ("h" if tipo in ("mano_obra", "equipo") else normalizar_unidad(self.unidad_de(tipo, nombre)))
        grupo = self._precio_tipo.get((tipo, ul), []) if ul else []
        if not grupo:
            return None
        v, lo, hi = _mediana(grupo, _CUATRO)
        return DatoEstimado(v, "por_defecto", lo, hi, len(grupo),
                            f"Tu biblioteca no trae precio de «{nombre}»: se usó la mediana de {len(grupo)} recursos del mismo tipo y "
                            f"unidad ({ul}); rango {_fmt(lo)} a {_fmt(hi)}. Es solo una referencia general.")


# ---- cómo se guarda en la línea (columna `estimacion`, JSON) ---------------------------------------

def cargar(texto: Optional[str]) -> dict:
    if not texto:
        return {}
    try:
        d = json.loads(texto)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def guardar(datos: Mapping) -> Optional[str]:
    return json.dumps(dict(datos), ensure_ascii=False) if datos else None
