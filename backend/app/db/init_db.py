"""Crea (o reinicia) las tablas.   python -m app.db.init_db [--reset]"""
import argparse

from sqlalchemy import inspect, select, text

from . import models
from .base import Base
from .session import DATABASE_URL, SessionLocal, engine

DEPARTAMENTOS = ["La Paz", "Cochabamba", "Santa Cruz", "Oruro", "Potosí", "Chuquisaca", "Tarija", "Beni", "Pando"]


def _agregar_columnas_faltantes() -> None:
    """Agrega columnas nuevas a tablas que ya existen (create_all no lo hace), para no perder los proyectos."""
    insp = inspect(engine)
    nuevas = {
        "proyecto": [("modelo_costos", "JSON"), ("ubicacion", "VARCHAR(200)"), ("notas", "TEXT"), ("es_plantilla", "BOOLEAN DEFAULT FALSE"),
                     ("precio_referencial", "NUMERIC(18, 2)")],
        "apu": [("grupo_id", "INTEGER")],
        "biblioteca": [("prioridad", "INTEGER DEFAULT 100")],
        "recurso": [("precio_referencia", "NUMERIC(18, 4)")],
        "apu_linea": [("confianza", "VARCHAR(12)"), ("estimacion", "TEXT"), ("valores_base", "TEXT")],
    }
    with engine.begin() as con:
        for tabla, columnas in nuevas.items():
            if not insp.has_table(tabla):
                continue
            existentes = {c["name"] for c in insp.get_columns(tabla)}
            for nombre, tipo in columnas:
                if nombre not in existentes:
                    con.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}"))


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
    equivalencias_nuevas = not inspect(engine).has_table("equivalencia_recurso")
    Base.metadata.create_all(engine)
    _agregar_columnas_faltantes()
    reparar_datos()
    from ..services import equivalencias, unidades
    with SessionLocal() as db:
        unidades.sembrar(db)
        if equivalencias_nuevas:  # se siembran una sola vez: si las borras, no vuelven
            equivalencias.sembrar(db)


def reiniciar() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from ..services import equivalencias
    with SessionLocal() as db:
        equivalencias.sembrar(db)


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
