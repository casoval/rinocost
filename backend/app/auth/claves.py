"""Contraseñas: hash con scrypt (de la biblioteca estándar de Python, sin dependencias nuevas).

Formato guardado:  scrypt$N$r$p$sal$hash   (sal y hash en base64). Guardar N, r y p permite subir el costo más adelante
sin invalidar las contraseñas ya guardadas.
"""
import base64
import hashlib
import hmac
import secrets

N, R, P, LARGO = 2**14, 8, 1, 32  # ~16 MB y unos 50 ms por verificación
CLAVE_MIN, CLAVE_MAX = 8, 128


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _derivar(clave: str, sal: bytes, n: int, r: int, p: int, largo: int) -> bytes:
    return hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=n, r=r, p=p, dklen=largo, maxmem=128 * n * r * 2 + 1024 * 1024)


def hashear(clave: str) -> str:
    sal = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${_b64(sal)}${_b64(_derivar(clave, sal, N, R, P, LARGO))}"


def verificar(clave: str, guardado: str) -> bool:
    """True si la clave corresponde al hash. Nunca lanza error: un hash dañado simplemente no coincide."""
    try:
        esquema, n, r, p, sal, esperado = guardado.split("$")
        if esquema != "scrypt":
            return False
        esperado_b = base64.b64decode(esperado)
        calculado = _derivar(clave, base64.b64decode(sal), int(n), int(r), int(p), len(esperado_b))
        return hmac.compare_digest(calculado, esperado_b)
    except (ValueError, TypeError):
        return False


# Hash de relleno: al probar un correo que no existe se verifica contra este, para que tardar lo mismo no delate qué correos tienen cuenta.
HASH_RELLENO = hashear(secrets.token_urlsafe(16))


def validar_fuerza(clave: str) -> str | None:
    """Devuelve el motivo si la clave no sirve, o None si está bien."""
    if len(clave) < CLAVE_MIN:
        return f"La contraseña debe tener al menos {CLAVE_MIN} caracteres."
    if len(clave) > CLAVE_MAX:
        return f"La contraseña no puede pasar de {CLAVE_MAX} caracteres."
    if clave.strip() == "" or len(set(clave)) < 4:
        return "La contraseña es demasiado simple."
    return None
