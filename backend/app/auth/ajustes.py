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


def sesion_unica() -> bool:
    """Una sola sesión por persona: al iniciar sesión en un dispositivo se cierran las demás. SESION_UNICA=0 permite varios dispositivos a la vez."""
    return os.environ.get("SESION_UNICA", "1") != "0"


def cookie_segura() -> bool:
    """En producción (HTTPS) poner COOKIE_SECURE=1: la cookie no viaja por HTTP."""
    return os.environ.get("COOKIE_SECURE", "0") == "1"


def registro_sin_verificar() -> bool:
    """REGISTRO_SIN_VERIFICAR=1 reabre el registro antiguo (`POST /auth/registro`: sin código al correo). Solo para desarrollo y pruebas.

    Por defecto está apagado: toda cuenta pública nace del flujo con verificación (`/auth/registro/solicitar` y `/verificar`).
    """
    return os.environ.get("REGISTRO_SIN_VERIFICAR", "0") == "1"


def verificar_mx() -> bool:
    """VERIFICAR_MX=0 desactiva la consulta DNS que comprueba que el dominio del correo recibe mensajes (útil sin internet)."""
    return os.environ.get("VERIFICAR_MX", "1") != "0"


def correos_bloqueados() -> set[str]:
    """Dominios extra que no pueden registrarse (CORREOS_BLOQUEADOS=a.com,b.com), además de la lista de correos desechables."""
    return {d.strip().lower() for d in os.environ.get("CORREOS_BLOQUEADOS", "").split(",") if d.strip()}


def _entero(nombre: str, por_defecto: int) -> int:
    try:
        return max(1, int(os.environ.get(nombre, str(por_defecto))))
    except ValueError:
        return por_defecto


def maximo_solicitudes_hora() -> int:
    """Tope de registros que pueden pedir su código en una hora, entre todas las personas: cuida la cuota del proveedor de correo."""
    return _entero("REGISTRO_MAX_HORA", 60)


def maximo_solicitudes_dia() -> int:
    """Igual, en 24 horas. Ajústalo a ~80 % del límite diario de envío de tu buzón o proveedor (p. ej. el correo gratuito de Hostinger: 100 al día)."""
    return _entero("REGISTRO_MAX_DIA", 500)
