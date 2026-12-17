"""Recuperar la contraseña con un código de 6 dígitos enviado al correo.

Flujo: (1) `solicitar` con el correo → si hay una cuenta activa, llega un código; (2) `restablecer` con correo + código + contraseña nueva →
se cambia la contraseña, se cierran TODAS las sesiones de esa cuenta, se levanta el bloqueo por intentos y se abre una sesión nueva.

Lo más delicado es no regalar información: la respuesta, los tiempos de espera y los topes son IGUALES exista o no la cuenta, para que el formulario
no sirva para averiguar qué correos están registrados.
  * Cada correo que se escribe deja una fila en `recuperacion_clave` (sin `usuario_id` si la cuenta no existe, y sin código ni correo enviado).
  * Si ese correo está en espera (menos de 60 s desde el último envío, o ya hubo 5 en la hora) simplemente no se envía otro, sin avisar con un error
    distinto. Los topes por IP y totales sí responden 429, pero no dependen de que la cuenta exista (ver `limites.py`).
  * Todos los fallos del código dicen lo mismo («no es correcto o ya venció»), y los intentos se cuentan también en las filas de cuentas que no existen.
  * El correo se manda en segundo plano (después de responder), así que no hay una respuesta más lenta cuando la cuenta existe.
El código vive 10 minutos, se guarda solo como hash con sal, se compara en tiempo constante, permite 5 intentos y se usa una sola vez.
"""
import hmac
import html
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .. import correo as correo_saliente
from ..db.models import RecuperacionClave, Sesion, Usuario
from . import claves, limites
from .registro import (CODIGO_DIGITOS, CODIGO_VIDA_MIN, ESPERA_REENVIO_SEG, MAX_ENVIOS_HORA, MAX_INTENTOS_CODIGO, _codigo_nuevo, _exigir_entrega,
                       _hash_codigo)
from .servicio import ErrorCuenta, _ahora, con_zona, normalizar_correo

log = logging.getLogger("rinocost.recuperacion")


@dataclass
class Mensaje:
    para: str
    asunto: str
    texto: str
    html: str


def _mensaje(correo: str, nombre: str, codigo: str) -> Mensaje:
    primero = (nombre or "").split(" ")[0] or "hola"
    asunto = f"{codigo} es tu código para cambiar la contraseña de RinoCost"
    texto = (
        f"Hola {primero},\n\n"
        f"Tu código para elegir una contraseña nueva en RinoCost es:\n\n    {codigo}\n\n"
        f"Vence en {CODIGO_VIDA_MIN} minutos. Si no lo pediste, ignora este mensaje: tu contraseña no cambia y nadie puede entrar con solo este correo.\n\n"
        "RinoCost\n"
    )
    cuerpo = (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:420px;margin:0 auto;padding:24px;color:#1f2933">'
        f'<p style="margin:0 0 16px">Hola {html.escape(primero)},</p>'
        '<p style="margin:0 0 12px">Tu código para elegir una contraseña nueva en RinoCost es:</p>'
        f'<p style="margin:0 0 16px;font-size:32px;font-weight:700;letter-spacing:8px;font-family:Consolas,Menlo,monospace">{codigo}</p>'
        f'<p style="margin:0 0 12px;color:#52606d;font-size:14px">Vence en {CODIGO_VIDA_MIN} minutos. '
        "Si no lo pediste, ignora este mensaje: tu contraseña no cambia.</p>"
        "</div>"
    )
    return Mensaje(para=correo, asunto=asunto, texto=texto, html=cuerpo)


def enviar(m: Mensaje) -> None:
    """Se ejecuta en segundo plano, ya respondida la petición: si el servidor de correo falla solo queda en el registro del servidor."""
    try:
        correo_saliente.enviar(m.para, m.asunto, m.texto, m.html)
    except correo_saliente.ErrorEnvio as e:
        log.error("No se pudo enviar el código de recuperación: %s", e)


def _en_espera(fila: RecuperacionClave, ahora: datetime) -> bool:
    if (ahora - con_zona(fila.ultimo_envio_en)).total_seconds() < ESPERA_REENVIO_SEG:
        return True
    return con_zona(fila.ventana_desde) > ahora - limites.HORA and fila.envios_hora >= MAX_ENVIOS_HORA


def _contar_envio(fila: RecuperacionClave, ip: str | None, ahora: datetime) -> None:
    if fila.ventana_desde is None or con_zona(fila.ventana_desde) <= ahora - limites.HORA:
        fila.ventana_desde, fila.envios_hora = ahora, 1
    else:
        fila.envios_hora += 1
    fila.ultimo_envio_en, fila.ip = ahora, ip


def solicitar(db: Session, correo: str, ip: str | None) -> Mensaje | None:
    """Registra la solicitud y devuelve el correo que hay que mandar (o None si no corresponde mandar nada). Quien llama responde siempre igual."""
    correo = normalizar_correo(correo)
    _exigir_entrega()
    ahora = _ahora()
    db.execute(delete(RecuperacionClave).where(RecuperacionClave.ultimo_envio_en < ahora - limites.VIDA_FILAS))
    limites.comprobar(db, ip, ahora)

    fila = db.scalar(select(RecuperacionClave).where(RecuperacionClave.correo == correo))
    if fila is not None and _en_espera(fila, ahora):
        return None   # en silencio: avisar de la espera delataría que la cuenta existe
    if fila is None:
        fila = RecuperacionClave(correo=correo)
        db.add(fila)
    _contar_envio(fila, ip, ahora)
    fila.intentos, fila.usado_en = 0, None

    u = db.scalar(select(Usuario).where(Usuario.correo == correo, Usuario.activo.is_(True)))
    if u is None:
        fila.usuario_id, fila.sal, fila.codigo_hash, fila.expira_en = None, "", "", ahora   # no existe: la fila solo cuenta para los topes
        db.commit()
        return None
    codigo = _codigo_nuevo()
    fila.usuario_id = u.id
    fila.sal = secrets.token_hex(16)
    fila.codigo_hash = _hash_codigo(fila.sal, codigo)
    fila.expira_en = ahora + timedelta(minutes=CODIGO_VIDA_MIN)
    db.commit()
    return _mensaje(u.correo, u.nombre, codigo)


def restablecer(db: Session, correo: str, codigo: str, clave_nueva: str) -> Usuario:
    """Con el código vigente cambia la contraseña, cierra todas las sesiones de la cuenta y levanta el bloqueo. Devuelve el usuario."""
    correo = normalizar_correo(correo)
    codigo = "".join((codigo or "").split())
    if not (codigo.isascii() and codigo.isdigit() and len(codigo) == CODIGO_DIGITOS):
        raise ErrorCuenta(f"El código tiene {CODIGO_DIGITOS} números.")
    # La fuerza de la contraseña se revisa antes que el código: un error aquí no gasta un intento ni dice nada sobre si el código era bueno.
    if (motivo := claves.validar_fuerza(clave_nueva)) is not None:
        raise ErrorCuenta(motivo)

    ahora = _ahora()
    fila = db.scalar(select(RecuperacionClave).where(RecuperacionClave.correo == correo))
    if fila is None:
        raise ErrorCuenta("El código no es correcto o ya venció. Pide uno nuevo.", 422)
    if fila.intentos >= MAX_INTENTOS_CODIGO:
        raise ErrorCuenta("Escribiste mal el código demasiadas veces. Pide uno nuevo.", 429)

    vigente = fila.usuario_id is not None and fila.usado_en is None and fila.codigo_hash != "" and con_zona(fila.expira_en) > ahora
    hash_escrito = _hash_codigo(fila.sal, codigo)   # se calcula siempre, sirva o no, para que el tiempo no delate nada
    if not (vigente and hmac.compare_digest(fila.codigo_hash, hash_escrito)):
        fila.intentos += 1
        db.commit()
        quedan = MAX_INTENTOS_CODIGO - fila.intentos
        if quedan <= 0:
            raise ErrorCuenta("Escribiste mal el código demasiadas veces. Pide uno nuevo.", 429)
        raise ErrorCuenta(f"El código no es correcto o ya venció. Te quedan {quedan} {'intento' if quedan == 1 else 'intentos'}.", 422)

    u = db.get(Usuario, fila.usuario_id)
    if u is None or not u.activo:   # (la cuenta se suspendió o se borró después de pedir el código)
        raise ErrorCuenta("El código no es correcto o ya venció. Pide uno nuevo.", 422)
    u.clave_hash = claves.hashear(clave_nueva)
    db.execute(update(Sesion).where(Sesion.usuario_id == u.id).values(revocada=True))   # quien tuviera la contraseña vieja pierde el acceso
    u.intentos_fallidos, u.bloqueado_hasta, u.ultimo_acceso = 0, None, ahora
    if u.correo_verificado_en is None:   # escribió un código que solo llegó a ese buzón: queda comprobado
        u.correo_verificado_en = ahora
    fila.usado_en, fila.codigo_hash, fila.sal = ahora, "", ""
    db.commit()
    return u
