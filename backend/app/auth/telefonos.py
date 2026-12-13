"""Celulares: se reciben con el país elegido y se guardan en formato internacional (E.164, «+59171234567»).

Usa la biblioteca `phonenumbers` (la misma base de reglas que Google), que conoce el largo y el formato de cada país. Si por algún motivo
no está instalada, se valida solo la forma general (+ y de 7 a 15 dígitos) y se avisa en el registro del servidor.
"""
import logging
import re

try:
    import phonenumbers
except ImportError:  # pragma: no cover - depende del entorno
    phonenumbers = None

log = logging.getLogger("rinocost.telefonos")
_E164 = re.compile(r"^\+[1-9]\d{6,14}$")
_PAIS = re.compile(r"^[A-Z]{2}$")
if phonenumbers is None:  # pragma: no cover
    log.warning("Falta la biblioteca `phonenumbers` (pip install phonenumbers): los celulares se validan solo en su forma general.")


def pais_valido(codigo: str) -> bool:
    if not _PAIS.match(codigo or ""):
        return False
    return codigo in phonenumbers.SUPPORTED_REGIONS if phonenumbers is not None else True


def normalizar(numero: str, pais: str) -> str | None:
    """Devuelve el número en E.164 si es un celular o línea válida del país `pais` (ISO alfa-2); si no, None."""
    if not pais_valido(pais):
        return None
    texto = (numero or "").strip()
    if phonenumbers is None:  # pragma: no cover
        limpio = "+" + re.sub(r"\D", "", texto)
        return limpio if _E164.match(limpio) else None
    try:
        n = phonenumbers.parse(texto, pais)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number_for_region(n, pais):
        return None
    return phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)
