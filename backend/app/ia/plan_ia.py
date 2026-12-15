"""Créditos mensuales del complemento de IA.

El complemento («IA Inicial», «IA Plus»…) entrega sus créditos al empezar cada mes contratado. No hay un proceso programado: la entrega se hace al
usar la IA (o al activar el complemento) y entrega los meses que falten. Es seguro repetirla: cada mes lleva una clave única en el libro,
así que nunca se acredita dos veces. Los créditos no vencen; al terminar el periodo deja de haber entregas nuevas.
Quien llama confirma (commit): aquí solo se hace flush.
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.servicio import con_zona
from ..db.models import ConfiguracionIa, CreditoMovimiento, ModeloIa, Plan, Suscripcion
from ..planes import precios, servicio
from . import creditos as libro
from .costos import dec


def en_venta(db: Session) -> bool:
    """¿Tiene sentido ofrecer el complemento? Solo con la IA encendida y al menos un nivel activo: no se vende lo que todavía no funciona."""
    cfg = db.get(ConfiguracionIa, 1)  # sin la fila (base sin sembrar) simplemente no hay IA en venta: el catálogo de planes nunca debe fallar por esto
    return bool(cfg is not None and cfg.ia_activa and db.scalar(select(ModeloIa.id).where(ModeloIa.activo.is_(True)).limit(1)))


def renovar(db: Session, usuario_id: int, momento: Optional[datetime] = None) -> Decimal:
    """Entrega los créditos de los meses ya iniciados que aún no se entregaron. Devuelve cuántos créditos entregó (0 si no había nada)."""
    momento = momento or servicio.ahora()
    total = Decimal(0)
    for sus in servicio._activas(db, usuario_id, servicio.IA):
        mensual = dec(sus.creditos_mensuales)
        inicio, fin = con_zona(sus.inicio), con_zona(sus.fin)
        if mensual <= 0 or inicio > momento:
            continue
        hechos = set(db.scalars(select(CreditoMovimiento.clave).where(CreditoMovimiento.clave.like(f"plan:{sus.id}:%"))).all())
        nombre = db.get(Plan, sus.plan_id).nombre
        for n in range(sus.meses):
            desde = precios.sumar_meses(inicio, n)
            if desde > momento or desde >= fin:
                break  # los meses que siguen todavía no empiezan (o la suscripción se cortó antes)
            clave = f"plan:{sus.id}:{n}"
            if clave not in hechos:
                libro.mover(db, usuario_id, mensual, "recarga", referencia=f"{nombre} · mes {n + 1} de {sus.meses}", clave=clave)
                total += mensual
    return total
