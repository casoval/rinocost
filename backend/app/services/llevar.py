"""Llevar ítems de un proyecto a una biblioteca: primero se revisa qué hay de nuevo, igual o parecido y luego se aplica lo elegido."""
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher

from sqlalchemy import select

from ..db.models import Apu, ApuLinea, Recurso
from ..importers.b1_parser import normalizar_unidad
from ..importers.simbolos import clave_nombre
from . import editor_biblioteca as ed
from .bibliotecas import mismo_nombre

UMBRAL = 0.8


def _num(v):
    return None if v is None else Decimal(str(v))


def _txt(v):
    return None if v is None else format(_num(v).normalize(), "f")


def clave(l) -> str:
    """Mismo recurso con otro precio = otra fila, para decidir cada precio por separado."""
    return f"{l.tipo}|{clave_nombre(l.descripcion[:200])}|{normalizar_unidad(l.unidad)}|{_txt(l.precio_unitario)}"


def _parecido(nombre, candidatos):
    """(objeto, razón) del más parecido, o None."""
    puntos = [(SequenceMatcher(None, nombre, c.nombre_normalizado).ratio(), c) for c in candidatos]
    mejor = max(puntos, key=lambda p: p[0], default=None)
    return mejor[1] if mejor and mejor[0] >= UMBRAL else None


def _items(proyecto, ids):
    todos = {i.id: i for m in proyecto.modulos for i in m.items}
    if any(i not in todos for i in ids):
        raise LookupError("Algún ítem ya no está en el proyecto.")
    return [todos[i] for i in ids]


def _item_existente(b, item):
    n = ed._nn(item.descripcion[:300])
    misma = [a for a in b.apus if a.unidad_normalizada == normalizar_unidad(item.unidad)]
    exacto = next((a for a in misma if a.nombre_normalizado == n and mismo_nombre(a.nombre, item.descripcion[:300])), None)  # «TUBO 32 mm» no es «TUBO 400 mm»
    if exacto is not None:
        return "existe", exacto
    p = _parecido(n, misma)
    return ("parecido", p) if p is not None else ("nuevo", None)


def revisar(proyecto, b, ids) -> dict:
    items, recursos = [], {}
    for it in _items(proyecto, ids):
        estado, a = _item_existente(b, it)
        lineas = it.apu.lineas if it.apu else []
        items.append({"item_id": it.id, "numero": it.numero, "descripcion": it.descripcion, "unidad": it.unidad,
                      "estado": estado, "en_biblioteca": a.nombre if a else None, "lineas": len(lineas)})
        for l in lineas:
            k = clave(l)
            if k in recursos:
                continue
            r = ed._buscar_recurso(b, l.tipo, l.descripcion[:200], l.unidad)
            if r is not None:
                est = "igual" if _num(r.precio_referencia) == _num(l.precio_unitario) else "precio_distinto"
            else:
                r = _parecido(ed._nn(l.descripcion[:200]), [x for x in b.recursos if x.tipo == l.tipo])
                est = "parecido" if r is not None else "nuevo"
            recursos[k] = {"clave": k, "tipo": l.tipo, "nombre": l.descripcion, "unidad": l.unidad, "precio": _txt(l.precio_unitario),
                           "estado": est, "en_biblioteca": f"{r.nombre} ({r.unidad})" if r else None,
                           "precio_biblioteca": _txt(r.precio_referencia) if r else None}
    return {"items": items, "recursos": list(recursos.values())}


def aplicar(db, proyecto, b, items: dict, recursos: dict) -> dict:
    """items: {id: crear|reemplazar|omitir}. recursos: {clave: biblioteca|actualizar|aparte}. Todo o nada."""
    hechos, resueltos, actualizados = 0, {}, set()
    try:
        for it in _items(proyecto, list(items)):
            accion = items[it.id]
            if accion == "omitir":
                continue
            estado, a = _item_existente(b, it)
            if accion == "reemplazar":
                if a is None:
                    raise ValueError(f"No hay un ítem que reemplazar para «{it.descripcion}».")
                a.lineas.clear()
            else:
                a = Apu(nombre=it.descripcion[:300], nombre_normalizado=ed._nn(it.descripcion[:300]), unidad=it.unidad,
                        unidad_normalizada=normalizar_unidad(it.unidad), fecha=date.today(), codigo=ed.codigo_item(db, b.id))
                b.apus.append(a)
                db.flush()
            for l in (it.apu.lineas if it.apu else []):
                k = clave(l)
                if k not in resueltos:
                    resueltos[k] = _recurso(db, b, l, recursos.get(k, "biblioteca"), actualizados)
                r, precio = resueltos[k]
                a.lineas.append(ApuLinea(recurso_id=r.id, tipo=r.tipo, descripcion=r.nombre, unidad=r.unidad, cantidad=l.cantidad,
                                         precio_unitario=precio, fecha_precio=l.fecha_del_precio() if precio == _num(l.precio_unitario) else r.fecha_cotizacion, origen_dato="manual", origen_rendimiento=l.origen_rendimiento,
                                         estado=ed._estado(l.cantidad, precio)))
            it.codigo_interno = a.codigo
            hechos += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"guardados": hechos}


def _recurso(db, b, l, accion, actualizados):
    """(recurso de la biblioteca, precio con el que queda la línea)."""
    nombre, precio = l.descripcion[:200], _num(l.precio_unitario)
    r = ed._buscar_recurso(b, l.tipo, nombre, l.unidad)
    if r is None and accion != "aparte":
        r = _parecido(ed._nn(nombre), [x for x in b.recursos if x.tipo == l.tipo])
    if r is None or accion == "aparte":
        final, n = nombre, 2
        while ed._buscar_recurso(b, l.tipo, final, l.unidad) is not None:
            final, n = f"{nombre[:190]} ({n})", n + 1
        r = Recurso(tipo=l.tipo, nombre=final, nombre_normalizado=ed._nn(final), unidad=l.unidad, precio_referencia=precio,
                    codigo=ed.codigo_recurso(db, b.id, l.tipo), fecha_cotizacion=l.fecha_del_precio())
        b.recursos.append(r)
        db.flush()
        return r, precio
    if accion == "actualizar" and precio is not None:
        if r.id in actualizados:
            raise ValueError(f"«{r.nombre}» tiene dos precios: solo uno puede actualizar la biblioteca; guarda el otro como recurso aparte.")
        actualizados.add(r.id)
        if _num(r.precio_referencia) != precio:
            r.precio_referencia, r.fecha_cotizacion = precio, l.fecha_del_precio()
            for x in db.scalars(select(ApuLinea).join(Apu, Apu.id == ApuLinea.apu_id).where(ApuLinea.recurso_id == r.id, Apu.biblioteca_id == b.id)).all():
                x.precio_unitario, x.estado = precio, ed._estado(x.cantidad, precio)
    return r, _num(r.precio_referencia) if r.precio_referencia is not None else precio
