"""Perfil personal de la cuenta (nombres, país, celular, profesión…): validar, guardar y saber si está completo.

Obligatorio para considerarlo completo: nombres, apellidos, país, celular, fecha de nacimiento (mayor de EDAD_MINIMA), profesión,
cómo supo de la aplicación y haber aceptado la versión vigente de los términos. Ciudad, empresa y novedades son opcionales.
"""
import re
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from ..db.models import PerfilUsuario, Usuario
from . import opciones, telefonos
from .servicio import ErrorCuenta

_NOMBRE_MALO = re.compile(r"[\d<>@/\\{}\[\]|_=+*#$%^&~`]")
_CODIGOS_PROFESION = {c for c, _ in opciones.PROFESIONES}
_CODIGOS_COMO_SUPO = {c for c, _ in opciones.COMO_SUPO}


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def limpiar_nombre(texto: str, campo: str) -> str:
    """Quita espacios sobrantes y revisa que parezca un nombre (con letras, sin números ni símbolos raros). `campo`: «nombres» o «apellidos»."""
    t = " ".join((texto or "").split())
    if not t:
        raise ErrorCuenta(f"Escribe tus {campo}.")
    if len(t) > 80:
        raise ErrorCuenta(f"Tus {campo} son demasiado largos (máximo 80 letras).")
    if not any(c.isalpha() for c in t) or _NOMBRE_MALO.search(t):
        raise ErrorCuenta(f"Revisa tus {campo}: solo letras, espacios, guiones y apóstrofes.")
    return t


def nombre_completo(nombres: str, apellidos: str) -> str:
    return f"{nombres} {apellidos}".strip()[:120]


def edad(nacimiento: date, hoy: date | None = None) -> int:
    hoy = hoy or _ahora().date()
    return hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))


def de(db: Session, u: Usuario) -> PerfilUsuario | None:
    return db.get(PerfilUsuario, u.id)


def faltantes(p: PerfilUsuario | None) -> list[str]:
    """Nombres de los datos obligatorios que todavía faltan (vacío = perfil completo)."""
    if p is None:
        return ["nombres", "apellidos", "pais", "telefono", "fecha_nacimiento", "profesion", "como_supo", "terminos"]
    f = []
    for campo in ("nombres", "apellidos", "pais", "telefono", "fecha_nacimiento", "profesion", "como_supo"):
        if not getattr(p, campo):
            f.append(campo)
    if p.acepto_terminos_en is None or p.version_terminos != opciones.VERSION_TERMINOS:
        f.append("terminos")
    return f


def completo(p: PerfilUsuario | None) -> bool:
    return not faltantes(p)


def guardar(db: Session, u: Usuario, d: dict) -> PerfilUsuario:
    """Valida lo que llega del formulario y lo guarda (crea el perfil o lo reemplaza). Lanza ErrorCuenta con un mensaje para la persona."""
    nombres = limpiar_nombre(d.get("nombres", ""), "nombres")
    apellidos = limpiar_nombre(d.get("apellidos", ""), "apellidos")

    pais = (d.get("pais") or "").strip().upper()
    if not telefonos.pais_valido(pais):
        raise ErrorCuenta("Elige tu país de residencia.")

    telefono_pais = (d.get("telefono_pais") or "").strip().upper()
    e164 = telefonos.normalizar(d.get("telefono", ""), telefono_pais)
    if e164 is None:
        raise ErrorCuenta("El número de celular no es válido para el país elegido.")

    nacimiento = d.get("fecha_nacimiento")
    if not isinstance(nacimiento, date):
        raise ErrorCuenta("Escribe tu fecha de nacimiento.")
    if nacimiento.year < 1900 or nacimiento > _ahora().date():
        raise ErrorCuenta("La fecha de nacimiento no es válida.")
    if edad(nacimiento) < opciones.EDAD_MINIMA:
        raise ErrorCuenta(f"Tienes que ser mayor de {opciones.EDAD_MINIMA} años para crear una cuenta.")

    profesion = d.get("profesion") or ""
    if profesion not in _CODIGOS_PROFESION:
        raise ErrorCuenta("Elige tu profesión.")
    profesion_otro = " ".join((d.get("profesion_otro") or "").split())[:80] or None
    if profesion == "otro" and not profesion_otro:
        raise ErrorCuenta("Cuéntanos cuál es tu profesión.")
    if profesion != "otro":
        profesion_otro = None

    como_supo = d.get("como_supo") or ""
    if como_supo not in _CODIGOS_COMO_SUPO:
        raise ErrorCuenta("Cuéntanos cómo supiste de la aplicación.")
    detalle = " ".join((d.get("como_supo_detalle") or "").split())[:120] or None
    if como_supo == "otro" and not detalle:
        raise ErrorCuenta("Cuéntanos por qué medio supiste de la aplicación.")

    if not d.get("acepto_terminos"):
        raise ErrorCuenta("Para continuar tienes que aceptar los términos de uso y la política de privacidad.")

    p = de(db, u)
    if p is None:
        p = PerfilUsuario(usuario_id=u.id)
        db.add(p)
    p.nombres, p.apellidos = nombres, apellidos
    p.pais = pais
    p.ciudad = " ".join((d.get("ciudad") or "").split())[:120] or None
    p.telefono, p.telefono_pais = e164, telefono_pais
    p.fecha_nacimiento = nacimiento
    p.profesion, p.profesion_otro = profesion, profesion_otro
    p.como_supo, p.como_supo_detalle = como_supo, detalle
    p.empresa = " ".join((d.get("empresa") or "").split())[:120] or None
    p.acepta_novedades = bool(d.get("acepta_novedades"))
    if p.acepto_terminos_en is None or p.version_terminos != opciones.VERSION_TERMINOS:
        p.acepto_terminos_en, p.version_terminos = _ahora(), opciones.VERSION_TERMINOS
    p.actualizado_en = _ahora()
    u.nombre = nombre_completo(nombres, apellidos)  # `nombre` es lo que ven la comunidad, el foro y el panel de administración
    db.commit()
    return p
