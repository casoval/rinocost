"""Configuración de la persona: datos de la empresa (con logo) y diseños de formularios guardados."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Optional

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import DisenoGuardado, PerfilEmpresa
from ..exportadores.diseno import PREDEFINIDOS, DisenoDef, predefinido

MAX_LOGO_BYTES = 1_000_000
MAX_LOGO_LADO = 4000  # px
TIPOS_LOGO = {"PNG": "image/png", "JPEG": "image/jpeg"}
CAMPOS_TEXTO = ("nombre", "nit", "direccion", "ciudad", "correo", "sitio_web", "eslogan", "representante", "cargo",
                "registro_profesional")
MAX_TELEFONOS = 8


# ---- datos de la empresa -------------------------------------------------------------------------------------

def obtener_empresa(db: Session) -> PerfilEmpresa:
    """Los datos de la empresa de esta persona (una fila por persona); se crea vacía la primera vez."""
    p = db.scalar(select(PerfilEmpresa).order_by(PerfilEmpresa.id).limit(1))  # con sesión de una persona, solo ve la suya
    if p is None:
        p = PerfilEmpresa(telefonos=[])
        db.add(p)
        db.commit()
    return p


def actualizar_empresa(db: Session, datos: dict) -> PerfilEmpresa:
    p = obtener_empresa(db)
    for campo in CAMPOS_TEXTO:
        if campo in datos and datos[campo] is not None:
            setattr(p, campo, str(datos[campo]).strip())
    if datos.get("telefonos") is not None:
        tels = [str(t).strip()[:40] for t in datos["telefonos"] if str(t).strip()]
        p.telefonos = tels[:MAX_TELEFONOS]
    p.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return p


def guardar_logo(db: Session, contenido: bytes) -> PerfilEmpresa:
    """Guarda el logo (PNG o JPG). Se comprueba el CONTENIDO, no el nombre ni el tipo que diga quien lo sube."""
    if not contenido:
        raise ValueError("El archivo está vacío.")
    if len(contenido) > MAX_LOGO_BYTES:
        raise ValueError(f"El logo pesa {len(contenido) / 1_000_000:.1f} MB; el máximo es {MAX_LOGO_BYTES // 1_000_000} MB.")
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(contenido)) as img:
            formato, (ancho, alto) = img.format, img.size
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise ValueError("El archivo no es una imagen válida. Usa un logo en PNG o JPG.") from e
    if formato not in TIPOS_LOGO:
        raise ValueError("El logo debe ser PNG o JPG.")
    if max(ancho, alto) > MAX_LOGO_LADO:
        raise ValueError(f"El logo mide {ancho}×{alto} px; el máximo es {MAX_LOGO_LADO} px por lado.")
    p = obtener_empresa(db)
    p.logo, p.logo_tipo, p.actualizado_en = contenido, TIPOS_LOGO[formato], datetime.now(timezone.utc)
    db.commit()
    return p


def quitar_logo(db: Session) -> PerfilEmpresa:
    p = obtener_empresa(db)
    p.logo = p.logo_tipo = None
    p.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return p


def empresa_para_exportar(db: Session) -> dict:
    """Los datos de la empresa como los reciben los exportadores (con el logo en bytes)."""
    p = obtener_empresa(db)
    return {**empresa_a_dict(p), "logo": p.logo}


def empresa_a_dict(p: PerfilEmpresa) -> dict:
    return {**{c: getattr(p, c) or "" for c in CAMPOS_TEXTO}, "telefonos": list(p.telefonos or []), "tiene_logo": p.logo is not None}


# ---- diseños de formularios ------------------------------------------------------------------------------------

def _validar(definicion: dict) -> DisenoDef:
    try:
        return DisenoDef.model_validate(definicion)
    except ValidationError as e:
        primero = e.errors()[0]
        donde = ".".join(str(x) for x in primero["loc"])
        raise ValueError(f"El diseño no es válido ({donde}): {primero['msg']}.") from e


def listar_disenos(db: Session) -> list[dict]:
    """Predefinidos + los guardados por la persona, cada uno con su `clave` (predefinido:<codigo> | propio:<id>)."""
    out = [{"clave": f"predefinido:{c}", "nombre": n, "descripcion": d, "propio": False, "id": None,
            "definicion": dis.model_dump()} for c, (n, d, dis) in PREDEFINIDOS.items()]
    for g in db.scalars(select(DisenoGuardado).order_by(DisenoGuardado.nombre)).all():
        out.append({"clave": f"propio:{g.id}", "nombre": g.nombre, "descripcion": "", "propio": True, "id": g.id,
                    "definicion": _validar(g.definicion).model_dump()})
    return out


def resolver_diseno(db: Session, clave: Optional[str]) -> DisenoDef:
    """'predefinido:clasico' | 'propio:3' | None (= clásico). Lanza LookupError si no existe."""
    if not clave:
        return predefinido("clasico")
    tipo, _, valor = clave.partition(":")
    if tipo == "predefinido":
        try:
            return predefinido(valor)
        except KeyError as e:
            raise LookupError(str(e).strip("'\"")) from e
    if tipo == "propio" and valor.isdigit():
        g = db.get(DisenoGuardado, int(valor))
        if g is None:
            raise LookupError("Ese diseño ya no existe.")
        return _validar(g.definicion)
    raise LookupError(f"Diseño desconocido: «{clave}».")


def guardar_diseno(db: Session, nombre: str, definicion: dict, diseno_id: Optional[int] = None) -> DisenoGuardado:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError("El diseño necesita un nombre.")
    if len(nombre) > 120:
        raise ValueError("El nombre del diseño es demasiado largo (máximo 120 letras).")
    d = _validar(definicion)
    if nombre.lower() in {n.lower() for n, _, _ in PREDEFINIDOS.values()}:
        raise ValueError(f"«{nombre}» es el nombre de un diseño de la app; elige otro.")
    repetido = db.scalar(select(DisenoGuardado).where(DisenoGuardado.nombre == nombre))
    if repetido is not None and repetido.id != diseno_id:
        raise ValueError(f"Ya tienes un diseño llamado «{nombre}».")
    g = db.get(DisenoGuardado, diseno_id) if diseno_id is not None else None
    if diseno_id is not None and g is None:
        raise LookupError("Ese diseño ya no existe.")
    if g is None:
        g = DisenoGuardado(nombre=nombre, definicion=d.model_dump())
        db.add(g)
    g.nombre, g.definicion = nombre, d.model_dump()
    db.commit()
    return g


def borrar_diseno(db: Session, diseno_id: int) -> None:
    g = db.get(DisenoGuardado, diseno_id)
    if g is None:
        raise LookupError("Ese diseño ya no existe.")
    db.delete(g)
    db.commit()
