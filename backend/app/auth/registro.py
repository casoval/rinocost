"""Registro de cuentas con verificación del correo.

Flujo (la cuenta NO existe hasta el paso 2, así no quedan cuentas basura ni nadie ocupa el correo de otra persona):
  1. `solicitar`: llegan nombres, apellidos, correo y contraseña. Se guardan en `registro_pendiente` (la clave con hash) y se manda
     un código de 6 dígitos al correo.
  2. `verificar`: la persona escribe el código; recién ahí se crea el `Usuario` (con el correo ya verificado) y su perfil, y el pendiente
     queda marcado como usado (sin clave ni código) 24 h para que cuente en los límites.
  `reenviar` genera un código nuevo (el anterior deja de servir).

Qué se cuida:
  * el código vive CODIGO_VIDA_MIN minutos, se guarda solo como hash con sal y se compara en tiempo constante;
  * MAX_INTENTOS_CODIGO errores y hay que pedir otro código;
  * entre dos envíos al mismo correo pasan ESPERA_REENVIO_SEG segundos y hay un tope por hora (por correo, por IP y en total), para que el
    formulario no sirva para bombardear buzones ajenos ni agotar la cuota del proveedor de correo;
  * antes de enviar se descartan dominios desechables y dominios que no reciben correo (ver `dominios.py`).
"""
import hashlib
import hmac
import html
import logging
import math
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import correo as correo_saliente
from ..db.models import PerfilUsuario, RegistroPendiente, Usuario
from . import ajustes, claves, dominios, perfil, servicio
from .servicio import ErrorCuenta, _ahora, con_zona, normalizar_correo

log = logging.getLogger("rinocost.registro")

CODIGO_DIGITOS = 6
CODIGO_VIDA_MIN = 10
MAX_INTENTOS_CODIGO = 5
ESPERA_REENVIO_SEG = 60
MAX_ENVIOS_HORA = 5  # por correo
MAX_POR_IP_HORA = 10
VIDA_PENDIENTE = timedelta(hours=24)  # pasado este tiempo sin actividad, el pendiente se borra
_HORA = timedelta(hours=1)
_LOCALES = {"127.0.0.1", "::1", "localhost"}  # detrás de un proxy sin cabecera de confianza todas las IP serían esta: no sirve para limitar


@dataclass
class Envio:
    correo: str
    vence_en_seg: int
    reenviar_en_seg: int


def _hash_codigo(sal: str, codigo: str) -> str:
    return hashlib.sha256((sal + ":" + codigo).encode()).hexdigest()


def _codigo_nuevo() -> str:
    return f"{secrets.randbelow(10 ** CODIGO_DIGITOS):0{CODIGO_DIGITOS}d}"


def _mensaje(nombres: str, codigo: str) -> tuple[str, str, str]:
    asunto = f"{codigo} es tu código de RinoCost"
    texto = (
        f"Hola {nombres},\n\n"
        f"Tu código para crear tu cuenta en RinoCost es:\n\n    {codigo}\n\n"
        f"Vence en {CODIGO_VIDA_MIN} minutos. Si no pediste crear una cuenta, ignora este mensaje: no pasa nada.\n\n"
        "RinoCost\n"
    )
    cuerpo = (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:420px;margin:0 auto;padding:24px;color:#1f2933">'
        f'<p style="margin:0 0 16px">Hola {html.escape(nombres)},</p>'
        '<p style="margin:0 0 12px">Tu código para crear tu cuenta en RinoCost es:</p>'
        f'<p style="margin:0 0 16px;font-size:32px;font-weight:700;letter-spacing:8px;font-family:Consolas,Menlo,monospace">{codigo}</p>'
        f'<p style="margin:0 0 12px;color:#52606d;font-size:14px">Vence en {CODIGO_VIDA_MIN} minutos. '
        "Si no pediste crear una cuenta, ignora este mensaje: no pasa nada.</p>"
        "</div>"
    )
    return asunto, texto, cuerpo


def _limpiar_vencidos(db: Session, ahora: datetime) -> None:
    db.execute(delete(RegistroPendiente).where(RegistroPendiente.ultimo_envio_en < ahora - VIDA_PENDIENTE))


def _comprobar_limites(db: Session, fila: RegistroPendiente | None, ip: str | None, ahora: datetime) -> None:
    if fila is not None:
        faltan = ESPERA_REENVIO_SEG - (ahora - con_zona(fila.ultimo_envio_en)).total_seconds()
        if faltan > 0:
            raise ErrorCuenta(f"Espera {math.ceil(faltan)} segundos para pedir otro código.", 429)
        if con_zona(fila.ventana_desde) > ahora - _HORA and fila.envios_hora >= MAX_ENVIOS_HORA:
            raise ErrorCuenta("Pediste demasiados códigos para este correo. Inténtalo de nuevo en un rato.", 429)
    reciente = RegistroPendiente.ultimo_envio_en > ahora - _HORA
    if ip and ip not in _LOCALES:
        de_la_ip = db.scalar(select(func.count()).select_from(RegistroPendiente).where(RegistroPendiente.ip == ip, reciente))
        if de_la_ip >= MAX_POR_IP_HORA:
            raise ErrorCuenta("Hay demasiadas solicitudes desde tu conexión. Inténtalo de nuevo en un rato.", 429)
    # Cuentan también las filas ya verificadas (siguen 24 h): si no, bastaría verificar cada una para escapar de los límites.
    en_la_hora = db.scalar(select(func.count()).select_from(RegistroPendiente).where(reciente))
    en_el_dia = db.scalar(select(func.count()).select_from(RegistroPendiente).where(RegistroPendiente.ultimo_envio_en > ahora - VIDA_PENDIENTE))
    if en_la_hora >= ajustes.maximo_solicitudes_hora() or en_el_dia >= ajustes.maximo_solicitudes_dia():
        raise ErrorCuenta("Hay muchas solicitudes de registro en este momento. Inténtalo de nuevo en unos minutos.", 429)


def _preparar_envio(fila: RegistroPendiente, ip: str | None, ahora: datetime) -> str:
    """Pone un código nuevo en la fila (invalida el anterior) y actualiza los contadores. Devuelve el código en claro, solo para enviarlo."""
    codigo = _codigo_nuevo()
    fila.sal = secrets.token_hex(16)
    fila.codigo_hash = _hash_codigo(fila.sal, codigo)
    fila.expira_en = ahora + timedelta(minutes=CODIGO_VIDA_MIN)
    fila.intentos = 0
    if fila.ventana_desde is None or con_zona(fila.ventana_desde) <= ahora - _HORA:
        fila.ventana_desde, fila.envios_hora = ahora, 1
    else:
        fila.envios_hora += 1
    fila.ultimo_envio_en, fila.ip = ahora, ip
    fila.verificado_en = None  # (si la cuenta de esa fila se borró antes de las 24 h, puede registrarse de nuevo)
    return codigo


def _enviar(db: Session, fila: RegistroPendiente, codigo: str) -> None:
    """Manda el código. Si el servidor de correo falla se deshace todo (no se gasta ni el tiempo de espera ni el cupo por hora)."""
    asunto, texto, cuerpo = _mensaje(fila.nombres, codigo)
    try:
        correo_saliente.enviar(fila.correo, asunto, texto, cuerpo)
    except correo_saliente.ErrorEnvio as e:
        db.rollback()
        log.error("No se pudo enviar el código de registro: %s", e)
        raise ErrorCuenta("No pudimos enviar el correo. Revisa que esté bien escrito e inténtalo de nuevo en unos minutos.", 503) from e


def _resultado(fila: RegistroPendiente) -> Envio:
    return Envio(correo=fila.correo, vence_en_seg=CODIGO_VIDA_MIN * 60, reenviar_en_seg=ESPERA_REENVIO_SEG)


def _exigir_entrega() -> None:
    # Sin SMTP el código solo queda en el registro del servidor: en producción (COOKIE_SECURE=1) nadie lo recibiría.
    if not correo_saliente.entrega_real() and ajustes.cookie_segura():
        log.error("Registro detenido: falta configurar el correo (SMTP_HOST, SMTP_USER, SMTP_PASSWORD…).")
        raise ErrorCuenta("El registro no está disponible todavía: falta configurar el envío de correos. Inténtalo más tarde.", 503)


def solicitar(db: Session, correo: str, nombres: str, apellidos: str, clave: str, ip: str | None) -> Envio:
    correo = normalizar_correo(correo)
    nombres = perfil.limpiar_nombre(nombres, "nombres")
    apellidos = perfil.limpiar_nombre(apellidos, "apellidos")
    if (motivo := claves.validar_fuerza(clave)) is not None:
        raise ErrorCuenta(motivo)
    dominio = dominios.dominio_de(correo)
    if dominios.es_bloqueado(dominio):
        raise ErrorCuenta("Ese correo es de un servicio de correo temporal. Usa tu correo personal o de trabajo.")
    _exigir_entrega()
    if db.scalar(select(Usuario.id).where(Usuario.correo == correo)) is not None:
        raise ErrorCuenta("Ya existe una cuenta con ese correo.", 409)

    ahora = _ahora()
    _limpiar_vencidos(db, ahora)
    fila = db.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == correo))
    _comprobar_limites(db, fila, ip, ahora)  # antes de la consulta DNS: lo barato primero
    if not dominios.recibe_correo(dominio):
        raise ErrorCuenta("El dominio de ese correo no existe o no recibe mensajes. Revisa que esté bien escrito.")

    if fila is None:
        fila = RegistroPendiente(correo=correo)
        db.add(fila)
    fila.nombres, fila.apellidos, fila.clave_hash = nombres, apellidos, claves.hashear(clave)
    codigo = _preparar_envio(fila, ip, ahora)
    db.flush()
    _enviar(db, fila, codigo)
    db.commit()
    return _resultado(fila)


def reenviar(db: Session, correo: str, ip: str | None) -> Envio:
    correo = normalizar_correo(correo)
    _exigir_entrega()
    ahora = _ahora()
    _limpiar_vencidos(db, ahora)
    fila = db.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == correo))
    if fila is None or fila.verificado_en is not None:
        raise ErrorCuenta("No hay un registro pendiente para ese correo. Empieza de nuevo.", 404)
    _comprobar_limites(db, fila, ip, ahora)
    codigo = _preparar_envio(fila, ip, ahora)
    db.flush()
    _enviar(db, fila, codigo)
    db.commit()
    return _resultado(fila)


def verificar(db: Session, correo: str, codigo: str) -> Usuario:
    """Si el código es el vigente crea la cuenta (con el correo verificado y el perfil iniciado con sus nombres) y la devuelve."""
    correo = normalizar_correo(correo)
    codigo = "".join((codigo or "").split())
    if not (codigo.isascii() and codigo.isdigit() and len(codigo) == CODIGO_DIGITOS):
        raise ErrorCuenta(f"El código tiene {CODIGO_DIGITOS} números.")
    fila = db.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == correo))
    if fila is None or fila.verificado_en is not None:
        raise ErrorCuenta("No hay un registro pendiente para ese correo. Empieza de nuevo.", 404)
    if con_zona(fila.expira_en) <= _ahora():
        raise ErrorCuenta("El código venció. Pide uno nuevo.", 410)
    if fila.intentos >= MAX_INTENTOS_CODIGO:
        raise ErrorCuenta("Escribiste mal el código demasiadas veces. Pide uno nuevo.", 429)
    if not hmac.compare_digest(fila.codigo_hash, _hash_codigo(fila.sal, codigo)):
        fila.intentos += 1
        db.commit()
        quedan = MAX_INTENTOS_CODIGO - fila.intentos
        if quedan <= 0:
            raise ErrorCuenta("Escribiste mal el código demasiadas veces. Pide uno nuevo.", 429)
        raise ErrorCuenta(f"El código no es correcto. Te quedan {quedan} {'intento' if quedan == 1 else 'intentos'}.", 422)

    u = servicio.crear_usuario_verificado(db, fila.correo, perfil.nombre_completo(fila.nombres, fila.apellidos), fila.clave_hash)
    db.add(PerfilUsuario(usuario_id=u.id, nombres=fila.nombres, apellidos=fila.apellidos))
    # La fila se queda 24 h para que sus envíos cuenten en los límites, pero ya sin clave ni código.
    fila.verificado_en, fila.clave_hash, fila.codigo_hash, fila.sal = _ahora(), "", "", ""
    db.commit()
    return u
