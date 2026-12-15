"""Datos para el panel del administrador: lista de personas con su plan y uso, y estadísticas generales.

Se calcula con pocas consultas agrupadas (no una por persona). Usar solo con una sesión SIN dueño (la del administrador).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import opciones, perfil as perfil_personal
from ..auth.servicio import con_zona
from ..db.models import Biblioteca, PerfilUsuario, Plan, Proyecto, Suscripcion, Usuario
from . import servicio

TOPE_LISTA = 500


def _usos(db: Session, ids: list[int]) -> dict[int, dict[str, int]]:
    uso = {i: {"proyectos": 0, "plantillas": 0, "bibliotecas": 0} for i in ids}
    if not ids:
        return uso
    for uid, plantilla, n in db.execute(select(Proyecto.usuario_id, Proyecto.es_plantilla, func.count()).where(Proyecto.usuario_id.in_(ids))
                                        .group_by(Proyecto.usuario_id, Proyecto.es_plantilla)):
        uso[uid]["plantillas" if plantilla else "proyectos"] = n
    for uid, n in db.execute(select(Biblioteca.usuario_id, func.count()).where(Biblioteca.usuario_id.in_(ids)).group_by(Biblioteca.usuario_id)):
        uso[uid]["bibliotecas"] = n
    return uso


def _datos_de_perfil(p: Optional[PerfilUsuario]) -> Optional[dict]:
    """Lo que el administrador ve del perfil personal. La fecha de nacimiento exacta no sale de la base: solo la edad."""
    if p is None:
        return None
    profesion = p.profesion_otro if p.profesion == "otro" and p.profesion_otro else dict(opciones.PROFESIONES).get(p.profesion or "", p.profesion)
    como = dict(opciones.COMO_SUPO).get(p.como_supo or "", p.como_supo)
    if p.como_supo_detalle:
        como = f"{como}: {p.como_supo_detalle}" if como else p.como_supo_detalle
    return {"pais": p.pais, "ciudad": p.ciudad, "telefono": p.telefono, "profesion": profesion, "como_supo": como, "empresa": p.empresa,
            "edad": perfil_personal.edad(p.fecha_nacimiento) if p.fecha_nacimiento else None, "completo": perfil_personal.completo(p)}


def listar_usuarios(db: Session, texto: Optional[str] = None, rol: Optional[str] = None, activo: Optional[bool] = None,
                    momento: Optional[datetime] = None) -> list[dict]:
    momento = momento or servicio.ahora()
    gracia = timedelta(days=servicio.configuracion(db).dias_gracia)
    q = select(Usuario).order_by(Usuario.id.desc()).limit(TOPE_LISTA)
    if texto and texto.strip():
        like = f"%{texto.strip().lower()}%"
        q = q.where(or_(func.lower(Usuario.correo).like(like), func.lower(Usuario.nombre).like(like)))
    if rol:
        q = q.where(Usuario.rol == rol)
    if activo is not None:
        q = q.where(Usuario.activo.is_(activo))
    usuarios = db.scalars(q).all()
    ids = [u.id for u in usuarios]
    subs: dict[int, list[Suscripcion]] = {}  # planes base: el complemento de IA se cuenta aparte y no cambia el plan de la cuenta
    subs_ia: dict[int, list[Suscripcion]] = {}
    if ids:
        for s in db.scalars(select(Suscripcion).where(Suscripcion.usuario_id.in_(ids), Suscripcion.estado == "activa")).all():
            (subs_ia if s.plan.tipo == servicio.IA else subs).setdefault(s.usuario_id, []).append(s)
    gratis = db.scalar(select(Plan).where(Plan.codigo == servicio.GRATIS))
    uso = _usos(db, ids)
    perfiles = {p.usuario_id: p for p in db.scalars(select(PerfilUsuario).where(PerfilUsuario.usuario_id.in_(ids))).all()} if ids else {}
    salida = []
    for u in usuarios:
        s = servicio.elegir_vigente(subs.get(u.id, []), momento, gracia)
        plan = s.plan if s else gratis
        estado = "gratis" if s is None else ("vigente" if momento < con_zona(s.fin) else "en_gracia")
        ia = servicio.elegir_vigente(subs_ia.get(u.id, []), momento, timedelta(0))
        salida.append({"ia_nombre": ia.plan.nombre if ia else None, "ia_fin": ia.fin if ia else None, "id": u.id, "correo": u.correo, "nombre": u.nombre, "rol": u.rol, "activo": u.activo, "creado_en": u.creado_en,
                       "ultimo_acceso": u.ultimo_acceso, "plan_codigo": plan.codigo if plan else None, "plan_nombre": plan.nombre if plan else None,
                       "estado_plan": estado, "plan_fin": s.fin if s else None, "uso": uso[u.id],
                       "correo_verificado": u.correo_verificado_en is not None, "perfil": _datos_de_perfil(perfiles.get(u.id))})
    return salida


def estadisticas(db: Session, momento: Optional[datetime] = None) -> dict:
    momento = momento or servicio.ahora()
    gracia = timedelta(days=servicio.configuracion(db).dias_gracia)
    hace7, hace30 = momento - timedelta(days=7), momento - timedelta(days=30)
    usuarios = db.scalars(select(Usuario)).all()
    subs: dict[int, list[Suscripcion]] = {}
    subs_ia: dict[int, list[Suscripcion]] = {}
    for s in db.scalars(select(Suscripcion).where(Suscripcion.estado == "activa")).all():
        (subs_ia if s.plan.tipo == servicio.IA else subs).setdefault(s.usuario_id, []).append(s)
    por_plan: dict[str, int] = {}
    vigentes = ia_vigentes = 0
    for u in usuarios:
        s = servicio.elegir_vigente(subs.get(u.id, []), momento, gracia)
        codigo = s.plan.codigo if s else servicio.GRATIS
        por_plan[codigo] = por_plan.get(codigo, 0) + 1
        vigentes += 1 if s is not None else 0
        ia = servicio.elegir_vigente(subs_ia.get(u.id, []), momento, timedelta(0))  # cada persona cuenta en su plan base y, aparte, en su complemento de IA
        if ia is not None:
            por_plan[ia.plan.codigo] = por_plan.get(ia.plan.codigo, 0) + 1
            ia_vigentes += 1
    planes = db.scalars(select(Plan).order_by(Plan.orden, Plan.id)).all()
    # Lo cobrado: toda suscripción acreditada (cuenta lo que pagó, aunque luego se cancele o reemplace; el reembolso es aparte).
    todas = db.scalars(select(Suscripcion)).all()
    por_mes: dict[str, float] = {}
    for s in todas:
        clave = con_zona(s.creado_en).astimezone(timezone(timedelta(hours=-4))).strftime("%Y-%m")
        por_mes[clave] = por_mes.get(clave, 0.0) + float(s.precio_final)
    meses = []
    y, m = momento.astimezone(timezone(timedelta(hours=-4))).year, momento.astimezone(timezone(timedelta(hours=-4))).month
    for _ in range(6):
        meses.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    meses.reverse()
    return {
        "usuarios": {"total": len(usuarios), "activos": sum(u.activo for u in usuarios), "suspendidos": sum(not u.activo for u in usuarios),
                     "administradores": sum(u.rol == "admin" for u in usuarios),
                     "nuevos_30_dias": sum(con_zona(u.creado_en) >= hace30 for u in usuarios),
                     "con_acceso_7_dias": sum(bool(u.ultimo_acceso) and con_zona(u.ultimo_acceso) >= hace7 for u in usuarios)},
        "planes": [{"codigo": p.codigo, "nombre": p.nombre, "personas": por_plan.get(p.codigo, 0)} for p in planes],
        "suscripciones_vigentes": vigentes, "complementos_ia_vigentes": ia_vigentes,
        "ingresos": {"moneda": "BOB", "total": round(sum(float(s.precio_final) for s in todas), 2),
                     "ultimos_30_dias": round(sum(float(s.precio_final) for s in todas if con_zona(s.creado_en) >= hace30), 2),
                     "por_mes": [{"mes": k, "monto": round(por_mes.get(k, 0.0), 2)} for k in meses]},
        "contenido": {"proyectos": db.scalar(select(func.count()).select_from(Proyecto).where(Proyecto.es_plantilla.is_(False))) or 0,
                      "plantillas": db.scalar(select(func.count()).select_from(Proyecto).where(Proyecto.es_plantilla.is_(True))) or 0,
                      "bibliotecas": db.scalar(select(func.count()).select_from(Biblioteca)) or 0},
    }
