"""Lo que ve la persona: los planes que se ofrecen (con su precio por duración) y su plan actual con el uso."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.dependencias import usuario_actual
from ..auth.servicio import con_zona
from ..db.models import Plan, PlanDuracion, Usuario
from ..ia import plan_ia
from ..db.session import get_db
from ..planes import servicio
from ..planes.esquemas import CotizacionOut

router = APIRouter(tags=["planes"])


def cotizacion_out(cot, promo) -> CotizacionOut:
    return CotizacionOut(meses=cot.meses, lista=cot.lista, descuento_duracion=cot.descuento_duracion,
                         descuento_promocion=cot.descuento_promocion, total=cot.total, ahorro=cot.ahorro, promocion=promo.nombre if promo else None)


@router.get("/planes")
def listar(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Planes activos y lo que costaría cada uno por 1, 3, 6, 12 meses PARA ESTA PERSONA (con sus promociones)."""
    duraciones = db.scalars(select(PlanDuracion).where(PlanDuracion.activo.is_(True)).order_by(PlanDuracion.meses)).all()
    actual = servicio.situacion(db, u.id).plan
    ia = servicio.complemento_ia(db, u.id)
    ofrecer_ia = plan_ia.en_venta(db)  # los complementos de IA solo se muestran si la IA está encendida y con algún nivel activo
    salida = []
    for p in db.scalars(select(Plan).where(Plan.activo.is_(True)).order_by(Plan.orden, Plan.id)).all():
        if p.tipo == servicio.IA and not ofrecer_ia:
            continue
        opciones = [] if p.codigo == servicio.GRATIS else [cotizacion_out(*servicio.cotizar(db, u.id, p, d.meses)) for d in duraciones]
        salida.append({"id": p.id, "codigo": p.codigo, "nombre": p.nombre, "descripcion": p.descripcion, "precio_mensual": p.precio_mensual,
                       "moneda": p.moneda, "max_proyectos": p.max_proyectos, "max_bibliotecas": p.max_bibliotecas,
                       "max_plantillas": p.max_plantillas, "max_usuarios": p.max_usuarios, "funciones": p.funciones,
                       "tipo": p.tipo, "creditos_mensuales": p.creditos_mensuales,
                       "es_actual": (actual is not None and actual.id == p.id) if p.tipo == servicio.BASE else (ia is not None and ia.plan_id == p.id), "opciones": opciones})
    return salida


@router.get("/suscripcion")
def mi_suscripcion(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    sit = servicio.situacion(db, u.id)
    s = sit.suscripcion
    ia = servicio.complemento_ia(db, u.id)
    return {"estado": sit.estado,
            "plan": None if sit.plan is None else {"id": sit.plan.id, "codigo": sit.plan.codigo, "nombre": sit.plan.nombre,
                                                  "funciones": sit.plan.funciones},
            "inicio": s.inicio if s else None, "fin": s.fin if s else None,
            "gracia_hasta": (con_zona(s.fin) + servicio.timedelta(days=servicio.configuracion(db).dias_gracia)) if s else None,
            "uso": servicio.uso(db, u.id, sit.plan),
            "ia": None if ia is None else {"plan_id": ia.plan_id, "nombre": ia.plan.nombre, "creditos_mensuales": ia.creditos_mensuales, "inicio": ia.inicio, "fin": ia.fin}}
