"""De dónde viene cada cantidad y cada precio de una línea del APU, en una frase para mostrar al pasar el mouse.

Solo describe lo que la línea ya guarda (origen del rendimiento, confianza, estimación, notas de la fuente, recurso de la biblioteca);
no calcula nada nuevo.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import object_session

from ..db.models import Apu, ApuLinea, Biblioteca
from ..matching import estimacion as estimacion_mod

_RENDIMIENTO = {
    "manual": "La escribiste tú, o es una cantidad que confirmaste antes.",
    "referencial": "Valor referencial (no medido en tu obra).",
    "medido": "Medida en obra.",
    "calculado": "Calculada por fórmula.",
    "comunitario": "Dato de la comunidad.",
}


def precio_de_la_persona(l: ApuLinea) -> bool:
    """Precio escrito a mano: tiene valor y ninguna marca de suposición (editarlo quita la marca; ver `_dato_de_la_persona`)."""
    if l.precio_unitario is None or Decimal(str(l.precio_unitario)) == 0:
        return False
    est = estimacion_mod.cargar(l.estimacion)
    if "precio" in est:
        return False
    return l.confianza is None or bool(est.get("editado"))


def cargar_base(l: ApuLinea) -> dict:
    """Valores originales (de la biblioteca, el pliego o el método automático) que la persona reemplazó a mano en esta línea:
    {"cantidad": {...}, "precio": {...}}. Vacío = no cambió nada (o lo que cambió no tenía un valor «por defecto» al que volver)."""
    return estimacion_mod.cargar(getattr(l, "valores_base", None))


def valor_base(l: ApuLinea, campo: str) -> Optional[str]:
    """Texto del valor por defecto de «cantidad» o «precio» si la persona lo cambió y ahora es DISTINTO (para mostrar la flecha
    circular de «volver al valor calculado»). None = no hay a qué volver o ya está en ese valor."""
    b = cargar_base(l).get(campo)
    if not b or b.get("valor") is None:
        return None
    actual = l.cantidad if campo == "cantidad" else l.precio_unitario
    if actual is not None and Decimal(str(actual)) == Decimal(str(b["valor"])):
        return None
    return str(b["valor"])


def _notas(fuente: Optional[str]) -> list[str]:
    return [t.strip() for t in (fuente or "").split(" · ") if t.strip()]


def _pagina(fuente: Optional[str]) -> Optional[str]:
    for t in _notas(fuente):
        if t.startswith("Especificaciones, p."):
            return t.replace("Especificaciones, ", "")
    return None


def _sesion(obj):
    try:
        return object_session(obj)
    except Exception:  # noqa: BLE001 — un objeto que no está en la base (pruebas): sin biblioteca
        return None



# Memoria de una sola lectura: al armar un proyecto completo, el texto de origen de cada línea se pedía dos veces (en el ítem y
# en la lista de recursos) y el nombre de cada biblioteca una vez por línea. Dentro de `memoria()` se calcula una sola vez.
# Solo se activa en lecturas que no modifican nada mientras tanto (a_proyecto_out): fuera del bloque no hay ninguna caché.
_memo: ContextVar[Optional[dict]] = ContextVar("origen_memo", default=None)


@contextmanager
def memoria():
    token = _memo.set({}) if _memo.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _memo.reset(token)


def _memorizado(clave, calcular):
    m = _memo.get()
    if m is None:
        return calcular()
    if clave not in m:
        m[clave] = calcular()
    return m[clave]


def _bib(sesion, biblioteca_id: Optional[int]) -> Optional[str]:
    if sesion is None or biblioteca_id is None:
        return None

    def calcular():
        b = sesion.get(Biblioteca, biblioteca_id)
        return b.nombre if b is not None else None
    return _memorizado(("b", id(sesion), biblioteca_id), calcular)


def biblioteca_del_apu(apu) -> Optional[str]:
    """Nombre de la biblioteca del APU del que se copió el APU del proyecto."""
    if apu is None or apu.origen_apu_id is None:
        return None
    sesion = object_session(apu)
    origen = sesion.get(Apu, apu.origen_apu_id) if sesion is not None else None
    return _bib(sesion, origen.biblioteca_id) if origen is not None else None


def _de(bib: Optional[str]) -> str:
    return f" de la biblioteca «{bib}»" if bib else " de tu biblioteca"


def origen_cantidad(l: ApuLinea, apu_origen: Optional[str] = None, bib_origen: Optional[str] = None) -> str:
    return _memorizado(("c", id(l), apu_origen, bib_origen), lambda: _origen_cantidad(l, apu_origen, bib_origen))


def _origen_cantidad(l: ApuLinea, apu_origen: Optional[str], bib_origen: Optional[str]) -> str:
    if l.cantidad is None:
        return "Sin dato: la cantidad queda pendiente. Escríbela o usa «Resolver el resto en automático»."
    est = estimacion_mod.cargar(l.estimacion)
    if "cantidad" in est:
        if est["cantidad"].get("fuente") == "referencia":
            return "Valor de referencia que elegiste (no es la norma ni un dato de tu proyecto): " + str(est["cantidad"].get("nota") or "")
        return "Estimada por el método automático: " + str(est["cantidad"].get("nota") or "mediana de tus bibliotecas.")
    if l.origen_rendimiento == "calculado" and l.formula:
        return "Calculada con una calculadora de la app: " + l.formula
    if l.origen_rendimiento == "similar":
        for t in _notas(l.fuente):
            if t.startswith("Cantidad tomada"):
                return t
        return "Tomada de otro APU parecido de tu biblioteca: es una suposición, revísala."
    if l.origen_rendimiento == "biblioteca":
        return f"Del APU «{apu_origen}»{_de(bib_origen)}." if apu_origen else f"Del APU{_de(bib_origen)}."
    return _RENDIMIENTO.get(l.origen_rendimiento, f"Origen: {l.origen_rendimiento}.")


def origen_precio(l: ApuLinea, apu_origen: Optional[str] = None, bib_origen: Optional[str] = None) -> str:
    return _memorizado(("p", id(l), apu_origen, bib_origen), lambda: _origen_precio(l, apu_origen, bib_origen))


def _origen_precio(l: ApuLinea, apu_origen: Optional[str], bib_origen: Optional[str]) -> str:
    if l.precio_unitario is None:
        return "Sin precio: ponlo en la pestaña «Recursos y precios» y se aplica a todos los ítems que usan este recurso."
    est = estimacion_mod.cargar(l.estimacion)
    if "precio" in est:
        return "Estimado por el método automático: " + str(est["precio"].get("nota") or "mediana de tus bibliotecas.")
    if precio_de_la_persona(l):
        return "Lo escribiste tú (o lo fijaste en «Recursos y precios»)."
    notas = [t for t in _notas(l.fuente) if not t.startswith(("Especificaciones, p.", "Cantidad tomada"))]
    recurso = getattr(l, "recurso", None)
    if recurso is not None and recurso.nombre:
        bib = _bib(_sesion(l), getattr(recurso, "biblioteca_id", None)) or bib_origen
        base = f"Precio de «{recurso.nombre}»{_de(bib)}."
    elif l.origen_dato in ("biblioteca", "ambos"):
        base = f"Precio de la línea del APU «{apu_origen}»{_de(bib_origen)}." if apu_origen else f"Precio de la línea del APU{_de(bib_origen)}."
    else:
        base = f"Precio tomado{_de(bib_origen)}."
    return " ".join([base, *[n if n.endswith((".", "»")) or n.endswith(")") else n + "." for n in notas]])


def origen_importe(l: ApuLinea) -> str:
    return "Cantidad × precio de esta línea, sin indirectos."


def nombre_apu_origen(apu) -> Optional[str]:
    """Nombre del APU de la biblioteca del que se copió el APU del proyecto (None si se armó solo con el pliego)."""
    if apu is None or apu.origen_apu_id is None:
        return None
    sesion = object_session(apu)
    origen = sesion.get(type(apu), apu.origen_apu_id) if sesion is not None else None
    return origen.nombre if origen is not None else None
