"""Buscador de las bibliotecas desde un ítem: encontrar un ítem (APU) parecido o un recurso suelto y añadirlo al ítem.

Todo lo que la persona elige aquí es DECISIÓN SUYA: la línea queda sin marca de confianza (verde si está completa) y el modo
automático no la pisa. Si el ítem ya tiene una línea del mismo recurso (con equivalencias y sinónimos: «Plomero» ≈ «Plomero
certificado»), se completa o se mejora esa línea en lugar de duplicarla.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Apu, ApuLinea, Biblioteca, Item, Recurso
from ..matching import (
    ApuRef, Candidato, RecursoRef, buscar_recurso, ordenar_candidatos, preparar, puntaje, sugerir,
)
from ..matching.apu_modos import unidad_por_defecto
from ..matching.estimacion import mediana_rango, normalizar_unidad
from ..schemas import ApuBusquedaOut, LineaBibPrevistaOut, RecursoBusquedaOut
from . import apu as apu_srv
from . import equivalencias as equivalencias_srv
from .bibliotecas import costo_apu

_MINIMO_FUZZY = 0.50
_SEIS, _CUATRO = Decimal("0.000001"), Decimal("0.0001")


def _txt(v) -> Optional[str]:
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def _coincide(consulta: Sequence[str], nombre: Sequence[str]) -> bool:
    """Todas las palabras que escribió la persona empiezan igual que alguna del nombre (búsqueda mientras escribe)."""
    if not consulta:
        return False
    return all(any(n.startswith(q) or q.startswith(n) and len(n) >= 4 for n in nombre) for q in consulta)


def _linea_equivalente(item: Item, tipo: str, nombre: str, equivalencias) -> Optional[ApuLinea]:
    """La línea del APU del ítem que ya es ese recurso (mismo nombre, sinónimo o equivalencia confirmada)."""
    if item.apu is None:
        return None
    lineas = list(item.apu.lineas)
    m = buscar_recurso(nombre, tipo, [RecursoRef(i, l.tipo, l.descripcion) for i, l in enumerate(lineas)], equivalencias)
    return lineas[m.ref.clave] if m else None


# ------------------------------------------------------------------ buscar ítems (APU) parecidos
def buscar_apus(db: Session, item: Item, texto: Optional[str], biblioteca_ids: Optional[Sequence[int]] = None,
                limite: int = 12) -> list[ApuBusquedaOut]:
    """Ítems de las bibliotecas parecidos a `texto` (o al propio ítem si no se escribe nada), con el más completo primero entre los
    que se parecen igual. Cada resultado trae sus líneas para elegir cuáles añadir."""
    texto = (texto or "").strip()
    apus = apu_srv._apus_de_biblioteca(db, biblioteca_ids)
    por_id = {a.id: a for a in apus}
    refs = [ApuRef(a.id, a.nombre, a.unidad_normalizada) for a in apus]
    base = sugerir(texto or item.descripcion, item.unidad_normalizada, refs, None if texto else apu_srv._equivalencias(db), 60)
    cands: dict[int, Candidato] = {c.apu_id: c for c in base}
    if texto:  # búsqueda por palabras (mientras escribe), además del parecido
        q, buscado = preparar(texto).tokens, preparar(texto)
        for a in apus:
            if a.id not in cands and _coincide(q, preparar(a.nombre).tokens):
                compatible = not a.unidad_normalizada or a.unidad_normalizada == item.unidad_normalizada
                cands[a.id] = Candidato(a.id, a.nombre, a.unidad_normalizada, max(puntaje(buscado, preparar(a.nombre)).valor, 0.2),
                                        "baja", "texto", compatible, [])
    lista = sorted(cands.values(), key=lambda c: (not c.compatible_unidad, -c.puntaje))
    equivalencias = equivalencias_srv.indice(db)
    lineas_ctx, prioridad_ctx, biblioteca_ctx = apu_srv._contexto_ranking(db, [por_id[i] for i in cands])
    lista = ordenar_candidatos(lista, apu_srv._requisitos(item), lineas_ctx, prioridad_ctx, biblioteca_ctx, equivalencias)[:limite]
    nombres = {b.id: b.nombre for b in db.scalars(select(Biblioteca)).all()}
    out = []
    for c in lista:
        a = por_id[c.apu_id]
        out.append(ApuBusquedaOut(
            apu_id=a.id, nombre=a.nombre, unidad=a.unidad_normalizada or a.unidad or "", codigo=a.codigo,
            biblioteca_id=a.biblioteca_id, biblioteca=nombres.get(a.biblioteca_id, ""), prioridad=c.prioridad,
            puntaje=round(c.puntaje, 3), confianza=c.confianza, compatible_unidad=c.compatible_unidad,
            cubiertos=c.cubiertos, pedidos=c.pedidos, completitud=round(c.completitud, 3), costo=_txt(costo_apu(a)),
            criterios=c.criterios + list(c.avisos),
            lineas=[LineaBibPrevistaOut(
                id=l.id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad, cantidad=_txt(l.cantidad),
                precio_unitario=_txt(l.precio_unitario if l.precio_unitario is not None else _precio_catalogo(db, l)),
                ya_en_item=_linea_equivalente(item, l.tipo, l.descripcion, equivalencias) is not None,
            ) for l in a.lineas],
        ))
    return out


def _precio_catalogo(db: Session, linea: ApuLinea):
    r = db.get(Recurso, linea.recurso_id) if linea.recurso_id else None
    return None if r is None else r.precio_referencia


# ------------------------------------------------------------------ buscar recursos sueltos
def buscar_recursos(db: Session, item: Item, texto: Optional[str], tipo: Optional[str] = None,
                    biblioteca_ids: Optional[Sequence[int]] = None, limite: int = 10) -> list[RecursoBusquedaOut]:
    """Materiales, mano de obra o equipo de las bibliotecas que coinciden con lo escrito. Si el mismo recurso está en varias
    bibliotecas, sale el de la de menor prioridad (y se cuenta en cuántas más está). Trae la cantidad típica por unidad del ítem."""
    texto = (texto or "").strip()
    if len(texto) < 2:
        return []
    if tipo is not None and tipo not in ("material", "mano_obra", "equipo"):
        raise ValueError("Tipo no válido: usa material, mano_obra o equipo.")
    consulta = select(Recurso, Biblioteca).join(Biblioteca, Recurso.biblioteca_id == Biblioteca.id).where(Recurso.biblioteca_id.is_not(None))
    if tipo:
        consulta = consulta.where(Recurso.tipo == tipo)
    if biblioteca_ids:
        consulta = consulta.where(Recurso.biblioteca_id.in_(list(biblioteca_ids)))
    consulta = consulta.order_by(Biblioteca.prioridad, Biblioteca.id, Recurso.id)
    buscado = preparar(texto)
    q = buscado.tokens
    puntuados: list[tuple[float, int, Recurso, Biblioteca]] = []
    for r, b in db.execute(consulta).all():
        nombre = preparar(r.nombre)
        fuzzy = puntaje(buscado, nombre).valor
        if q and _coincide(q, nombre.tokens):
            puntuados.append((0.8 + 0.2 * fuzzy, b.prioridad or 100, r, b))
        elif fuzzy >= _MINIMO_FUZZY:
            puntuados.append((fuzzy, b.prioridad or 100, r, b))
    puntuados.sort(key=lambda t: (-t[0], t[1], t[2].id))

    grupos: dict[tuple[str, str], list[tuple[Recurso, Biblioteca]]] = {}
    for _, _, r, b in puntuados:
        grupos.setdefault((r.tipo, " ".join(preparar(r.nombre).tokens) or r.nombre.lower()), []).append((r, b))
    elegidos = list(grupos.values())[:limite]
    ids = [r.id for g in elegidos for r, _ in g]
    unidad_item = normalizar_unidad(item.unidad_normalizada or item.unidad)
    muestras: dict[int, list[Decimal]] = {}
    if ids:
        filas = db.execute(
            select(ApuLinea.recurso_id, ApuLinea.cantidad, Apu.unidad_normalizada).join(Apu, ApuLinea.apu_id == Apu.id)
            .where(Apu.biblioteca_id.is_not(None), ApuLinea.recurso_id.in_(ids), ApuLinea.cantidad.is_not(None))).all()
        for rid, cant, ua in filas:
            if cant is not None and Decimal(str(cant)) > 0 and unidad_item and normalizar_unidad(ua) == unidad_item:
                muestras.setdefault(rid, []).append(Decimal(str(cant)))
    equivalencias = equivalencias_srv.indice(db)
    out = []
    for g in elegidos:
        r, b = g[0]
        valores = [v for rr, _ in g for v in muestras.get(rr.id, [])]
        tipica = minimo = maximo = None
        if valores:
            tipica, minimo, maximo = mediana_rango(valores, _SEIS)
        out.append(RecursoBusquedaOut(
            recurso_id=r.id, tipo=r.tipo, nombre=r.nombre, unidad=r.unidad or unidad_por_defecto(r.tipo),
            precio=_txt(r.precio_referencia), biblioteca_id=b.id, biblioteca=b.nombre, prioridad=b.prioridad or 100,
            otras_bibliotecas=len(g) - 1, ya_en_item=_linea_equivalente(item, r.tipo, r.nombre, equivalencias) is not None,
            cantidad_tipica=_txt(tipica), cantidad_minima=_txt(minimo), cantidad_maxima=_txt(maximo), muestras=len(valores),
        ))
    return out


# ------------------------------------------------------------------ añadir al ítem
def _asegurar_apu(db: Session, item: Item) -> Apu:
    if item.apu is None:
        proyecto = item.modulo.proyecto
        apu = Apu(proyecto_id=proyecto.id, nombre=item.descripcion, nombre_normalizado=" ".join(preparar(item.descripcion).tokens),
                  unidad=item.unidad, unidad_normalizada=item.unidad_normalizada)
        db.add(apu)
        db.flush()
        item.apu = apu
    return item.apu


def _aplicar(db: Session, item: Item, tipo: str, nombre: str, unidad: str, cantidad: Optional[Decimal], precio: Optional[Decimal],
             origen_rend: str, recurso_id: Optional[int], equivalencias) -> str:
    """Añade el recurso al APU del ítem o mejora la línea que ya lo es. Devuelve «agregada», «completada» u «omitida»."""
    existente = _linea_equivalente(item, tipo, nombre, equivalencias)
    if existente is not None:
        mejorable = (existente.confianza in ("supuesta", "estimada", "por_defecto")
                     or existente.cantidad is None or existente.precio_unitario is None)
        if not mejorable:
            return "omitida"
        cambio = False
        if cantidad is not None:
            existente.cantidad, existente.origen_rendimiento, cambio = cantidad, origen_rend, True
        if precio is not None:
            existente.precio_unitario, cambio = precio, True
        if not cambio:
            return "omitida"
        if not existente.unidad:
            existente.unidad = (unidad or unidad_por_defecto(tipo))[:20]
        if existente.recurso_id is None:
            existente.recurso_id = recurso_id
        existente.origen_dato = "ambos" if existente.origen_dato == "pliego" else existente.origen_dato
        existente.confianza, existente.estimacion = None, None  # ahora es decisión de la persona
        apu_srv._estado_linea(existente)
        return "completada"

    apu = _asegurar_apu(db, item)
    if precio is None:  # el mismo recurso ya tiene precio en otro ítem del proyecto
        clave = apu_srv.clave_recurso(tipo, nombre)
        for l in apu_srv._lineas_del_proyecto(db, item.modulo.proyecto.id):
            if l.precio_unitario is not None and apu_srv.clave_recurso(l.tipo, l.descripcion) == clave:
                precio = Decimal(l.precio_unitario)
                break
    linea = ApuLinea(
        recurso_id=recurso_id, tipo=tipo, descripcion=nombre, unidad=((unidad or "").strip() or unidad_por_defecto(tipo))[:20],
        cantidad=cantidad, precio_unitario=precio, origen_dato="biblioteca",
        origen_rendimiento=origen_rend if cantidad is not None else "pendiente", requerido_por_pliego=False,
    )
    apu_srv._estado_linea(linea)
    apu.lineas.append(linea)
    return "agregada"


def _cerrar(db: Session, item: Item) -> None:
    db.flush()
    if item.apu is not None:
        apu_srv._recalcular_apus(db, {item.apu.id})
    db.commit()


def agregar_desde_apu(db: Session, item: Item, apu_id: int, linea_ids: Optional[Sequence[int]] = None) -> dict:
    """Copia al ítem los recursos elegidos de un APU de la biblioteca (por omisión, todos). No duplica lo que el ítem ya tiene."""
    origen = db.get(Apu, apu_id)
    if origen is None or origen.biblioteca_id is None:
        raise LookupError("Ese ítem no existe en ninguna biblioteca.")
    equivalencias = equivalencias_srv.indice(db)
    cuenta = {"agregada": 0, "completada": 0, "omitida": 0}
    avisos: list[str] = []
    for l in origen.lineas:
        if linea_ids is not None and l.id not in linea_ids:
            continue
        precio = l.precio_unitario if l.precio_unitario is not None else _precio_catalogo(db, l)
        cant = None if l.cantidad is None else Decimal(str(l.cantidad))
        res = _aplicar(db, item, l.tipo, l.descripcion, l.unidad, cant, None if precio is None else Decimal(str(precio)),
                       l.origen_rendimiento if l.origen_rendimiento not in (None, "pendiente") else "biblioteca", l.recurso_id, equivalencias)
        cuenta[res] += 1
        if res != "omitida" and (cant is None or precio is None):
            avisos.append(f"«{l.descripcion}» se añadió sin {'cantidad' if cant is None else 'precio'}: complétalo en el detalle.")
    _cerrar(db, item)
    return {"agregadas": cuenta["agregada"], "completadas": cuenta["completada"], "omitidas": cuenta["omitida"], "avisos": avisos}


def agregar_recurso(db: Session, item: Item, recurso_id: int, cantidad: Optional[str] = None, precio: Optional[str] = None) -> dict:
    """Añade al ítem un recurso del catálogo de las bibliotecas, con su unidad y su precio de referencia."""
    r = db.get(Recurso, recurso_id)
    if r is None or r.biblioteca_id is None:
        raise LookupError("Ese recurso no existe en ninguna biblioteca.")
    cant = apu_srv._num(cantidad, _SEIS, "La cantidad")
    prec = apu_srv._num(precio, _CUATRO, "El precio")
    if prec is None and r.precio_referencia is not None:
        prec = Decimal(str(r.precio_referencia))
    res = _aplicar(db, item, r.tipo, r.nombre, r.unidad or unidad_por_defecto(r.tipo), cant, prec,
                   "manual" if cant is not None else "pendiente", r.id, equivalencias_srv.indice(db))
    _cerrar(db, item)
    avisos = [f"«{r.nombre}» se añadió sin cantidad: escríbela en el detalle."] if res == "agregada" and cant is None else []
    if res == "omitida":
        avisos.append(f"«{r.nombre}» ya está en el ítem con datos propios: no se cambió.")
    return {"agregadas": int(res == "agregada"), "completadas": int(res == "completada"), "omitidas": int(res == "omitida"), "avisos": avisos}
