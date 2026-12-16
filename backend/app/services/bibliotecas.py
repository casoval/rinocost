"""Bibliotecas de APU: importación desde Excel y consulta."""
from collections import Counter
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session, selectinload

from ..db.models import Apu, ApuLinea, Biblioteca, Recurso
from ..importers.b1_parser import normalizar_unidad
from ..importers.biblioteca_excel import ResultadoBiblioteca
from ..importers.simbolos import clave_nombre
from ..matching import LineaApuNueva, costo_unitario, preparar
from ..matching.apu_modos import unidad_por_defecto
from ..schemas import ApuResumenOut, BibliotecaOut
from . import unidades


def _nombre_normalizado(texto: str) -> str:
    """Para BUSCAR: solo las palabras (sin números ni símbolos), así «codo 4» encuentra «CODO PVC D=4"». NO sirve para decidir
    si dos nombres son el mismo ítem o recurso: «SUPERTUBO 32 mm» y «SUPERTUBO 400 mm» dan lo mismo. Para eso, `mismo_nombre`."""
    return " ".join(preparar(texto).tokens)


def mismo_nombre(a: str, b: str) -> bool:
    """¿Son el mismo ítem o recurso? Cuentan las medidas y los símbolos (< > + % Ø / "), no las mayúsculas, tildes ni espacios."""
    return clave_nombre(a) == clave_nombre(b)


def precio_mas_usado(precios) -> Optional[Decimal]:
    """El precio que más se repite entre las líneas de un recurso (en empate, el primero que apareció). None si no hay."""
    validos = [Decimal(str(p)) for p in precios if p is not None]
    if not validos:
        return None
    return Counter(validos).most_common(1)[0][0]  # most_common conserva el orden de aparición en los empates


def siguiente_prioridad(db: Session) -> int:
    """La prioridad de una biblioteca nueva: la siguiente a la última (las anteriores se consultan primero)."""
    return (db.scalar(select(func.max(Biblioteca.prioridad))) or 0) + 1


def crear_desde_excel(db: Session, nombre: str, resultado: ResultadoBiblioteca) -> Biblioteca:
    """Crea la biblioteca con sus APU y un catálogo de recursos sin duplicados (por tipo y nombre normalizado).
    El precio de referencia de cada recurso es el que más se repite en sus líneas (así se ve en las pestañas de
    Materiales, Mano de obra y Equipo)."""
    bib = Biblioteca(nombre=nombre, prioridad=siguiente_prioridad(db))
    catalogo: dict[tuple[str, str, str], Recurso] = {}
    precios_vistos: dict[tuple[str, str, str], list] = {}
    for a in resultado.apus:
        apu = Apu(
            codigo=a.codigo, nombre=a.nombre, nombre_normalizado=_nombre_normalizado(a.nombre),
            unidad=a.unidad, unidad_normalizada=a.unidad_normalizada,
        )
        for l in a.lineas:
            unidad_l = l.unidad or unidad_por_defecto(l.tipo)  # mano de obra y equipo sin unidad: horas
            clave = (l.tipo, clave_nombre(l.recurso), normalizar_unidad(unidad_l))  # mismo nombre en otra unidad = otro recurso
            recurso = catalogo.get(clave)
            if recurso is None:
                recurso = Recurso(tipo=l.tipo, nombre=l.recurso, nombre_normalizado=_nombre_normalizado(l.recurso) or l.recurso.lower(), unidad=unidad_l)
                catalogo[clave] = recurso
                bib.recursos.append(recurso)
            precios_vistos.setdefault(clave, []).append(l.precio_unitario)
            apu.lineas.append(ApuLinea(
                tipo=l.tipo, descripcion=l.recurso, unidad=unidad_l, cantidad=l.cantidad,
                precio_unitario=l.precio_unitario, origen_dato="biblioteca", origen_rendimiento=l.origen_rendimiento,
                estado="completo" if l.cantidad is not None and l.precio_unitario is not None else "pendiente",
                recurso=recurso,
            ))
        bib.apus.append(apu)
    for clave, recurso in catalogo.items():
        recurso.precio_referencia = precio_mas_usado(precios_vistos.get(clave, []))
    # las unidades nuevas quedan disponibles al elegir; cada una se revisa una sola vez (no una consulta por línea)
    vistas = dict.fromkeys(par for a in resultado.apus
                           for par in [("item", a.unidad)] + [(l.tipo, l.unidad or unidad_por_defecto(l.tipo)) for l in a.lineas])
    for tipo, unidad in vistas:
        unidades.registrar(db, tipo, unidad)
    db.add(bib)
    db.commit()
    db.refresh(bib)
    return bib


def costo_apu(apu: Apu) -> Optional[Decimal]:
    lineas = [
        LineaApuNueva(l.tipo, l.descripcion, l.unidad, None if l.cantidad is None else Decimal(l.cantidad),
                      None if l.precio_unitario is None else Decimal(l.precio_unitario),
                      l.origen_dato, l.origen_rendimiento, l.requerido_por_pliego, l.estado)
        for l in apu.lineas
    ]
    return costo_unitario(lineas)[0]


def _con_totales(db: Session, bibs: list[Biblioteca]) -> list[BibliotecaOut]:
    """Los totales se cuentan en la base (agrupados): cargar los APU y sus líneas como objetos solo para contarlos tarda
    segundos con miles de ítems."""
    if not bibs:
        return []
    ids = [b.id for b in bibs]
    n_apus = dict(db.execute(select(Apu.biblioteca_id, func.count(Apu.id)).where(Apu.biblioteca_id.in_(ids)).group_by(Apu.biblioteca_id)).all())
    n_lineas = dict(db.execute(select(Apu.biblioteca_id, func.count(ApuLinea.id)).join(ApuLinea, ApuLinea.apu_id == Apu.id)
                               .where(Apu.biblioteca_id.in_(ids)).group_by(Apu.biblioteca_id)).all())
    tipos: dict[int, Counter] = {}
    for bid, tipo, n in db.execute(select(Recurso.biblioteca_id, Recurso.tipo, func.count(Recurso.id)).where(Recurso.biblioteca_id.in_(ids))
                                   .group_by(Recurso.biblioteca_id, Recurso.tipo)).all():
        tipos.setdefault(bid, Counter())[tipo] = n
    return [BibliotecaOut(id=b.id, nombre=b.nombre, total_apus=n_apus.get(b.id, 0), total_lineas=n_lineas.get(b.id, 0),
                          prioridad=b.prioridad if b.prioridad is not None else 100,
                          materiales=tipos.get(b.id, Counter())["material"], mano_obra=tipos.get(b.id, Counter())["mano_obra"],
                          equipo=tipos.get(b.id, Counter())["equipo"]) for b in bibs]


def a_biblioteca_out(b: Biblioteca) -> BibliotecaOut:
    return _con_totales(object_session(b), [b])[0]


def listar(db: Session) -> list[BibliotecaOut]:
    return _con_totales(db, list(db.scalars(select(Biblioteca).order_by(Biblioteca.prioridad, Biblioteca.id)).all()))


def listar_apus(db: Session, biblioteca: Biblioteca, modelo=None, despues: Optional[int] = None, limite: Optional[int] = None,
                ids: Optional[list[int]] = None, recurso_id: Optional[int] = None) -> list[ApuResumenOut]:
    """`modelo` (un ModeloCostos) agrega el precio unitario de cada ítem con ese cálculo; sin él solo va el costo directo."""
    from . import intercambio
    out = []
    # selectinload: las líneas llegan en pocas consultas (por lotes), no una consulta por ítem
    consulta = select(Apu).where(Apu.biblioteca_id == biblioteca.id).order_by(Apu.id).options(selectinload(Apu.lineas))
    if despues is not None:  # página siguiente: por id (no se salta ítems aunque se borre uno mientras se carga)
        consulta = consulta.where(Apu.id > despues)
    if ids is not None:
        consulta = consulta.where(Apu.id.in_(ids))
    if recurso_id is not None:  # solo los ítems que usan ese recurso
        consulta = consulta.where(Apu.id.in_(select(ApuLinea.apu_id).where(ApuLinea.recurso_id == recurso_id)))
    if limite is not None:
        consulta = consulta.limit(limite)
    apus = db.scalars(consulta)
    for a in apus:
        costo = costo_apu(a)
        precio = None if modelo is None else intercambio.precio_con_modelo(modelo, a)
        out.append(ApuResumenOut(id=a.id, nombre=a.nombre, unidad=a.unidad, codigo=a.codigo, lineas=len(a.lineas),
                                 costo=None if costo is None else f"{costo:.2f}", grupo_id=a.grupo_id,
                                 precio=None if precio is None else f"{precio:.2f}"))
    return out
