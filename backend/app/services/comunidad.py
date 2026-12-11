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
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Sequence

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..auth import servicio as cuentas
from ..db.models import (
    Apu, ApuLinea, Biblioteca, Calificacion, Comentario, GrupoApu, Item, Modulo, Proyecto, Publicacion, PublicacionAcceso,
    PublicacionLlevada, Recurso, Usuario, _ahora,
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


def _tarjetas(db: Session, pubs: Sequence[Publicacion], uid: Optional[int]) -> list[dict]:
    ids = [p.id for p in pubs]
    cal, llev = _estrellas_y_llevadas(db, ids)
    cifras = _cifras(db, pubs)
    autores = {u.id: u for u in db.scalars(select(Usuario).where(Usuario.id.in_({p.usuario_id for p in pubs}))).all()} if pubs else {}
    mias = set(db.scalars(select(PublicacionLlevada.publicacion_id).where(PublicacionLlevada.usuario_id == uid, PublicacionLlevada.publicacion_id.in_(ids))).all()) \
        if uid is not None and ids else set()
    out = []
    for p in pubs:
        prom, n = cal.get(p.id, (None, 0))
        a = autores.get(p.usuario_id)
        out.append({
            "id": p.id, "tipo": p.tipo, "titulo": p.titulo, "descripcion": p.descripcion, "visibilidad": p.visibilidad, "estado": p.estado,
            "autor": {"id": p.usuario_id, "nombre": a.nombre if a else "Cuenta eliminada"}, "es_mia": uid is not None and p.usuario_id == uid,
            "calificacion": {"promedio": None if prom is None else round(prom, 1), "total": n},
            "llevadas": int(llev.get(p.id, 0)), "ya_llevada": p.id in mias, "cifras": cifras[p.id],
            "comentarios_habilitados": p.comentarios_habilitados, "creado_en": p.creado_en, "actualizado_en": p.actualizado_en,
            "objeto_id": p.biblioteca_id if p.tipo == "biblioteca" else p.proyecto_id,
        })
    return out


# ---------------------------------------------------------------------------------------------------- catálogo y perfil
def catalogo(db: Session, uid: Optional[int], q: str = "", tipo: str = "", orden: str = "recientes", autor_id: Optional[int] = None,
             pagina: int = 1, por_pagina: int = 24) -> dict:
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
        cond.append(or_(Publicacion.titulo.icontains(texto, autoescape=True), Publicacion.descripcion.icontains(texto, autoescape=True),
                        Publicacion.usuario_id.in_(select(Usuario.id).where(Usuario.nombre.icontains(texto, autoescape=True)))))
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
    return {"publicaciones": pubs, "autores": autores, "llevadas": llevadas}


def perfil(db: Session, usuario_id: int, uid: Optional[int]) -> dict:
    u = db.get(Usuario, usuario_id)
    if u is None or not u.activo:
        raise ErrorComunidad("Esa persona no existe.", 404)
    vis = and_(Publicacion.usuario_id == usuario_id, _filtro_catalogo(uid))
    pubs = db.scalars(select(Publicacion).where(vis).order_by(Publicacion.creado_en.desc(), Publicacion.id.desc())).all()
    tarjetas = _tarjetas(db, pubs, uid)
    votos = sum(t["calificacion"]["total"] for t in tarjetas)
    suma = sum((t["calificacion"]["promedio"] or 0) * t["calificacion"]["total"] for t in tarjetas)
    return {
        "id": u.id, "nombre": u.nombre, "miembro_desde": u.creado_en, "es_yo": uid is not None and uid == u.id,
        "estadisticas": {"publicaciones": len(tarjetas), "llevadas": sum(t["llevadas"] for t in tarjetas),
                         "calificaciones": votos, "promedio": round(suma / votos, 1) if votos else None},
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


def _contenido_biblioteca(lector: Session, bid: int) -> dict:
    grupos = [{"id": g.id, "nombre": g.nombre, "padre_id": g.padre_id} for g in lector.scalars(
        select(GrupoApu).where(GrupoApu.biblioteca_id == bid).order_by(GrupoApu.orden, GrupoApu.id)).all()]
    apus = lector.execute(select(_t(Apu).id, _t(Apu).codigo, _t(Apu).nombre, _t(Apu).unidad, _t(Apu).grupo_id)
                          .where(_t(Apu).biblioteca_id == bid).order_by(_t(Apu).id).limit(MAX_FILAS_VISTA_PREVIA + 1)).all()
    total = lector.scalar(select(func.count()).where(_t(Apu).biblioteca_id == bid)) or 0
    ids = [a.id for a in apus[:MAX_FILAS_VISTA_PREVIA]]
    L = _t(ApuLinea)
    costos = _costo(lector.execute(select(L.apu_id, func.sum(L.cantidad * L.precio_unitario),
                                          func.sum(case((or_(L.cantidad.is_(None), L.precio_unitario.is_(None)), 1), else_=0)))
                                   .where(L.apu_id.in_(ids)).group_by(L.apu_id)).all()) if ids else {}
    lineas = dict(lector.execute(select(L.apu_id, func.count()).where(L.apu_id.in_(ids)).group_by(L.apu_id)).all()) if ids else {}
    items = []
    for a in apus[:MAX_FILAS_VISTA_PREVIA]:
        costo, incompleto = costos.get(a.id, (None, False))
        items.append({"id": a.id, "codigo": a.codigo, "nombre": a.nombre, "unidad": a.unidad, "grupo_id": a.grupo_id,
                      "lineas": int(lineas.get(a.id, 0)), "costo_directo": costo, "incompleto": incompleto})
    return {"grupos": grupos, "items": items, "total_items": total, "truncado": total > MAX_FILAS_VISTA_PREVIA}


def _contenido_proyecto(lector: Session, prid: int) -> dict:
    modulos = lector.execute(select(_t(Modulo).id, _t(Modulo).codigo, _t(Modulo).nombre).where(_t(Modulo).proyecto_id == prid).order_by(_t(Modulo).orden)).all()
    mids = [m.id for m in modulos]
    filas = lector.execute(select(_t(Item).id, _t(Item).modulo_id, _t(Item).descripcion, _t(Item).unidad, _t(Item).cantidad_texto)
                           .where(_t(Item).modulo_id.in_(mids)).order_by(_t(Item).modulo_id, _t(Item).orden).limit(MAX_FILAS_VISTA_PREVIA + 1)).all() if mids else []
    por_modulo: dict[int, list] = {}
    for f in filas[:MAX_FILAS_VISTA_PREVIA]:
        por_modulo.setdefault(f.modulo_id, []).append({"id": f.id, "descripcion": f.descripcion, "unidad": f.unidad, "cantidad": f.cantidad_texto})
    total = lector.scalar(select(func.count()).where(_t(Item).modulo_id.in_(mids))) if mids else 0
    return {"modulos": [{"id": m.id, "codigo": m.codigo, "nombre": m.nombre, "items": por_modulo.get(m.id, [])} for m in modulos],
            "total_items": total or 0, "truncado": (total or 0) > MAX_FILAS_VISTA_PREVIA}


def detalle(db: Session, pub_id: int, uid: Optional[int], es_admin: bool = False) -> dict:
    pub = obtener(db, pub_id, uid, es_admin)
    tarjeta = _tarjetas(db, [pub], uid)[0]
    with _lector(db) as lector:
        contenido = _contenido_biblioteca(lector, pub.biblioteca_id) if pub.tipo == "biblioteca" else _contenido_proyecto(lector, pub.proyecto_id)
    es_autor = uid is not None and pub.usuario_id == uid
    distribucion = {str(i): 0 for i in range(1, 6)}
    for est, n in db.execute(select(Calificacion.estrellas, func.count()).where(Calificacion.publicacion_id == pub.id).group_by(Calificacion.estrellas)).all():
        distribucion[str(est)] = n
    mi = db.scalar(select(Calificacion.estrellas).where(Calificacion.publicacion_id == pub.id, Calificacion.usuario_id == uid)) if uid is not None else None
    comentarios = []
    if pub.comentarios_habilitados:
        for c, nombre in db.execute(select(Comentario, Usuario.nombre).join(Usuario, Usuario.id == Comentario.usuario_id)
                                    .where(Comentario.publicacion_id == pub.id).order_by(Comentario.creado_en.desc(), Comentario.id.desc()).limit(200)).all():
            comentarios.append({"id": c.id, "texto": c.texto, "creado_en": c.creado_en, "autor": {"id": c.usuario_id, "nombre": nombre},
                                "puede_borrar": uid is not None and (c.usuario_id == uid or es_autor or es_admin)})
    return {
        **tarjeta, "contenido": contenido, "distribucion": distribucion, "mi_calificacion": mi,
        "puede_calificar": uid is not None and not es_autor and pub.estado == "activa",
        "puede_comentar": uid is not None and pub.comentarios_habilitados and pub.estado == "activa",
        "comentarios": comentarios, "motivo_retiro": pub.motivo_retiro if (es_autor or es_admin) else None,
        "con_acceso": con_acceso(db, pub) if es_autor else None,
    }


def con_acceso(db: Session, pub: Publicacion) -> list[dict]:
    filas = db.execute(select(Usuario.id, Usuario.nombre, Usuario.correo).join(PublicacionAcceso, PublicacionAcceso.usuario_id == Usuario.id)
                       .where(PublicacionAcceso.publicacion_id == pub.id).order_by(Usuario.nombre)).all()
    return [{"id": i, "nombre": n, "correo": c} for i, n, c in filas]


# ---------------------------------------------------------------------------------------------------- publicar y editar
def _datos(titulo, descripcion, visibilidad) -> tuple[str, Optional[str], str]:
    t = _limpio(titulo, 200)
    if not t:
        raise ErrorComunidad("Escribe un título para la publicación.")
    if visibilidad not in VISIBILIDADES:
        raise ErrorComunidad("La visibilidad debe ser «publica», «usuarios» o «privada».")
    d = (descripcion or "").strip()[:2000] or None
    return t, d, visibilidad


def publicar(db: Session, uid: int, tipo: str, objeto_id: int, titulo: str, descripcion: Optional[str], visibilidad: str,
             comentarios: bool = True, correos: Sequence[str] = ()) -> Publicacion:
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
def _copia_biblioteca(lector: Session, bid: int, item_ids: Optional[Sequence[int]], grupo_ids: Optional[Sequence[int]]) -> dict:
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
    apus = []
    for a in lector.scalars(consulta).all():
        apus.append({"codigo": a.codigo, "nombre": a.nombre, "unidad": a.unidad, "grupo_id": a.grupo_id, "lineas": [
            {"tipo": l.tipo, "descripcion": l.descripcion, "unidad": l.unidad, "cantidad": l.cantidad, "precio_unitario": l.precio_unitario,
             "origen_rendimiento": l.origen_rendimiento, "estado": l.estado, "formula": l.formula, "fuente": l.fuente}
            for l in a.lineas]})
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


def _copia_proyecto(lector: Session, prid: int, modulo_ids: Optional[Sequence[int]], item_ids: Optional[Sequence[int]]) -> dict:
    p = lector.get(Proyecto, prid)
    parcial = modulo_ids is not None or item_ids is not None
    modulos = []
    apus: dict[int, dict] = {}
    for m in lector.scalars(select(Modulo).where(Modulo.proyecto_id == prid).options(selectinload(Modulo.items)).order_by(Modulo.orden)).all():
        items = [i for i in m.items if not parcial or (m.id in set(modulo_ids or ())) or i.id in set(item_ids or ())]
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
        copia = (_copia_biblioteca(lector, pub.biblioteca_id, item_ids, grupo_ids) if pub.tipo == "biblioteca"
                 else _copia_proyecto(lector, pub.proyecto_id, modulo_ids, item_ids))
    if parcial and not (copia["apus"] if pub.tipo == "biblioteca" else copia["modulos"]):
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
