"""Base común de las calculadoras: parámetros con su ORIGEN, rango por supuestos por defecto y formato de respuesta.

Cada parámetro de un cálculo viene de uno de tres sitios:
  - «usuario»: lo escribió o confirmó la persona;
  - «pliego»: lo tomó del pliego (con su página);
  - «defecto»: es un valor típico de la app, con un rango de lo que citan las fuentes.
Si algún supuesto quedó «por defecto», el resultado se aplica como ESTIMACIÓN (naranja) con el rango que producen esos supuestos
en sus extremos; si todo es del usuario o del pliego, se aplica como dato calculado (verde). Cambiar un valor, aunque sea por el
mismo número, lo convierte en del usuario.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import product
from typing import Callable, Optional, Sequence

from .norma_nb1225001 import Aviso

D = Decimal
_SEIS = D("0.000001")
ORIGENES = ("usuario", "pliego", "defecto")
MAXIMO_SUPUESTO = D("1000000")  # un supuesto mayor que esto es un error de tipeo, no un dato


def fmt(v, dec: int = 2) -> str:
    """Número con coma decimal (como se escribe en Bolivia)."""
    return f"{Decimal(v).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP):f}".replace(".", ",")


def q6(v: Decimal) -> Decimal:
    return Decimal(v).quantize(_SEIS, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Param:
    """Un supuesto con valor típico y el rango que citan las fuentes. `fuentes`: ((nombre, url), ...)."""
    clave: str
    etiqueta: str
    valor: Decimal
    minimo: Decimal
    maximo: Decimal
    unidad: str = ""
    nota: str = ""
    fuentes: tuple = ()

    def a_dict(self) -> dict:
        return {"clave": self.clave, "etiqueta": self.etiqueta, "valor": str(self.valor), "minimo": str(self.minimo), "maximo": str(self.maximo),
                "unidad": self.unidad, "nota": self.nota, "fuentes": [{"fuente": n, "url": u} for n, u in self.fuentes]}


@dataclass
class Linea:
    """Una línea propuesta para el APU. `valores`: la cantidad en cada unidad equivalente (p. ej. cemento en kg y en bolsas)."""
    clave: str
    tipo: str  # material | mano_obra | equipo
    descripcion: str
    unidad: str  # unidad preferida (una clave de `valores`)
    valores: dict
    formula: str


Calculo = tuple  # (list[Linea], list[tuple[str, str]], list[Aviso])


def valor_positivo(v, nombre: str, *, permitir_cero: bool = False) -> Decimal:
    if v is None:
        raise ValueError(f"Falta {nombre}.")
    d = Decimal(v)
    if d < 0 or (d == 0 and not permitir_cero):
        raise ValueError(f"{nombre[0].upper() + nombre[1:]} debe ser mayor que cero.")
    return d


def volumen_por_unidad_item(unidad_item: str, espesor_m: Optional[Decimal], seccion_m2: Optional[Decimal]) -> tuple[Decimal, str]:
    """m³ de mezcla por cada unidad del ítem: m³ → 1; m² → espesor; m → sección. Devuelve también la unidad normalizada."""
    from ..matching.estimacion import normalizar_unidad
    u = normalizar_unidad(unidad_item)
    if u == "m3":
        return D(1), u
    if u == "m2":
        return valor_positivo(espesor_m, "el espesor (m) para un ítem en m²"), u
    if u == "m":
        return valor_positivo(seccion_m2, "la sección (m²) para un ítem en metros"), u
    raise ValueError(f"La unidad «{unidad_item}» no está soportada para este cálculo: usa m³, m² o m.")


def resolver_parametros(definiciones: Sequence[Param], params: Optional[dict], origenes: Optional[dict]) -> tuple[dict, dict]:
    """(valores, origen de cada uno). Lo que no se da toma el valor por defecto y queda «defecto»."""
    params, origenes = params or {}, origenes or {}
    valores, orig = {}, {}
    for d in definiciones:
        if d.clave in params and params[d.clave] is not None:
            v = Decimal(params[d.clave])
            if not v.is_finite() or abs(v) > MAXIMO_SUPUESTO:
                raise ValueError(f"El valor de «{d.etiqueta.lower()}» está fuera de rango.")
            valores[d.clave] = v
            o = origenes.get(d.clave, "usuario")
            if o not in ORIGENES:
                raise ValueError(f"Origen no válido para {d.clave}: usa usuario, pliego o defecto.")
            orig[d.clave] = o
        else:
            valores[d.clave], orig[d.clave] = d.valor, "defecto"
    return valores, orig


def ejecutar(fn: Callable[[dict], Calculo], definiciones: Sequence[Param], params: Optional[dict] = None, origenes: Optional[dict] = None) -> dict:
    """Corre `fn` con los parámetros resueltos y, si quedó algún supuesto por defecto, calcula el rango recorriendo sus extremos."""
    valores, orig = resolver_parametros(definiciones, params, origenes)
    lineas, resumen, avisos = fn(valores)
    por_defecto = [d.clave for d in definiciones if orig[d.clave] == "defecto"]
    rangos: dict[str, dict] = {}
    if por_defecto:
        limites = {d.clave: (d.minimo, d.maximo) for d in definiciones if d.clave in por_defecto}
        for combo in product(*[limites[k] for k in por_defecto]):
            for l in fn({**valores, **dict(zip(por_defecto, combo))})[0]:
                for u, v in l.valores.items():
                    r = rangos.setdefault(l.clave, {}).setdefault(u, [v, v])
                    r[0], r[1] = min(r[0], v), max(r[1], v)
        for l in lineas:  # el valor nominal también cuenta
            for u, v in l.valores.items():
                r = rangos[l.clave][u]
                r[0], r[1] = min(r[0], v), max(r[1], v)
    return {
        "lineas": [{"clave": l.clave, "tipo": l.tipo, "descripcion": l.descripcion, "unidad": l.unidad,
                    "valores": {u: str(q6(v)) for u, v in l.valores.items()},
                    "rango": ({u: [str(q6(a)), str(q6(b))] for u, (a, b) in rangos[l.clave].items()} if por_defecto else None),
                    "formula": l.formula} for l in lineas],
        "resumen": [{"etiqueta": e, "valor": v} for e, v in resumen],
        "avisos": [a.a_dict() for a in avisos],
        "supuestos": [{**d.a_dict(), "valor": str(valores[d.clave]), "origen": orig[d.clave]} for d in definiciones],
        "por_defecto": por_defecto,
    }


def aviso(nivel: str, codigo: str, mensaje: str, articulo: str = "") -> Aviso:
    return Aviso(nivel, codigo, mensaje, articulo)
