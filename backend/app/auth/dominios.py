"""Filtros del dominio del correo, antes de gastar un envío. NO prueban que el buzón exista (eso solo lo prueba el código que la persona
escribe); sirven para no mandar mensajes a dominios inventados (que rebotan y dañan la reputación del remitente) ni a buzones desechables.
"""
import logging

from . import ajustes

log = logging.getLogger("rinocost.dominios")

# Servicios de correo temporal muy conocidos. No es exhaustiva (nadie lo es); se amplía con CORREOS_BLOQUEADOS en el entorno.
DESECHABLES = frozenset({
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "guerrillamailblock.com", "sharklasers.com",
    "grr.la", "10minutemail.com", "10minutemail.net", "20minutemail.com", "tempmail.com", "temp-mail.org", "temp-mail.io",
    "tempmailo.com", "tempail.com", "yopmail.com", "yopmail.net", "yopmail.fr", "trashmail.com", "trashmail.net", "getnada.com",
    "nada.email", "dispostable.com", "throwawaymail.com", "maildrop.cc", "mailnesia.com", "mintemail.com", "mohmal.com",
    "emailondeck.com", "fakeinbox.com", "mytemp.email", "burnermail.io", "spamgourmet.com", "tmail.ws", "tmpmail.org",
    "tmpmail.net", "moakt.com", "inboxkitten.com", "mailcatch.com", "discard.email", "spambox.us", "33mail.com", "anonbox.net",
    "harakirimail.com", "emailfake.com", "fakemailgenerator.com", "crazymailing.com", "linshiyouxiang.net", "luxusmail.org",
})


def dominio_de(correo: str) -> str:
    return correo.rsplit("@", 1)[-1].strip().lower().rstrip(".")


def es_bloqueado(dominio: str) -> bool:
    """¿El dominio (o un subdominio suyo) es de correo desechable o está en CORREOS_BLOQUEADOS?"""
    todos = DESECHABLES | ajustes.correos_bloqueados()
    return any(dominio == d or dominio.endswith("." + d) for d in todos)


def recibe_correo(dominio: str) -> bool:
    """¿El dominio puede recibir correo? Se consulta el DNS: debe tener registros MX (o, como manda el estándar, una dirección A/AAAA).

    Ante cualquier falla de la consulta (sin internet, DNS caído, tiempo agotado) se deja pasar: el código por correo es la verificación real.
    """
    if not ajustes.verificar_mx():
        return True
    try:
        import dns.exception
        import dns.resolver
    except ImportError:  # pragma: no cover
        return True

    def _buscar(tipo: str):
        return dns.resolver.resolve(dominio, tipo, lifetime=3.0, raise_on_no_answer=True)

    try:
        respuesta = _buscar("MX")
        servidores = [str(r.exchange).rstrip(".") for r in respuesta]
        return any(servidores)  # un único MX «.» (MX nulo, RFC 7505) significa «este dominio no recibe correo»
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        pass  # sin MX: el estándar permite recibir en la dirección A/AAAA del propio dominio
    except (dns.exception.DNSException, OSError) as e:
        log.warning("No se pudo consultar el MX de %s (%s); se deja pasar.", dominio, type(e).__name__)
        return True
    for tipo in ("A", "AAAA"):
        try:
            _buscar(tipo)
            return True
        except dns.resolver.NXDOMAIN:
            return False
        except dns.resolver.NoAnswer:
            continue
        except (dns.exception.DNSException, OSError):
            return True
    return False
