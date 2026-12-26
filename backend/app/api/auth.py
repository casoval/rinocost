"""Registro, inicio y cierre de sesión. Es la única parte de la API que se puede usar sin haber iniciado sesión."""
import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..auth import ajustes, opciones, perfil, recuperacion, registro as registro_con_codigo, servicio
from ..auth.dependencias import token_de, usuario_actual
from ..auth.esquemas import (CambiarClaveIn, EnvioOut, LoginIn, PerfilIn, PerfilOut, RegistroIn, ReenviarCodigoIn, RestablecerClaveIn,
                             SolicitarRecuperacionIn, SolicitarRegistroIn, UsuarioOut, VerificarCodigoIn)
from ..db.models import Usuario
from ..db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _error(e: servicio.ErrorCuenta) -> HTTPException:
    return HTTPException(status_code=e.codigo, detail=e.mensaje)


def _poner_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(ajustes.NOMBRE_COOKIE, token, max_age=ajustes.dias_de_sesion() * 86400, httponly=True,
                    samesite="lax", secure=ajustes.cookie_segura(), path="/",
                    domain=os.getenv("COOKIE_DOMINIO") or None)


def _ip(request: Request) -> str | None:
    # La IP es la de la conexión. Detrás de un proxy hay que arrancar uvicorn con --proxy-headers (viene activado) y que nginx mande
    # X-Forwarded-For; si no, todas llegan como 127.0.0.1 y los límites por IP se ignoran (los límites por correo y total siguen).
    return request.client.host if request.client else None


def _salida(db: Session, u: Usuario) -> UsuarioOut:
    return UsuarioOut(id=u.id, correo=u.correo, nombre=u.nombre, rol=u.rol, correo_verificado=u.correo_verificado_en is not None,
                      perfil_completo=perfil.completo(perfil.de(db, u)))


def _abrir(db: Session, request: Request, resp: Response, u: Usuario) -> UsuarioOut:
    _poner_cookie(resp, servicio.abrir_sesion(db, u, ajustes.dias_de_sesion(), _ip(request), request.headers.get("user-agent")))
    return _salida(db, u)


def _exigir_registro_abierto() -> None:
    if not ajustes.registro_abierto():
        raise HTTPException(status_code=403, detail="El registro de cuentas nuevas está cerrado por ahora.")


@router.get("/opciones-registro")
def opciones_registro():
    """Listas del formulario de registro (profesiones, «cómo supo de nosotros»), edad mínima y versión de los términos."""
    return opciones.como_json()


@router.post("/registro/solicitar", response_model=EnvioOut, status_code=202)
def solicitar_registro(datos: SolicitarRegistroIn, request: Request, db: Session = Depends(get_db)):
    """Paso 1: guarda la solicitud y manda un código de 6 dígitos al correo. La cuenta todavía no existe."""
    _exigir_registro_abierto()
    try:
        return registro_con_codigo.solicitar(db, datos.correo, datos.nombres, datos.apellidos, datos.clave, _ip(request))
    except servicio.ErrorCuenta as e:
        raise _error(e) from e


@router.post("/registro/reenviar", response_model=EnvioOut, status_code=202)
def reenviar_codigo(datos: ReenviarCodigoIn, request: Request, db: Session = Depends(get_db)):
    _exigir_registro_abierto()
    try:
        return registro_con_codigo.reenviar(db, datos.correo, _ip(request))
    except servicio.ErrorCuenta as e:
        raise _error(e) from e


@router.post("/registro/verificar", response_model=UsuarioOut, status_code=201)
def verificar_registro(datos: VerificarCodigoIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    """Paso 2: con el código correcto se crea la cuenta y queda la sesión abierta."""
    _exigir_registro_abierto()
    try:
        u = registro_con_codigo.verificar(db, datos.correo, datos.codigo)
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    return _abrir(db, request, resp, u)


@router.post("/recuperar/solicitar", response_model=EnvioOut, status_code=202)
def solicitar_recuperacion(datos: SolicitarRecuperacionIn, request: Request, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """«¿Olvidaste tu contraseña?»: manda un código al correo SI hay una cuenta activa. La respuesta es la misma exista o no (no delata qué correos están
    registrados) y el correo se envía en segundo plano. El registro cerrado (REGISTRO_ABIERTO=0) no impide recuperar la contraseña."""
    try:
        mensaje = recuperacion.solicitar(db, datos.correo, _ip(request))
        correo = servicio.normalizar_correo(datos.correo)
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    if mensaje is not None:
        tareas.add_task(recuperacion.enviar, mensaje)
    return EnvioOut(correo=correo, vence_en_seg=registro_con_codigo.CODIGO_VIDA_MIN * 60, reenviar_en_seg=registro_con_codigo.ESPERA_REENVIO_SEG)


@router.post("/recuperar/restablecer", response_model=UsuarioOut)
def restablecer_clave(datos: RestablecerClaveIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    """Con el código del correo cambia la contraseña, cierra las demás sesiones de la cuenta y deja abierta una sesión nueva."""
    try:
        u = recuperacion.restablecer(db, datos.correo, datos.codigo, datos.clave)
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    return _abrir(db, request, resp, u)


@router.post("/registro", response_model=UsuarioOut, status_code=201)
def registro(datos: RegistroIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    """Registro antiguo, sin verificar el correo. Solo existe si REGISTRO_SIN_VERIFICAR=1 (desarrollo y pruebas)."""
    _exigir_registro_abierto()
    if not ajustes.registro_sin_verificar():
        raise HTTPException(status_code=403, detail="Para crear una cuenta hay que verificar el correo: usa el registro con código.")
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
    resp.delete_cookie(ajustes.NOMBRE_COOKIE, path="/", domain=os.getenv("COOKIE_DOMINIO") or None)
    resp.status_code = 204
    return resp


@router.get("/yo", response_model=UsuarioOut)
def yo(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return _salida(db, u)


@router.get("/perfil", response_model=PerfilOut)
def ver_perfil(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Los datos personales de quien tiene la sesión. Si todavía no hay perfil, se ofrece su nombre como punto de partida."""
    p = perfil.de(db, u)
    if p is None:
        return PerfilOut(nombres=u.nombre, faltan=perfil.faltantes(None))
    falta = perfil.faltantes(p)
    return PerfilOut(
        nombres=p.nombres or "", apellidos=p.apellidos or "", pais=p.pais, ciudad=p.ciudad, telefono=p.telefono, telefono_pais=p.telefono_pais,
        fecha_nacimiento=p.fecha_nacimiento, profesion=p.profesion, profesion_otro=p.profesion_otro, como_supo=p.como_supo,
        como_supo_detalle=p.como_supo_detalle, empresa=p.empresa, acepta_novedades=p.acepta_novedades,
        acepto_terminos="terminos" not in falta, completo=not falta, faltan=falta)


@router.put("/perfil", response_model=UsuarioOut)
def guardar_perfil(datos: PerfilIn, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    try:
        perfil.guardar(db, u, datos.model_dump())
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
    return _salida(db, u)


@router.post("/cambiar-clave", status_code=204)
def cambiar_clave(datos: CambiarClaveIn, request: Request, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    try:
        servicio.cambiar_clave(db, u, datos.actual, datos.nueva, token_de(request))
    except servicio.ErrorCuenta as e:
        raise _error(e) from e
