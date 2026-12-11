"""Pone la base al día con las migraciones de Alembic (o la reinicia).   python -m app.db.init_db [--reset]

El esquema ya NO se crea con create_all: lo manejan las migraciones de backend/alembic/versions.
Para cambiar una tabla: edita models.py y ejecuta, desde backend/,   alembic revision --autogenerate -m "qué cambia"
"""
import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine

from . import models
from .base import Base
from .session import DATABASE_URL, SessionLocal, engine

DEPARTAMENTOS = ["La Paz", "Cochabamba", "Santa Cruz", "Oruro", "Potosí", "Chuquisaca", "Tarija", "Beni", "Pando"]


RAIZ_BACKEND = Path(__file__).resolve().parents[2]  # la carpeta backend/


def _config_alembic() -> Config:
    cfg = Config(str(RAIZ_BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ_BACKEND / "alembic"))  # absoluta: no depende de dónde se ejecute
    return cfg


def migrar(eng: Engine | None = None) -> None:
    """Aplica todas las migraciones pendientes (`alembic upgrade head`). Sirve igual para:
    una base nueva (la crea), una base creada antes de Alembic (la completa sin tocar sus datos) y una base ya al día (no hace nada).
    Con `eng` se migra otra base (las pruebas); sin él, la de la app."""
    eng = eng or engine
    cfg = _config_alembic()
    with eng.connect() as con:
        cfg.attributes["connection"] = con
        command.upgrade(cfg, "head")
        con.commit()


# Bibliotecas en las que NINGÚN recurso tiene precio de referencia: así quedaron las importadas desde Excel antes de que
# el precio se guardara en el recurso. El precio que se les pone es el más repetido entre sus líneas (ver services/bibliotecas).
_PRECIOS_PARA_REPARAR = """
SELECT r.id, l.precio_unitario, COUNT(*) AS veces
FROM recurso r
JOIN apu_linea l ON l.recurso_id = r.id
JOIN apu a ON a.id = l.apu_id AND a.biblioteca_id = r.biblioteca_id
WHERE l.precio_unitario IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM recurso x WHERE x.biblioteca_id = r.biblioteca_id AND x.precio_referencia IS NOT NULL)
GROUP BY r.id, l.precio_unitario
ORDER BY r.id, veces DESC, MIN(l.id)
"""


def reparar_datos() -> None:
    """Repara datos de versiones anteriores. Solo rellena lo que está VACÍO; nunca cambia un valor ya puesto.
    - Mano de obra y equipo sin unidad quedan en «Hr».
    - Bibliotecas importadas sin precio de referencia en sus recursos lo reciben de sus líneas."""
    insp = inspect(engine)
    if not all(insp.has_table(t) for t in ("recurso", "apu_linea", "apu")):
        return
    with engine.begin() as con:
        for tabla in ("apu_linea", "recurso"):
            con.execute(text(f"UPDATE {tabla} SET unidad = 'Hr' WHERE tipo IN ('mano_obra', 'equipo') AND (unidad IS NULL OR unidad = '')"))
        elegidos: dict[int, object] = {}
        for recurso_id, precio, _veces in con.execute(text(_PRECIOS_PARA_REPARAR)):
            elegidos.setdefault(recurso_id, precio)  # la primera fila de cada recurso es la del precio más repetido
        for recurso_id, precio in elegidos.items():
            con.execute(text("UPDATE recurso SET precio_referencia = :p WHERE id = :i"), {"p": precio, "i": recurso_id})


def crear() -> None:
    migrar()
    reparar_datos()
    from ..services import unidades
    with SessionLocal() as db:
        unidades.sembrar(db)  # las predefinidas son de todos; las equivalencias iniciales se siembran al crear cada cuenta
        from ..planes import servicio as planes
        planes.sembrar(db)  # planes de ejemplo y ajustes: solo agrega lo que falta
        from ..ia import semillas as ia_semillas
        ia_semillas.sembrar(db)  # ajustes y modelos de IA (apagados hasta que el administrador los verifique)


def reiniciar() -> None:
    """BORRA todo (incluido el control de versiones de Alembic) y vuelve a crear la base con las migraciones."""
    Base.metadata.drop_all(engine)
    with engine.begin() as con:
        con.execute(text("DROP TABLE IF EXISTS alembic_version"))
    migrar()


def sembrar_regiones() -> None:
    with SessionLocal() as db:
        if db.scalars(select(models.Region).limit(1)).first():
            return
        pais = models.Region(nombre="Bolivia", tipo="pais")
        db.add(pais)
        db.flush()
        db.add_all(models.Region(nombre=d, tipo="departamento", padre_id=pais.id) for d in DEPARTAMENTOS)
        db.commit()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="BORRA todo y vuelve a crear las tablas")
    args = ap.parse_args()
    reiniciar() if args.reset else crear()
    sembrar_regiones()
    print(("Base reiniciada: " if args.reset else "Base lista: ") + DATABASE_URL)


if __name__ == "__main__":
    main()
