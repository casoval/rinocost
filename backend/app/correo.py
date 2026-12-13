"""Envío de correo (hoy solo lo usa el registro, para mandar el código de verificación).

Modo, según el entorno (se puede forzar con CORREO_MODO):
  * smtp     — si hay SMTP_HOST. Sirve con cualquier proveedor (Hostinger, Gmail, Resend, Brevo, Amazon SES…): solo cambian las variables.
  * consola  — sin SMTP_HOST: el mensaje se escribe en el registro del servidor. Es lo cómodo en desarrollo; en producción no entrega nada
               (ver `entrega_real`: el registro de cuentas se detiene con un aviso en vez de fingir que mandó el correo).
  * memoria  — lo usan las pruebas: los mensajes quedan en `BUZON`.

Variables del modo smtp:
  SMTP_HOST, SMTP_PORT (465 por defecto), SMTP_USER, SMTP_PASSWORD,
  SMTP_SECURITY = ssl | starttls | none (por defecto: ssl con el puerto 465 y starttls con cualquier otro),
  CORREO_REMITENTE (por defecto SMTP_USER) y CORREO_NOMBRE («RinoCost»).
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

log = logging.getLogger("rinocost.correo")

BUZON: list[dict] = []  # solo en modo memoria
TIEMPO_ESPERA = 15  # segundos: un proveedor lento no debe dejar colgado el registro


class ErrorEnvio(Exception):
    """No se pudo entregar el mensaje al servidor de correo. El texto es para el registro del servidor, no para la persona."""


def modo() -> str:
    forzado = os.environ.get("CORREO_MODO", "").strip().lower()
    if forzado in ("smtp", "consola", "memoria"):
        return forzado
    return "smtp" if os.environ.get("SMTP_HOST") else "consola"


def entrega_real() -> bool:
    """¿Un correo enviado llega de verdad a alguien (o queda a la vista de las pruebas)? En modo consola no."""
    return modo() != "consola"


def _remitente() -> tuple[str, str]:
    direccion = os.environ.get("CORREO_REMITENTE") or os.environ.get("SMTP_USER") or ""
    return os.environ.get("CORREO_NOMBRE", "RinoCost"), direccion


def enviar(destino: str, asunto: str, texto: str, html: str | None = None) -> None:
    m = modo()
    if m == "memoria":
        BUZON.append({"para": destino, "asunto": asunto, "texto": texto, "html": html})
        return
    if m == "consola":
        log.warning("[correo en modo consola, no se envió] Para: %s | Asunto: %s\n%s", destino, asunto, texto)
        return

    nombre, direccion = _remitente()
    if not direccion:
        raise ErrorEnvio("Falta CORREO_REMITENTE (o SMTP_USER).")
    msg = EmailMessage()
    msg["From"] = formataddr((nombre, direccion))
    msg["To"] = destino
    msg["Subject"] = asunto
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=direccion.rsplit("@", 1)[-1])
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")

    host = os.environ["SMTP_HOST"]
    try:
        puerto = int(os.environ.get("SMTP_PORT", "465"))
    except ValueError as e:
        raise ErrorEnvio("SMTP_PORT no es un número.") from e
    seguridad = (os.environ.get("SMTP_SECURITY") or ("ssl" if puerto == 465 else "starttls")).lower()
    usuario, clave = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    try:
        contexto = ssl.create_default_context()
        if seguridad == "ssl":
            srv = smtplib.SMTP_SSL(host, puerto, timeout=TIEMPO_ESPERA, context=contexto)
        else:
            srv = smtplib.SMTP(host, puerto, timeout=TIEMPO_ESPERA)
        with srv:
            if seguridad == "starttls":
                srv.starttls(context=contexto)
            if usuario:
                srv.login(usuario, clave or "")
            srv.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        # Nunca se escribe la contraseña ni el contenido: solo qué falló y con qué servidor.
        raise ErrorEnvio(f"No se pudo enviar por {host}:{puerto} ({type(e).__name__}: {e})") from e
