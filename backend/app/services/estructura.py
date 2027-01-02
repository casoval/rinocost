"""Edición libre de la estructura de un proyecto importado (B-1, propuesta virtual, DBC) con vuelta a la configuración inicial.

Por defecto lo importado no se mueve ni se borra. Si la persona decide «Editar estructura» (con advertencia) se guarda en
`Proyecto.estructura` una foto de cómo estaba, y al borrar un ítem se guarda además cómo quedó (con su APU). «Volver a la
inicial» repone módulos, orden, numeración, textos y cantidades, devuelve lo borrado y quita lo agregado después. Los precios
y APU de los ítems que siguen en el proyecto NO se tocan.
"""
from __future__ import annotations

import copy
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import Session

from ..db.models import Apu, ApuLinea, DatoTecnicoItem, EspecificacionItem, Item, Modulo, Proyecto, RequisitoRecurso

# Lo que define la estructura: se repone desde la foto. El resto (precio, APU, columnas propias) es trabajo de la persona.
_ESTRUCTURALES = ("numero", "orden", "codigo", "descripcion", "descripcion_original", "unidad", "unidad_normalizada",
                  "cantidad", "cantidad_texto", "pagina", "bloqueado", "original", "origen")


def _a_dict(obj, excluir: set[str] = frozenset()) -> dict:
    out = {}
    for a in sa_inspect(type(obj)).mapper.column_attrs:
        if a.key in excluir:
            continue
        v = getattr(obj, a.key)
        out[a.key] = str(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, (date, datetime)) else copy.deepcopy(v)
    return out


def _valor(cls, clave: str, v):
    """De JSON al tipo de la columna."""
    if v is None:
        return None
    try:
        tipo = sa_inspect(cls).mapper.column_attrs[clave].columns[0].type.python_type
    except NotImplementedError:
        return v
    if tipo is Decimal or (tipo is float and isinstance(v, str)):
        return Decimal(v)
    if tipo in (date, datetime) and isinstance(v, str):
        return tipo.fromisoformat(v)
    return v


def _nuevo(cls, datos: dict, **extra):
    campos = {k: _valor(cls, k, v) for k, v in datos.items() if k not in {"id", *extra}}
    return cls(**campos, **extra)


def _ficha(it: Item) -> dict:
    return dict(item=_a_dict(it), modulo=it.modulo_id,
                especificacion=None if it.especificacion is None else _a_dict(it.especificacion, {"id", "item_id"}),
                requisitos=[_a_dict(r, {"id", "item_id"}) for r in it.requisitos],
                datos=[_a_dict(d, {"id", "item_id"}) for d in it.datos_tecnicos])


def importado(p: Proyecto) -> bool:
    return any(it.bloqueado for m in p.modulos for it in m.items)


def liberar(db: Session, p: Proyecto) -> None:
    if p.estructura is not None:
        return
    if not importado(p):
        raise ValueError("Este proyecto no viene de un documento importado: ya se puede editar libremente.")
    p.estructura = dict(
        modulos=[_a_dict(m) for m in p.modulos], items=[_ficha(it) for m in p.modulos for it in m.items],
        alertas={str(a.id): a.item_numero for a in p.alertas if a.item_numero is not None},
        numeracion=copy.deepcopy(p.numeracion), borrados={}, modulos_borrados=[])
    db.commit()


def al_borrar_item(db: Session, it: Item) -> None:
    """Antes de borrar: cómo estaba el ítem y su APU, para devolverlos con la configuración inicial."""
    p = it.modulo.proyecto
    if p.estructura is None:
        return
    apu = db.get(Apu, it.apu_id) if it.apu_id else None
    ficha = _ficha(it)
    if apu is not None and apu.proyecto_id == p.id:
        ficha["apu"] = dict(apu=_a_dict(apu, {"id", "proyecto_id"}), lineas=[_a_dict(l, {"id", "apu_id"}) for l in apu.lineas])
    e = copy.deepcopy(p.estructura)
    e["borrados"][str(it.id)] = ficha
    p.estructura = e


def al_borrar_modulo(m: Modulo) -> None:
    p = m.proyecto
    if p.estructura is not None:
        e = copy.deepcopy(p.estructura)
        e["modulos_borrados"].append(m.id)
        p.estructura = e


def renumerar(p: Proyecto, items: list[Item]) -> None:
    """En edición libre el N° sigue el orden en pantalla; los avisos que apuntan a un ítem lo siguen."""
    cambios = {it.numero: n for n, it in enumerate(items, start=1)}
    for a in p.alertas:
        if a.item_numero is not None:
            a.item_numero = cambios.get(a.item_numero)
    for n, it in enumerate(items, start=1):
        it.numero = n


def restaurar(db: Session, p: Proyecto) -> None:
    e = p.estructura
    if e is None:
        raise ValueError("El proyecto ya está en su configuración inicial.")
    idos = set(e["borrados"])
    actuales = {it.id: it for m in p.modulos for it in m.items if str(it.id) not in idos}  # un id borrado puede reutilizarse
    existentes = {m.id: m for m in p.modulos if m.id not in e["modulos_borrados"]}
    modulos: dict[int, Modulo] = {}
    for datos in e["modulos"]:
        m = existentes.get(datos["id"])
        if m is None:
            m = _nuevo(Modulo, {k: v for k, v in datos.items() if k != "proyecto_id"})
            p.modulos.append(m)
        else:
            for k in ("codigo", "nombre", "nombre_original", "orden"):
                setattr(m, k, datos[k])
        modulos[datos["id"]] = m
    db.flush()

    conservados: set[int] = set()
    for ficha in e["items"]:
        inicial = ficha["item"]
        destino = modulos[ficha["modulo"]]
        it = actuales.get(inicial["id"])
        if it is None:
            guardado = e["borrados"].get(str(inicial["id"])) or ficha
            it = _nuevo(Item, {k: v for k, v in guardado["item"].items() if k not in ("modulo_id", "apu_id")})
            if guardado["especificacion"]:
                it.especificacion = _nuevo(EspecificacionItem, guardado["especificacion"])
            it.requisitos = [_nuevo(RequisitoRecurso, r) for r in guardado["requisitos"]]
            it.datos_tecnicos = [_nuevo(DatoTecnicoItem, d) for d in guardado["datos"]]
            if guardado.get("apu"):
                apu = _nuevo(Apu, guardado["apu"]["apu"], proyecto_id=p.id)
                apu.lineas = [_nuevo(ApuLinea, l) for l in guardado["apu"]["lineas"]]
                p.apus.append(apu)
                db.flush()
                it.apu_id = apu.id
            else:
                compartido = db.get(Apu, guardado["item"]["apu_id"]) if guardado["item"].get("apu_id") else None
                if compartido is not None and compartido.proyecto_id == p.id:
                    it.apu_id = compartido.id
                elif it.modo_precio == "apu":
                    it.modo_precio, it.precio_unitario = "pendiente", None
            destino.items.append(it)
        else:
            it.modulo = destino
        for k in _ESTRUCTURALES:
            setattr(it, k, _valor(Item, k, inicial[k]))
        db.flush()
        conservados.add(it.id)

    for m in list(p.modulos):  # lo agregado después de liberar
        for it in list(m.items):
            if it.id not in conservados:
                apu = db.get(Apu, it.apu_id) if it.apu_id else None
                it.apu_id = None
                m.items.remove(it)
                db.flush()
                if apu is not None and apu.proyecto_id == p.id and db.scalars(select(Item.id).where(Item.apu_id == apu.id)).first() is None:
                    db.delete(apu)
    for m in list(p.modulos):
        if m not in modulos.values():
            p.modulos.remove(m)
    for a in p.alertas:
        if str(a.id) in e["alertas"]:
            a.item_numero = e["alertas"][str(a.id)]
    p.numeracion = e["numeracion"]
    p.estructura = None
    db.commit()
    db.expire(p)


def para_copia(e: dict | None, modulos: dict[int, int], items: dict[int, int], alertas: dict[int, int]) -> dict | None:
    """La foto de un proyecto duplicado apunta a los ids de la copia; lo que no se copió queda con un id imposible."""
    if e is None:
        return None
    e = copy.deepcopy(e)
    de = lambda mapa, i: mapa.get(i, -abs(i))
    for m in e["modulos"]:
        m["id"] = de(modulos, m["id"])
    for f in e["items"]:
        f["modulo"], f["item"]["id"] = de(modulos, f["modulo"]), de(items, f["item"]["id"])
    e["borrados"] = {str(de(items, int(k))): v for k, v in e["borrados"].items()}
    e["modulos_borrados"] = [de(modulos, i) for i in e["modulos_borrados"]]
    e["alertas"] = {str(de(alertas, int(k))): v for k, v in e["alertas"].items()}
    return e
