"""Entre APU de la biblioteca que se parecen igual al ítem, elige el MÁS COMPLETO y el que mejor se adapta.

El nombre manda: solo se reordenan los candidatos de unidad compatible, de la misma confianza que el primero y a menos de
TOLERANCIA puntos de él (los que «se parecen igual»). Entre ellos gana, en este orden:
  1. el que trae más de los recursos que pide el pliego,
  2. el que tiene más líneas con cantidad y precio,
  3. el de la biblioteca con menor número de prioridad (1 = la primera),
  4. el de nombre más parecido.
Un vínculo que la persona ya confirmó (equivalencia) nunca se reordena. Cada candidato queda con los criterios que lo explican.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from .apu_modos import LineaBib, RequisitoRef
from .motor import Candidato, RecursoRef, buscar_recurso

TOLERANCIA = 0.10
PRIORIDAD_POR_DEFECTO = 100


@dataclass(frozen=True)
class Calidad:
    cubiertos: int
    pedidos: int
    completitud: float
    lineas: int


def calidad_apu(requisitos: Sequence[RequisitoRef], lineas: Sequence[LineaBib], equivalencias: Optional[Mapping] = None) -> Calidad:
    """Cuántos de los recursos que pide el pliego trae el APU (con sinónimos y equivalencias) y qué tan completo está."""
    refs = [RecursoRef(i, l.tipo, l.descripcion) for i, l in enumerate(lineas)]
    usados: set[int] = set()
    cubiertos = 0
    for r in requisitos:
        m = buscar_recurso(r.nombre, r.tipo, refs, equivalencias, excluidos=frozenset(usados))
        if m is not None:
            cubiertos += 1
            usados.add(m.ref.clave)
    completas = sum(1 for l in lineas if l.cantidad is not None and l.precio_unitario is not None)
    return Calidad(cubiertos, len(requisitos), (completas / len(lineas)) if lineas else 0.0, len(lineas))


_GEMELO = "Hay otro APU casi igual"


def _degradado_por_gemelo(c: Candidato) -> bool:
    """sugerir() baja a «media» al primero de dos APU casi idénticos para que no se decida solo; aquí sí se puede decidir."""
    return c.confianza == "media" and any(a.startswith(_GEMELO) for a in c.avisos)


def _nivel(c: Candidato) -> str:
    return "alta" if _degradado_por_gemelo(c) else c.confianza


def describir(c: Candidato) -> list[str]:
    out = []
    if c.pedidos:
        out.append(f"Trae {c.cubiertos} de los {c.pedidos} recursos que pide el pliego.")
    if c.lineas:
        out.append(f"{round(c.completitud * 100)} % de sus líneas tienen cantidad y precio.")
    else:
        out.append("No tiene líneas todavía.")
    out.append(f"Biblioteca de prioridad {c.prioridad}.")
    return out


def ordenar_candidatos(
    cands: Sequence[Candidato], requisitos: Sequence[RequisitoRef], lineas_por_apu: Mapping[int, Sequence[LineaBib]],
    prioridad_por_apu: Mapping[int, int], biblioteca_por_apu: Optional[Mapping[int, int]] = None,
    equivalencias: Optional[Mapping] = None,
) -> list[Candidato]:
    """Rellena la calidad de cada candidato y reordena los que se parecen igual. No cambia la confianza de ninguno."""
    cands = list(cands)
    for c in cands:
        q = calidad_apu(requisitos, lineas_por_apu.get(c.apu_id, ()), equivalencias)
        c.cubiertos, c.pedidos, c.completitud, c.lineas = q.cubiertos, q.pedidos, q.completitud, q.lineas
        c.prioridad = prioridad_por_apu.get(c.apu_id, PRIORIDAD_POR_DEFECTO)
        c.biblioteca_id = (biblioteca_por_apu or {}).get(c.apu_id)
        c.criterios = describir(c)
    compatibles = [c for c in cands if c.compatible_unidad]
    if not compatibles or compatibles[0].motivo == "equivalencia":
        return cands
    cima = compatibles[0]
    grupo = [c for c in compatibles if c.motivo == "texto" and _nivel(c) == _nivel(cima) and c.puntaje >= cima.puntaje - TOLERANCIA]
    if len(grupo) < 2:
        return cands
    calidad = lambda c: (-(c.cubiertos / c.pedidos if c.pedidos else 0.0), -c.completitud, c.prioridad)  # noqa: E731
    grupo.sort(key=lambda c: calidad(c) + (-c.puntaje,))
    if grupo[0] is not cima:
        grupo[0].criterios.insert(0, f"Elegido sobre «{cima.nombre}»: se parece igual y es más completo o está en una biblioteca de mayor prioridad.")
    if _degradado_por_gemelo(grupo[0]) and calidad(grupo[0]) != calidad(grupo[1]):
        # la cobertura, lo completo o la prioridad desempatan: ya no es una duda, sino una decisión
        grupo[0].confianza = "alta"
        grupo[0].avisos = [a for a in grupo[0].avisos if not a.startswith(_GEMELO)]
        grupo[0].criterios.append("Había otro ítem casi igual; se eligió este por completitud o prioridad.")
    ids = {id(c) for c in grupo}
    return grupo + [c for c in cands if id(c) not in ids]
