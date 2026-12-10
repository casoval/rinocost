"""Dependencias de FastAPI: quién hace la petición.

`usuario_actual` protege cualquier ruta; `admin_actual` exige además rol «admin». El rol se comprueba SIEMPRE aquí, en el
servidor: la interfaz solo oculta botones.
"""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..db import alcance
from ..db.models import Usuario
from ..db.session import get_db
from . import ajustes, servicio


def token_de(request: Request) -> str | None:
    """Cookie de sesión o, si no hay, cabecera «Authorization: Bearer …» (para scripts y herramientas)."""
    if (t := request.cookies.get(ajustes.NOMBRE_COOKIE)):
        return t
    cab = request.headers.get("authorization", "")
    return cab[7:].strip() if cab.lower().startswith("bearer ") else None


def usuario_actual(request: Request, db: Session = Depends(get_db)) -> Usuario:
    u = servicio.usuario_de_token(db, token_de(request))
    if u is None:
        raise HTTPException(status_code=401, detail="Inicia sesión para continuar.")
    if not u.activo:
        raise HTTPException(status_code=403, detail="Tu cuenta está suspendida. Comunícate con el administrador.")
    # A partir de aquí, TODA consulta de esta petición ve solo los datos de esta persona (ver db/alcance.py).
    # `get_db` entrega la misma sesión a la ruta y a esta dependencia, así que la marca llega a todo el código de la ruta.
    alcance.fijar(db, u.id)
    return u


def admin_actual(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)) -> Usuario:
    if u.rol != "admin":
        raise HTTPException(status_code=403, detail="Esta acción es solo para administradores.")
    alcance.fijar(db, None)  # el administrador ve las cuentas de todos: su sesión no se filtra por dueño
    return u
