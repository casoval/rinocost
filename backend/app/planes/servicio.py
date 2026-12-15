"""Planes, promociones y suscripciones. La lógica vive aquí; los routers solo la llaman.

Reglas
  * Quien no tiene una suscripción vigente está en el plan «gratis». Tras vencer se conserva el plan `dias_gracia` días más.
  * La promoción individual (de una persona) gana sobre la general; dentro de cada grupo gana la que deja el precio más bajo.
  * Una suscripción guarda el precio aplicado: cambiar precios después no altera lo ya cobrado.
  * Hay dos clases de plan: «base» (el de la cuenta) e «ia» (complemento de IA con créditos mensuales). Se contratan por separado:
    una persona puede tener un plan base y un complemento de IA a la vez, y cada clase reemplaza solo a la suya.
  * Renovar el MISMO plan extiende desde la fecha de fin; cambiar de plan empieza hoy y reemplaza la anterior.
    (No se prorratea el saldo no usado: por ahora lo ajusta a mano el administrador con las fechas y el precio de la referencia.)
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth.servicio import con_zona
from ..db.models import Biblioteca, ConfiguracionPlataforma, Plan, PlanDuracion, Promocion, Proyecto, Suscripcion, Usuario
from . import precios

GRATIS = "gratis"
BASE, IA = "base", "ia"  # clases de plan (columna plan.tipo)
LIMITES = ("proyectos", "plantillas", "bibliotecas")  # lo que cuenta cada plan (columnas max_<nombre>)

# Valores de ejemplo para arrancar. «marca_agua» del plan gratis arranca apagada para atraer usuarios; el administrador la activa desde «Planes y precios». El administrador los cambia desde la app; esto solo se siembra si faltan, y nunca pisa lo ya editado.
PLANES_INICIALES = [
    dict(codigo="gratis", nombre="Estudiante / Gratis", orden=10, precio_mensual="0", max_proyectos=1, max_bibliotecas=1, max_plantillas=1, max_usuarios=1,
         funciones={"marca_agua": False, "logo_propio": False}, descripcion="Para estudiantes y para probar."),
    dict(codigo="independiente", nombre="Independiente", orden=20, precio_mensual="30", max_proyectos=20, max_bibliotecas=20, max_plantillas=20, max_usuarios=1,
         funciones={"marca_agua": False, "logo_propio": True}, descripcion="Para el profesional que trabaja solo."),
    dict(codigo="profesional", nombre="Profesional", orden=30, precio_mensual="70", max_proyectos=100, max_bibliotecas=100, max_plantillas=100, max_usuarios=1,
         funciones={"marca_agua": False, "logo_propio": True}, descripcion="Para uso intensivo."),
    dict(codigo="empresa", nombre="Empresa", orden=40, precio_mensual="180", max_proyectos=500, max_bibliotecas=500, max_plantillas=500, max_usuarios=10,
         funciones={"marca_agua": False, "logo_propio": True}, descripcion="Para estudios y constructoras, con usuarios internos."),
]
# Complementos de IA: precio al mes y créditos que entregan cada mes (1 crédito = 1 Bs cobrado con la configuración de IA por defecto).
# Los grandes dan más créditos por boliviano. El administrador los edita desde «Planes y precios».
PLANES_IA_INICIALES = [
    dict(codigo="ia_inicial", nombre="IA Inicial", orden=110, precio_mensual="50", creditos_mensuales="55", descripcion="Para empezar a usar la IA: unas 55 tareas de agente al mes."),
    dict(codigo="ia_plus", nombre="IA Plus", orden=120, precio_mensual="100", creditos_mensuales="115", descripcion="Para uso frecuente de la IA."),
    dict(codigo="ia_total", nombre="IA Total", orden=130, precio_mensual="200", creditos_mensuales="240", descripcion="Para quien trabaja con IA todos los días."),
]
DURACIONES_INICIALES = [(1, "0"), (3, "5"), (6, "10"), (12, "17")]


class ErrorPlan(Exception):
    """Error que se le puede mostrar a la persona. `codigo` es el HTTP que le corresponde."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.mensaje, self.codigo = mensaje, codigo


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def a_utc(d: Optional[datetime]) -> Optional[datetime]:
    """Las fechas que escribe el administrador sin zona se entienden en hora de Bolivia (UTC−4, sin cambio de hora)."""
    if d is None:
        return None
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=-4))).astimezone(timezone.utc)


def sembrar(db: Session) -> int:
    """Agrega lo que falte (planes, duraciones y ajustes). Se puede llamar siempre. Devuelve cuántas filas agregó."""
    n = 0
    existentes = set(db.scalars(select(Plan.codigo)).all())
    for p in PLANES_INICIALES:
        if p["codigo"] not in existentes:
            db.add(Plan(**{**p, "precio_mensual": Decimal(p["precio_mensual"])}))
            n += 1
    for p in PLANES_IA_INICIALES:
        if p["codigo"] not in existentes:
            db.add(Plan(**{**p, "precio_mensual": Decimal(p["precio_mensual"]), "creditos_mensuales": Decimal(p["creditos_mensuales"]), "tipo": IA}))
            n += 1
    meses = set(db.scalars(select(PlanDuracion.meses)).all())
    for m, pct in DURACIONES_INICIALES:
        if m not in meses:
            db.add(PlanDuracion(meses=m, descuento_pct=Decimal(pct)))
            n += 1
    if db.get(ConfiguracionPlataforma, 1) is None:
        db.add(ConfiguracionPlataforma(id=1))
        n += 1
    if n:
        db.commit()
    return n


def configuracion(db: Session) -> ConfiguracionPlataforma:
    """Ajustes vigentes. Solo lee: si la fila aún no existe devuelve los valores por defecto sin guardar nada (esta función se
    llama desde ganchos de la sesión, donde no se puede hacer commit)."""
    c = db.get(ConfiguracionPlataforma, 1)
    return c if c is not None else ConfiguracionPlataforma(id=1, combinar_descuentos="acumular", dias_gracia=7)


# ---- Plan actual --------------------------------------------------------------------------------------------

@dataclass
class Situacion:
    plan: Optional[Plan]  # None si la base no tiene planes sembrados (no se aplican límites)
    suscripcion: Optional[Suscripcion]
    estado: str  # gratis | vigente | en_gracia


def elegir_vigente(candidatas: list[Suscripcion], momento: datetime, gracia: timedelta) -> Optional[Suscripcion]:
    """De las suscripciones activas de una persona, la más reciente que ya empezó y no terminó (contando los días de gracia)."""
    for s in sorted(candidatas, key=lambda x: con_zona(x.inicio), reverse=True):
        if con_zona(s.inicio) <= momento < con_zona(s.fin) + gracia:
            return s
    return None


def situacion(db: Session, usuario_id: int, momento: Optional[datetime] = None) -> Situacion:
    momento = momento or ahora()
    gracia = timedelta(days=configuracion(db).dias_gracia)
    s = elegir_vigente(_activas(db, usuario_id, BASE), momento, gracia)
    if s is not None:
        return Situacion(s.plan, s, "vigente" if momento < con_zona(s.fin) else "en_gracia")
    return Situacion(db.scalar(select(Plan).where(Plan.codigo == GRATIS)), None, "gratis")


def _activas(db: Session, usuario_id: int, tipo: str) -> list[Suscripcion]:
    """Suscripciones activas de la persona de una clase de plan (base o ia)."""
    q = select(Suscripcion).join(Plan, Plan.id == Suscripcion.plan_id).where(Suscripcion.usuario_id == usuario_id, Suscripcion.estado == "activa", Plan.tipo == tipo)
    return list(db.scalars(q).all())


def complemento_ia(db: Session, usuario_id: int, momento: Optional[datetime] = None) -> Optional[Suscripcion]:
    """El complemento de IA vigente de la persona, o None. No tiene días de gracia: al vencer deja de entregar créditos (los que ya tiene los conserva)."""
    return elegir_vigente(_activas(db, usuario_id, IA), momento or ahora(), timedelta(0))


def contar(db: Session, usuario_id: int, recurso: str) -> int:
    """Cuántos tiene la persona. Filtra por dueño de forma explícita, así sirve con o sin sesión «con dueño»."""
    if recurso == "proyectos":
        q = select(func.count()).select_from(Proyecto).where(Proyecto.usuario_id == usuario_id, Proyecto.es_plantilla.is_(False))
    elif recurso == "plantillas":
        q = select(func.count()).select_from(Proyecto).where(Proyecto.usuario_id == usuario_id, Proyecto.es_plantilla.is_(True))
    elif recurso == "bibliotecas":
        q = select(func.count()).select_from(Biblioteca).where(Biblioteca.usuario_id == usuario_id)
    else:
        raise ValueError(recurso)
    return db.scalar(q) or 0


def uso(db: Session, usuario_id: int, plan: Optional[Plan]) -> dict[str, dict]:
    return {r: {"usados": contar(db, usuario_id, r), "limite": getattr(plan, f"max_{r}") if plan else None} for r in LIMITES}


# ---- Promociones y cotización --------------------------------------------------------------------------------

def _vigente(p: Promocion, momento: datetime) -> bool:
    return p.activa and (p.inicio is None or con_zona(p.inicio) <= momento) and (p.fin is None or momento < con_zona(p.fin))


def promociones_aplicables(db: Session, usuario_id: Optional[int], plan_id: int, momento: datetime) -> list[Promocion]:
    q = select(Promocion).where(Promocion.activa.is_(True), or_(Promocion.plan_id.is_(None), Promocion.plan_id == plan_id),
                                or_(Promocion.usuario_id.is_(None), Promocion.usuario_id == usuario_id) if usuario_id else Promocion.usuario_id.is_(None))
    return [p for p in db.scalars(q).all() if _vigente(p, momento)]


def cotizar(db: Session, usuario_id: Optional[int], plan: Plan, meses: int, momento: Optional[datetime] = None) -> tuple[precios.Cotizacion, Optional[Promocion]]:
    """Precio de contratar `plan` por `meses` meses para esa persona: devuelve la cotización y la promoción que se aplicó (si hay)."""
    momento = momento or ahora()
    d = db.scalar(select(PlanDuracion).where(PlanDuracion.meses == meses, PlanDuracion.activo.is_(True)))
    if d is None:
        raise ErrorPlan(f"No se ofrece contratar por {meses} meses.")
    combinar = configuracion(db).combinar_descuentos
    candidatas = promociones_aplicables(db, usuario_id, plan.id, momento)
    individuales = [p for p in candidatas if p.usuario_id is not None]
    elegibles = individuales or candidatas  # la individual gana sobre la general

    def con(p: Optional[Promocion]) -> precios.Cotizacion:
        return precios.cotizar(plan.precio_mensual, meses, d.descuento_pct, precios.Promo(p.tipo, precios.dec(p.valor)) if p else None, combinar)

    mejor, mejor_cot = None, con(None)
    for p in elegibles:
        c = con(p)
        if c.total < mejor_cot.total or (mejor is None and individuales and c.total <= mejor_cot.total):
            mejor, mejor_cot = p, c
    if mejor is not None and mejor_cot.descuento_promocion == 0:
        return con(None), None  # en modo «mayor» la promoción no ganó: no se anota como aplicada
    return mejor_cot, mejor


# ---- Contratar -----------------------------------------------------------------------------------------------

def activar(db: Session, usuario_id: int, plan_id: int, meses: int, *, origen: str = "manual", actor_id: Optional[int] = None,
            referencia: Optional[str] = None, momento: Optional[datetime] = None) -> tuple[Suscripcion, precios.Cotizacion]:
    """Registra un periodo contratado y devuelve la suscripción con su cotización. No confirma: lo hace quien llama."""
    momento = momento or ahora()
    plan = db.get(Plan, plan_id)
    if plan is None or not plan.activo:
        raise ErrorPlan("Ese plan no existe o ya no se ofrece.")
    if plan.codigo == GRATIS:
        raise ErrorPlan("El plan gratis no se contrata: es el que queda sin suscripción.")
    if db.get(Usuario, usuario_id) is None:
        raise ErrorPlan("No existe esa cuenta.", 404)
    cot, promo = cotizar(db, usuario_id, plan, meses, momento)

    # Cada clase de plan reemplaza solo a la suya: contratar IA no toca el plan de la cuenta.
    previa = situacion(db, usuario_id, momento).suscripcion if plan.tipo == BASE else complemento_ia(db, usuario_id, momento)
    inicio = momento
    if previa is not None:
        if previa.plan_id == plan.id and momento < con_zona(previa.fin):
            inicio = con_zona(previa.fin)  # renovar el mismo plan: sigue donde terminaba
        else:
            previa.estado, previa.fin = "reemplazada", min(con_zona(previa.fin), momento)
    s = Suscripcion(usuario_id=usuario_id, plan_id=plan.id, meses=meses, inicio=inicio, fin=precios.sumar_meses(inicio, meses), origen=origen,
                    referencia=(referencia or None) and referencia[:120], moneda=plan.moneda, precio_lista=cot.lista,
                    descuento_duracion=cot.descuento_duracion, promocion_id=promo.id if promo else None,
                    descuento_promocion=cot.descuento_promocion, precio_final=cot.total, creditos_mensuales=plan.creditos_mensuales if plan.tipo == IA else 0,
                    creado_por=actor_id)
    db.add(s)
    db.flush()
    return s, cot


def cancelar(db: Session, suscripcion_id: int, momento: Optional[datetime] = None) -> Suscripcion:
    s = db.get(Suscripcion, suscripcion_id)
    if s is None:
        raise ErrorPlan("No existe esa suscripción.", 404)
    if s.estado != "activa":
        raise ErrorPlan("Esa suscripción ya no está activa.")
    momento = momento or ahora()
    s.estado, s.fin = "cancelada", min(con_zona(s.fin), momento)
    return s
