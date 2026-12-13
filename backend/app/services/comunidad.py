"""Comunidad: publicar bibliotecas, plantillas y proyectos, verlos, llevarlos a la cuenta propia, calificarlos y comentarlos.

Cómo se cuida lo ajeno (leer junto con db/alcance.py)
  * Cada persona solo «ve» sus propios datos: una sesión con dueño no encuentra nada de otra persona. Para mostrar lo que alguien
    publicó, el CONTENIDO se lee con una sesión SIN dueño (`_lector`) y solo después de comprobar en `puede_ver` que esa persona tiene
    derecho a esa publicación. Nunca se devuelve ni se guarda un objeto de esa sesión en la sesión de la persona.
  * LLEVAR a la cuenta = leer una copia en datos simples (diccionarios) y escribirla con la sesión de la persona. Así todo lo nuevo
    nace con su dueño y pasa por los límites de su plan, igual que si lo hubiera creado a mano. La copia es independiente: no deja
    ningún vínculo con el original (ni `origen_apu_id`), y si el autor la cambia o la borra, la copia no se entera.
  * Visibilidad: «publica» (cualquiera, incluso sin cuenta), «usuarios» (solo las personas elegidas por el autor) y «privada»
    (solo el autor: queda guardada la ficha pero nadie más la ve). Una publicación «retirada» por el administrador solo la ve su autor.
  * Calificar: 1 a 5 estrellas, una por persona (volver a calificar reemplaza), nunca la propia. Comentar: el autor puede
    deshabilitar los comentarios; mientras estén deshabilitados no se muestran ni se aceptan nuevos (los ya escritos se conservan).
"""
import io
import re
import unicodedata
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Sequence

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..auditoria import registrar
from ..auth import servicio as cuentas
from ..db.models import (
    Apu, ApuLinea, Biblioteca, Calificacion, Comentario, ForoRespuesta, ForoTema, GrupoApu, Item, Modulo, PerfilComunidad, Proyecto, Publicacion,
    PublicacionAcceso, PublicacionLlevada, Recurso, Region, Reporte, Sesion, Usuario, _ahora,
)
from ..importers.b1_parser import normalizar_unidad
from . import intercambio, unidades
from . import plantillas as plantillas_srv
from .bibliotecas import _nombre_normalizado

TIPOS = ("biblioteca", "plantilla", "proyecto")
VISIBILIDADES = ("publica", "usuarios", "privada")
ORDENES = ("recientes", "mejor_calificadas", "mas_llevadas")
MAX_COMENTARIO = 1000
MAX_FILAS_VISTA_PREVIA = 3000


class ErrorComunidad(Exception):
    """Error que se le puede mostrar a la persona. `codigo` es el HTTP que le corresponde."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.mensaje, self.codigo = mensaje, codigo


def _lector(db: Session) -> Session:
    """Sesión SIN dueño sobre la misma base: solo para LEER el contenido de lo publicado, y solo tras `puede_ver`."""
    return Session(bind=db.get_bind(), expire_on_commit=False, autoflush=False)


def _limpio(texto: Optional[str], maximo: int) -> str:
    return " ".join((texto or "").split())[:maximo]


def _t(modelo):
    return modelo.__table__.c


# ---------------------------------------------------------------------------------------------------- visibilidad
def _objeto_existe():
    """La publicación apunta a algo que todavía existe (en bases sin claves foráneas el borrado en cascada no ocurre)."""
    return or_(
        and_(Publicacion.tipo == "biblioteca", Publicacion.biblioteca_id.in_(select(_t(Biblioteca).id))),
        and_(Publicacion.tipo != "biblioteca", Publicacion.proyecto_id.in_(select(_t(Proyecto).id))),
    )


def _filtro_catalogo(uid: Optional[int]):
    """Lo que se ve en el catálogo común: lo público, y lo que alguien compartió con esta persona."""
    cond = [Publicacion.visibilidad == "publica"]
    if uid is not None:
        cond.append(and_(Publicacion.visibilidad == "usuarios",
                         Publicacion.id.in_(select(PublicacionAcceso.publicacion_id).where(PublicacionAcceso.usuario_id == uid))))
    return and_(Publicacion.estado == "activa", _objeto_existe(), or_(*cond))


def puede_ver(db: Session, pub: Publicacion, uid: Optional[int], es_admin: bool = False) -> bool:
    if uid is not None and (pub.usuario_id == uid or es_admin):
        return True
    if pub.estado != "activa" or pub.visibilidad == "privada":
        return False
    if pub.visibilidad == "publica":
        return True
    return uid is not None and db.scalar(select(PublicacionAcceso.id).where(
        PublicacionAcceso.publicacion_id == pub.id, PublicacionAcceso.usuario_id == uid)) is not None


def obtener(db: Session, pub_id: int, uid: Optional[int] = None, es_admin: bool = False) -> Publicacion:
    """La publicación, o 404 si no existe o esta persona no tiene derecho a verla (no se distingue: no se revela que existe)."""
    pub = db.get(Publicacion, pub_id)
    if pub is None or not puede_ver(db, pub, uid, es_admin) or not _existe_objeto(db, pub):
        raise ErrorComunidad("Esa publicación no existe o no está disponible.", 404)
    return pub


def _existe_objeto(db: Session, pub: Publicacion) -> bool:
    tabla, columna = (_t(Biblioteca), pub.biblioteca_id) if pub.tipo == "biblioteca" else (_t(Proyecto), pub.proyecto_id)
    return columna is not None and db.scalar(select(tabla.id).where(tabla.id == columna)) is not None


# ---------------------------------------------------------------------------------------------------- tarjetas
def _estrellas_y_llevadas(db: Session, ids: Sequence[int]) -> tuple[dict, dict]:
    if not ids:
        return {}, {}
    cal = {pid: (float(p), int(n)) for pid, p, n in db.execute(
        select(Calificacion.publicacion_id, func.avg(Calificacion.estrellas), func.count()).where(Calificacion.publicacion_id.in_(ids))
        .group_by(Calificacion.publicacion_id)).all()}
    llev = dict(db.execute(select(PublicacionLlevada.publicacion_id, func.count()).where(PublicacionLlevada.publicacion_id.in_(ids))
                           .group_by(PublicacionLlevada.publicacion_id)).all())
    return cal, llev


def _cifras(db: Session, pubs: Sequence[Publicacion]) -> dict[int, dict]:
    """Cuánto trae cada publicación (ítems, recursos o módulos), con consultas por lotes."""
    out: dict[int, dict] = {p.id: {} for p in pubs}
    bib = {p.biblioteca_id: p.id for p in pubs if p.tipo == "biblioteca" and p.biblioteca_id}
    pro = {p.proyecto_id: p.id for p in pubs if p.tipo != "biblioteca" and p.proyecto_id}
    # Lo compartido solo en parte se cuenta aparte, sobre lo elegido: las cifras no deben delatar el resto.
    for p in pubs:
        if p.seleccion is None:
            continue
        ids = p.seleccion
        if p.tipo == "biblioteca":
            A, L = _t(Apu), _t(ApuLinea)
            vivos = list(db.scalars(select(A.id).where(A.biblioteca_id == p.biblioteca_id, A.id.in_(ids))).all())
            out[p.id] = {"items": len(vivos), "recursos": db.scalar(select(func.count(func.distinct(L.recurso_id))).where(L.apu_id.in_(vivos))) or 0}
            bib.pop(p.biblioteca_id, None)
        else:
            I, M = _t(Item), _t(Modulo)
            n, m = db.execute(select(func.count(I.id), func.count(func.distinct(I.modulo_id))).join(Modulo.__table__, I.modulo_id == M.id)
                              .where(M.proyecto_id == p.proyecto_id, I.id.in_(ids))).one()
            out[p.id] = {"items": n, "modulos": m}
            pro.pop(p.proyecto_id, None)
    if bib:
        for bid, n in db.execute(select(_t(Apu).biblioteca_id, func.count()).where(_t(Apu).biblioteca_id.in_(bib)).group_by(_t(Apu).biblioteca_id)).all():
            out[bib[bid]]["items"] = n
        for bid, n in db.execute(select(_t(Recurso).biblioteca_id, func.count()).where(_t(Recurso).biblioteca_id.in_(bib)).group_by(_t(Recurso).biblioteca_id)).all():
            out[bib[bid]]["recursos"] = n
    if pro:
        for prid, n in db.execute(select(_t(Modulo).proyecto_id, func.count()).where(_t(Modulo).proyecto_id.in_(pro)).group_by(_t(Modulo).proyecto_id)).all():
            out[pro[prid]]["modulos"] = n
        for prid, n in db.execute(select(_t(Modulo).proyecto_id, func.count(_t(Item).id)).join(Item.__table__, _t(Item).modulo_id == _t(Modulo).id)
                                  .where(_t(Modulo).proyecto_id.in_(pro)).group_by(_t(Modulo).proyecto_id)).all():
            out[pro[prid]]["items"] = n
    for c in out.values():
        c.setdefault("items", 0)
    return out


def _url_foto(uid: int, version: int) -> str:
    return f"/comunidad/usuarios/{uid}/foto?v={version}"


def identidades(db: Session, ids) -> dict[int, dict]:
    """Cómo se presenta cada persona en la comunidad: su alias (o su nombre si no puso uno), su foto y su ciudad. NUNCA el correo."""
    ids = set(ids)
    if not ids:
        return {}
    out = {i: {"id": i, "nombre": n, "foto": None, "ciudad": None, "bio": None, "tiene_alias": False}
           for i, n in db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(ids))).all()}
    for i, alias, ciudad, bio, ver, hay in db.execute(
            select(PerfilComunidad.usuario_id, PerfilComunidad.alias, PerfilComunidad.ciudad, PerfilComunidad.bio, PerfilComunidad.foto_version,
                   PerfilComunidad.foto.is_not(None)).where(PerfilComunidad.usuario_id.in_(ids))).all():
        if i not in out:
            continue
        if alias:
            out[i].update(nombre=alias, tiene_alias=True)
        out[i].update(ciudad=ciudad, bio=bio, foto=_url_foto(i, ver or 0) if hay else None)
    return out


def _autor(ident: dict, uid: int) -> dict:
    a = ident.get(uid)
    return {"id": uid, "nombre": a["nombre"] if a else "Cuenta eliminada", "foto": a["foto"] if a else None, "ciudad": a["ciudad"] if a else None}


def _tarjetas(db: Session, pubs: Sequence[Publicacion], uid: Optional[int]) -> list[dict]:
    ids = [p.id for p in pubs]
    cal, llev = _estrellas_y_llevadas(db, ids)
    cifras = _cifras(db, pubs)
    autores = identidades(db, {p.usuario_id for p in pubs})
    mias = set(db.scalars(select(PublicacionLlevada.publicacion_id).where(PublicacionLlevada.usuario_id == uid, PublicacionLlevada.publicacion_id.in_(ids))).all()) \
        if uid is not None and ids else set()
    out = []
    for p in pubs:
        prom, n = cal.get(p.id, (None, 0))
        out.append({
            "id": p.id, "tipo": p.tipo, "titulo": p.titulo, "descripcion": p.descripcion, "visibilidad": p.visibilidad, "estado": p.estado,
            "autor": _autor(autores, p.usuario_id), "es_mia": uid is not None and p.usuario_id == uid,
            "precios": {"ciudad": p.precios_ciudad, "moneda": p.precios_moneda, "fecha": p.precios_fecha},
            "calificacion": {"promedio": None if prom is None else round(prom, 1), "total": n},
            "llevadas": int(llev.get(p.id, 0)), "ya_llevada": p.id in mias, "cifras": cifras[p.id],
            "parcial": p.seleccion is not None,
            "comentarios_habilitados": p.comentarios_habilitados, "creado_en": p.creado_en, "actualizado_en": p.actualizado_en,
            "objeto_id": p.biblioteca_id if p.tipo == "biblioteca" else p.proyecto_id,
        })
    return out


# ---------------------------------------------------------------------------------------------------- catálogo y perfil
def catalogo(db: Session, uid: Optional[int], q: str = "", tipo: str = "", orden: str = "recientes", autor_id: Optional[int] = None,
             pagina: int = 1, por_pagina: int = 24, ciudad: str = "") -> dict:
    if tipo and tipo not in TIPOS:
        raise ErrorComunidad("Tipo desconocido: usa «biblioteca», «plantilla» o «proyecto».")
    if orden not in ORDENES:
        raise ErrorComunidad(f"Orden desconocido: usa {', '.join(ORDENES)}.")
    cond = [_filtro_catalogo(uid)]
    if autor_id is not None:
        cond = [and_(Publicacion.usuario_id == autor_id, _filtro_catalogo(uid))]   # en su perfil nadie ve de más: mismas reglas
    if tipo:
        cond.append(Publicacion.tipo == tipo)
    texto = _limpio(q, 80)
    if texto:
        # Se busca por lo que la persona muestra: su alias; solo si no puso alias, su nombre (así no se «descubre» el nombre real de un alias).
        con_alias = select(PerfilComunidad.usuario_id).where(PerfilComunidad.alias.is_not(None))
        autores = select(Usuario.id).where(or_(
            Usuario.id.in_(select(PerfilComunidad.usuario_id).where(PerfilComunidad.alias.icontains(texto, autoescape=True))),
            and_(Usuario.id.not_in(con_alias), Usuario.nombre.icontains(texto, autoescape=True))))
        cond.append(or_(Publicacion.titulo.icontains(texto, autoescape=True), Publicacion.descripcion.icontains(texto, autoescape=True),
                        Publicacion.precios_ciudad.icontains(texto, autoescape=True), Publicacion.usuario_id.in_(autores)))
    lugar = _limpio(ciudad, 120)
    if lugar:
        cond.append(Publicacion.precios_ciudad.icontains(lugar, autoescape=True))
    cal = (select(Calificacion.publicacion_id.label("pid"), func.avg(Calificacion.estrellas).label("prom"), func.count().label("n"))
           .group_by(Calificacion.publicacion_id).subquery())
    llev = select(PublicacionLlevada.publicacion_id.label("pid"), func.count().label("n")).group_by(PublicacionLlevada.publicacion_id).subquery()
    cons = select(Publicacion).outerjoin(cal, cal.c.pid == Publicacion.id).outerjoin(llev, llev.c.pid == Publicacion.id).where(*cond)
    if orden == "mejor_calificadas":
        # Con pocas calificaciones el promedio engaña: se suaviza hacia 3 con 3 votos «de ajuste» (promedio bayesiano simple).
        puntaje = (func.coalesce(cal.c.prom, 0) * func.coalesce(cal.c.n, 0) + 3 * 3) / (func.coalesce(cal.c.n, 0) + 3)
        cons = cons.order_by(puntaje.desc(), Publicacion.creado_en.desc(), Publicacion.id.desc())
    elif orden == "mas_llevadas":
        cons = cons.order_by(func.coalesce(llev.c.n, 0).desc(), Publicacion.creado_en.desc(), Publicacion.id.desc())
    else:
        cons = cons.order_by(Publicacion.creado_en.desc(), Publicacion.id.desc())
    total = db.scalar(select(func.count()).select_from(cons.order_by(None).subquery())) or 0
    por_pagina = max(1, min(por_pagina, 60))
    pagina = max(1, pagina)
    pubs = db.scalars(cons.limit(por_pagina).offset((pagina - 1) * por_pagina)).all()
    return {"total": total, "pagina": pagina, "por_pagina": por_pagina, "publicaciones": _tarjetas(db, pubs, uid)}


def resumen(db: Session) -> dict:
    """Cifras públicas para la portada (solo lo que cualquiera puede ver)."""
    vis = _filtro_catalogo(None)
    pubs = db.scalar(select(func.count()).select_from(Publicacion).where(vis)) or 0
    autores = db.scalar(select(func.count(func.distinct(Publicacion.usuario_id))).where(vis)) or 0
    llevadas = db.scalar(select(func.count()).select_from(PublicacionLlevada).where(PublicacionLlevada.publicacion_id.in_(select(Publicacion.id).where(vis)))) or 0
    ciudades = [c for c, _ in db.execute(select(Publicacion.precios_ciudad, func.count().label("n")).where(vis, Publicacion.precios_ciudad.is_not(None))
                                         .group_by(Publicacion.precios_ciudad).order_by(func.count().desc(), Publicacion.precios_ciudad).limit(40)).all()]
    return {"publicaciones": pubs, "autores": autores, "llevadas": llevadas, "ciudades": ciudades}


def perfil(db: Session, usuario_id: int, uid: Optional[int]) -> dict:
    u = db.get(Usuario, usuario_id)
    if u is None or not u.activo:
        raise ErrorComunidad("Esa persona no existe.", 404)
    ident = identidades(db, [u.id])[u.id]
    vis = and_(Publicacion.usuario_id == usuario_id, _filtro_catalogo(uid))
    pubs = db.scalars(select(Publicacion).where(vis).order_by(Publicacion.creado_en.desc(), Publicacion.id.desc())).all()
    tarjetas = _tarjetas(db, pubs, uid)
    votos = sum(t["calificacion"]["total"] for t in tarjetas)
    suma = sum((t["calificacion"]["promedio"] or 0) * t["calificacion"]["total"] for t in tarjetas)
    from . import foro   # aquí y no arriba: el foro importa este módulo
    return {
        "id": u.id, "nombre": ident["nombre"], "foto": ident["foto"], "ciudad": ident["ciudad"], "bio": ident["bio"],
        "miembro_desde": u.creado_en, "es_yo": uid is not None and uid == u.id, "puede_reportar": uid is not None and uid != u.id,
        "estadisticas": {"publicaciones": len(tarjetas), "llevadas": sum(t["llevadas"] for t in tarjetas),
                         "calificaciones": votos, "promedio": round(suma / votos, 1) if votos else None},
        "foro": foro.estadisticas_de(db, u.id),
        "publicaciones": tarjetas,
    }


def mias(db: Session, uid: int) -> list[dict]:
    """Todo lo que la persona publicó, en cualquier visibilidad, para marcarlo en sus pantallas."""
    pubs = db.scalars(select(Publicacion).where(Publicacion.usuario_id == uid, _objeto_existe()).order_by(Publicacion.creado_en.desc())).all()
    return _tarjetas(db, pubs, uid)


# ---------------------------------------------------------------------------------------------------- detalle
def _costo(filas) -> dict[int, tuple[Optional[str], bool]]:
    return {aid: (None if total is None else f"{Decimal(str(total)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}", bool(faltan))
            for aid, total, faltan in filas}


def _con_ancestros(grupos: dict, usados) -> set:
    """Los grupos que hacen falta para ubicar lo compartido: los que lo contienen y sus padres."""
    dentro: set = set()
    for g in usados:
        while g in grupos and g not in dentro:
            dentro.add(g)
            g = grupos[g]["padre_id"]
    return dentro


def _contenido_biblioteca(lector: Session, bid: int, seleccion: Optional[Sequence[int]] = None, tope: Optional[int] = MAX_FILAS_VISTA_PREVIA) -> dict:
    grupos = [{"id": g.id, "nombre": g.nombre, "padre_id": g.padre_id} for g in lector.scalars(
        select(GrupoApu).where(GrupoApu.biblioteca_id == bid).order_by(GrupoApu.orden, GrupoApu.id)).all()]
    cond = [_t(Apu).biblioteca_id == bid] + ([] if seleccion is None else [_t(Apu).id.in_(seleccion)])
    consulta = select(_t(Apu).id, _t(Apu).codigo, _t(Apu).nombre, _t(Apu).unidad, _t(Apu).grupo_id).where(*cond).order_by(_t(Apu).id)
    apus = lector.execute(consulta if tope is None else consulta.limit(tope + 1)).all()
    total = lector.scalar(select(func.count()).where(*cond)) or 0
    if seleccion is not None:
        dentro = _con_ancestros({g["id"]: g for g in grupos}, {a.grupo_id for a in apus})
        grupos = [g for g in grupos if g["id"] in dentro]
    ids = [a.id for a in apus[:tope]]
    L = _t(ApuLinea)
    costos = _costo(lector.execute(select(L.apu_id, func.sum(L.cantidad * L.precio_unitario),
                                          func.sum(case((or_(L.cantidad.is_(None), L.precio_unitario.is_(None)), 1), else_=0)))
                                   .where(L.apu_id.in_(ids)).group_by(L.apu_id)).all()) if ids else {}
    lineas = dict(lector.execute(select(L.apu_id, func.count()).where(L.apu_id.in_(ids)).group_by(L.apu_id)).all()) if ids else {}
    items = []
    for a in apus[:tope]:
        costo, incompleto = costos.get(a.id, (None, False))
        items.append({"id": a.id, "codigo": a.codigo, "nombre": a.nombre, "unidad": a.unidad, "grupo_id": a.grupo_id,
                      "lineas": int(lineas.get(a.id, 0)), "costo_directo": costo, "incompleto": incompleto})
    return {"grupos": grupos, "items": items, "total_items": total, "truncado": tope is not None and total > tope}


def _contenido_proyecto(lector: Session, prid: int, seleccion: Optional[Sequence[int]] = None, tope: Optional[int] = MAX_FILAS_VISTA_PREVIA) -> dict:
    modulos = lector.execute(select(_t(Modulo).id, _t(Modulo).codigo, _t(Modulo).nombre).where(_t(Modulo).proyecto_id == prid).order_by(_t(Modulo).orden)).all()
    mids = [m.id for m in modulos]
    cond = [_t(Item).modulo_id.in_(mids)] + ([] if seleccion is None else [_t(Item).id.in_(seleccion)])
    consulta = select(_t(Item).id, _t(Item).modulo_id, _t(Item).descripcion, _t(Item).unidad, _t(Item).cantidad_texto).where(*cond).order_by(_t(Item).modulo_id, _t(Item).orden)
    filas = lector.execute(consulta if tope is None else consulta.limit(tope + 1)).all() if mids else []
    por_modulo: dict[int, list] = {}
    for f in filas[:tope]:
        por_modulo.setdefault(f.modulo_id, []).append({"id": f.id, "descripcion": f.descripcion, "unidad": f.unidad, "cantidad": f.cantidad_texto})
    total = lector.scalar(select(func.count()).where(*cond)) if mids else 0
    if seleccion is not None:
        modulos = [m for m in modulos if m.id in por_modulo]
    return {"modulos": [{"id": m.id, "codigo": m.codigo, "nombre": m.nombre, "items": por_modulo.get(m.id, [])} for m in modulos],
            "total_items": total or 0, "truncado": tope is not None and (total or 0) > tope}


def detalle(db: Session, pub_id: int, uid: Optional[int], es_admin: bool = False) -> dict:
    pub = obtener(db, pub_id, uid, es_admin)
    tarjeta = _tarjetas(db, [pub], uid)[0]
    with _lector(db) as lector:
        contenido = (_contenido_biblioteca(lector, pub.biblioteca_id, pub.seleccion) if pub.tipo == "biblioteca"
                     else _contenido_proyecto(lector, pub.proyecto_id, pub.seleccion))
    es_autor = uid is not None and pub.usuario_id == uid
    distribucion = {str(i): 0 for i in range(1, 6)}
    for est, n in db.execute(select(Calificacion.estrellas, func.count()).where(Calificacion.publicacion_id == pub.id).group_by(Calificacion.estrellas)).all():
        distribucion[str(est)] = n
    mi = db.scalar(select(Calificacion.estrellas).where(Calificacion.publicacion_id == pub.id, Calificacion.usuario_id == uid)) if uid is not None else None
    comentarios = []
    if pub.comentarios_habilitados:
        filas = db.scalars(select(Comentario).where(Comentario.publicacion_id == pub.id).order_by(Comentario.creado_en.desc(), Comentario.id.desc()).limit(200)).all()
        quienes = identidades(db, {c.usuario_id for c in filas})
        for c in filas:
            comentarios.append({"id": c.id, "texto": c.texto, "creado_en": c.creado_en, "autor": _autor(quienes, c.usuario_id),
                                "puede_borrar": uid is not None and (c.usuario_id == uid or es_autor or es_admin),
                                "puede_reportar": uid is not None and c.usuario_id != uid})
    return {
        **tarjeta, "contenido": contenido, "distribucion": distribucion, "mi_calificacion": mi,
        "puede_calificar": uid is not None and not es_autor and pub.estado == "activa",
        "puede_comentar": uid is not None and pub.comentarios_habilitados and pub.estado == "activa",
        "puede_reportar": uid is not None and not es_autor,
        "comentarios": comentarios, "motivo_retiro": pub.motivo_retiro if (es_autor or es_admin) else None,
        "con_acceso": con_acceso(db, pub) if es_autor else None,
        "seleccion": pub.seleccion if es_autor else None,
    }


def con_acceso(db: Session, pub: Publicacion) -> list[dict]:
    filas = db.execute(select(Usuario.id, Usuario.nombre, Usuario.correo).join(PublicacionAcceso, PublicacionAcceso.usuario_id == Usuario.id)
                       .where(PublicacionAcceso.publicacion_id == pub.id).order_by(Usuario.nombre)).all()
    return [{"id": i, "nombre": n, "correo": c} for i, n, c in filas]


# ---------------------------------------------------------------------------------------------------- publicar y editar
def contenido_propio(db: Session, tipo: str, objeto_id: int) -> dict:
    """Todo lo que tiene algo MÍO, para elegir qué compartir."""
    if tipo == "biblioteca":
        if db.get(Biblioteca, objeto_id) is None:
            raise ErrorComunidad("Esa biblioteca no existe.", 404)
        return _contenido_biblioteca(db, objeto_id, tope=None)
    p = db.get(Proyecto, objeto_id)
    if tipo not in TIPOS or p is None or p.es_plantilla != (tipo == "plantilla"):
        raise ErrorComunidad("Eso no existe.", 404)
    return _contenido_proyecto(db, objeto_id, tope=None)


def _seleccion(db: Session, tipo: str, objeto_id: int, item_ids: Optional[Sequence[int]]) -> Optional[list[int]]:
    """Valida lo que el autor eligió compartir: solo ids de ítems de ESE objeto. None = todo."""
    if item_ids is None:
        return None
    contenido = contenido_propio(db, tipo, objeto_id)
    filas = contenido["items"] if tipo == "biblioteca" else [i for m in contenido["modulos"] for i in m["items"]]
    elegidos = sorted(set(item_ids) & {f["id"] for f in filas})
    if not elegidos:
        raise ErrorComunidad("Elige al menos un ítem para compartir.")
    return elegidos


def _datos(titulo, descripcion, visibilidad) -> tuple[str, Optional[str], str]:
    t = _limpio(titulo, 200)
    if not t:
        raise ErrorComunidad("Escribe un título para la publicación.")
    if visibilidad not in VISIBILIDADES:
        raise ErrorComunidad("La visibilidad debe ser «publica», «usuarios» o «privada».")
    d = (descripcion or "").strip()[:2000] or None
    return t, d, visibilidad


_MONEDA = re.compile(r"^[A-Z]{3}$")


def _precios(ciudad: Optional[str], moneda: Optional[str], fecha: Optional[date]) -> tuple[Optional[str], Optional[str], Optional[date]]:
    """Valida los datos de precios que declara el autor: ciudad (texto), moneda (3 letras) y fecha a la que están al día."""
    c = _limpio(ciudad, 120) or None
    m = (moneda or "").strip().upper() or None
    if m is not None and not _MONEDA.match(m):
        raise ErrorComunidad("La moneda es un código de tres letras, por ejemplo BOB o USD.")
    if fecha is not None and fecha > _ahora().date() + timedelta(days=1):
        raise ErrorComunidad("La fecha de actualización de los precios no puede estar en el futuro.")
    return c, m, fecha


def _region_de(db: Session, pub: Publicacion) -> Optional[str]:
    """Nombre de la región (ciudad) con que el autor armó la biblioteca o el proyecto, si la tiene."""
    modelo, oid = (Biblioteca, pub.biblioteca_id) if pub.tipo == "biblioteca" else (Proyecto, pub.proyecto_id)
    rid = db.scalar(select(modelo.region_id).where(modelo.id == oid))
    return db.scalar(select(Region.nombre).where(Region.id == rid)) if rid else None


def publicar(db: Session, uid: int, tipo: str, objeto_id: int, titulo: str, descripcion: Optional[str], visibilidad: str,
             comentarios: bool = True, correos: Sequence[str] = (), precios_ciudad: Optional[str] = None, precios_moneda: Optional[str] = None,
             precios_fecha: Optional[date] = None, item_ids: Optional[Sequence[int]] = None) -> Publicacion:
    """Publica algo PROPIO (la sesión de `db` tiene dueño: lo ajeno no existe para ella)."""
    if tipo not in TIPOS:
        raise ErrorComunidad("Tipo desconocido: usa «biblioteca», «plantilla» o «proyecto».")
    t, d, v = _datos(titulo, descripcion, visibilidad)
    if tipo == "biblioteca":
        if db.get(Biblioteca, objeto_id) is None:
            raise ErrorComunidad("Esa biblioteca no existe.", 404)
        pub = Publicacion(usuario_id=uid, tipo=tipo, biblioteca_id=objeto_id)
    else:
        p = db.get(Proyecto, objeto_id)
        if p is None or p.es_plantilla != (tipo == "plantilla"):
            raise ErrorComunidad("Esa plantilla no existe." if tipo == "plantilla" else "Ese proyecto no existe.", 404)
        pub = Publicacion(usuario_id=uid, tipo=tipo, proyecto_id=objeto_id)
    if db.scalar(select(Publicacion.id).where(Publicacion.biblioteca_id == pub.biblioteca_id if tipo == "biblioteca" else Publicacion.proyecto_id == pub.proyecto_id)):
        raise ErrorComunidad("Eso ya está publicado: edita su publicación en lugar de crear otra.", 409)
    pub.titulo, pub.descripcion, pub.visibilidad, pub.comentarios_habilitados = t, d, v, bool(comentarios)
    pub.seleccion = _seleccion(db, tipo, objeto_id, item_ids)
    ciudad, moneda, fecha = _precios(precios_ciudad, precios_moneda, precios_fecha)
    # Si no dice de qué ciudad son los precios se propone la de la región del objeto, y si no, la de su perfil de comunidad.
    pub.precios_ciudad = ciudad or _region_de(db, pub) or db.scalar(select(PerfilComunidad.ciudad).where(PerfilComunidad.usuario_id == uid))
    pub.precios_moneda, pub.precios_fecha = moneda, fecha or _ahora().date()
    db.add(pub)
    db.flush()
    if v == "usuarios" and correos:
        compartir(db, pub, correos)
    db.commit()
    return pub


def _propia(db: Session, pub_id: int, uid: int) -> Publicacion:
    pub = db.get(Publicacion, pub_id)
    if pub is None or pub.usuario_id != uid:
        raise ErrorComunidad("Esa publicación no existe.", 404)
    return pub


def editar(db: Session, uid: int, pub_id: int, cambios: dict) -> Publicacion:
    pub = _propia(db, pub_id, uid)
    t, d, v = _datos(cambios.get("titulo", pub.titulo), cambios["descripcion"] if "descripcion" in cambios else pub.descripcion,
                     cambios.get("visibilidad") or pub.visibilidad)
    pub.titulo, pub.descripcion, pub.visibilidad = t, d, v
    if "item_ids" in cambios:   # ausente = no se toca; null = compartir todo
        pub.seleccion = _seleccion(db, pub.tipo, pub.biblioteca_id if pub.tipo == "biblioteca" else pub.proyecto_id, cambios["item_ids"])
    if {"precios_ciudad", "precios_moneda", "precios_fecha"} & set(cambios):
        pub.precios_ciudad, pub.precios_moneda, pub.precios_fecha = _precios(
            cambios["precios_ciudad"] if "precios_ciudad" in cambios else pub.precios_ciudad,
            cambios["precios_moneda"] if "precios_moneda" in cambios else pub.precios_moneda,
            cambios["precios_fecha"] if "precios_fecha" in cambios else pub.precios_fecha)
    if cambios.get("comentarios_habilitados") is not None:
        pub.comentarios_habilitados = bool(cambios["comentarios_habilitados"])
    pub.actualizado_en = _ahora()
    db.commit()
    return pub


def despublicar(db: Session, uid: int, pub_id: int) -> None:
    """Quita la publicación (con sus calificaciones y comentarios). La biblioteca o plantilla original no se toca, y lo que otras
    personas ya llevaron a su cuenta tampoco: son copias."""
    pub = _propia(db, pub_id, uid)
    for modelo in (Calificacion, Comentario, PublicacionAcceso, PublicacionLlevada):   # sin depender de que la base tenga claves foráneas activas
        for fila in db.scalars(select(modelo).where(modelo.publicacion_id == pub.id)).all():
            db.delete(fila)
    db.delete(pub)
    db.commit()


def compartir(db: Session, pub: Publicacion, correos: Sequence[str]) -> dict:
    """Deja el acceso exactamente con las cuentas de esos correos (el autor no hace falta). Devuelve a quién se compartió y qué correos
    no tienen cuenta."""
    vistos: dict[str, None] = {}
    for c in correos:
        try:
            vistos[cuentas.normalizar_correo(c)] = None
        except cuentas.ErrorCuenta as e:
            raise ErrorComunidad(f"«{c}»: {e.mensaje}") from e
    encontrados = {u.correo: u for u in db.scalars(select(Usuario).where(Usuario.correo.in_(list(vistos)), Usuario.activo.is_(True))).all()} if vistos else {}
    sin_cuenta = [c for c in vistos if c not in encontrados]
    quedan = {u.id for u in encontrados.values() if u.id != pub.usuario_id}
    actuales = {a.usuario_id: a for a in db.scalars(select(PublicacionAcceso).where(PublicacionAcceso.publicacion_id == pub.id)).all()}
    for uid_, fila in actuales.items():
        if uid_ not in quedan:
            db.delete(fila)
    for uid_ in quedan - set(actuales):
        db.add(PublicacionAcceso(publicacion_id=pub.id, usuario_id=uid_))
    db.flush()
    return {"con_acceso": con_acceso(db, pub), "sin_cuenta": sin_cuenta}


def actualizar_acceso(db: Session, uid: int, pub_id: int, correos: Sequence[str]) -> dict:
    pub = _propia(db, pub_id, uid)
    r = compartir(db, pub, correos)
    db.commit()
    return r


# ---------------------------------------------------------------------------------------------------- calificar y comentar
def calificar(db: Session, uid: int, pub_id: int, estrellas: int) -> None:
    pub = obtener(db, pub_id, uid)
    if pub.usuario_id == uid:
        raise ErrorComunidad("No puedes calificar tu propia publicación.", 403)
    if pub.estado != "activa":
        raise ErrorComunidad("Esa publicación no está disponible.", 404)
    if not isinstance(estrellas, int) or isinstance(estrellas, bool) or not 1 <= estrellas <= 5:
        raise ErrorComunidad("Las estrellas van de 1 a 5.")
    c = db.scalar(select(Calificacion).where(Calificacion.publicacion_id == pub.id, Calificacion.usuario_id == uid))
    if c is None:
        db.add(Calificacion(publicacion_id=pub.id, usuario_id=uid, estrellas=estrellas))
    else:
        c.estrellas, c.actualizado_en = estrellas, _ahora()
    db.commit()


def quitar_calificacion(db: Session, uid: int, pub_id: int) -> None:
    obtener(db, pub_id, uid)
    for c in db.scalars(select(Calificacion).where(Calificacion.publicacion_id == pub_id, Calificacion.usuario_id == uid)).all():
        db.delete(c)
    db.commit()


def comentar(db: Session, uid: int, pub_id: int, texto: str) -> Comentario:
    pub = obtener(db, pub_id, uid)
    if pub.estado != "activa":
        raise ErrorComunidad("Esa publicación no está disponible.", 404)
    if not pub.comentarios_habilitados:
        raise ErrorComunidad("El autor desactivó los comentarios de esta publicación.", 403)
    t = (texto or "").strip()
    if not t:
        raise ErrorComunidad("Escribe tu comentario.")
    if len(t) > MAX_COMENTARIO:
        raise ErrorComunidad(f"El comentario es demasiado largo (máximo {MAX_COMENTARIO} caracteres).")
    c = Comentario(publicacion_id=pub.id, usuario_id=uid, texto=t)
    db.add(c)
    db.commit()
    return c


def borrar_comentario(db: Session, uid: int, es_admin: bool, comentario_id: int) -> None:
    """Lo borra quien lo escribió, el autor de la publicación o el administrador."""
    c = db.get(Comentario, comentario_id)
    pub = db.get(Publicacion, c.publicacion_id) if c else None
    if c is None or pub is None or not puede_ver(db, pub, uid, es_admin):
        raise ErrorComunidad("Ese comentario no existe.", 404)
    if not (c.usuario_id == uid or pub.usuario_id == uid or es_admin):
        raise ErrorComunidad("No puedes borrar ese comentario.", 403)
    db.delete(c)
    db.commit()


# ---------------------------------------------------------------------------------------------------- moderación
def retirar(db: Session, pub_id: int, motivo: str, restaurar: bool = False) -> None:
    pub = db.get(Publicacion, pub_id)
    if pub is None:
        raise ErrorComunidad("Esa publicación no existe.", 404)
    pub.estado = "activa" if restaurar else "retirada"
    pub.motivo_retiro = None if restaurar else (_limpio(motivo, 300) or "Retirada por el administrador.")
    db.commit()


# ---------------------------------------------------------------------------------------------------- llevar a mi cuenta
def _copia_biblioteca(lector: Session, bid: int, item_ids: Optional[Sequence[int]], grupo_ids: Optional[Sequence[int]],
                      seleccion: Optional[Sequence[int]] = None) -> dict:
    """Datos simples de una biblioteca (todo, o solo los ítems y grupos pedidos). Sin objetos de la sesión sin dueño."""
    b = lector.get(Biblioteca, bid)
    grupos = {g.id: {"id": g.id, "nombre": g.nombre, "padre_id": g.padre_id} for g in lector.scalars(select(GrupoApu).where(GrupoApu.biblioteca_id == bid)).all()}
    consulta = select(Apu).where(Apu.biblioteca_id == bid).options(selectinload(Apu.lineas)).order_by(Apu.id)
    if item_ids is not None or grupo_ids is not None:
        pedidos = set(item_ids or ())
        if grupo_ids:   # un grupo trae también sus subgrupos
            dentro, pendientes = set(), [g for g in grupo_ids if g in grupos]
            while pendientes:
                g = pendientes.pop()
                if g in dentro:
                    continue
                dentro.add(g)
                pendientes += [h["id"] for h in grupos.values() if h["padre_id"] == g]
            pedidos |= set(lector.scalars(select(Apu.id).where(Apu.biblioteca_id == bid, Apu.grupo_id.in_(dentro))).all())
        consulta = consulta.where(Apu.id.in_(pedidos or {-1}))
    if seleccion is not None:   # el límite del autor manda, pida lo que pida quien la trae
        consulta = consulta.where(Apu.id.in_(seleccion))
    apus = []
    for a in lector.scalars(consulta).all():
        apus.append({"codigo": a.codigo, "nombre": a.nombre, "unidad": a.unidad, "grupo_id": a.grupo_id, "lineas": [
            {"tipo": l.tipo, "descripcion": l.descripcion, "unidad": l.unidad, "cantidad": l.cantidad, "precio_unitario": l.precio_unitario,
             "origen_rendimiento": l.origen_rendimiento, "estado": l.estado, "formula": l.formula, "fuente": l.fuente}
            for l in a.lineas]})
    if seleccion is not None:
        dentro = _con_ancestros(grupos, {a["grupo_id"] for a in apus})
        grupos = {k: v for k, v in grupos.items() if k in dentro}
    return {"nombre": b.nombre, "grupos": grupos, "apus": apus}


def _insertar_en_biblioteca(db: Session, destino: Biblioteca, copia: dict) -> tuple[int, list[str]]:
    grupos_destino = list(db.scalars(select(GrupoApu).where(GrupoApu.biblioteca_id == destino.id)).all()) if destino.id else []
    nuevos: dict[int, GrupoApu] = {}

    def grupo(gid: Optional[int]) -> Optional[GrupoApu]:
        if gid is None or gid not in copia["grupos"]:
            return None
        if gid in nuevos:
            return nuevos[gid]
        g = copia["grupos"][gid]
        padre = grupo(g["padre_id"])
        existente = next((x for x in grupos_destino if x.nombre == g["nombre"] and x.padre_id == (padre.id if padre else None)), None)
        if existente is None:
            existente = GrupoApu(biblioteca_id=destino.id, padre_id=padre.id if padre else None, nombre=g["nombre"], orden=len(grupos_destino))
            db.add(existente)
            db.flush()
            grupos_destino.append(existente)
        nuevos[gid] = existente
        return existente

    agregados, omitidos = 0, []
    for a in copia["apus"]:
        if intercambio._existe_apu(destino, a["nombre"], a["unidad"]):
            omitidos.append(f"«{a['nombre']}» ({a['unidad'] or 'sin unidad'}) ya estaba en esa biblioteca: no se tocó.")
            continue
        g = grupo(a["grupo_id"])
        apu = Apu(codigo=a["codigo"], nombre=a["nombre"], nombre_normalizado=_nombre_normalizado(a["nombre"]), unidad=a["unidad"],
                  unidad_normalizada=normalizar_unidad(a["unidad"]), grupo_id=g.id if g else None)
        for l in a["lineas"]:
            r = intercambio._recurso_en(destino, l["tipo"], l["descripcion"], l["unidad"])
            if r is None:
                r = Recurso(tipo=l["tipo"], nombre=l["descripcion"], nombre_normalizado=_nombre_normalizado(l["descripcion"]) or l["descripcion"].lower(),
                            unidad=l["unidad"], precio_referencia=l["precio_unitario"])
                destino.recursos.append(r)
                db.flush()
            apu.lineas.append(ApuLinea(
                recurso_id=r.id, tipo=l["tipo"], descripcion=l["descripcion"], unidad=l["unidad"], cantidad=l["cantidad"],
                precio_unitario=l["precio_unitario"], origen_dato="biblioteca", estado=l["estado"], formula=l["formula"], fuente=l["fuente"],
                # De dónde sale el rendimiento: de la comunidad (queda trazable). Lo pendiente sigue pendiente: no se inventa.
                origen_rendimiento="comunitario" if l["cantidad"] is not None and l["origen_rendimiento"] != "pendiente" else "pendiente"))
        destino.apus.append(apu)
        agregados += 1
        unidades.registrar(db, "item", a["unidad"])
        for l in a["lineas"]:
            unidades.registrar(db, l["tipo"], l["unidad"])
    return agregados, omitidos


def _copia_proyecto(lector: Session, prid: int, modulo_ids: Optional[Sequence[int]], item_ids: Optional[Sequence[int]],
                    seleccion: Optional[Sequence[int]] = None) -> dict:
    p = lector.get(Proyecto, prid)
    parcial = modulo_ids is not None or item_ids is not None
    permitidos = None if seleccion is None else set(seleccion)
    modulos = []
    apus: dict[int, dict] = {}
    for m in lector.scalars(select(Modulo).where(Modulo.proyecto_id == prid).options(selectinload(Modulo.items)).order_by(Modulo.orden)).all():
        items = [i for i in m.items if not parcial or (m.id in set(modulo_ids or ())) or i.id in set(item_ids or ())]
        items = [i for i in items if permitidos is None or i.id in permitidos]
        if not items:
            continue
        for i in items:
            if i.apu_id and i.apu_id not in apus:
                a = lector.scalar(select(Apu).where(Apu.id == i.apu_id, Apu.proyecto_id == prid).options(selectinload(Apu.lineas)))
                if a is not None:
                    apus[a.id] = {"nombre": a.nombre, "codigo": a.codigo, "unidad": a.unidad, "lineas": [
                        {"tipo": l.tipo, "descripcion": l.descripcion, "unidad": l.unidad, "cantidad": l.cantidad, "precio_unitario": l.precio_unitario,
                         "origen_rendimiento": l.origen_rendimiento, "estado": l.estado, "formula": l.formula, "fuente": l.fuente} for l in a.lineas]}
        modulos.append({"codigo": m.codigo, "nombre": m.nombre, "items": [
            {"numero": i.numero, "descripcion": i.descripcion, "unidad": i.unidad, "unidad_normalizada": i.unidad_normalizada, "cantidad": i.cantidad,
             "cantidad_texto": i.cantidad_texto, "modo_precio": i.modo_precio, "precio_unitario": i.precio_unitario, "apu_id": i.apu_id} for i in items]})
    return {"nombre": p.nombre, "notas": p.notas, "modelo_costos": p.modelo_costos, "modulos": modulos, "apus": apus}


def _insertar_plantilla(db: Session, copia: dict, titulo: str, descripcion: Optional[str]) -> Proyecto:
    import copy as _copy
    base, n, nombre = _limpio(titulo, 190), 1, _limpio(titulo, 200)
    while True:   # el nombre de una plantilla no se repite entre las tuyas
        try:
            nombre = plantillas_srv._libre(db, nombre)
            break
        except ValueError:
            n += 1
            nombre = f"{base} ({n})"
    p = Proyecto(nombre=nombre, notas=(descripcion or "").strip()[:1000] or None, es_plantilla=True, modelo_costos=_copy.deepcopy(copia["modelo_costos"]))
    db.add(p)
    db.flush()
    apus: dict[int, Apu] = {}
    for viejo, a in copia["apus"].items():
        nuevo = Apu(proyecto_id=p.id, codigo=a["codigo"], nombre=a["nombre"], nombre_normalizado=_nombre_normalizado(a["nombre"]), unidad=a["unidad"],
                    unidad_normalizada=normalizar_unidad(a["unidad"]))
        for l in a["lineas"]:
            nuevo.lineas.append(ApuLinea(tipo=l["tipo"], descripcion=l["descripcion"], unidad=l["unidad"], cantidad=l["cantidad"], precio_unitario=l["precio_unitario"],
                                         origen_dato="manual", estado=l["estado"], formula=l["formula"], fuente=l["fuente"],
                                         origen_rendimiento="comunitario" if l["cantidad"] is not None and l["origen_rendimiento"] != "pendiente" else "pendiente"))
        db.add(nuevo)
        apus[viejo] = nuevo
    db.flush()
    for orden_m, m in enumerate(copia["modulos"], start=1):
        modulo = Modulo(codigo=m["codigo"], nombre=m["nombre"], orden=orden_m)
        for orden_i, i in enumerate(m["items"], start=1):
            apu = apus.get(i["apu_id"]) if i["apu_id"] else None
            modulo.items.append(Item(
                numero=i["numero"], orden=orden_i, descripcion=i["descripcion"], descripcion_original=i["descripcion"], unidad=i["unidad"],
                unidad_normalizada=i["unidad_normalizada"], cantidad=i["cantidad"], cantidad_texto=i["cantidad_texto"], pagina=1, bloqueado=False,
                origen="plantilla", modo_precio=i["modo_precio"] if (apu is not None or i["modo_precio"] != "apu") else "pendiente",
                precio_unitario=i["precio_unitario"], apu_id=apu.id if apu is not None else None))
        p.modulos.append(modulo)
    return p


def llevar(db: Session, uid: int, es_admin: bool, pub_id: int, destino: str = "nueva", biblioteca_id: Optional[int] = None,
           nombre: Optional[str] = None, item_ids: Optional[Sequence[int]] = None, grupo_ids: Optional[Sequence[int]] = None,
           modulo_ids: Optional[Sequence[int]] = None) -> dict:
    """Copia a la cuenta de la persona la publicación entera o solo una parte.
    Biblioteca → una biblioteca nueva o una existente suya (con `item_ids` y/o `grupo_ids` para llevar solo una parte).
    Plantilla o proyecto → una plantilla nueva en su cuenta (con `modulo_ids` y/o `item_ids` para llevar solo una parte)."""
    pub = obtener(db, pub_id, uid, es_admin)
    if destino not in ("nueva", "existente"):
        raise ErrorComunidad("El destino debe ser «nueva» o «existente».")
    autor = db.get(Usuario, pub.usuario_id)
    firma = f"Traída de la comunidad: «{pub.titulo}», de {autor.nombre if autor else 'otra persona'}."
    parcial = item_ids is not None or grupo_ids is not None or modulo_ids is not None
    with _lector(db) as lector:
        copia = (_copia_biblioteca(lector, pub.biblioteca_id, item_ids, grupo_ids, pub.seleccion) if pub.tipo == "biblioteca"
                 else _copia_proyecto(lector, pub.proyecto_id, modulo_ids, item_ids, pub.seleccion))
    if (parcial or pub.seleccion is not None) and not (copia["apus"] if pub.tipo == "biblioteca" else copia["modulos"]):
        raise ErrorComunidad("Elige al menos un elemento que llevar.")

    if pub.tipo == "biblioteca":
        if destino == "existente":
            dest = db.get(Biblioteca, biblioteca_id) if biblioteca_id is not None else None
            if dest is None:
                raise ErrorComunidad("Esa biblioteca tuya no existe.", 404)
        else:
            dest = Biblioteca(nombre=_limpio(nombre, 200) or pub.titulo, descripcion=firma, publica=False)
            db.add(dest)
            db.flush()
        agregados, omitidos = _insertar_en_biblioteca(db, dest, copia)
        resultado = {"tipo": "biblioteca", "id": dest.id, "nombre": dest.nombre, "agregados": agregados, "omitidos": omitidos}
    else:
        if destino == "existente":
            raise ErrorComunidad("Una plantilla o un proyecto se lleva como plantilla nueva.")
        p = _insertar_plantilla(db, copia, _limpio(nombre, 200) or pub.titulo, firma + (f"\n{pub.descripcion}" if pub.descripcion else ""))
        resultado = {"tipo": "plantilla", "id": p.id, "nombre": p.nombre, "agregados": sum(len(m["items"]) for m in copia["modulos"]), "omitidos": []}

    if pub.usuario_id != uid and db.scalar(select(PublicacionLlevada.id).where(PublicacionLlevada.publicacion_id == pub.id,
                                                                                PublicacionLlevada.usuario_id == uid)) is None:
        db.add(PublicacionLlevada(publicacion_id=pub.id, usuario_id=uid))
    db.commit()   # aquí se aplican los límites del plan: si no puede crear otra biblioteca o plantilla, no se guarda nada
    return resultado


# ---------------------------------------------------------------------------------------------------- perfil en la comunidad
MAX_FOTO_BYTES = 3 * 1024 * 1024
LADO_FOTO = 256
# Reservados: no se pueden usar enteros (equipo, ayuda…) y, los que suplantan al equipo, ni siquiera dentro de otro alias («Soporte RinoCost»).
ALIAS_RESERVADOS = {"equipo", "ayuda", "oficial", "sistema"}
ALIAS_CON_MARCA = ("rinocost", "admin", "soporte", "moderador", "moderacion", "staff")
_ALIAS = re.compile(r"^[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ][0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ _.\-]{1,28}[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]$")


def _alias_norm(alias: str) -> str:
    """Forma comparable del alias: sin tildes, en minúsculas y sin espacios ni separadores («Ana_G» y «ana.g» son el mismo alias)."""
    sin = "".join(c for c in unicodedata.normalize("NFKD", alias) if not unicodedata.combining(c))
    return re.sub(r"[ _.\-]", "", sin.lower())


def _perfil_de(db: Session, uid: int) -> PerfilComunidad:
    p = db.get(PerfilComunidad, uid)
    if p is None:
        p = PerfilComunidad(usuario_id=uid, foto_version=0)
        db.add(p)
    return p


def mi_perfil(db: Session, uid: int) -> dict:
    u = db.get(Usuario, uid)
    ident = identidades(db, [uid]).get(uid, {})
    p = db.get(PerfilComunidad, uid)
    return {"id": uid, "alias": p.alias if p else None, "bio": p.bio if p else None, "ciudad": p.ciudad if p else None, "foto": ident.get("foto"),
            "nombre_real": u.nombre if u else "", "nombre_publico": ident.get("nombre", ""), "tiene_alias": bool(p and p.alias)}


def guardar_perfil(db: Session, uid: int, es_admin: bool, cambios: dict) -> dict:
    """Cambia alias, bio y/o ciudad (lo que no viene no se toca; vacío = quitarlo). El alias es único y no puede imitar a otro."""
    p = _perfil_de(db, uid)
    if "alias" in cambios:
        alias = _limpio(cambios["alias"], 40)
        if not alias:
            p.alias = p.alias_norm = None
        else:
            if not _ALIAS.match(alias):
                raise ErrorComunidad("El alias tiene de 3 a 30 caracteres: letras, números, espacios, punto, guion o guion bajo, y empieza y termina con letra o número.")
            norma = _alias_norm(alias)
            if len(norma) < 3:
                raise ErrorComunidad("El alias es demasiado corto: usa al menos tres letras o números.")
            if (norma in ALIAS_RESERVADOS or any(m in norma for m in ALIAS_CON_MARCA)) and not es_admin:
                raise ErrorComunidad("Ese alias está reservado. Elige otro.", 409)
            if db.scalar(select(PerfilComunidad.usuario_id).where(PerfilComunidad.alias_norm == norma, PerfilComunidad.usuario_id != uid)) is not None:
                raise ErrorComunidad("Ese alias ya lo usa otra persona. Prueba con otro.", 409)
            p.alias, p.alias_norm = alias, norma
    if "bio" in cambios:
        p.bio = _limpio(cambios["bio"], 300) or None
    if "ciudad" in cambios:
        p.ciudad = _limpio(cambios["ciudad"], 120) or None
    p.actualizado_en = _ahora()
    try:
        db.commit()
    except IntegrityError as e:   # dos personas eligieron el mismo alias a la vez
        db.rollback()
        raise ErrorComunidad("Ese alias ya lo usa otra persona. Prueba con otro.", 409) from e
    return mi_perfil(db, uid)


def procesar_foto(datos: bytes) -> bytes:
    """Foto de perfil: acepta JPG, PNG o WebP, la endereza, la recorta al centro en un cuadrado y la guarda como WebP de 256 px.
    Así pesa pocos KB, no conserva datos ocultos (EXIF, ubicación) y no se sirve nunca el archivo original."""
    if not datos:
        raise ErrorComunidad("Elige una imagen.")
    if len(datos) > MAX_FOTO_BYTES:
        raise ErrorComunidad("La foto pesa demasiado: el máximo es 3 MB.", 413)
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as e:   # pragma: no cover
        raise ErrorComunidad("Las fotos de perfil no están disponibles en este servidor.", 503) from e
    try:
        img = Image.open(io.BytesIO(datos))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ErrorComunidad("Usa una imagen JPG, PNG o WebP.")
        if img.width * img.height > 25_000_000:
            raise ErrorComunidad("La imagen es demasiado grande (más de 25 megapíxeles). Reduce su tamaño y vuelve a intentar.")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
            img = Image.alpha_composite(fondo, img)
        img = ImageOps.fit(img.convert("RGB"), (LADO_FOTO, LADO_FOTO), method=Image.Resampling.LANCZOS)
        sal = io.BytesIO()
        img.save(sal, format="WEBP", quality=85, method=4)
        return sal.getvalue()
    except ErrorComunidad:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
        raise ErrorComunidad("No pude leer esa imagen. Prueba con otra JPG, PNG o WebP.") from e


def guardar_foto(db: Session, uid: int, datos: bytes) -> dict:
    listo = procesar_foto(datos)
    p = _perfil_de(db, uid)
    p.foto, p.foto_version, p.actualizado_en = listo, (p.foto_version or 0) + 1, _ahora()
    db.commit()
    return mi_perfil(db, uid)


def quitar_foto(db: Session, uid: int) -> dict:
    p = db.get(PerfilComunidad, uid)
    if p is not None and p.foto is not None:
        p.foto, p.foto_version, p.actualizado_en = None, (p.foto_version or 0) + 1, _ahora()
        db.commit()
    return mi_perfil(db, uid)


def foto_de(db: Session, usuario_id: int) -> Optional[bytes]:
    """La foto (WebP) de una persona activa, o None. Es pública, igual que su perfil."""
    u = db.get(Usuario, usuario_id)
    if u is None or not u.activo:
        return None
    return db.scalar(select(PerfilComunidad.foto).where(PerfilComunidad.usuario_id == usuario_id))


# ---------------------------------------------------------------------------------------------------- reportes
MOTIVOS = {
    "spam": "Publicidad o spam", "ofensivo": "Contenido ofensivo o acoso", "suplantacion": "Se hace pasar por otra persona",
    "datos_falsos": "Precios o datos engañosos", "derechos": "Material con derechos de autor", "otro": "Otro motivo",
}
MAX_REPORTES_POR_DIA = 10
DECISIONES = ("atendido", "descartado")


def _igual(columna, valor):
    return columna.is_(None) if valor is None else columna == valor


def reportar(db: Session, uid: int, reportado_id: int, motivo: str, detalle: Optional[str] = None, publicacion_id: Optional[int] = None,
             comentario_id: Optional[int] = None) -> dict:
    """Una persona se queja de otra. Solo lo ve el administrador; la persona reportada no se entera de quién fue.
    Se puede indicar la publicación o el comentario que motivó la queja (solo uno que esa persona pueda ver)."""
    if motivo not in MOTIVOS:
        raise ErrorComunidad("Elige el motivo del reporte.")
    texto = " ".join((detalle or "").split())[:1000] or None
    if motivo == "otro" and (texto is None or len(texto) < 10):
        raise ErrorComunidad("Cuéntanos qué pasó (al menos unas pocas palabras) para poder revisarlo.")
    if reportado_id == uid:
        raise ErrorComunidad("No puedes reportar tu propia cuenta.", 422)
    reportado = db.get(Usuario, reportado_id)
    if reportado is None:
        raise ErrorComunidad("Esa persona no existe.", 404)
    pub = None
    if comentario_id is not None:
        c = db.get(Comentario, comentario_id)
        pub = db.get(Publicacion, c.publicacion_id) if c else None
        if c is None or c.usuario_id != reportado_id or pub is None or not pub.comentarios_habilitados or not puede_ver(db, pub, uid):
            raise ErrorComunidad("Ese comentario no existe.", 404)
        publicacion_id = pub.id
    elif publicacion_id is not None:
        pub = db.get(Publicacion, publicacion_id)
        if pub is None or pub.usuario_id != reportado_id or not puede_ver(db, pub, uid):
            raise ErrorComunidad("Esa publicación no existe o no está disponible.", 404)
    if db.scalar(select(Reporte.id).where(Reporte.reportante_id == uid, Reporte.reportado_id == reportado_id, Reporte.estado == "pendiente",
                                          _igual(Reporte.publicacion_id, publicacion_id), _igual(Reporte.comentario_id, comentario_id))) is not None:
        raise ErrorComunidad("Ya enviaste este reporte y está en revisión. Gracias.", 409)
    hoy = db.scalar(select(func.count()).select_from(Reporte).where(Reporte.reportante_id == uid, Reporte.creado_en >= _ahora() - timedelta(days=1))) or 0
    if hoy >= MAX_REPORTES_POR_DIA:
        raise ErrorComunidad("Enviaste muchos reportes hoy. Prueba de nuevo mañana.", 429)
    evidencia = f"Comentario: «{c.texto[:500]}»" if comentario_id is not None else (f"Publicación: «{pub.titulo}»" if pub is not None else None)
    r = Reporte(reportante_id=uid, reportado_id=reportado_id, publicacion_id=publicacion_id, comentario_id=comentario_id, motivo=motivo, detalle=texto,
                evidencia=evidencia)
    db.add(r)
    db.commit()
    return {"id": r.id, "mensaje": "Gracias. Recibimos tu reporte y lo va a revisar el equipo. La otra persona no sabrá que fuiste tú."}


def _nombre_real(u: Optional[Usuario]) -> Optional[dict]:
    return None if u is None else {"id": u.id, "nombre": u.nombre, "correo": u.correo, "activo": u.activo, "rol": u.rol}


def listar_reportes(db: Session, estado: str = "pendiente", pagina: int = 1, por_pagina: int = 30) -> dict:
    """Para el administrador: aquí sí se ven los nombres reales y los correos, y cuántos reportes pendientes acumula cada persona."""
    if estado not in ("pendiente", "atendido", "descartado", "todos"):
        raise ErrorComunidad("Estado desconocido.")
    cond = [] if estado == "todos" else [Reporte.estado == estado]
    cons = select(Reporte).where(*cond).order_by(Reporte.creado_en.asc() if estado == "pendiente" else Reporte.creado_en.desc(), Reporte.id.desc())
    total = db.scalar(select(func.count()).select_from(Reporte).where(*cond)) or 0
    por_pagina, pagina = max(1, min(por_pagina, 100)), max(1, pagina)
    filas = db.scalars(cons.limit(por_pagina).offset((pagina - 1) * por_pagina)).all()
    gente = {u.id: u for u in db.scalars(select(Usuario).where(Usuario.id.in_({i for r in filas for i in (r.reportante_id, r.reportado_id, r.resuelto_por) if i}))).all()} if filas else {}
    pubs = {x.id: x for x in db.scalars(select(Publicacion).where(Publicacion.id.in_({r.publicacion_id for r in filas if r.publicacion_id}))).all()} if filas else {}
    coms = {x.id: x for x in db.scalars(select(Comentario).where(Comentario.id.in_({r.comentario_id for r in filas if r.comentario_id}))).all()} if filas else {}
    temas = {x.id: x for x in db.scalars(select(ForoTema).where(ForoTema.id.in_({r.tema_id for r in filas if r.tema_id}))).all()} if filas else {}
    resps = {x.id: x for x in db.scalars(select(ForoRespuesta).where(ForoRespuesta.id.in_({r.foro_respuesta_id for r in filas if r.foro_respuesta_id}))).all()} if filas else {}
    ident = identidades(db, {r.reportado_id for r in filas})
    pendientes = dict(db.execute(select(Reporte.reportado_id, func.count()).where(Reporte.estado == "pendiente", Reporte.reportado_id.in_({r.reportado_id for r in filas}))
                                 .group_by(Reporte.reportado_id)).all()) if filas else {}
    out = []
    for r in filas:
        pub, com = pubs.get(r.publicacion_id), coms.get(r.comentario_id)
        tema, resp = temas.get(r.tema_id), resps.get(r.foro_respuesta_id)
        if resp is not None and tema is None:
            tema = db.get(ForoTema, resp.tema_id)
        reportado = _nombre_real(gente.get(r.reportado_id))
        if reportado:
            reportado.update(alias=ident.get(r.reportado_id, {}).get("nombre") if ident.get(r.reportado_id, {}).get("tiene_alias") else None,
                             pendientes=int(pendientes.get(r.reportado_id, 0)))
        out.append({
            "id": r.id, "estado": r.estado, "motivo": r.motivo, "motivo_texto": MOTIVOS.get(r.motivo, r.motivo), "detalle": r.detalle, "evidencia": r.evidencia, "creado_en": r.creado_en,
            "reportante": _nombre_real(gente.get(r.reportante_id)), "reportado": reportado,
            "publicacion": None if pub is None else {"id": pub.id, "titulo": pub.titulo, "estado": pub.estado},
            "comentario": None if com is None else {"id": com.id, "texto": com.texto},
            "tema_foro": None if tema is None else {"id": tema.id, "titulo": tema.titulo, "estado": tema.estado},
            "respuesta_foro": None if resp is None else {"id": resp.id, "texto": resp.texto, "oculta": resp.oculta},
            "nota_admin": r.nota_admin, "resuelto_en": r.resuelto_en, "resuelto_por": (gente.get(r.resuelto_por).nombre if gente.get(r.resuelto_por) else None),
        })
    return {"total": total, "pagina": pagina, "por_pagina": por_pagina, "reportes": out,
            "pendientes": db.scalar(select(func.count()).select_from(Reporte).where(Reporte.estado == "pendiente")) or 0}


def resolver_reporte(db: Session, admin_id: int, reporte_id: int, decision: str, nota: str = "", retirar_publicacion: bool = False,
                     suspender_cuenta: bool = False, ip: Optional[str] = None) -> dict:
    """«descartado»: no había nada que hacer. «atendido»: se hizo algo; opcionalmente se retira la publicación y/o se suspende la cuenta
    (suspender cierra sus sesiones y conserva sus datos, igual que desde Personas)."""
    r = db.get(Reporte, reporte_id)
    if r is None:
        raise ErrorComunidad("Ese reporte no existe.", 404)
    if r.estado != "pendiente":
        raise ErrorComunidad("Ese reporte ya fue resuelto.", 409)
    if decision not in DECISIONES:
        raise ErrorComunidad("La decisión es «atendido» o «descartado».")
    if decision == "descartado" and (retirar_publicacion or suspender_cuenta):
        raise ErrorComunidad("Un reporte descartado no lleva acciones.")
    nota = _limpio(nota, 500)
    hecho: dict = {}
    if retirar_publicacion and (r.tema_id is not None or r.foro_respuesta_id is not None):
        from . import foro   # aquí y no arriba: el foro importa este módulo
        quitado = foro.retirar_por_reporte(db, r, nota)
        if not quitado:
            raise ErrorComunidad("Lo reportado en el foro ya no existe.")
        hecho.update(quitado)
    elif retirar_publicacion:
        pub = db.get(Publicacion, r.publicacion_id) if r.publicacion_id else None
        if pub is None:
            raise ErrorComunidad("Este reporte no tiene una publicación que retirar.")
        pub.estado, pub.motivo_retiro = "retirada", nota or "Retirada por el administrador tras un reporte."
        hecho["publicacion_retirada"] = pub.id
    if suspender_cuenta:
        u = db.get(Usuario, r.reportado_id)
        if u is None:
            raise ErrorComunidad("Esa cuenta ya no existe.", 404)
        if u.rol == "admin" or u.id == admin_id:
            raise ErrorComunidad("Un administrador no se suspende desde aquí.")
        if u.activo:
            u.activo = False
            for ses in db.scalars(select(Sesion).where(Sesion.usuario_id == u.id, Sesion.revocada.is_(False))).all():
                ses.revocada = True
            registrar(db, admin_id, "CUENTA_SUSPENDIDA", f"usuario:{u.id}", {"correo": u.correo, "motivo": f"reporte {r.id}: {nota}"}, ip)
        hecho["cuenta_suspendida"] = u.id
    r.estado, r.nota_admin, r.resuelto_por, r.resuelto_en = decision, nota or None, admin_id, _ahora()
    registrar(db, admin_id, "REPORTE_ATENDIDO" if decision == "atendido" else "REPORTE_DESCARTADO", f"reporte:{r.id}", {"reportado": r.reportado_id, **hecho}, ip)
    db.commit()
    return {"id": r.id, "estado": r.estado, **hecho}
