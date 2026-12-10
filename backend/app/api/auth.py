"""Registro, inicio y cierre de sesión. Es la única parte de la API que se puede usar sin haber iniciado sesión."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..auth import ajustes, servicio
from ..auth.dependencias import token_de, usuario_actual
from ..auth.esquemas import CambiarClaveIn, LoginIn, RegistroIn, UsuarioOut
from ..db.models import Usuario
from ..db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _error(e: servicio.ErrorCuenta) -> HTTPException:
    return HTTPException(status_code=e.codigo, detail=e.mensaje)


def _poner_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(ajustes.NOMBRE_COOKIE, token, max_age=ajustes.dias_de_sesion() * 86400, httponly=True,
                    samesite="lax", secure=ajustes.cookie_segura(), path="/")


def _abrir(db: Session, request: Request, resp: Response, u: Usuario) -> Usuario:
    # La IP es la de la conexión. Detrás de un proxy habrá que leer su cabecera, y solo si es de confianza.
    ip = request.client.host if request.client else None
    _poner_cookie(resp, servicio.abrir_sesion(db, u, ajustes.dias_de_sesion(), ip, request.headers.get("user-agent")))
    return u


@router.post("/registro", response_model=UsuarioOut, status_code=201)
def registro(datos: RegistroIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    if not ajustes.registro_abierto():
        raise HTTPException(status_code=403, detail="El registro de cuentas nuevas está cerrado por ahora.")
    try:
        u = servicio.crear_usuario(db, datos.correo, datos.nombre, datos.clave)
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    return _abrir(db, request, resp, u)


@router.post("/login", response_model=UsuarioOut)
def login(datos: LoginIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    try:
        u = servicio.autenticar(db, datos.correo, datos.clave)
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    return _abrir(db, request, resp, u)


@router.post("/logout", status_code=204)
def logout(request: Request, resp: Response, db: Session = Depends(get_db)):
    servicio.cerrar_sesion(db, token_de(request))
    resp.delete_cookie(ajustes.NOMBRE_COOKIE, path="/")
    resp.status_code = 204
    return resp


@router.get("/yo", response_model=UsuarioOut)
def yo(u: Usuario = Depends(usuario_actual)):
    return u


@router.post("/cambiar-clave", status_code=204)
def cambiar_clave(datos: CambiarClaveIn, request: Request, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    try:
        servicio.cambiar_clave(db, u, datos.actual, datos.nueva, token_de(request))
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
