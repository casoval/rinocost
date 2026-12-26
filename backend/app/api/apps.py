"""«Mis apps»: qué app gratuita usa la cuenta. Todavía no bloquea nada: eso llega junto con los planes."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth.dependencias import usuario_actual
from ..db.models import CuentaApp, Usuario
from ..db.session import get_db

router = APIRouter(prefix="/auth/apps", tags=["apps"])

APPS = {"rinocost": "RinoCost", "rinogest": "RinoGest"}
MAX_CAMBIOS = 1


class EleccionIn(BaseModel):
    app: Literal["rinocost", "rinogest"]


def _salida(db: Session, u: Usuario) -> dict:
    c = db.get(CuentaApp, u.id)
    return {
        "apps": [{"app": k, "nombre": v, "gratuita": bool(c and c.gratuita == k)} for k, v in APPS.items()],
        "gratuita": c.gratuita if c else None,
        "cambios_restantes": MAX_CAMBIOS - (c.cambios if c else 0),
    }


@router.get("")
def mis_apps(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return _salida(db, u)


@router.put("/gratuita")
def elegir(datos: EleccionIn, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = db.get(CuentaApp, u.id)
    if c is None:
        db.add(CuentaApp(usuario_id=u.id, gratuita=datos.app, cambios=0))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Ya se guardó una elección. Recarga la página.")
    elif c.gratuita != datos.app:
        # condición en la propia actualización: dos pedidos a la vez no gastan el cambio dos veces
        hecho = db.execute(update(CuentaApp).where(CuentaApp.usuario_id == u.id, CuentaApp.cambios < MAX_CAMBIOS)
                           .values(gratuita=datos.app, cambios=CuentaApp.cambios + 1)).rowcount
        if not hecho:
            raise HTTPException(409, "Ya usaste tu único cambio de app gratuita.")
        db.commit()
    db.expire_all()
    return _salida(db, u)
