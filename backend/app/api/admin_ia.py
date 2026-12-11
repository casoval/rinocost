"""Administración de la IA: modelos por nivel, precios, tipo de cambio, márgenes, créditos de cada persona y consumo. Todo exige rol admin y se audita."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auditoria import registrar
from ..auth.dependencias import admin_actual
from ..db.models import ConfiguracionIa, CreditoCuenta, CreditoMovimiento, ModeloIa, UsoIa, Usuario
from ..db.session import get_db
from ..ia import creditos as libro
from ..ia.costos import costo_usd, creditos as a_creditos
from ..ia.esquemas import ConfiguracionIaIn, ConfiguracionIaOut, CreditosIn, ModeloIaIn, ModeloIaOut, MovimientoOut, ProbarModeloOut
from ..ia.medicion import configuracion
from ..ia.proveedores import ErrorProveedor, Mensaje, obtener
from ..ia.semillas import NIVELES

router = APIRouter(prefix="/admin/ia", tags=["admin-ia"])


def _ip(r: Request) -> Optional[str]:
    return r.client.host if r.client else None


def _vista(o, campos) -> dict:
    return {c: (float(v) if isinstance(v := getattr(o, c), Decimal) else v) for c in campos}


_CAMPOS_CFG = tuple(ConfiguracionIaIn.model_fields)
_CAMPOS_MODELO = tuple(ModeloIaIn.model_fields)


@router.get("/configuracion", response_model=ConfiguracionIaOut)
def ver_configuracion(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return configuracion(db)


@router.put("/configuracion", response_model=ConfiguracionIaOut)
def cambiar_configuracion(datos: ConfiguracionIaIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    cfg = configuracion(db)
    antes = _vista(cfg, _CAMPOS_CFG)
    for k, v in datos.model_dump().items():
        setattr(cfg, k, v)
    registrar(db, a.id, "IA_CONFIGURACION_EDITADA", "configuracion_ia:1", {"antes": antes, "despues": datos.model_dump()}, _ip(request))
    db.commit()
    return cfg


@router.get("/modelos", response_model=list[ModeloIaOut])
def modelos(db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    return db.scalars(select(ModeloIa).order_by(ModeloIa.id)).all()


@router.put("/modelos/{nivel}", response_model=ModeloIaOut)
def cambiar_modelo(nivel: str, datos: ModeloIaIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    if nivel not in NIVELES:
        raise HTTPException(404, "Nivel desconocido.")
    m = db.scalar(select(ModeloIa).where(ModeloIa.nivel == nivel))
    if datos.activo and datos.modelo_id.strip() == "(definir)":
        raise HTTPException(422, "Define el modelo antes de activar el nivel.")
    if datos.activo and datos.precio_entrada_usd == 0 and datos.precio_salida_usd == 0:
        raise HTTPException(422, "No se puede activar un nivel con precio 0: se usaría gratis.")
    antes = _vista(m, _CAMPOS_MODELO)
    for k, v in datos.model_dump().items():
        setattr(m, k, v)
    registrar(db, a.id, "IA_MODELO_EDITADO", f"modelo_ia:{nivel}", {"antes": antes, "despues": datos.model_dump()}, _ip(request))
    db.commit()
    return m


@router.post("/modelos/{nivel}/probar", response_model=ProbarModeloOut)
def probar_modelo(nivel: str, db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    """Una llamada mínima para comprobar clave, modelo y precios. No se cobra a nadie ni entra al libro de créditos."""
    m = db.scalar(select(ModeloIa).where(ModeloIa.nivel == nivel))
    if m is None:
        raise HTTPException(404, "Nivel desconocido.")
    cfg = configuracion(db)
    try:
        r = obtener(m.proveedor).generar(modelo_id=m.modelo_id, nivel=nivel, sistema="Responde en una sola palabra.",
                                         mensajes=[Mensaje("user", "Di «listo».")], max_salida=64, temperatura=0)
    except ErrorProveedor as e:
        raise HTTPException(502, str(e))
    costo = costo_usd(r.tokens_entrada, r.tokens_salida, m.precio_entrada_usd, m.precio_salida_usd)
    return ProbarModeloOut(texto=r.texto, tokens_entrada=r.tokens_entrada, tokens_salida=r.tokens_salida, costo_usd=float(costo),
                           creditos_equivalentes=float(a_creditos(costo, cfg.tipo_cambio_bob_usd, cfg.margen, cfg.bs_por_credito)), estimado=r.estimado)


def _persona(db: Session, usuario_id: int) -> Usuario:
    u = db.get(Usuario, usuario_id)
    if u is None:
        raise HTTPException(404, "No existe esa cuenta.")
    return u


@router.post("/usuarios/{usuario_id}/creditos", response_model=MovimientoOut, status_code=201)
def acreditar(usuario_id: int, datos: CreditosIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    """Recarga manual (el administrador confirmó el pago). Con `clave`, repetir la petición no acredita dos veces."""
    _persona(db, usuario_id)
    if datos.creditos == 0 or (datos.creditos < 0 and datos.tipo != "ajuste"):
        raise HTTPException(422, "Solo un «ajuste» puede restar créditos, y no puede ser cero.")
    try:
        mov = libro.mover(db, usuario_id, datos.creditos, datos.tipo, referencia=datos.referencia, creado_por=a.id,
                          clave=f"admin:{usuario_id}:{datos.clave}" if datos.clave else None)
    except libro.SaldoInsuficiente as e:
        raise HTTPException(422, f"El ajuste dejaría el saldo en negativo (saldo actual: {e.disponible}).")
    registrar(db, a.id, "IA_CREDITOS_" + datos.tipo.upper(), f"usuario:{usuario_id}", {"creditos": datos.creditos, "referencia": datos.referencia, "movimiento": mov.id}, _ip(request))
    db.commit()
    return mov


@router.get("/usuarios/{usuario_id}/creditos", response_model=list[MovimientoOut])
def movimientos_de(usuario_id: int, limite: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    _persona(db, usuario_id)
    return db.scalars(select(CreditoMovimiento).where(CreditoMovimiento.usuario_id == usuario_id).order_by(CreditoMovimiento.id.desc()).limit(limite)).all()


@router.get("/consumo")
def consumo(dias: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), _: Usuario = Depends(admin_actual)):
    """Consumo de la plataforma: lo cobrado, el costo real y por tanto el margen, por agente, modelo y canal."""
    desde = datetime.now(timezone.utc) - timedelta(days=dias)
    filas = db.execute(select(UsoIa.agente, UsoIa.modelo_id, UsoIa.canal, func.count(), func.sum(UsoIa.tokens_entrada), func.sum(UsoIa.tokens_salida),
                              func.sum(UsoIa.costo_usd), func.sum(UsoIa.creditos))
                       .where(UsoIa.fecha >= desde, UsoIa.estado == "ok").group_by(UsoIa.agente, UsoIa.modelo_id, UsoIa.canal)).all()
    grupos = [dict(agente=a, modelo=m, canal=c, llamadas=n, tokens_entrada=int(ti or 0), tokens_salida=int(to or 0), costo_usd=float(cu or 0), creditos=float(cr or 0))
              for a, m, c, n, ti, to, cu, cr in filas]
    circulacion = db.scalar(select(func.coalesce(func.sum(CreditoCuenta.saldo), 0)))
    return dict(dias=dias, grupos=grupos, costo_usd_total=sum(g["costo_usd"] for g in grupos), creditos_cobrados_total=sum(g["creditos"] for g in grupos),
                creditos_en_circulacion=float(circulacion))
