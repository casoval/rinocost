"""«Mis apps»: qué app gratuita usa la cuenta. Todavía no bloquea nada: eso llega junto con los planes."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth.dependencias import admin_actual, usuario_actual
from ..db.models import CuentaApp, Usuario
from ..db.session import get_db

router = APIRouter(prefix="/auth/apps", tags=["apps"])

APPS = {"rinocost": "RinoCost", "rinogest": "RinoGest"}
MAX_CAMBIOS = 1


class EleccionIn(BaseModel):
    app: Literal["rinocost", "rinogest"]


def _salida(db: Session, u: Usuario) -> dict:
    c = db.get(CuentaApp, u.id)
    extras = c.extras.split(",") if c and c.extras else []
    admin = u.rol == "admin"
    return {
        "admin": admin,
        "activas": [k for k in APPS if admin or k in extras or (c and c.gratuita == k)],
        "apps": [{"app": k, "nombre": v, "gratuita": bool(c and c.gratuita == k)} for k, v in APPS.items()],
        "gratuita": (c.gratuita or None) if c else None,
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
    elif not c.gratuita:  # tenía apps habilitadas pero aún no eligió: no gasta el cambio
        c.gratuita = datos.app
        db.commit()
    elif c.gratuita != datos.app:
        # condición en la propia actualización: dos pedidos a la vez no gastan el cambio dos veces
        hecho = db.execute(update(CuentaApp).where(CuentaApp.usuario_id == u.id, CuentaApp.cambios < MAX_CAMBIOS)
                           .values(gratuita=datos.app, cambios=CuentaApp.cambios + 1)).rowcount
        if not hecho:
            raise HTTPException(409, "Ya usaste tu único cambio de app gratuita.")
        db.commit()
    db.expire_all()
    return _salida(db, u)


class PermisosIn(BaseModel):
    extras: list[Literal["rinocost", "rinogest"]]
    reiniciar: bool = False  # borra la elección gratuita y devuelve el cambio


@router.get("/cuentas")
def cuentas(_: Usuario = Depends(admin_actual), db: Session = Depends(get_db)):
    filas = db.execute(select(Usuario, CuentaApp).outerjoin(CuentaApp, CuentaApp.usuario_id == Usuario.id)
                       .order_by(Usuario.id.desc())).all()
    return [{"id": u.id, "nombre": u.nombre, "correo": u.correo, "admin": u.rol == "admin",
             "gratuita": (c.gratuita or None) if c else None,
             "extras": c.extras.split(",") if c and c.extras else []} for u, c in filas]


@router.put("/cuentas/{uid}")
def permisos(uid: int, datos: PermisosIn, _: Usuario = Depends(admin_actual), db: Session = Depends(get_db)):
    if db.get(Usuario, uid) is None:
        raise HTTPException(404, "Cuenta no encontrada.")
    c = db.get(CuentaApp, uid)
    if c is None:
        c = CuentaApp(usuario_id=uid, gratuita="", cambios=0)
        db.add(c)
    c.extras = ",".join(sorted(set(datos.extras)))
    if datos.reiniciar:
        c.gratuita, c.cambios = "", 0
    db.commit()
    return {"ok": True}
