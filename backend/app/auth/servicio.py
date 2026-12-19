"""Cuentas y sesiones. La lógica vive aquí; los routers y las dependencias solo la llaman.

Reglas:
  * el correo se guarda en minúsculas y es único;
  * tras MAX_INTENTOS contraseñas incorrectas seguidas la cuenta se bloquea BLOQUEO_MINUTOS (se cuenta en la base, así
    vale con varios procesos);
  * del token de sesión solo se guarda el hash; cerrar sesión o cambiar la contraseña revoca las sesiones.
"""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import alcance
from ..db.models import Sesion, Usuario
from . import ajustes, claves

ROLES = ("usuario", "admin")
MAX_INTENTOS = 5
BLOQUEO_MINUTOS = 15
_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


class ErrorCuenta(Exception):
    """Error que se le puede mostrar a la persona. `codigo` es el HTTP que le corresponde."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.mensaje, self.codigo = mensaje, codigo


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def con_zona(d: datetime | None) -> datetime | None:
    """SQLite devuelve las fechas sin zona; todas se guardan en UTC, así que se la devolvemos."""
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def normalizar_correo(correo: str) -> str:
    c = (correo or "").strip().lower()
    if len(c) > 254 or not _CORREO.match(c):
        raise ErrorCuenta("Escribe un correo válido.")
    return c


def crear_usuario(db: Session, correo: str, nombre: str, clave: str, rol: str = "usuario", verificado: bool = False) -> Usuario:
    """Crea la cuenta directamente (sin código al correo). La usan `crear_admin` (con verificado=True: lo crea alguien de confianza en la
    consola del servidor), las pruebas y el registro antiguo reabierto con REGISTRO_SIN_VERIFICAR=1. El registro público usa `registro.py`."""
    if rol not in ROLES:
        raise ErrorCuenta(f"Rol desconocido: {rol}.")
    correo = normalizar_correo(correo)
    nombre = " ".join((nombre or "").split())
    if not nombre:
        raise ErrorCuenta("Escribe tu nombre.")
    if len(nombre) > 120:
        raise ErrorCuenta("El nombre es demasiado largo.")
    if (motivo := claves.validar_fuerza(clave)) is not None:
        raise ErrorCuenta(motivo)
    return _guardar_usuario(db, correo, nombre, claves.hashear(clave), rol, verificado)


def crear_usuario_verificado(db: Session, correo: str, nombre: str, clave_hash: str) -> Usuario:
    """Cuenta que nace del registro con código: la contraseña ya viene con hash y el correo ya se confirmó."""
    return _guardar_usuario(db, correo, nombre, clave_hash, "usuario", True)


def _guardar_usuario(db: Session, correo: str, nombre: str, clave_hash: str, rol: str, verificado: bool) -> Usuario:
    if db.scalar(select(Usuario.id).where(Usuario.correo == correo)) is not None:
        raise ErrorCuenta("Ya existe una cuenta con ese correo.", 409)
    u = Usuario(correo=correo, nombre=nombre, clave_hash=clave_hash, rol=rol, correo_verificado_en=_ahora() if verificado else None)
    db.add(u)
    try:
        db.commit()
    except IntegrityError as e:  # dos registros del mismo correo a la vez: gana el primero
        db.rollback()
        raise ErrorCuenta("Ya existe una cuenta con ese correo.", 409) from e
    _sembrar_datos_iniciales(db, u)
    return u


def _sembrar_datos_iniciales(db: Session, u: Usuario) -> None:
    """Lo que toda cuenta nueva trae de fábrica (hoy, las equivalencias de recursos conocidas). Se guarda a nombre de la cuenta."""
    from ..services import equivalencias  # aquí dentro: evita un import circular al cargar la app
    anterior = alcance.dueno(db)
    alcance.fijar(db, u.id)
    try:
        equivalencias.sembrar(db)
    finally:
        alcance.fijar(db, anterior)


def autenticar(db: Session, correo: str, clave: str) -> Usuario:
    """Devuelve el usuario si correo y clave coinciden. Mismo mensaje para «no existe» y «clave mala»."""
    mal = ErrorCuenta("Correo o contraseña incorrectos.", 401)
    try:
        correo = normalizar_correo(correo)
    except ErrorCuenta:
        claves.verificar(clave, claves.HASH_RELLENO)
        raise mal
    u = db.scalar(select(Usuario).where(Usuario.correo == correo))
    if u is None:
        claves.verificar(clave, claves.HASH_RELLENO)
        raise mal
    ahora = _ahora()
    if (bloqueo := con_zona(u.bloqueado_hasta)) and bloqueo > ahora:
        raise ErrorCuenta("Demasiados intentos. Espera unos minutos e inténtalo de nuevo.", 429)
    if not claves.verificar(clave, u.clave_hash):
        # Contador atómico en la base: dos intentos a la vez no se pisan.
        db.execute(update(Usuario).where(Usuario.id == u.id).values(intentos_fallidos=Usuario.intentos_fallidos + 1))
        db.commit()
        db.refresh(u)
        if u.intentos_fallidos >= MAX_INTENTOS:
            u.bloqueado_hasta, u.intentos_fallidos = ahora + timedelta(minutes=BLOQUEO_MINUTOS), 0
            db.commit()
        raise mal
    if not u.activo:
        raise ErrorCuenta("Tu cuenta está suspendida. Comunícate con el administrador.", 403)
    u.intentos_fallidos, u.bloqueado_hasta, u.ultimo_acceso = 0, None, ahora
    db.commit()
    return u


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def abrir_sesion(db: Session, usuario: Usuario, dias: int, ip: str | None = None, agente: str | None = None) -> str:
    """Crea una sesión y devuelve el token (única vez que existe en claro). Con sesión única, cierra las demás de esa persona."""
    if ajustes.sesion_unica():
        db.execute(update(Sesion).where(Sesion.usuario_id == usuario.id, Sesion.revocada.is_(False)).values(revocada=True))
    token = secrets.token_urlsafe(32)
    db.add(Sesion(usuario_id=usuario.id, token_hash=_hash_token(token), expira_en=_ahora() + timedelta(days=dias),
                  ip=(ip or None) and ip[:45], agente=(agente or None) and agente[:255]))
    db.commit()
    return token


def usuario_de_token(db: Session, token: str | None) -> Usuario | None:
    """El usuario dueño de una sesión vigente, o None. No distingue por qué falló (expirada, revocada, inventada)."""
    if not token:
        return None
    fila = db.execute(
        select(Sesion, Usuario).join(Usuario, Usuario.id == Sesion.usuario_id).where(Sesion.token_hash == _hash_token(token))
    ).first()
    if fila is None:
        return None
    sesion, usuario = fila
    if sesion.revocada or con_zona(sesion.expira_en) <= _ahora():
        return None
    return usuario


def cerrar_sesion(db: Session, token: str | None) -> None:
    if token:
        db.execute(update(Sesion).where(Sesion.token_hash == _hash_token(token)).values(revocada=True))
        db.commit()


def cambiar_clave(db: Session, usuario: Usuario, actual: str, nueva: str, token_vigente: str | None) -> None:
    """Cambia la contraseña y cierra TODAS las demás sesiones (la actual sigue abierta)."""
    if not claves.verificar(actual, usuario.clave_hash):
        raise ErrorCuenta("La contraseña actual no es correcta.", 403)
    if (motivo := claves.validar_fuerza(nueva)) is not None:
        raise ErrorCuenta(motivo)
    usuario.clave_hash = claves.hashear(nueva)
    q = update(Sesion).where(Sesion.usuario_id == usuario.id)
    if token_vigente:
        q = q.where(Sesion.token_hash != _hash_token(token_vigente))
    db.execute(q.values(revocada=True))
    db.commit()
