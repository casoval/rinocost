"""Ajustes de las cuentas, leídos del entorno al usarlos (así las pruebas pueden cambiarlos)."""
import os

NOMBRE_COOKIE = "rc_sesion"


def registro_abierto() -> bool:
    return os.environ.get("REGISTRO_ABIERTO", "1") == "1"


def dias_de_sesion() -> int:
    try:
        return max(1, int(os.environ.get("SESION_DIAS", "30")))
    except ValueError:
        return 30


def cookie_segura() -> bool:
    """En producción (HTTPS) poner COOKIE_SECURE=1: la cookie no viaja por HTTP."""
    return os.environ.get("COOKIE_SECURE", "0") == "1"
