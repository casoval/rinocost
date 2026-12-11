"""Asigna a una cuenta los datos que existían ANTES de las cuentas (los que no tienen dueño).

    python -m app.auth.adoptar correo@ejemplo.com

Mientras no se asignen, nadie los ve (ver db/alcance.py). Se puede ejecutar varias veces: solo toca filas sin dueño.
De las unidades solo se asignan las que agregó la persona; las predefinidas siguen siendo de todos.
Si la cuenta ya tiene algo que choca con lo que se va a asignar (por ejemplo, ya tiene sus datos de empresa o un perfil con el mismo
nombre), esa tabla se omite y se informa: no se mezcla ni se pisa nada.
"""
import argparse
import sys

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.session import SessionLocal
from . import servicio

# tabla -> condición extra para considerar una fila «sin dueño y asignable»
TABLAS = {
    "proyecto": "", "biblioteca": "", "perfil_costos": "", "perfil_empresa": "", "diseno_guardado": "",
    "confirmacion": "", "equivalencia_recurso": "", "equivalencia": "",
    "unidad": " AND NOT predefinida",  # NOT sirve en SQLite y PostgreSQL; «= 0» falla en PostgreSQL (la columna es booleana)
}


def contar_huerfanos(db: Session) -> dict[str, int]:
    """Cuántas filas sin dueño hay por tabla (solo las que tienen alguna)."""
    n = {t: db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE usuario_id IS NULL{extra}")).scalar_one() for t, extra in TABLAS.items()}
    return {t: c for t, c in n.items() if c}


def adoptar(db: Session, usuario_id: int) -> tuple[dict[str, int], list[str]]:
    """Devuelve (filas asignadas por tabla, tablas omitidas por chocar con algo que la cuenta ya tiene)."""
    hechas: dict[str, int] = {}
    omitidas: list[str] = []
    for tabla, extra in TABLAS.items():
        try:
            with db.begin_nested():
                r = db.execute(text(f"UPDATE {tabla} SET usuario_id = :u WHERE usuario_id IS NULL{extra}"), {"u": usuario_id})
            if r.rowcount:
                hechas[tabla] = r.rowcount
        except IntegrityError:
            omitidas.append(tabla)
    db.commit()
    return hechas, omitidas


def informar(hechas: dict[str, int], omitidas: list[str]) -> None:
    if hechas:
        print("Asignado: " + ", ".join(f"{t} ({n})" for t, n in hechas.items()) + ".")
    else:
        print("No había datos sin dueño que asignar.")
    for t in omitidas:
        print(f"Omitido «{t}»: la cuenta ya tiene algo igual. Revísalo a mano.", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("correo")
    args = ap.parse_args(argv)
    from ..db.init_db import migrar
    migrar()
    from sqlalchemy import select
    from ..db.models import Usuario
    with SessionLocal() as db:
        u = db.scalar(select(Usuario).where(Usuario.correo == servicio.normalizar_correo(args.correo)))
        if u is None:
            print("No existe una cuenta con ese correo.", file=sys.stderr)
            return 1
        informar(*adoptar(db, u.id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
