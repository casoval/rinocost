"""Administración de planes, duraciones, promociones, suscripciones y ajustes. Todo exige rol «admin» y queda en la auditoría."""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditoria import registrar
from ..auth.dependencias import admin_actual
from ..db.models import Auditoria, Plan, PlanDuracion, Promocion, Sesion, Suscripcion, Usuario
from ..db.session import get_db
from ..ia import plan_ia
from ..planes import panel, servicio
from ..planes.esquemas import (ActivarIn, CuentaIn, ConfiguracionIn, CotizacionOut, DuracionIn, DuracionOut, PlanNuevo, PlanIn, PlanOut, PromocionIn,
                               PromocionOut, SuscripcionOut)
from .planes import cotizacion_out

router = APIRouter(prefix="/admin", tags=["admin"])


def _ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _ya(db: Session, modelo, id_: int, nombre: str):
    o = db.get(modelo, id_)
    if o is None:
        raise HTTPException(404, f"No existe {nombre}.")
    return o


def _plano(v):
    """Valor listo para guardar como JSON en la auditoría (los montos y fechas no son JSON por sí solos)."""
    return float(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, datetime) else v


def _vista(o, campos) -> dict:
    return {c: _plano(getattr(o, c)) for c in campos}


_CAMPOS_PLAN = ("nombre", "descripcion", "precio_mensual", "max_proyectos", "max_bibliotecas", "max_plantillas", "max_usuarios", "creditos_mensuales", "funciones", "activo", "orden")
_CAMPOS_PROMO = ("nombre", "tipo", "valor", "plan_id", "usuario_id", "inicio", "fin", "activa")


# ---- Planes ----------------------------------------------------------------------------------------------

@router.get("/planes", response_model=list[PlanOut])
def planes(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return db.scalars(select(Plan).order_by(Plan.orden, Plan.id)).all()


@router.post("/planes", response_model=PlanOut, status_code=201)
def crear_plan(datos: PlanNuevo, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    if db.scalar(select(Plan).where(Plan.codigo == datos.codigo)):
        raise HTTPException(409, "Ya existe un plan con ese código.")
    p = Plan(**datos.model_dump())
    db.add(p)
    db.flush()
    registrar(db, a.id, "PLAN_CREADO", f"plan:{p.id}", {"despues": _vista(p, ("codigo",) + _CAMPOS_PLAN)}, _ip(request))
    db.commit()
    return p


@router.put("/planes/{plan_id}", response_model=PlanOut)
def editar_plan(plan_id: int, datos: PlanIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    p = _ya(db, Plan, plan_id, "ese plan")
    if p.codigo == servicio.GRATIS and not datos.activo:
        raise HTTPException(422, "El plan gratis no se puede desactivar: es el de quien no tiene suscripción.")
    antes = _vista(p, _CAMPOS_PLAN)
    for k, v in datos.model_dump().items():
        setattr(p, k, v)  # el precio nuevo no toca las suscripciones ya registradas: guardan lo que pagaron
    db.flush()
    registrar(db, a.id, "PLAN_EDITADO", f"plan:{p.id}", {"antes": antes, "despues": _vista(p, _CAMPOS_PLAN)}, _ip(request))
    db.commit()
    return p


# ---- Duraciones --------------------------------------------------------------------------------------------

@router.get("/duraciones", response_model=list[DuracionOut])
def duraciones(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return db.scalars(select(PlanDuracion).order_by(PlanDuracion.meses)).all()


@router.put("/duraciones", response_model=DuracionOut)
def guardar_duracion(datos: DuracionIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    """Crea la duración o la cambia si esos meses ya existen."""
    d = db.scalar(select(PlanDuracion).where(PlanDuracion.meses == datos.meses))
    antes = _vista(d, ("meses", "descuento_pct", "activo")) if d else None
    if d is None:
        d = PlanDuracion(**datos.model_dump())
        db.add(d)
    else:
        d.descuento_pct, d.activo = datos.descuento_pct, datos.activo
    db.flush()
    registrar(db, a.id, "DURACION_GUARDADA", f"duracion:{d.meses}", {"antes": antes, "despues": _vista(d, ("meses", "descuento_pct", "activo"))}, _ip(request))
    db.commit()
    return d


# ---- Promociones ---------------------------------------------------------------------------------------------

def _validar_promo(db: Session, d: PromocionIn) -> None:
    if d.tipo == "porcentaje" and d.valor > 100:
        raise HTTPException(422, "Un porcentaje no puede pasar de 100.")
    if d.plan_id is not None and db.get(Plan, d.plan_id) is None:
        raise HTTPException(422, "El plan de la promoción no existe.")
    if d.usuario_id is not None and db.get(Usuario, d.usuario_id) is None:
        raise HTTPException(422, "La cuenta de la promoción no existe.")
    ini, fin = servicio.a_utc(d.inicio), servicio.a_utc(d.fin)
    if ini and fin and fin <= ini:
        raise HTTPException(422, "La promoción debe terminar después de empezar.")


@router.get("/promociones", response_model=list[PromocionOut])
def promociones(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return db.scalars(select(Promocion).order_by(Promocion.id.desc())).all()


@router.post("/promociones", response_model=PromocionOut, status_code=201)
def crear_promocion(datos: PromocionIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    _validar_promo(db, datos)
    p = Promocion(**{**datos.model_dump(), "inicio": servicio.a_utc(datos.inicio), "fin": servicio.a_utc(datos.fin)})
    db.add(p)
    db.flush()
    registrar(db, a.id, "PROMOCION_CREADA", f"promocion:{p.id}", {"despues": _vista(p, _CAMPOS_PROMO)}, _ip(request))
    db.commit()
    return p


@router.put("/promociones/{promo_id}", response_model=PromocionOut)
def editar_promocion(promo_id: int, datos: PromocionIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    p = _ya(db, Promocion, promo_id, "esa promoción")
    _validar_promo(db, datos)
    antes = _vista(p, _CAMPOS_PROMO)
    for k, v in datos.model_dump().items():
        setattr(p, k, servicio.a_utc(v) if k in ("inicio", "fin") else v)
    db.flush()
    registrar(db, a.id, "PROMOCION_EDITADA", f"promocion:{p.id}", {"antes": antes, "despues": _vista(p, _CAMPOS_PROMO)}, _ip(request))
    db.commit()
    return p


@router.delete("/promociones/{promo_id}", status_code=204)
def desactivar_promocion(promo_id: int, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    """Borrado lógico: la promoción queda inactiva y las suscripciones que la usaron conservan su referencia."""
    p = _ya(db, Promocion, promo_id, "esa promoción")
    p.activa = False
    registrar(db, a.id, "PROMOCION_DESACTIVADA", f"promocion:{p.id}", None, _ip(request))
    db.commit()


# ---- Ajustes -----------------------------------------------------------------------------------------------

@router.get("/configuracion")
def ver_configuracion(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    c = servicio.configuracion(db)
    return {"combinar_descuentos": c.combinar_descuentos, "dias_gracia": c.dias_gracia}


@router.put("/configuracion")
def cambiar_configuracion(datos: ConfiguracionIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    servicio.sembrar(db)  # por si la fila de ajustes aún no existe
    c = servicio.configuracion(db)
    antes = {"combinar_descuentos": c.combinar_descuentos, "dias_gracia": c.dias_gracia}
    c.combinar_descuentos, c.dias_gracia = datos.combinar_descuentos, datos.dias_gracia
    registrar(db, a.id, "CONFIGURACION_EDITADA", "configuracion", {"antes": antes, "despues": datos.model_dump()}, _ip(request))
    db.commit()
    return datos.model_dump()


# ---- Cotizar y suscripciones -----------------------------------------------------------------------------------

@router.get("/cotizar", response_model=CotizacionOut)
def cotizar(plan_id: int, meses: int, usuario_id: Optional[int] = None, db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    """Vista previa del precio (útil para probar una promoción antes de publicarla)."""
    try:
        return cotizacion_out(*servicio.cotizar(db, usuario_id, _ya(db, Plan, plan_id, "ese plan"), meses))
    except servicio.ErrorPlan as e:
        raise HTTPException(e.codigo, e.mensaje)


@router.get("/suscripciones", response_model=list[SuscripcionOut])
def suscripciones(usuario_id: Optional[int] = None, db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    q = select(Suscripcion).order_by(Suscripcion.id.desc()).limit(500)
    if usuario_id is not None:
        q = q.where(Suscripcion.usuario_id == usuario_id)
    return db.scalars(q).all()


@router.post("/suscripciones", response_model=SuscripcionOut, status_code=201)
def activar(datos: ActivarIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    """Acredita un periodo a mano (pago en efectivo, cortesía…). El pago por QR llegará en la 0.4 y usará la misma función."""
    try:
        s, cot = servicio.activar(db, datos.usuario_id, datos.plan_id, datos.meses, origen="manual", actor_id=a.id, referencia=datos.referencia)
    except servicio.ErrorPlan as e:
        db.rollback()
        raise HTTPException(e.codigo, e.mensaje)
    registrar(db, a.id, "SUSCRIPCION_ACREDITADA", f"suscripcion:{s.id}",
              {"usuario_id": s.usuario_id, "plan_id": s.plan_id, "meses": s.meses, "precio_final": float(cot.total), "referencia": s.referencia}, _ip(request))
    plan_ia.renovar(db, s.usuario_id)  # si es un complemento de IA, entrega ya los créditos del primer mes
    db.commit()
    return s


@router.post("/suscripciones/{sus_id}/cancelar", response_model=SuscripcionOut)
def cancelar(sus_id: int, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    try:
        s = servicio.cancelar(db, sus_id)
    except servicio.ErrorPlan as e:
        raise HTTPException(e.codigo, e.mensaje)
    registrar(db, a.id, "SUSCRIPCION_CANCELADA", f"suscripcion:{s.id}", {"usuario_id": s.usuario_id}, _ip(request))
    db.commit()
    return s


@router.get("/auditoria")
def auditoria(accion: Optional[str] = None, limite: int = 100, db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    q = select(Auditoria).order_by(Auditoria.id.desc()).limit(max(1, min(limite, 500)))
    if accion:
        q = q.where(Auditoria.accion == accion)
    return [{"id": f.id, "fecha": f.fecha, "actor_id": f.actor_id, "accion": f.accion, "objeto": f.objeto, "detalle": f.detalle, "ip": f.ip}
            for f in db.scalars(q).all()]


# ---- Personas y estadísticas ---------------------------------------------------------------------------------

@router.get("/usuarios")
def usuarios(q: Optional[str] = None, rol: Optional[str] = None, activo: Optional[bool] = None, db: Session = Depends(get_db),
             _: Usuario = Depends(admin_actual)):
    """Cuentas con su plan vigente y cuánto usan (hasta 500, las más nuevas primero). Busca por correo o nombre."""
    return panel.listar_usuarios(db, q, rol, activo)


@router.patch("/usuarios/{usuario_id}")
def cambiar_cuenta(usuario_id: int, datos: CuentaIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    """Suspende o reactiva una cuenta. No se puede cambiar el rol desde la web (los administradores se crean por línea de comandos).
    Suspender cierra sus sesiones; sus datos se conservan."""
    u = _ya(db, Usuario, usuario_id, "esa cuenta")
    if u.id == a.id:
        raise HTTPException(422, "No puedes suspender tu propia cuenta.")
    if u.rol == "admin" and not datos.activo:
        raise HTTPException(422, "Un administrador no se suspende desde aquí.")
    if u.activo != datos.activo:
        u.activo = datos.activo
        if not datos.activo:
            for ses in db.scalars(select(Sesion).where(Sesion.usuario_id == u.id, Sesion.revocada.is_(False))).all():
                ses.revocada = True
        registrar(db, a.id, "CUENTA_REACTIVADA" if datos.activo else "CUENTA_SUSPENDIDA", f"usuario:{u.id}", {"correo": u.correo, "motivo": datos.motivo}, _ip(request))
        db.commit()
    return {"id": u.id, "activo": u.activo}


@router.get("/estadisticas")
def estadisticas(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return panel.estadisticas(db)
