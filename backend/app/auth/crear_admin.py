"""Crea (o promueve a) una cuenta de administrador.   python -m app.auth.crear_admin correo@ejemplo.com "Nombre"

Los administradores se crean SOLO por aquí (nunca desde la web). La contraseña se pide sin mostrarla y debe tener 10 o más caracteres.
Si el correo ya tiene cuenta, la promueve a administrador y NO cambia su contraseña.
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from ..db.init_db import migrar
from ..db.models import Usuario
from ..db.session import SessionLocal
from . import adoptar, servicio

CLAVE_MIN_ADMIN = 10


def _ofrecer_datos_previos(db, usuario_id: int, sin_preguntar: bool) -> None:
    """Si hay datos de antes de las cuentas (sin dueño), ofrece asignarlos a esta cuenta: mientras no tengan dueño, nadie los ve."""
    pendientes = adoptar.contar_huerfanos(db)
    if not pendientes:
        return
    print("Hay datos de antes de las cuentas, que nadie ve todavía: " + ", ".join(f"{t} ({n})" for t, n in pendientes.items()) + ".")
    if sin_preguntar or input("¿Asignarlos a esta cuenta? [s/N] ").strip().lower() in ("s", "si", "sí", "y", "yes"):
        adoptar.informar(*adoptar.adoptar(db, usuario_id))
    else:
        print("No se asignaron. Puedes hacerlo luego con:  python -m app.auth.adoptar correo@ejemplo.com")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("correo")
    ap.add_argument("nombre", nargs="?", default="Administrador")
    ap.add_argument("--adoptar", action="store_true", help="asigna a esta cuenta los datos que existían antes de las cuentas, sin preguntar")
    args = ap.parse_args(argv)
    migrar()
    with SessionLocal() as db:
        try:
            correo = servicio.normalizar_correo(args.correo)
        except servicio.ErrorCuenta as e:
            print(e.mensaje, file=sys.stderr)
            return 1
        existente = db.scalar(select(Usuario).where(Usuario.correo == correo))
        if existente is not None:
            existente.rol, existente.activo = "admin", True
            db.commit()
            print(f"{correo} ahora es administrador (su contraseña no cambió).")
            _ofrecer_datos_previos(db, existente.id, args.adoptar)
            return 0
        clave = getpass.getpass("Contraseña (mínimo 10 caracteres): ")
        if len(clave) < CLAVE_MIN_ADMIN:
            print(f"Para un administrador la contraseña debe tener al menos {CLAVE_MIN_ADMIN} caracteres.", file=sys.stderr)
            return 1
        if clave != getpass.getpass("Repítela: "):
            print("No coinciden.", file=sys.stderr)
            return 1
        try:
            nuevo = servicio.crear_usuario(db, correo, args.nombre, clave, rol="admin", verificado=True)
        except servicio.ErrorCuenta as e:
            print(e.mensaje, file=sys.stderr)
            return 1
        print(f"Administrador creado: {correo}")
        _ofrecer_datos_previos(db, nuevo.id, args.adoptar)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
