"""Foro de la comunidad: la gente abre temas sobre presupuestos, rendimientos, licitaciones…, se responde entre sí y marca lo que le sirvió.

Quién puede qué (se comprueba SIEMPRE aquí, la interfaz solo oculta botones)
  * Mirar (lista, tema, categorías) es público: no pide sesión. Abrir temas, responder, «me sirvió» y reportar sí.
  * Un tema «cerrado» se lee pero no admite respuestas nuevas. Lo cierra su autor o el administrador.
  * Un tema «oculto» (moderación) solo lo ve su autor y el administrador; para el resto responde 404, igual que uno inexistente.
    Una respuesta oculta se muestra a todos como «retirada por moderación» sin su texto (el autor y el administrador sí la leen).
  * El autor del tema (o el administrador) marca UNA respuesta como la que resolvió el tema; el tema pasa a «resuelto».
  * «Me sirvió»: una marca por persona y por tema o respuesta, nunca en lo propio. Volver a marcar la quita.
  * Borrar: cada quien lo suyo. El autor de un tema solo puede borrarlo mientras nadie más haya respondido (después, que lo cierre
    o pida al administrador); el administrador borra lo que sea.
  * Freno al abuso: pocos temas y respuestas por día, sin repetir lo mismo en seguida y sin llenar de enlaces.
Nada aquí depende del borrado en cascada de la base: al borrar se limpian a mano las marcas y los reportes (las pruebas corren sin claves foráneas).
"""
from datetime import timedelta
from typing import Optional

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from ..db.models import ForoMeSirve, ForoRespuesta, ForoTema, Reporte, _ahora
from . import comunidad as com
from .comunidad import ErrorComunidad, MAX_REPORTES_POR_DIA, MOTIVOS

ErrorForo = ErrorComunidad   # mismo error y mismo HTTP que el resto de la comunidad

CATEGORIAS: dict[str, tuple[str, str]] = {
    "presupuestos": ("Presupuestos y APU", "Cómo armar un presupuesto, analizar precios unitarios y cuadrar cantidades."),
    "rendimientos": ("Rendimientos y precios", "Rendimientos de mano de obra y equipo, consumos de materiales y precios de plaza."),
    "licitaciones": ("Licitaciones y formularios", "Convocatorias, formularios B-1 y B-2, pliegos, DBC y requisitos para presentar."),
    "cronogramas": ("Cronogramas y plazos", "Programación de la obra, rutas críticas, cuadrillas y plazos."),
    "bim": ("Modelos IFC y BIM", "Cantidades desde modelos, vínculos con ítems y dudas de modelado."),
    "obra": ("Obra y materiales", "Procedimientos constructivos, materiales, proveedores y lo que pasa en el terreno."),
    "app": ("Uso de RinoCost", "Dudas sobre la aplicación, trucos y problemas para resolver entre todos."),
    "ideas": ("Ideas y sugerencias", "Lo que le falta a RinoCost o lo que se podría hacer mejor."),
    "general": ("Conversación libre", "Presentaciones, noticias del rubro y todo lo que no cabe en otro lado."),
}
ORDENES = ("actividad", "recientes", "sin_respuesta", "resueltos", "populares")
ESTADOS_TEMA = ("abierto", "cerrado", "oculto")

MIN_TITULO, MAX_TITULO = 8, 160
MIN_TEXTO, MAX_TEXTO = 10, 5000
MAX_RESPUESTA = 3000
MAX_ENLACES = 5                 # por mensaje
MAX_TEMAS_POR_DIA = 8
MAX_RESPUESTAS_POR_DIA = 60
MAX_RESPUESTAS_POR_TEMA = 500   # tope de lo que devuelve un tema (protege la pantalla)
POR_PAGINA_MAX = 50
SEGUNDOS_ANTI_REPETIDO = 600


# ---------------------------------------------------------------------------------------------------- texto y reglas comunes
def _texto(valor: Optional[str], minimo: int, maximo: int, nombre: str) -> str:
    """Quita caracteres de control y espacios sobrantes, conserva los saltos de línea (no más de uno en blanco seguido)."""
    limpio = "".join(c for c in (valor or "") if c in "\n\t" or c >= " ").replace("\t", " ").replace("\r", "")
    lineas = [" ".join(linea.split()) for linea in limpio.split("\n")]
    out: list[str] = []
    for linea in lineas:
        if linea == "" and (not out or out[-1] == ""):
            continue
        out.append(linea)
    t = "\n".join(out).strip()
    if len(t) < minimo:
        raise ErrorForo(f"{nombre} es muy corto (mínimo {minimo} letras)." if minimo > 1 else f"Escribe {nombre.lower()}.")
    if len(t) > maximo:
        raise ErrorForo(f"{nombre} es demasiado largo (máximo {maximo} caracteres).")
    if t.lower().count("http://") + t.lower().count("https://") + t.lower().count("www.") > MAX_ENLACES:
        raise ErrorForo(f"Demasiados enlaces (máximo {MAX_ENLACES} por mensaje).")
    return t


def _una_linea(valor: Optional[str], minimo: int, maximo: int, nombre: str) -> str:
    t = " ".join((valor or "").split())
    if len(t) < minimo:
        raise ErrorForo(f"{nombre} es muy corto (mínimo {minimo} letras).")
    if len(t) > maximo:
        raise ErrorForo(f"{nombre} es demasiado largo (máximo {maximo} caracteres).")
    if t.lower().count("http://") + t.lower().count("https://") > 0:
        raise ErrorForo(f"{nombre} no puede llevar enlaces; ponlos en el texto.")
    return t


def _contar_desde(db: Session, modelo, uid: int, dias: float) -> int:
    return db.scalar(select(func.count()).select_from(modelo).where(modelo.usuario_id == uid, modelo.creado_en >= _ahora() - timedelta(days=dias))) or 0


def _repetido(db: Session, modelo, uid: int, texto: str, **extra) -> bool:
    """¿Ya mandó exactamente lo mismo hace un momento? (doble clic, o reenvío al fallar la conexión)."""
    desde = _ahora() - timedelta(seconds=SEGUNDOS_ANTI_REPETIDO)
    cond = [modelo.usuario_id == uid, modelo.texto == texto, modelo.creado_en >= desde] + [getattr(modelo, k) == v for k, v in extra.items()]
    return db.scalar(select(modelo.id).where(*cond).limit(1)) is not None


def _tema_visible(db: Session, tema_id: int, uid: Optional[int], es_admin: bool) -> ForoTema:
    t = db.get(ForoTema, tema_id)
    if t is None or (t.estado == "oculto" and not (es_admin or t.usuario_id == uid)):
        raise ErrorForo("Ese tema no existe.", 404)
    return t


def _categoria(cat: Optional[str]) -> str:
    if cat not in CATEGORIAS:
        raise ErrorForo("Elige una categoría del foro.")
    return cat


def _extracto(texto: str, largo: int = 200) -> str:
    plano = " ".join(texto.split())
    return plano if len(plano) <= largo else plano[: largo - 1].rstrip() + "…"


# ---------------------------------------------------------------------------------------------------- lectura
def _visibles(es_admin: bool):
    return [] if es_admin else [ForoTema.estado != "oculto"]


def resumen(db: Session) -> dict:
    """Las categorías con cuántos temas tiene cada una, y las cifras generales (para el encabezado del foro)."""
    por_cat = dict(db.execute(select(ForoTema.categoria, func.count()).where(ForoTema.estado != "oculto").group_by(ForoTema.categoria)).all())
    temas = sum(por_cat.values())
    respuestas = db.scalar(select(func.count()).select_from(ForoRespuesta).join(ForoTema, ForoTema.id == ForoRespuesta.tema_id)
                           .where(ForoTema.estado != "oculto", ForoRespuesta.oculta.is_(False))) or 0
    autores = set(db.scalars(select(ForoTema.usuario_id).where(ForoTema.estado != "oculto")).all())
    autores |= set(db.scalars(select(ForoRespuesta.usuario_id).join(ForoTema, ForoTema.id == ForoRespuesta.tema_id)
                              .where(ForoTema.estado != "oculto", ForoRespuesta.oculta.is_(False))).all())
    return {
        "categorias": [{"id": k, "titulo": t, "descripcion": d, "temas": int(por_cat.get(k, 0))} for k, (t, d) in CATEGORIAS.items()],
        "temas": temas, "respuestas": respuestas, "participantes": len(autores),
    }


def _cifras_temas(db: Session, ids: list[int], uid: Optional[int]) -> tuple[dict, dict, dict, dict]:
    """(respuestas por tema, «me sirvió» por tema, los que marcó la persona, última respuesta por tema)."""
    if not ids:
        return {}, {}, {}, {}
    resp = dict(db.execute(select(ForoRespuesta.tema_id, func.count()).where(ForoRespuesta.tema_id.in_(ids), ForoRespuesta.oculta.is_(False))
                           .group_by(ForoRespuesta.tema_id)).all())
    sirve = dict(db.execute(select(ForoMeSirve.tema_id, func.count()).where(ForoMeSirve.tema_id.in_(ids)).group_by(ForoMeSirve.tema_id)).all())
    mios = set(db.scalars(select(ForoMeSirve.tema_id).where(ForoMeSirve.tema_id.in_(ids), ForoMeSirve.usuario_id == uid)).all()) if uid else set()
    ultima = {}
    for tid, quien in db.execute(select(ForoRespuesta.tema_id, ForoRespuesta.usuario_id).where(ForoRespuesta.tema_id.in_(ids), ForoRespuesta.oculta.is_(False))
                                 .order_by(ForoRespuesta.creado_en.asc(), ForoRespuesta.id.asc())).all():
        ultima[tid] = quien
    return resp, sirve, mios, ultima


def _tarjeta(t: ForoTema, ident: dict, resp: dict, sirve: dict, mios: set, ultima: dict, uid: Optional[int]) -> dict:
    return {
        "id": t.id, "titulo": t.titulo, "extracto": _extracto(t.texto), "categoria": t.categoria, "categoria_titulo": CATEGORIAS.get(t.categoria, (t.categoria, ""))[0],
        "estado": t.estado, "fijado": t.fijado, "resuelto": t.resuelto, "vistas": t.vistas,
        "respuestas": int(resp.get(t.id, 0)), "me_sirve": int(sirve.get(t.id, 0)), "yo_me_sirve": t.id in mios,
        "autor": com._autor(ident, t.usuario_id), "es_mio": uid is not None and t.usuario_id == uid,
        "ultima_respuesta_de": com._autor(ident, ultima[t.id]) if t.id in ultima else None,
        "creado_en": t.creado_en, "ultima_actividad": t.ultima_actividad,
    }


def listar(db: Session, uid: Optional[int], es_admin: bool = False, categoria: str = "", q: str = "", orden: str = "actividad",
           pagina: int = 1, por_pagina: int = 20, solo_mios: bool = False) -> dict:
    if categoria and categoria not in CATEGORIAS:
        raise ErrorForo("Esa categoría no existe.")
    if orden not in ORDENES:
        raise ErrorForo("Orden desconocido.")
    if solo_mios and uid is None:
        raise ErrorForo("Inicia sesión para ver tus temas.", 401)
    cond = _visibles(es_admin)
    if solo_mios:
        # «Mis temas»: los que abrí y aquellos donde respondí
        donde_respondi = select(ForoRespuesta.tema_id).where(ForoRespuesta.usuario_id == uid)
        cond.append(or_(ForoTema.usuario_id == uid, ForoTema.id.in_(donde_respondi)))
    if categoria:
        cond.append(ForoTema.categoria == categoria)
    for palabra in [p for p in (q or "").split() if p][:6]:
        fragmento = "%" + palabra.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        cond.append(or_(ForoTema.titulo.ilike(fragmento, escape="\\"), ForoTema.texto.ilike(fragmento, escape="\\")))
    n_resp = select(func.count()).select_from(ForoRespuesta).where(ForoRespuesta.tema_id == ForoTema.id, ForoRespuesta.oculta.is_(False)).scalar_subquery()
    n_sirve = select(func.count()).select_from(ForoMeSirve).where(ForoMeSirve.tema_id == ForoTema.id).scalar_subquery()
    if orden == "sin_respuesta":
        cond += [n_resp == 0, ForoTema.estado == "abierto"]
    elif orden == "resueltos":
        cond.append(ForoTema.resuelto.is_(True))
    criterio = {
        "actividad": [ForoTema.ultima_actividad.desc()], "recientes": [ForoTema.creado_en.desc()], "sin_respuesta": [ForoTema.creado_en.desc()],
        "resueltos": [ForoTema.ultima_actividad.desc()], "populares": [(n_resp + n_sirve).desc(), ForoTema.ultima_actividad.desc()],
    }[orden]
    fijados_primero = [] if (q or solo_mios) else [ForoTema.fijado.desc()]
    por_pagina, pagina = max(1, min(por_pagina, POR_PAGINA_MAX)), max(1, pagina)
    total = db.scalar(select(func.count()).select_from(ForoTema).where(*cond)) or 0
    filas = db.scalars(select(ForoTema).where(*cond).order_by(*fijados_primero, *criterio, ForoTema.id.desc()).limit(por_pagina).offset((pagina - 1) * por_pagina)).all()
    resp, sirve, mios, ultima = _cifras_temas(db, [t.id for t in filas], uid)
    ident = com.identidades(db, {t.usuario_id for t in filas} | set(ultima.values()))
    return {"total": total, "pagina": pagina, "por_pagina": por_pagina, "temas": [_tarjeta(t, ident, resp, sirve, mios, ultima, uid) for t in filas]}


def detalle(db: Session, tema_id: int, uid: Optional[int], es_admin: bool = False, contar_vista: bool = True) -> dict:
    t = _tema_visible(db, tema_id, uid, es_admin)
    if contar_vista:
        db.execute(update(ForoTema).where(ForoTema.id == t.id).values(vistas=ForoTema.vistas + 1))
        db.commit()
        db.refresh(t)
    resps = db.scalars(select(ForoRespuesta).where(ForoRespuesta.tema_id == t.id).order_by(ForoRespuesta.creado_en.asc(), ForoRespuesta.id.asc())
                       .limit(MAX_RESPUESTAS_POR_TEMA)).all()
    ids = [r.id for r in resps]
    sirve = dict(db.execute(select(ForoMeSirve.respuesta_id, func.count()).where(ForoMeSirve.respuesta_id.in_(ids)).group_by(ForoMeSirve.respuesta_id)).all()) if ids else {}
    mios = set(db.scalars(select(ForoMeSirve.respuesta_id).where(ForoMeSirve.respuesta_id.in_(ids), ForoMeSirve.usuario_id == uid)).all()) if (ids and uid) else set()
    ident = com.identidades(db, {t.usuario_id} | {r.usuario_id for r in resps})
    resp_t, sirve_t, mios_t, ultima = _cifras_temas(db, [t.id], uid)
    abierto = t.estado == "abierto"
    salida = []
    for r in resps:
        propia = uid is not None and r.usuario_id == uid
        ver_texto = (not r.oculta) or es_admin or propia
        salida.append({
            "id": r.id, "texto": r.texto if ver_texto else None, "oculta": r.oculta,
            "autor": com._autor(ident, r.usuario_id) if (not r.oculta or es_admin or propia) else None,
            "creado_en": r.creado_en, "editado_en": r.editado_en,
            "me_sirve": int(sirve.get(r.id, 0)), "yo_me_sirve": r.id in mios, "es_util": t.respuesta_util_id == r.id and not r.oculta,
            "es_mia": propia, "puede_editar": propia and not r.oculta and t.estado != "oculto", "puede_borrar": propia or es_admin,
            "puede_reportar": uid is not None and not propia and not r.oculta, "puede_dar_me_sirve": uid is not None and not propia and not r.oculta,
            "puede_marcar_util": uid is not None and (t.usuario_id == uid or es_admin) and not r.oculta,
        })
    propio = uid is not None and t.usuario_id == uid
    tarjeta = _tarjeta(t, ident, resp_t, sirve_t, mios_t, ultima, uid)
    tarjeta.update({
        "texto": t.texto, "motivo_oculto": t.motivo_oculto if (es_admin or propio) else None, "editado_en": t.editado_en,
        "respuesta_util_id": t.respuesta_util_id, "respuestas_lista": salida, "truncado": (tarjeta["respuestas"] > len(salida)),
        "puede_responder": uid is not None and abierto,
        "puede_editar": propio and t.estado != "oculto",
        "puede_borrar": es_admin or (propio and not _otros_respondieron(db, t)),
        "puede_cerrar": uid is not None and (propio or es_admin) and t.estado != "oculto",
        "puede_reportar": uid is not None and not propio and t.estado != "oculto",
        "puede_dar_me_sirve": uid is not None and not propio and t.estado != "oculto",
        "puede_marcar_util": uid is not None and (propio or es_admin),
    })
    return tarjeta


def _otros_respondieron(db: Session, t: ForoTema) -> bool:
    return db.scalar(select(ForoRespuesta.id).where(ForoRespuesta.tema_id == t.id, ForoRespuesta.usuario_id != t.usuario_id).limit(1)) is not None


# ---------------------------------------------------------------------------------------------------- escribir
def crear_tema(db: Session, uid: int, categoria: str, titulo: str, texto: str) -> ForoTema:
    categoria = _categoria(categoria)
    titulo = _una_linea(titulo, MIN_TITULO, MAX_TITULO, "El título")
    texto = _texto(texto, MIN_TEXTO, MAX_TEXTO, "El mensaje")
    if _contar_desde(db, ForoTema, uid, 1) >= MAX_TEMAS_POR_DIA:
        raise ErrorForo("Abriste muchos temas hoy. Prueba de nuevo mañana o sigue la conversación en los que ya existen.", 429)
    if _repetido(db, ForoTema, uid, texto):
        raise ErrorForo("Ya abriste un tema con ese mismo mensaje hace un momento.", 409)
    t = ForoTema(usuario_id=uid, categoria=categoria, titulo=titulo, texto=texto)
    db.add(t)
    db.commit()
    return t


def editar_tema(db: Session, uid: int, tema_id: int, cambios: dict) -> ForoTema:
    t = db.get(ForoTema, tema_id)
    if t is None or (t.estado == "oculto" and t.usuario_id != uid):
        raise ErrorForo("Ese tema no existe.", 404)
    if t.usuario_id != uid:
        raise ErrorForo("Solo quien abrió el tema puede editarlo.", 403)
    if t.estado == "oculto":
        raise ErrorForo("Este tema fue retirado por moderación y no se puede editar.", 403)
    if "categoria" in cambios:
        t.categoria = _categoria(cambios["categoria"])
    if "titulo" in cambios:
        t.titulo = _una_linea(cambios["titulo"], MIN_TITULO, MAX_TITULO, "El título")
    if "texto" in cambios:
        t.texto = _texto(cambios["texto"], MIN_TEXTO, MAX_TEXTO, "El mensaje")
    t.editado_en = _ahora()
    db.commit()
    return t


def _limpiar_tema(db: Session, tema_id: int) -> None:
    """Borra lo que cuelga de un tema (la base de pruebas no tiene claves foráneas activas)."""
    ids_resp = list(db.scalars(select(ForoRespuesta.id).where(ForoRespuesta.tema_id == tema_id)).all())
    if ids_resp:
        db.execute(delete(ForoMeSirve).where(ForoMeSirve.respuesta_id.in_(ids_resp)))
        db.execute(update(Reporte).where(Reporte.foro_respuesta_id.in_(ids_resp)).values(foro_respuesta_id=None))
        db.execute(delete(ForoRespuesta).where(ForoRespuesta.id.in_(ids_resp)))
    db.execute(delete(ForoMeSirve).where(ForoMeSirve.tema_id == tema_id))
    db.execute(update(Reporte).where(Reporte.tema_id == tema_id).values(tema_id=None))


def borrar_tema(db: Session, uid: int, es_admin: bool, tema_id: int) -> None:
    t = _tema_visible(db, tema_id, uid, es_admin)
    if not es_admin:
        if t.usuario_id != uid:
            raise ErrorForo("No puedes borrar un tema ajeno.", 403)
        if _otros_respondieron(db, t):
            raise ErrorForo("Ya hay respuestas de otras personas: no se puede borrar. Puedes cerrarlo para que no reciba más.", 409)
    _limpiar_tema(db, t.id)
    db.delete(t)
    db.commit()


def responder(db: Session, uid: int, tema_id: int, texto: str) -> ForoRespuesta:
    t = _tema_visible(db, tema_id, uid, False)
    if t.estado == "cerrado":
        raise ErrorForo("Este tema está cerrado: ya no admite respuestas.", 403)
    if t.estado != "abierto":
        raise ErrorForo("Ese tema no existe.", 404)
    texto = _texto(texto, 2, MAX_RESPUESTA, "La respuesta")
    if _contar_desde(db, ForoRespuesta, uid, 1) >= MAX_RESPUESTAS_POR_DIA:
        raise ErrorForo("Enviaste muchas respuestas hoy. Prueba de nuevo mañana.", 429)
    if (db.scalar(select(func.count()).select_from(ForoRespuesta).where(ForoRespuesta.tema_id == t.id)) or 0) >= MAX_RESPUESTAS_POR_TEMA:
        raise ErrorForo("Este tema llegó al máximo de respuestas. Abre uno nuevo para seguir.", 403)
    if _repetido(db, ForoRespuesta, uid, texto, tema_id=t.id):
        raise ErrorForo("Ya enviaste exactamente esa respuesta hace un momento.", 409)
    r = ForoRespuesta(tema_id=t.id, usuario_id=uid, texto=texto)
    db.add(r)
    t.ultima_actividad = _ahora()
    db.commit()
    return r


def _respuesta(db: Session, resp_id: int) -> tuple[ForoRespuesta, ForoTema]:
    r = db.get(ForoRespuesta, resp_id)
    t = db.get(ForoTema, r.tema_id) if r else None
    if r is None or t is None:
        raise ErrorForo("Esa respuesta no existe.", 404)
    return r, t


def editar_respuesta(db: Session, uid: int, resp_id: int, texto: str) -> ForoRespuesta:
    r, t = _respuesta(db, resp_id)
    if r.usuario_id != uid or t.estado == "oculto":
        raise ErrorForo("Esa respuesta no existe." if r.usuario_id != uid else "Este tema fue retirado por moderación.", 404 if r.usuario_id != uid else 403)
    if r.oculta:
        raise ErrorForo("Esta respuesta fue retirada por moderación y no se puede editar.", 403)
    if t.estado == "cerrado":
        raise ErrorForo("Este tema está cerrado: ya no se pueden editar las respuestas.", 403)
    r.texto = _texto(texto, 2, MAX_RESPUESTA, "La respuesta")
    r.editado_en = _ahora()
    db.commit()
    return r


def borrar_respuesta(db: Session, uid: int, es_admin: bool, resp_id: int) -> None:
    r, t = _respuesta(db, resp_id)
    if t.estado == "oculto" and not (es_admin or t.usuario_id == uid or r.usuario_id == uid):
        raise ErrorForo("Esa respuesta no existe.", 404)
    if not (r.usuario_id == uid or es_admin):
        raise ErrorForo("No puedes borrar una respuesta ajena.", 403)
    if t.respuesta_util_id == r.id:
        t.respuesta_util_id, t.resuelto = None, False
    db.execute(delete(ForoMeSirve).where(ForoMeSirve.respuesta_id == r.id))
    db.execute(update(Reporte).where(Reporte.foro_respuesta_id == r.id).values(foro_respuesta_id=None))
    db.delete(r)
    db.commit()


def me_sirve(db: Session, uid: int, tipo: str, objeto_id: int, es_admin: bool = False) -> dict:
    """Marca o desmarca «me sirvió» (si ya estaba, la quita). Devuelve cómo quedó."""
    if tipo == "tema":
        t = _tema_visible(db, objeto_id, uid, es_admin)
        if t.estado == "oculto":
            raise ErrorForo("Ese tema no existe.", 404)
        if t.usuario_id == uid:
            raise ErrorForo("No puedes marcar «me sirvió» en lo tuyo.", 422)
        columna, campo = ForoMeSirve.tema_id, "tema_id"
    elif tipo == "respuesta":
        r, t = _respuesta(db, objeto_id)
        if t.estado == "oculto" or r.oculta:
            raise ErrorForo("Esa respuesta no existe.", 404)
        if r.usuario_id == uid:
            raise ErrorForo("No puedes marcar «me sirvió» en lo tuyo.", 422)
        columna, campo = ForoMeSirve.respuesta_id, "respuesta_id"
    else:
        raise ErrorForo("Tipo desconocido.")
    ya = db.scalar(select(ForoMeSirve).where(ForoMeSirve.usuario_id == uid, columna == objeto_id))
    if ya is not None:
        db.delete(ya)
        activo = False
    else:
        db.add(ForoMeSirve(usuario_id=uid, **{campo: objeto_id}))
        activo = True
    db.commit()
    total = db.scalar(select(func.count()).select_from(ForoMeSirve).where(columna == objeto_id)) or 0
    return {"activo": activo, "total": int(total)}


def marcar_util(db: Session, uid: int, es_admin: bool, tema_id: int, respuesta_id: Optional[int]) -> dict:
    """Marca la respuesta que resolvió el tema (o, con None, quita la marca)."""
    t = _tema_visible(db, tema_id, uid, es_admin)
    if not (t.usuario_id == uid or es_admin):
        raise ErrorForo("Solo quien abrió el tema puede marcar qué respuesta lo resolvió.", 403)
    if t.estado == "oculto":
        raise ErrorForo("Ese tema no existe.", 404)
    if respuesta_id is None:
        t.respuesta_util_id, t.resuelto = None, False
    else:
        r = db.get(ForoRespuesta, respuesta_id)
        if r is None or r.tema_id != t.id or r.oculta:
            raise ErrorForo("Esa respuesta no pertenece a este tema.", 404)
        t.respuesta_util_id, t.resuelto = r.id, True
    db.commit()
    return {"resuelto": t.resuelto, "respuesta_util_id": t.respuesta_util_id}


def cerrar(db: Session, uid: int, es_admin: bool, tema_id: int, cerrado: bool) -> dict:
    t = _tema_visible(db, tema_id, uid, es_admin)
    if not (t.usuario_id == uid or es_admin):
        raise ErrorForo("Solo quien abrió el tema puede cerrarlo o reabrirlo.", 403)
    if t.estado == "oculto":
        raise ErrorForo("Este tema está retirado por moderación.", 403)
    t.estado = "cerrado" if cerrado else "abierto"
    db.commit()
    return {"estado": t.estado}


# ---------------------------------------------------------------------------------------------------- reportes y moderación
def reportar(db: Session, uid: int, motivo: str, detalle: Optional[str], tema_id: Optional[int], respuesta_id: Optional[int]) -> dict:
    """Queja por un tema o una respuesta (solo una de las dos). Solo la ve el administrador; el reportado no sabe quién fue."""
    if (tema_id is None) == (respuesta_id is None):
        raise ErrorForo("Indica qué tema o qué respuesta reportas.")
    if motivo not in MOTIVOS:
        raise ErrorForo("Elige el motivo del reporte.")
    texto = " ".join((detalle or "").split())[:1000] or None
    if motivo == "otro" and (texto is None or len(texto) < 10):
        raise ErrorForo("Cuéntanos qué pasó (al menos unas pocas palabras) para poder revisarlo.")
    if respuesta_id is not None:
        r, t = _respuesta(db, respuesta_id)
        if t.estado == "oculto" or r.oculta:
            raise ErrorForo("Esa respuesta no existe.", 404)
        reportado, evidencia, tema_ref, resp_ref = r.usuario_id, f"Respuesta en «{t.titulo}»: «{r.texto[:500]}»", None, r.id
    else:
        t = _tema_visible(db, tema_id, uid, False)
        if t.estado == "oculto":
            raise ErrorForo("Ese tema no existe.", 404)
        reportado, evidencia, tema_ref, resp_ref = t.usuario_id, f"Tema «{t.titulo}»: «{_extracto(t.texto, 500)}»", t.id, None
    if reportado == uid:
        raise ErrorForo("No puedes reportar lo tuyo.", 422)
    ya = db.scalar(select(Reporte.id).where(Reporte.reportante_id == uid, Reporte.estado == "pendiente", com._igual(Reporte.tema_id, tema_ref),
                                            com._igual(Reporte.foro_respuesta_id, resp_ref), Reporte.reportado_id == reportado))
    if ya is not None:
        raise ErrorForo("Ya enviaste este reporte y está en revisión. Gracias.", 409)
    hoy = db.scalar(select(func.count()).select_from(Reporte).where(Reporte.reportante_id == uid, Reporte.creado_en >= _ahora() - timedelta(days=1))) or 0
    if hoy >= MAX_REPORTES_POR_DIA:
        raise ErrorForo("Enviaste muchos reportes hoy. Prueba de nuevo mañana.", 429)
    rep = Reporte(reportante_id=uid, reportado_id=reportado, tema_id=tema_ref, foro_respuesta_id=resp_ref, motivo=motivo, detalle=texto, evidencia=evidencia)
    db.add(rep)
    db.commit()
    return {"id": rep.id, "mensaje": "Gracias. Recibimos tu reporte y lo va a revisar el equipo. La otra persona no sabrá que fuiste tú."}


def ocultar_tema(db: Session, tema_id: int, motivo: str, restaurar: bool = False) -> None:
    t = db.get(ForoTema, tema_id)
    if t is None:
        raise ErrorForo("Ese tema no existe.", 404)
    if restaurar:
        t.estado, t.motivo_oculto = "abierto", None
    else:
        t.estado, t.motivo_oculto = "oculto", (" ".join((motivo or "").split())[:300] or "Retirado por el administrador.")
    db.commit()


def ocultar_respuesta(db: Session, resp_id: int, restaurar: bool = False) -> None:
    r, t = _respuesta(db, resp_id)
    r.oculta = not restaurar
    if r.oculta and t.respuesta_util_id == r.id:
        t.respuesta_util_id, t.resuelto = None, False
    db.commit()


def fijar(db: Session, tema_id: int, fijado: bool) -> dict:
    t = db.get(ForoTema, tema_id)
    if t is None or t.estado == "oculto":
        raise ErrorForo("Ese tema no existe.", 404)
    t.fijado = fijado
    db.commit()
    return {"fijado": t.fijado}


def retirar_por_reporte(db: Session, r: Reporte, nota: str) -> dict:
    """Lo usa `comunidad.resolver_reporte` cuando el administrador atiende un reporte del foro y pide retirar lo reportado."""
    if r.foro_respuesta_id is not None:
        resp = db.get(ForoRespuesta, r.foro_respuesta_id)
        if resp is not None:
            resp.oculta = True
            t = db.get(ForoTema, resp.tema_id)
            if t is not None and t.respuesta_util_id == resp.id:
                t.respuesta_util_id, t.resuelto = None, False
            return {"respuesta_foro_retirada": resp.id}
    if r.tema_id is not None:
        t = db.get(ForoTema, r.tema_id)
        if t is not None:
            t.estado, t.motivo_oculto = "oculto", (nota or "Retirado por el administrador tras un reporte.")
            return {"tema_retirado": t.id}
    return {}


def estadisticas_de(db: Session, usuario_id: int) -> dict:
    """Para el perfil público: cuánto participa la persona en el foro (sin contar lo oculto)."""
    temas = db.scalar(select(func.count()).select_from(ForoTema).where(ForoTema.usuario_id == usuario_id, ForoTema.estado != "oculto")) or 0
    resps = db.scalar(select(func.count()).select_from(ForoRespuesta).join(ForoTema, ForoTema.id == ForoRespuesta.tema_id)
                      .where(ForoRespuesta.usuario_id == usuario_id, ForoRespuesta.oculta.is_(False), ForoTema.estado != "oculto")) or 0
    return {"temas": int(temas), "respuestas": int(resps)}
