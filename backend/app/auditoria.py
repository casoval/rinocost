"""Registro de auditoría: quién hizo qué. Solo se agregan filas. Quien llama confirma (commit) junto con su propio cambio,
así el cambio y su registro se guardan juntos o no se guarda ninguno."""
from typing import Any, Optional

from sqlalchemy.orm import Session

from .db.models import Auditoria


def registrar(db: Session, actor_id: Optional[int], accion: str, objeto: Optional[str] = None, detalle: Optional[dict[str, Any]] = None,
              ip: Optional[str] = None) -> Auditoria:
    fila = Auditoria(actor_id=actor_id, accion=accion[:60], objeto=(objeto or None) and objeto[:60], detalle=detalle, ip=(ip or None) and ip[:45])
    db.add(fila)
    return fila
