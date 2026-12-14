"""Ajuste del presupuesto a un precio referencial: probar variantes en tiempo real y, si convencen, aplicarlas.

Casi siempre hay un tope (el precio referencial de la convocatoria o lo que el cliente está dispuesto a pagar). Este módulo
responde: «¿qué tendría que cambiar para quedar por debajo (o por encima) y cuánto aporta cada cosa?».

Qué se puede variar (cada cosa es una PALANCA que la persona activa con una casilla):
    precio:<tipo>    precio de los materiales / la mano de obra / el equipo   (tipo = material | mano_obra | equipo)
    precio:directo   precio de los ítems que tienen un precio escrito a mano (sin análisis de precios)
    rend:<tipo>      cantidad por unidad de los recursos de ese tipo (consumo o rendimiento; menos cantidad = más rendimiento)
    modelo:<paso>    porcentaje de un paso del modelo de cálculo (gastos generales, utilidad, IT, cargas sociales…)
Además: cambios PUNTUALES sobre un recurso (mandan sobre lo general de su tipo) y ítems que se dejan fuera.

Cada palanca lleva un % de cambio relativo (−5 = 5 % menos). Si la persona NO escribe el %, la palanca es LIBRE: el programa
calcula el único % que, aplicado a todas las libres, lleva el total a la meta (búsqueda por bisección; el total solo crece
cuando el % crece). Las que tienen % escrito quedan fijas.

Simular NO guarda nada: calcula en memoria con las mismas reglas y el mismo redondeo que el resto de la app (Decimal; cantidad a
6 decimales, precio de línea a 4, precio unitario según el modelo). Aplicar guarda los cambios línea por línea conservando el
valor original (la flecha circular de cada línea sigue devolviéndolo) y, si se pide, deja antes una copia del proyecto.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm import Session

from ..monedas import conversion
from . import monedas as monedas_srv

from ..costos import ModeloCostos, calcular, controlar_propuesta, validar_modelo
from ..db.models import Item, Proyecto
from ..schemas import (
    AjusteAplicadoOut, AjusteIn, AjusteOut, ConceptoAjusteOut, ItemAjusteOut, ModuloAjusteOut, PalancaOut, PrecioDivididoOut,
    RecursoAjusteOut, RecursoCambioOut, RecursoDisponibleOut, ReferencialAjusteOut, ResultadoMetaOut,
)
from . import apu as apu_srv
from . import costos as costos_srv
from . import proyectos as proyectos_srv

TIPOS = ("material", "mano_obra", "equipo")
NOMBRE_TIPO = {"material": "materiales", "mano_obra": "mano de obra", "equipo": "equipo"}
_CERO, _UNO, _CIEN = Decimal("0"), Decimal("1"), Decimal("100")
_DOS, _CUATRO, _SEIS = Decimal("0.01"), Decimal("0.0001"), Decimal("0.000001")
_T_MIN, _T_MAX = Decimal("-100"), Decimal("1000")  # rango del % libre (−100 = todo a cero; 1000 = once veces más)
_PASO_T = Decimal("0.001")  # el % libre se redondea a milésimas de punto
_MAX_ITERACIONES = 60


def _dec(texto, que: str) -> Decimal:
    t = "" if texto is None else str(texto).strip().replace(" ", "").replace(",", ".")
    try:
        d = Decimal(t)
    except ArithmeticError:
        raise ValueError(f"{que}: «{texto}» no es un número.") from None
    if not d.is_finite():
        raise ValueError(f"{que}: «{texto}» no es un número válido.")
    return d


def _vacio(texto) -> bool:
    return texto is None or str(texto).strip() == ""


def _bs(v: Decimal) -> str:
    return f"{v.quantize(_DOS, rounding=ROUND_HALF_UP):.2f}"


# Moneda en la que la persona trabaja el ajuste (None = bolivianos): decide cómo se escriben los montos de los mensajes. ContextVar y no una
# variable global: cada petición tiene la suya.
_MONEDA_TRABAJO: ContextVar = ContextVar("ajuste_moneda_trabajo", default=None)


def _msg(v: Decimal) -> str:
    """«Bs 1.340,00» o, si se trabaja en otra moneda, «US$ 112,50»: un monto en bolivianos escrito para leer en un mensaje."""
    t = _MONEDA_TRABAJO.get()
    if t is None:
        return f"Bs {_mon(v)}"
    d, tc = t
    return f"{d.simbolo} {_mon(conversion.bob_a_moneda(v, tc, d.decimales), d.decimales)}"


def _mon(v: Decimal, decimales: int = 2) -> str:
    """Monto para leer en un mensaje, como se escribe en Bolivia: 1.340,00."""
    return f"{conversion.redondear(v, decimales):,.{decimales}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---- Datos del proyecto, ya leídos --------------------------------------------------------------------------

@dataclass
class _Linea:
    id: int
    tipo: str
    clave: str
    nombre: str
    cantidad: Decimal
    precio: Decimal
    unidad: str = ""


@dataclass
class _Item:
    id: int
    numero: int
    descripcion: str
    unidad: str
    modulo_id: int
    cantidad: Decimal                 # del B-1 (no cambia)
    precio_actual: Decimal            # el que tiene guardado
    clase: str                        # apu | directo
    lineas: list[_Linea] = field(default_factory=list)


def _leer(proyecto: Proyecto) -> tuple[list[_Item], int]:
    """Los ítems con cantidad y precio. Devuelve también cuántos quedan fuera por no tener precio completo."""
    items: list[_Item] = []
    sin_precio = 0
    for m in proyecto.modulos:
        for it in m.items:
            if it.cantidad is None:
                continue
            if it.precio_unitario is None:
                sin_precio += 1
                continue
            base = dict(id=it.id, numero=it.numero, descripcion=it.descripcion, unidad=it.unidad, modulo_id=m.id,
                        cantidad=Decimal(it.cantidad), precio_actual=Decimal(it.precio_unitario))
            if it.apu is not None:
                lineas = [_Linea(l.id, l.tipo, apu_srv.clave_recurso(l.tipo, l.descripcion), l.descripcion,
                                 Decimal(l.cantidad), Decimal(l.precio_unitario), l.unidad or "")
                          for l in it.apu.lineas if l.cantidad is not None and l.precio_unitario is not None]
                if len(lineas) != len(it.apu.lineas) or not lineas:  # APU incompleto: el ítem no tiene precio por APU
                    sin_precio += 1
                    continue
                items.append(_Item(**base, clase="apu", lineas=lineas))
            else:
                items.append(_Item(**base, clase="directo"))
    return items, sin_precio


# ---- Factores: lo que cada palanca hace -----------------------------------------------------------------------

@dataclass
class _Puntual:
    precio: Optional[Decimal] = None      # precio nuevo (absoluto)
    precio_mult: Optional[Decimal] = None
    cant_mult: Optional[Decimal] = None


@dataclass
class _Factores:
    precio: dict[str, Decimal] = field(default_factory=dict)     # tipo (o «directo») -> multiplicador
    cant: dict[str, Decimal] = field(default_factory=dict)
    modelo_mult: dict[str, Decimal] = field(default_factory=dict)  # paso -> multiplicador de su porcentaje
    modelo_abs: dict[str, Decimal] = field(default_factory=dict)   # paso -> porcentaje nuevo
    puntuales: dict[str, _Puntual] = field(default_factory=dict)
    excluidos: frozenset = frozenset()
    pct: dict[str, Decimal] = field(default_factory=dict)          # palanca -> % relativo aplicado (para informar)

    def cambia_modelo(self) -> bool:
        return bool(self.modelo_mult or self.modelo_abs)


def _etiqueta(clave: str, modelo: ModeloCostos) -> str:
    tipo, _, resto = clave.partition(":")
    if tipo == "precio":
        return "Precio de los ítems con precio escrito a mano" if resto == "directo" else f"Precio de {NOMBRE_TIPO[resto]}"
    if tipo == "rend":
        return f"Cantidad por unidad de {NOMBRE_TIPO[resto]} (rendimiento)"
    for s in modelo.secciones:
        for p in s.pasos:
            if p.codigo == resto:
                texto = p.etiqueta.split("=")[0].strip().capitalize()
                return re.sub(r"\b(iva|it)\b", lambda m: m.group(1).upper(), texto) or p.codigo
    return clave


def _validar_clave(clave: str, modelo: ModeloCostos) -> None:
    tipo, _, resto = clave.partition(":")
    if tipo == "precio" and (resto in TIPOS or resto == "directo"):
        return
    if tipo == "rend" and resto in TIPOS:
        return
    if tipo == "modelo":
        for s in modelo.secciones:
            for p in s.pasos:
                if p.codigo == resto and p.activo and s.activo:
                    return
        raise ValueError(f"«{resto}» no es un paso activo del modelo de cálculo de este proyecto.")
    raise ValueError(f"No conozco la palanca «{clave}».")


def _pct_fijo(texto, que: str) -> Decimal:
    d = _dec(texto, que)
    if d < _T_MIN:
        raise ValueError(f"{que}: no se puede bajar más de 100 %.")
    if d > _T_MAX:
        raise ValueError(f"{que}: el cambio no puede pasar de {_T_MAX} %.")
    return d


@dataclass
class _Config:
    ajuste: AjusteIn
    modelo: ModeloCostos
    activas: dict[str, tuple]  # clave -> (pct fijo | None, valor absoluto | None)
    libres: list[str]
    puntuales: dict[str, _Puntual]
    excluidos: frozenset


def _configurar(ajuste: AjusteIn, modelo: ModeloCostos) -> _Config:
    activas: dict[str, tuple] = {}
    libres: list[str] = []
    for clave, p in ajuste.palancas.items():
        if not p.activa:
            continue
        _validar_clave(clave, modelo)
        pct = None if _vacio(p.pct) else _pct_fijo(p.pct, f"«{_etiqueta(clave, modelo)}»")
        valor = None
        if clave.startswith("modelo:") and not _vacio(p.valor):
            valor = _dec(p.valor, f"«{_etiqueta(clave, modelo)}»")
            if valor < 0:
                raise ValueError(f"«{_etiqueta(clave, modelo)}»: el porcentaje no puede ser negativo.")
            pct = None
        activas[clave] = (pct, valor)
        if pct is None and valor is None:
            libres.append(clave)
    puntuales: dict[str, _Puntual] = {}
    for r in ajuste.recursos:
        pu = _Puntual()
        if not _vacio(r.precio):
            pu.precio = _dec(r.precio, f"Precio de «{r.clave}»")
            if pu.precio < 0:
                raise ValueError(f"Precio de «{r.clave}»: no puede ser negativo.")
        elif not _vacio(r.precio_pct):
            pu.precio_mult = _UNO + _pct_fijo(r.precio_pct, f"Precio de «{r.clave}»") / _CIEN
        if not _vacio(r.cantidad_pct):
            pu.cant_mult = _UNO + _pct_fijo(r.cantidad_pct, f"Cantidad de «{r.clave}»") / _CIEN
        if pu.precio is not None or pu.precio_mult is not None or pu.cant_mult is not None:
            puntuales[r.clave] = pu
    return _Config(ajuste, modelo, activas, libres, puntuales, frozenset(ajuste.items_excluidos))


def _factores(c: _Config, t: Optional[Decimal], solo: Optional[str] = None) -> _Factores:
    """Los factores con el % libre `t` (None = las libres no cambian). `solo` deja únicamente esa palanca (para medir su efecto)."""
    f = _Factores(excluidos=c.excluidos)
    f.puntuales = {} if solo is not None else dict(c.puntuales)
    for clave, (pct, valor) in c.activas.items():
        if solo is not None and clave != solo:
            continue
        tipo, _, resto = clave.partition(":")
        if valor is not None:
            f.modelo_abs[resto] = valor
            continue
        efectivo = pct if pct is not None else (t if t is not None else _CERO)
        f.pct[clave] = efectivo
        mult = _UNO + efectivo / _CIEN
        if tipo == "precio":
            f.precio[resto] = mult
        elif tipo == "rend":
            f.cant[resto] = mult
        else:
            f.modelo_mult[resto] = mult
    return f


def _modelo_con(base: ModeloCostos, f: _Factores) -> ModeloCostos:
    if not f.cambia_modelo():
        return base
    m = base.copia()
    for s in m.secciones:
        for p in s.pasos:
            if p.codigo in f.modelo_abs:
                p.porcentaje = f.modelo_abs[p.codigo]
            elif p.codigo in f.modelo_mult:
                p.porcentaje = p.porcentaje * f.modelo_mult[p.codigo]
    problemas = validar_modelo(m)
    if problemas:
        raise ValueError("El modelo de cálculo ajustado no es válido: " + " | ".join(problemas))
    return m


# ---- Cálculo de un ítem ---------------------------------------------------------------------------------------

def _linea_nueva(l: _Linea, f: _Factores) -> tuple[Decimal, Decimal]:
    """(cantidad, precio) de la línea con los factores. Lo puntual de un recurso manda sobre lo general de su tipo."""
    pu = f.puntuales.get(l.clave)
    cantidad, precio = l.cantidad, l.precio
    cm = (pu.cant_mult if pu and pu.cant_mult is not None else f.cant.get(l.tipo, _UNO))
    if cm != _UNO:
        cantidad = (l.cantidad * cm).quantize(_SEIS, rounding=ROUND_HALF_UP)
    if pu and pu.precio is not None:
        precio = pu.precio.quantize(_CUATRO, rounding=ROUND_HALF_UP)
    else:
        pm = pu.precio_mult if pu and pu.precio_mult is not None else f.precio.get(l.tipo, _UNO)
        if pm != _UNO:
            precio = (l.precio * pm).quantize(_CUATRO, rounding=ROUND_HALF_UP)
    return cantidad, precio


def _directos(it: _Item, f: _Factores, dec_lineas: Optional[int] = None) -> dict[str, Decimal]:
    d = {t: _CERO for t in TIPOS}
    for l in it.lineas:
        c, p = _linea_nueva(l, f) if it.id not in f.excluidos else (l.cantidad, l.precio)
        importe = c * p
        if dec_lineas is not None:   # el modelo del proyecto redondea cada línea del APU (PRESCOM): igual aquí que al aplicar
            importe = importe.quantize(Decimal(1).scaleb(-dec_lineas), rounding=ROUND_HALF_UP)
        d[l.tipo] += importe
    return d


class _Coeficientes:
    """El modelo es LINEAL en los costos directos (cada paso es un % de sumas): precio = a·M + b·MO + c·E. Se calcula una vez por
    modelo y así el buscador del % libre no recorre el modelo miles de veces. El resultado final sí pasa por `calcular`."""

    def __init__(self, modelo: ModeloCostos):
        self.dec = modelo.decimales
        self.k = {t: calcular(modelo, *[_UNO if x == t else _CERO for x in TIPOS]).total for t in TIPOS}
        self.cuanto = Decimal(1).scaleb(-modelo.decimales)

    def precio(self, d: dict[str, Decimal]) -> Decimal:
        return sum((self.k[t] * d[t] for t in TIPOS), _CERO).quantize(self.cuanto, rounding=ROUND_HALF_UP)


def _precios_rapidos(items: list[_Item], f: _Factores, base: ModeloCostos, coef_base: _Coeficientes) -> dict[int, Decimal]:
    """Precio unitario de cada ítem con los factores (exacto: mismo redondeo de línea que al aplicar)."""
    coef = _Coeficientes(_modelo_con(base, f)) if f.cambia_modelo() else coef_base
    m_directo = f.precio.get("directo", _UNO)
    out: dict[int, Decimal] = {}
    for it in items:
        if it.id in f.excluidos:
            out[it.id] = it.precio_actual
        elif it.clase == "apu":
            out[it.id] = coef.precio(_directos(it, f, base.decimales_lineas))
        else:
            out[it.id] = (it.precio_actual * m_directo).quantize(_DOS, rounding=ROUND_HALF_UP) if m_directo != _UNO else it.precio_actual
    return out


def _total_de(items: list[_Item], precios: dict[int, Decimal]) -> Decimal:
    return sum(((it.cantidad * precios[it.id]).quantize(_DOS, rounding=ROUND_HALF_UP) for it in items), _CERO)


def _total_rapido(items: list[_Item], f: _Factores, base: ModeloCostos, coef_base: _Coeficientes) -> Decimal:
    return _total_de(items, _precios_rapidos(items, f, base, coef_base))


class _Aproximado:
    """Total en coma flotante SIN redondeos de línea, en tiempo constante por prueba: como el precio es lineal en los costos
    directos, el total es Σ k·(precio × cantidad × costo directo de todos los ítems), que se suma una sola vez. Sirve solo para
    ACERCARSE al % libre; la respuesta final se comprueba con el cálculo exacto."""

    def __init__(self, items: list[_Item], c: _Config):
        self.c = c
        self.suma = {t: 0.0 for t in TIPOS}   # Σ cantidad_ítem × cantidad × precio, de las líneas sin cambio puntual
        self.puntuales: list[tuple[Decimal, _Linea]] = []
        self.fijo = 0.0                        # ítems dejados fuera
        self.directo = 0.0                     # ítems con precio escrito a mano
        for it in items:
            if it.id in c.excluidos:
                self.fijo += float(it.cantidad * it.precio_actual)
            elif it.clase == "directo":
                self.directo += float(it.cantidad * it.precio_actual)
            else:
                for l in it.lineas:
                    if l.clave in c.puntuales:
                        self.puntuales.append((it.cantidad, l))
                    else:
                        self.suma[l.tipo] += float(it.cantidad * l.cantidad * l.precio)
        self._k0 = {t: float(k) for t, k in _Coeficientes(c.modelo).k.items()}

    def total(self, f: _Factores) -> float:
        k = {t: float(v) for t, v in _Coeficientes(_modelo_con(self.c.modelo, f)).k.items()} if f.cambia_modelo() else self._k0
        total = self.fijo + self.directo * float(f.precio.get("directo", _UNO))
        for t in TIPOS:
            total += k[t] * float(f.cant.get(t, _UNO)) * float(f.precio.get(t, _UNO)) * self.suma[t]
        for cant_item, l in self.puntuales:
            c, p = _linea_nueva(l, f)
            total += k[l.tipo] * float(cant_item * c * p)
        return total


# ---- Meta y búsqueda del % libre -------------------------------------------------------------------------------

def _objetivo(ajuste: AjusteIn, total_antes: Decimal, referencial: Optional[Decimal]) -> Optional[Decimal]:
    m = ajuste.meta
    if m.tipo == "ninguna":
        return None
    if m.tipo == "referencial":
        if referencial is None:
            raise ValueError("Escribe el precio referencial para usarlo como meta.")
        debajo = _CERO if _vacio(m.valor) else _dec(m.valor, "El porcentaje por debajo del referencial")
        if not _CERO <= debajo < _CIEN:
            raise ValueError("El porcentaje por debajo del referencial debe estar entre 0 y 100.")
        return referencial * (_UNO - debajo / _CIEN)
    v = _dec(m.valor, "El valor de la meta")
    if v < 0:
        raise ValueError("El valor de la meta no puede ser negativo (la dirección se elige aparte).")
    signo = -_UNO if m.direccion == "bajar" else _UNO
    if m.tipo == "porcentaje":
        if m.direccion == "bajar" and v >= _CIEN:
            raise ValueError("No se puede bajar el 100 % o más del presupuesto.")
        return total_antes * (_UNO + signo * v / _CIEN)
    if m.tipo == "monto":
        return total_antes + signo * v
    return v  # total


def _resolver(c: _Config, items: list[_Item], coef: _Coeficientes, objetivo: Decimal
              ) -> tuple[Optional[Decimal], bool, Optional[Decimal], str]:
    """Busca el % libre. Devuelve (t, alcanzada, límite_alcanzable, mensaje). Con 'bajar' se busca el mayor t ≤ 0 cuyo total sea
    ≤ objetivo; con 'subir', el menor t ≥ 0 cuyo total sea ≥ objetivo. Primero se acerca con el total aproximado y luego se
    ajusta de milésima en milésima con el total exacto."""
    bajar = c.ajuste.meta.direccion == "bajar"

    def exacto(t: Decimal) -> Decimal:
        return _total_rapido(items, _factores(c, t), c.modelo, coef)

    if not c.libres:
        hecho = exacto(_CERO)
        return None, (hecho <= objetivo if bajar else hecho >= objetivo), None, \
            "Marca al menos una palanca y deja vacío su % para que el programa calcule cuánto hace falta."
    aprox = _Aproximado(items, c)
    obj = float(objetivo)

    def a(t: float) -> float:
        return aprox.total(_factores(c, Decimal(str(t))))

    if bajar:
        if exacto(_CERO) <= objetivo:
            return _CERO, True, None, "Con lo que ya tienes marcado el total ya queda dentro de la meta."
        piso = exacto(_T_MIN)
        if piso > objetivo:
            return None, False, piso, ("Con las palancas libres marcadas no alcanza ni llevándolas a cero: lo más bajo posible es "
                                       f"{_msg(piso)}. Marca más palancas o baja las fijas.")
        lo, hi = float(_T_MIN), 0.0
        for _ in range(_MAX_ITERACIONES):
            if hi - lo < 1e-7:
                break
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if a(mid) <= obj else (lo, mid)
        t = Decimal(str(lo)).quantize(_PASO_T, rounding=ROUND_FLOOR)
        t = max(_T_MIN, min(t, _CERO))
        for _ in range(200):  # el exacto manda: bajar hasta cumplir, luego subir mientras siga cumpliendo
            if exacto(t) <= objetivo or t <= _T_MIN:
                break
            t -= _PASO_T
        while t + _PASO_T <= _CERO and exacto(t + _PASO_T) <= objetivo:
            t += _PASO_T
        return t, True, None, ""
    if exacto(_CERO) >= objetivo:
        return _CERO, True, None, "Con lo que ya tienes marcado el total ya llega a la meta."
    techo = exacto(_T_MAX)
    if techo < objetivo:
        return None, False, techo, f"Ni subiendo al máximo las palancas libres se llega: lo más alto posible es {_msg(techo)}."
    lo, hi = 0.0, float(_T_MAX)
    for _ in range(_MAX_ITERACIONES):
        if hi - lo < 1e-7:
            break
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if a(mid) >= obj else (mid, hi)
    t = Decimal(str(hi)).quantize(_PASO_T, rounding=ROUND_CEILING)
    t = min(_T_MAX, max(t, _CERO))
    for _ in range(200):
        if exacto(t) >= objetivo or t >= _T_MAX:
            break
        t += _PASO_T
    while t - _PASO_T >= _CERO and exacto(t - _PASO_T) >= objetivo:
        t -= _PASO_T
    return t, True, None, ""


# ---- Evaluación completa (con desglose) ------------------------------------------------------------------------

def _evaluar(items: list[_Item], f: _Factores, base: ModeloCostos) -> dict:
    """Precio y total de cada ítem con el modelo real (`calcular`) y el desglose del proyecto por concepto. Los ítems dejados
    fuera se calculan con los valores y el modelo ACTUALES (nada de ellos cambia)."""
    modelo = _modelo_con(base, f)
    por_item: dict[int, tuple[Decimal, Decimal]] = {}   # id -> (precio, total)
    conceptos: dict[str, list] = {}                      # código -> [etiqueta, valor]
    orden: list[str] = []
    total = suma_valores = _CERO
    m_directo = f.precio.get("directo", _UNO)

    def sumar(codigo: str, etiqueta: str, valor: Decimal) -> None:
        if codigo not in conceptos:
            conceptos[codigo] = [etiqueta, _CERO]
            orden.append(codigo)
        conceptos[codigo][1] += valor

    for it in items:
        fuera = it.id in f.excluidos
        if it.clase == "apu":
            d = _directos(it, f, base.decimales_lineas)
            res = calcular(base if fuera else modelo, d["material"], d["mano_obra"], d["equipo"])
            precio = res.precio
            for l in res.lineas:
                sumar(l.codigo, l.etiqueta, it.cantidad * l.valor)
                suma_valores += it.cantidad * l.valor
        else:
            precio = it.precio_actual if fuera or m_directo == _UNO else (it.precio_actual * m_directo).quantize(_DOS, rounding=ROUND_HALF_UP)
            sumar("directo", "Ítems con precio escrito a mano", it.cantidad * precio)
            suma_valores += it.cantidad * precio
        t = (it.cantidad * precio).quantize(_DOS, rounding=ROUND_HALF_UP)
        por_item[it.id] = (precio, t)
        total += t
    sumar("_redondeo", "Redondeo de los precios unitarios", total - suma_valores)
    return {"items": por_item, "total": total, "conceptos": conceptos, "orden": orden}


def _contar_lineas(items: list[_Item], f: _Factores) -> int:
    n = 0
    for it in items:
        if it.clase != "apu" or it.id in f.excluidos:
            continue
        for l in it.lineas:
            if _linea_nueva(l, f) != (l.cantidad, l.precio):
                n += 1
    return n


def _aviso_rango(modelo: ModeloCostos, codigo: str, nuevo: Decimal) -> Optional[str]:
    for s in modelo.secciones:
        for p in s.pasos:
            if p.codigo == codigo and p.minimo is not None and p.maximo is not None and not p.minimo <= nuevo <= p.maximo:
                return (f"Queda en {nuevo.quantize(_DOS).normalize():f} %, fuera del rango de referencia "
                        f"({p.minimo.normalize():f} %–{p.maximo.normalize():f} %). Verifica el DBC.")
    return None


def _nombre_recurso(items: list[_Item], clave: str) -> tuple[str, str]:
    for it in items:
        for l in it.lineas:
            if l.clave == clave:
                return l.nombre, l.tipo
    return clave, ""


# ---- Simular ---------------------------------------------------------------------------------------------------

@dataclass
class _Resolucion:
    config: _Config
    items: list[_Item]
    sin_precio: int
    antes: dict
    factores: _Factores
    t: Optional[Decimal]
    meta: ResultadoMetaOut
    objetivo: Optional[Decimal]
    referencial: Optional[Decimal]
    avisos: list[str]


def _resolver_todo(proyecto: Proyecto, ajuste: AjusteIn) -> _Resolucion:
    modelo = costos_srv.modelo_del_proyecto(proyecto)
    config = _configurar(ajuste, modelo)
    items, sin_precio = _leer(proyecto)
    ids = {it.id for it in items}
    for i in config.excluidos:
        if i not in ids:
            raise ValueError(f"El ítem {i} no está en el proyecto o no tiene precio completo.")
    claves = {l.clave for it in items for l in it.lineas}
    for k in config.puntuales:
        if k not in claves:
            raise ValueError(f"El recurso «{k}» no se usa en ningún ítem del proyecto.")
    referencial = None
    if not _vacio(ajuste.precio_referencial):
        referencial = proyectos_srv.leer_precio_referencial(ajuste.precio_referencial)
    elif proyecto.precio_referencial is not None:
        referencial = Decimal(proyecto.precio_referencial)

    sin_cambios = _factores(_Config(AjusteIn(), modelo, {}, [], {}, frozenset()), None)
    antes = _evaluar(items, sin_cambios, modelo)
    avisos: list[str] = []
    if sin_precio:
        avisos.append(f"{sin_precio} {'ítem' if sin_precio == 1 else 'ítems'} sin precio completo no se tocan ni suman al total.")
    distintos = sum(1 for it in items if antes["items"][it.id][0] != it.precio_actual)
    if distintos:
        avisos.append(f"{distintos} {'ítem tiene' if distintos == 1 else 'ítems tienen'} guardado un precio distinto al que da su análisis con el "
                      "modelo actual; aquí se usa el recalculado.")
    if not proyecto.modelo_costos:
        avisos.append("Este proyecto no tiene modelo de cálculo (el precio es solo el costo directo): no hay gastos generales ni utilidad que variar.")

    objetivo = _objetivo(ajuste, antes["total"], referencial)
    t: Optional[Decimal] = None
    meta = ResultadoMetaOut(tipo=ajuste.meta.tipo, objetivo=None if objetivo is None else _bs(objetivo))
    if objetivo is not None:
        t, alcanzada, limite, mensaje = _resolver(config, items, _Coeficientes(modelo), objetivo)
        meta.alcanzada, meta.mensaje = alcanzada, mensaje
        if limite is not None:
            meta.minimo_alcanzable = _bs(limite)
        if t is not None and config.libres:
            meta.pct_libre = format(t.normalize(), "f")
    return _Resolucion(config, items, sin_precio, antes, _factores(config, t), t, meta, objetivo, referencial, avisos)


def _items_afectados(items: list[_Item], clave: str, f: _Factores) -> int:
    tipo, _, resto = clave.partition(":")
    n = 0
    for it in items:
        if it.id in f.excluidos:
            continue
        if tipo == "precio" and resto == "directo":
            n += it.clase == "directo"
        elif it.clase == "apu" and (tipo == "modelo" or any(l.tipo == resto for l in it.lineas)):
            n += 1
    return n


def _recursos_disponibles(items: list[_Item], f: _Factores, coef: _Coeficientes, total: Decimal) -> list[RecursoDisponibleOut]:
    """Todos los recursos de los ítems que SÍ se tocan, del que más pesa al que menos. El peso es lo que ese recurso aporta al total
    del proyecto con los indirectos incluidos (cantidad del ítem × cantidad × precio × lo que el modelo le suma): es lo que mueve
    el total si el recurso cambia un 100 %; con un cambio de 5 % mueve la vigésima parte."""
    grupos: dict[str, dict] = {}
    for it in items:
        if it.clase != "apu" or it.id in f.excluidos:
            continue
        for l in it.lineas:
            g = grupos.setdefault(l.clave, {"nombre": l.nombre, "tipo": l.tipo, "unidad": l.unidad, "peso": _CERO, "items": set(), "precios": set()})
            g["peso"] += it.cantidad * l.cantidad * l.precio * coef.k[l.tipo]
            g["items"].add(it.id)
            g["precios"].add(l.precio)
    out = [RecursoDisponibleOut(clave=k, nombre=g["nombre"], tipo=g["tipo"], unidad=g["unidad"],
                                precio=format(next(iter(g["precios"])).normalize(), "f") if len(g["precios"]) == 1 else None,
                                usos=len(g["items"]), peso=_bs(g["peso"]),
                                peso_pct=str((g["peso"] / total * _CIEN).quantize(_DOS, rounding=ROUND_HALF_UP)) if total else "0.00")
           for k, g in grupos.items()]
    out.sort(key=lambda r: (-Decimal(r.peso), r.nombre.lower()))
    return out


def _recursos_cambio(items: list[_Item], f: _Factores) -> list[RecursoCambioOut]:
    """Cada recurso antes y después (costo directo: sin cargas, gastos generales ni utilidad)."""
    grupos: dict[str, dict] = {}
    for it in items:
        if it.clase != "apu":
            continue
        for l in it.lineas:
            c1, p1 = (l.cantidad, l.precio) if it.id in f.excluidos else _linea_nueva(l, f)
            g = grupos.setdefault(l.clave, {"nombre": l.nombre, "tipo": l.tipo, "unidad": l.unidad, "q0": _CERO, "q1": _CERO, "i0": _CERO, "i1": _CERO})
            g["q0"] += it.cantidad * l.cantidad
            g["q1"] += it.cantidad * c1
            g["i0"] += it.cantidad * l.cantidad * l.precio
            g["i1"] += it.cantidad * c1 * p1
    orden = {t: i for i, t in enumerate(TIPOS)}
    out = []
    for k, g in grupos.items():
        medio = lambda imp, q: (imp / q) if q else _CERO  # noqa: E731
        out.append(RecursoCambioOut(
            clave=k, nombre=g["nombre"], tipo=g["tipo"], unidad=g["unidad"], cantidad_antes=format(g["q0"].quantize(_CUATRO).normalize(), "f"),
            cantidad_despues=format(g["q1"].quantize(_CUATRO).normalize(), "f"), precio_antes=_bs(medio(g["i0"], g["q0"])),
            precio_despues=_bs(medio(g["i1"], g["q1"])), importe_antes=_bs(g["i0"]), importe_despues=_bs(g["i1"]),
            diferencia=_bs(g["i1"] - g["i0"]), cambia=g["i1"] != g["i0"] or g["q1"] != g["q0"]))
    out.sort(key=lambda r: (orden.get(r.tipo, 9), -abs(Decimal(r.diferencia)), -Decimal(r.importe_antes), r.nombre.lower()))
    return out


def _precios_divididos(items: list[_Item], f: _Factores) -> list[PrecioDivididoOut]:
    """Recursos que quedarían con MÁS precios distintos que ahora porque algunos ítems se dejaron fuera del cambio."""
    grupos: dict[str, dict] = {}
    for it in items:
        if it.clase != "apu":
            continue
        fuera = it.id in f.excluidos
        for l in it.lineas:
            p1 = l.precio if fuera else _linea_nueva(l, f)[1]
            g = grupos.setdefault(l.clave, {"nombre": l.nombre, "tipo": l.tipo, "antes": set(), "despues": set(), "cambian": set(), "fuera": {}})
            g["antes"].add(l.precio)
            g["despues"].add(p1)
            if fuera:
                g["fuera"][it.id] = it.numero
            elif p1 != l.precio:
                g["cambian"].add(it.id)
    out = [PrecioDivididoOut(clave=k, nombre=g["nombre"], tipo=g["tipo"], precios=[format(p.normalize(), "f") for p in sorted(g["despues"])],
                             items_cambian=len(g["cambian"]), items_fuera=len(g["fuera"]), numeros_fuera=sorted(g["fuera"].values()))
           for k, g in grupos.items() if g["fuera"] and g["cambian"] and len(g["despues"]) > len(g["antes"])]
    out.sort(key=lambda r: r.nombre.lower())
    return out


def _simular(proyecto: Proyecto, ajuste: AjusteIn) -> AjusteOut:
    """Calcula en memoria cómo quedaría el presupuesto. No guarda nada."""
    r = _resolver_todo(proyecto, ajuste)
    modelo = r.config.modelo
    despues = _evaluar(r.items, r.factores, modelo)
    total_antes, total_despues = r.antes["total"], despues["total"]

    # ¿Se llegó a la meta? Se vuelve a comprobar con el total final (el que verá la persona).
    if r.objetivo is not None and not (r.meta.alcanzada is False and r.t is None and r.config.libres):
        bajar = ajuste.meta.direccion == "bajar"
        logrado = total_despues <= r.objetivo if bajar else total_despues >= r.objetivo
        r.meta.alcanzada = logrado
        if not r.config.libres:
            r.meta.mensaje = ("Con lo que marcaste el total llega a la meta." if logrado else
                              f"Con lo que marcaste el total queda en {_msg(total_despues)}; la meta es {_msg(r.objetivo)}. "
                              "Deja una palanca sin % para que el programa calcule cuánto hace falta.")
        elif logrado and not r.meta.mensaje:
            holgura = abs(r.objetivo - total_despues)
            r.meta.mensaje = (f"Meta lograda: el total queda en {_msg(total_despues)}, "
                              f"{_msg(holgura)} {'por debajo' if bajar else 'por encima'} de {_msg(r.objetivo)}.")

    coef0 = _Coeficientes(modelo)
    precios_antes = _precios_rapidos(r.items, _factores(_Config(AjusteIn(), modelo, {}, [], {}, frozenset()), None), modelo, coef0)
    base_total = _total_de(r.items, precios_antes)
    palancas: list[PalancaOut] = []
    for clave, (pct, valor) in r.config.activas.items():
        # Efecto de esta palanca SOLA (informativo: juntas se multiplican, por eso la suma no tiene que dar el total).
        solo = _factores(r.config, r.t, solo=clave)
        solo.puntuales = {}
        efecto = _total_rapido(r.items, solo, modelo, coef0) - base_total
        out = PalancaOut(clave=clave, etiqueta=_etiqueta(clave, modelo), libre=pct is None and valor is None,
                         pct=format(r.factores.pct[clave].normalize(), "f") if clave in r.factores.pct else None,
                         efecto=_bs(efecto), items_afectados=_items_afectados(r.items, clave, r.factores))
        if clave.startswith("modelo:"):
            codigo = clave.partition(":")[2]
            antes_p = modelo.paso(codigo).porcentaje
            nuevo = valor if valor is not None else antes_p * (_UNO + r.factores.pct[clave] / _CIEN)
            out.antes, out.despues = format(antes_p.normalize(), "f"), format(nuevo.quantize(_SEIS).normalize(), "f")
            out.aviso = _aviso_rango(modelo, codigo, nuevo)
        if clave == "rend:mano_obra" and clave in r.factores.pct and r.factores.pct[clave] < 0:
            mejora = (_UNO / (_UNO + r.factores.pct[clave] / _CIEN) - _UNO) * _CIEN if r.factores.pct[clave] > _T_MIN else None
            out.rendimiento_equivalente = None if mejora is None else format(mejora.quantize(_DOS), "f")
        palancas.append(out)

    recursos_out: list[RecursoAjusteOut] = []
    for clave, pu in r.config.puntuales.items():
        solo = _Factores(excluidos=r.config.excluidos, puntuales={clave: pu})
        efecto = _total_rapido(r.items, solo, modelo, coef0) - base_total
        nombre, tipo = _nombre_recurso(r.items, clave)
        lineas = sum(1 for it in r.items if it.id not in r.config.excluidos for l in it.lineas if l.clave == clave)
        recursos_out.append(RecursoAjusteOut(clave=clave, nombre=nombre, tipo=tipo, efecto=_bs(efecto), lineas=lineas))

    items_out: list[ItemAjusteOut] = []
    por_modulo: dict[int, list[Decimal]] = {}
    for it in r.items:
        pa, ta = r.antes["items"][it.id]
        pd, td = despues["items"][it.id]
        items_out.append(ItemAjusteOut(id=it.id, numero=it.numero, descripcion=it.descripcion, unidad=it.unidad, modulo_id=it.modulo_id,
                                       cantidad=format(it.cantidad.normalize(), "f"), precio_antes=_bs(pa), precio_despues=_bs(pd),
                                       total_antes=_bs(ta), total_despues=_bs(td), diferencia=_bs(td - ta), cambia=td != ta))
        acum = por_modulo.setdefault(it.modulo_id, [_CERO, _CERO])
        acum[0] += ta
        acum[1] += td
    modulos_out = []
    for m in proyecto.modulos:
        ant, des = por_modulo.get(m.id, [_CERO, _CERO])
        modulos_out.append(ModuloAjusteOut(id=m.id, codigo=m.codigo, nombre=m.nombre, antes=_bs(ant), despues=_bs(des), diferencia=_bs(des - ant)))

    conceptos_out = []
    for codigo in dict.fromkeys(r.antes["orden"] + despues["orden"]):
        ea = r.antes["conceptos"].get(codigo, ["", _CERO])
        ed = despues["conceptos"].get(codigo, ["", _CERO])
        conceptos_out.append(ConceptoAjusteOut(codigo=codigo, etiqueta=ed[0] or ea[0], antes=_bs(ea[1]), despues=_bs(ed[1]),
                                               diferencia=_bs(ed[1] - ea[1])))

    ref_out = None
    if r.referencial is not None:
        ca, cd = controlar_propuesta(r.referencial, total_antes), controlar_propuesta(r.referencial, total_despues)
        ref_out = ReferencialAjusteOut(precio_referencial=_bs(r.referencial), antes_pct=str(ca.porcentaje_del_referencial),
                                       despues_pct=str(cd.porcentaje_del_referencial), excede_antes=ca.excede_referencial,
                                       excede_despues=cd.excede_referencial, umbral_85=_bs(cd.umbral_85), estado_despues=cd.estado,
                                       garantia_adicional=_bs(cd.garantia_adicional), avisos=cd.avisos)
    diferencia = total_despues - total_antes
    return AjusteOut(
        total_antes=_bs(total_antes), total_despues=_bs(total_despues), diferencia=_bs(diferencia),
        diferencia_pct=None if total_antes == 0 else str((diferencia / total_antes * _CIEN).quantize(_DOS, rounding=ROUND_HALF_UP)),
        meta=r.meta, referencial=ref_out, palancas=palancas, recursos=recursos_out, modulos=modulos_out, items=items_out,
        conceptos=conceptos_out, avisos=r.avisos, items_sin_precio=r.sin_precio, lineas_cambiadas=_contar_lineas(r.items, r.factores),
        recursos_disponibles=_recursos_disponibles(r.items, r.factores, coef0, total_antes),
        recursos_cambio=_recursos_cambio(r.items, r.factores), precios_divididos=_precios_divididos(r.items, r.factores))


# ---- Aplicar ---------------------------------------------------------------------------------------------------

def _aplicar(db: Session, proyecto: Proyecto, ajuste: AjusteIn) -> AjusteAplicadoOut:
    """Guarda el resultado de la simulación. Cada línea cambiada anota su valor original (se puede restablecer con la flecha
    circular). Si `copia_previa`, antes se duplica el proyecto. Un error no deja el proyecto a medias."""
    r = _resolver_todo(proyecto, ajuste)
    if r.meta.alcanzada is False and r.meta.pct_libre is None and r.config.libres:
        raise ValueError(r.meta.mensaje or "No se llega a la meta con las palancas marcadas.")
    if not r.config.activas and not r.config.puntuales:
        raise ValueError("No hay nada que aplicar: marca al menos una palanca o un recurso.")
    f = r.factores
    modelo_nuevo = _modelo_con(r.config.modelo, f)

    copia = None
    if ajuste.copia_previa:
        copia = proyectos_srv.duplicar(db, proyecto, f"{proyecto.nombre} (antes del ajuste)")
    try:
        if not _vacio(ajuste.precio_referencial):
            proyecto.precio_referencial = proyectos_srv.leer_precio_referencial(ajuste.precio_referencial)
        por_id = {it.id: it for it in db.query(Item).filter(Item.id.in_([i.id for i in r.items])).all()}
        lineas_cambiadas = items_cambiados = 0
        for it in r.items:
            if it.id in f.excluidos:
                continue
            obj = por_id[it.id]
            if it.clase == "directo":
                m = f.precio.get("directo", _UNO)
                if m != _UNO:
                    obj.precio_unitario = (it.precio_actual * m).quantize(_DOS, rounding=ROUND_HALF_UP)
                    obj.moneda_origen = obj.monto_origen = None  # el precio ya no es el que la persona escribió
                    items_cambiados += 1
                continue
            lineas = {l.id: l for l in obj.apu.lineas}
            tocado = False
            for l in it.lineas:
                cant, precio = _linea_nueva(l, f)
                if (cant, precio) == (l.cantidad, l.precio):
                    continue
                linea = lineas[l.id]
                apu_srv._guardar_base(linea)
                if cant != l.cantidad:
                    linea.cantidad = cant
                    linea.origen_rendimiento = "manual"
                    apu_srv._dato_de_la_persona(linea, "cantidad")
                if precio != l.precio:
                    if linea.fecha_precio or "fecha_precio" in linea.__dict__: flag_modified(linea, "fecha_precio")  # ajustar el presupuesto no es cotizar
                    linea.precio_unitario = precio
                    linea.moneda_origen = linea.monto_origen = None  # el precio ya no es el que la persona escribió
                    apu_srv._dato_de_la_persona(linea, "precio")
                apu_srv._estado_linea(linea)
                lineas_cambiadas += 1
                tocado = True
            if tocado:
                items_cambiados += 1
        if f.cambia_modelo():
            proyecto.modelo_costos = modelo_nuevo.a_dict()
        db.flush()
        for obj in por_id.values():
            if obj.apu_id is not None:
                apu_srv.recalcular_item(obj)
        db.commit()
    except Exception:
        db.rollback()
        if copia is not None:  # no dejar una copia huérfana si el ajuste falló
            db.delete(db.get(type(copia), copia.id))
            db.commit()
        raise
    db.refresh(proyecto)
    return AjusteAplicadoOut(proyecto=proyectos_srv.a_proyecto_out(proyecto), copia_id=None if copia is None else copia.id,
                             copia_nombre=None if copia is None else copia.nombre, lineas_cambiadas=lineas_cambiadas,
                             items_cambiados=items_cambiados)


# ---- moneda de trabajo ---------------------------------------------------------------------------------------------------
def _a_bolivianos(proyecto: Proyecto, ajuste: AjusteIn):
    """Los montos que la persona escribió (monto o total a lograr, precio referencial, precio de un recurso) vienen en su moneda de trabajo
    (`ajuste.moneda`): se pasan a bolivianos con el cambio del proyecto y el motor trabaja como siempre. Los porcentajes no se tocan."""
    t = monedas_srv.cambio_de_trabajo(proyecto, ajuste.moneda)
    if t is None:
        return ajuste, None
    _d, tc = t

    def bob(texto):
        return texto if _vacio(texto) else format(conversion.moneda_a_bob(_dec(texto, "El monto"), tc, 4), "f")

    meta = ajuste.meta.model_copy(update={"valor": bob(ajuste.meta.valor)}) if ajuste.meta.tipo in ("monto", "total") else ajuste.meta
    recursos = [r.model_copy(update={"precio": bob(r.precio)}) for r in ajuste.recursos]
    return ajuste.model_copy(update={"meta": meta, "precio_referencial": bob(ajuste.precio_referencial), "recursos": recursos}), t


def simular(proyecto: Proyecto, ajuste: AjusteIn) -> AjusteOut:
    """Calcula en memoria cómo quedaría el presupuesto. No guarda nada. Los montos escritos y los mensajes van en la moneda de trabajo."""
    ajuste, t = _a_bolivianos(proyecto, ajuste)
    token = _MONEDA_TRABAJO.set(t)
    try:
        return _simular(proyecto, ajuste)
    finally:
        _MONEDA_TRABAJO.reset(token)


def aplicar(db: Session, proyecto: Proyecto, ajuste: AjusteIn) -> AjusteAplicadoOut:
    """Guarda el resultado de la simulación (los precios quedan en bolivianos, como todo)."""
    ajuste, t = _a_bolivianos(proyecto, ajuste)
    token = _MONEDA_TRABAJO.set(t)
    try:
        return _aplicar(db, proyecto, ajuste)
    finally:
        _MONEDA_TRABAJO.reset(token)
