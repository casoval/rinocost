"""Topes de envío de los correos con código (registro y recuperación de contraseña).

Los dos flujos mandan desde el mismo buzón y gastan la misma cuota del proveedor, así que los topes por IP y los totales (por hora y por día)
cuentan los dos juntos. Los topes por correo (espera entre envíos, envíos por hora) los pone cada flujo en lo suyo.
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import RecuperacionClave, RegistroPendiente
from . import ajustes
from .servicio import ErrorCuenta

MAX_POR_IP_HORA = 10
HORA = timedelta(hours=1)
VIDA_FILAS = timedelta(hours=24)  # las filas de solicitudes se conservan 24 h para que sigan contando; después se borran
LOCALES = {"127.0.0.1", "::1", "localhost"}  # detrás de un proxy sin cabecera de confianza todas las IP serían esta: no sirve para limitar


def _contar(db: Session, desde: datetime, ip: str | None = None) -> int:
    total = 0
    for tabla in (RegistroPendiente, RecuperacionClave):
        q = select(func.count()).select_from(tabla).where(tabla.ultimo_envio_en > desde)
        if ip is not None:
            q = q.where(tabla.ip == ip)
        total += db.scalar(q) or 0
    return total


def comprobar(db: Session, ip: str | None, ahora: datetime) -> None:
    """Lanza 429 si esta IP o el servidor entero ya pidieron demasiados códigos. Cuenta también las filas ya usadas (siguen 24 h)."""
    if ip and ip not in LOCALES and _contar(db, ahora - HORA, ip) >= MAX_POR_IP_HORA:
        raise ErrorCuenta("Hay demasiadas solicitudes desde tu conexión. Inténtalo de nuevo en un rato.", 429)
    if _contar(db, ahora - HORA) >= ajustes.maximo_solicitudes_hora() or _contar(db, ahora - VIDA_FILAS) >= ajustes.maximo_solicitudes_dia():
        raise ErrorCuenta("Hay muchas solicitudes de registro en este momento. Inténtalo de nuevo en unos minutos.", 429)
