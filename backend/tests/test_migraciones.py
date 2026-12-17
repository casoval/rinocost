"""Pruebas de las migraciones de Alembic (backend/alembic).

Usan archivos SQLite temporales con las claves foráneas ACTIVAS, igual que la app.
Lo que protegen:
  * una base nueva queda IDÉNTICA a lo que dicen los modelos (si cambias models.py y olvidas crear la migración,
    la primera prueba falla: ejecuta `alembic revision --autogenerate -m "…"`);
  * una base creada antes de Alembic se completa sin perder datos;
  * una migración que reconstruye una tabla (SQLite lo hace al modificar columnas) no borra en cascada las tablas hijas.
"""
import re
import tempfile
import textwrap
import unittest
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text

from app.db import models  # noqa: F401  (registra las tablas)
from app.db.base import Base
from app.db.init_db import _config_alembic, migrar


def _motor(ruta: Path):
    eng = create_engine(f"sqlite:///{ruta}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _r):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


def _diferencias(eng) -> list:
    with eng.connect() as con:
        mc = MigrationContext.configure(con, opts={"compare_type": True})
        return compare_metadata(mc, Base.metadata)


def _cabeza() -> str:
    return ScriptDirectory.from_config(_config_alembic()).get_current_head()


def _version(eng) -> str:
    with eng.connect() as con:
        return con.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


class MigracionesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.eng = _motor(self.dir / "prueba.db")

    def tearDown(self):
        self.eng.dispose()
        self._tmp.cleanup()

    def _datos_de_ejemplo(self):
        with self.eng.begin() as con:
            con.execute(text("INSERT INTO proyecto (id, nombre, modo_recursos, creado_en) VALUES (1, 'Casa', 'hibrido', '2026-01-01')"))
            con.execute(text("INSERT INTO modulo (id, proyecto_id, codigo, nombre, orden) VALUES (1, 1, 'M01', 'Obra gruesa', 1)"))
            con.execute(text(
                "INSERT INTO item (id, modulo_id, numero, orden, descripcion, descripcion_original, unidad, unidad_normalizada,"
                " cantidad_texto, pagina, bloqueado, origen, modo_precio, vinculo_confirmado)"
                " VALUES (1, 1, 1, 1, 'Excavación', 'Excavación', 'm3', 'm3', '12.5', 1, 0, 'manual', 'pendiente', 0)"))

    @staticmethod
    def _quitar_fk_de_apu_a_grupo(con) -> None:
        """Deja `apu` como en una base antigua, donde grupo_id se agregó con ALTER TABLE y no tiene clave foránea
        (procedimiento oficial de SQLite para reconstruir una tabla)."""
        sql = con.exec_driver_sql("SELECT sql FROM sqlite_master WHERE type='table' AND name='apu'").scalar_one()
        indices = [r[0] for r in con.exec_driver_sql("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='apu' AND sql IS NOT NULL")]
        sin_fk, n = re.subn(r",\s*CONSTRAINT fk_apu_grupo_id_grupo_apu FOREIGN KEY\(grupo_id\) REFERENCES grupo_apu \(id\) ON DELETE SET NULL", "", sql)
        assert n == 1, sql
        con.exec_driver_sql(sin_fk.replace("CREATE TABLE apu ", "CREATE TABLE apu_nueva ", 1))
        con.exec_driver_sql("INSERT INTO apu_nueva SELECT * FROM apu")
        con.exec_driver_sql("DROP TABLE apu")
        con.exec_driver_sql("ALTER TABLE apu_nueva RENAME TO apu")
        for ix in indices:
            con.exec_driver_sql(ix)

    def _conteos(self) -> dict:
        with self.eng.connect() as con:
            return {t: con.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one() for t in ("proyecto", "modulo", "item")}

    # ---------------------------------------------------------------------------------------------------------------

    def test_base_nueva_queda_identica_a_los_modelos(self):
        migrar(self.eng)
        self.assertEqual(_version(self.eng), _cabeza())
        tablas = set(inspect(self.eng).get_table_names())
        self.assertEqual(tablas, set(Base.metadata.tables) | {"alembic_version"})
        self.assertEqual(_diferencias(self.eng), [],
                         "models.py cambió sin su migración: ejecuta  alembic revision --autogenerate -m \"…\"")

    def test_migrar_varias_veces_no_cambia_nada(self):
        migrar(self.eng)
        self._datos_de_ejemplo()
        migrar(self.eng)
        migrar(self.eng)
        self.assertEqual(self._conteos(), {"proyecto": 1, "modulo": 1, "item": 1})
        self.assertEqual(_version(self.eng), _cabeza())

    def test_base_anterior_a_alembic_se_completa_sin_perder_datos(self):
        # Una base como las de antes: sin alembic_version, sin las columnas «tardías», sin una tabla y con UNIQUE sin nombre.
        Base.metadata.create_all(self.eng)
        self._datos_de_ejemplo()
        with self.eng.begin() as con:
            con.execute(text("PRAGMA foreign_keys=OFF"))
        with self.eng.connect() as con:
            for tabla, columna in [("proyecto", "precio_referencial"), ("proyecto", "modelo_costos"), ("proyecto", "ubicacion"),
                                   ("proyecto", "notas"), ("recurso", "precio_referencia"), ("apu_linea", "confianza"),
                                   ("apu_linea", "estimacion"), ("apu_linea", "valores_base"), ("biblioteca", "prioridad")]:
                con.exec_driver_sql(f"ALTER TABLE {tabla} DROP COLUMN {columna}")
            con.exec_driver_sql("DROP TABLE vinculo_bim")  # una base de antes de Alembic no tiene las tablas BIM (migraciones 0003 a 0005)
            con.exec_driver_sql("DROP TABLE elemento_bim")
            con.exec_driver_sql("DROP TABLE modelo_bim")
            con.exec_driver_sql("DROP TABLE pregunta_omitida")
            con.exec_driver_sql("DROP TABLE perfil_costos")
            con.exec_driver_sql("CREATE TABLE perfil_costos (id INTEGER NOT NULL, nombre VARCHAR(120) NOT NULL, descripcion TEXT,"
                                " definicion JSON NOT NULL, creado_en DATETIME NOT NULL, PRIMARY KEY (id), UNIQUE (nombre))")
            con.exec_driver_sql("INSERT INTO perfil_costos (nombre, definicion, creado_en) VALUES ('Mi perfil', '{}', '2026-01-01')")
            self._quitar_fk_de_apu_a_grupo(con)
            con.commit()
        self.assertNotIn("alembic_version", inspect(self.eng).get_table_names())

        migrar(self.eng)

        self.assertEqual(_version(self.eng), _cabeza())
        self.assertEqual(self._conteos(), {"proyecto": 1, "modulo": 1, "item": 1})
        with self.eng.connect() as con:
            self.assertEqual(con.execute(text("SELECT nombre FROM perfil_costos")).scalars().all(), ["Mi perfil"])
            self.assertEqual(con.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
            self.assertEqual(con.execute(text("PRAGMA foreign_keys")).scalar_one(), 1, "debe quedar activada otra vez")
        self.assertEqual(_diferencias(self.eng), [])
        fks = inspect(self.eng).get_foreign_keys("apu")
        self.assertTrue(any(f["referred_table"] == "grupo_apu" for f in fks), "apu.grupo_id debe recuperar su clave foránea")

    def test_una_migracion_que_reconstruye_una_tabla_no_borra_las_hijas(self):
        migrar(self.eng)
        self._datos_de_ejemplo()
        extra = self.dir / "extra"
        extra.mkdir()
        (extra / "0099_ejemplo.py").write_text(textwrap.dedent('''
            from alembic import op
            import sqlalchemy as sa

            revision = "0099"
            down_revision = "@CABEZA@"
            branch_labels = None
            depends_on = None


            def upgrade():
                # En SQLite cambiar el tipo de una columna reconstruye la tabla «proyecto» (padre de módulos e ítems).
                with op.batch_alter_table("proyecto") as b:
                    b.alter_column("nombre", existing_type=sa.String(length=200), type_=sa.String(length=300), existing_nullable=False)


            def downgrade():
                pass
        ''').replace("@CABEZA@", _cabeza()), encoding="utf-8")  # cuelga de la última revisión real, sea cual sea
        cfg = _config_alembic()
        cfg.set_main_option("version_locations", f"{cfg.get_main_option('script_location')}/versions{__import__('os').pathsep}{extra}")
        with self.eng.connect() as con:
            cfg.attributes["connection"] = con
            command.upgrade(cfg, "0099")
            con.commit()

        self.assertEqual(_version(self.eng), "0099")
        self.assertEqual(self._conteos(), {"proyecto": 1, "modulo": 1, "item": 1},
                         "la reconstrucción de la tabla borró en cascada sus tablas hijas")

    def test_el_esquema_base_no_se_puede_deshacer(self):
        migrar(self.eng)
        cfg = _config_alembic()
        with self.eng.connect() as con:
            cfg.attributes["connection"] = con
            with self.assertRaises(NotImplementedError):
                command.downgrade(cfg, "base")

    def test_repara_columnas_de_una_base_anterior_a_alembic(self):
        migrar(self.eng)
        self._datos_de_ejemplo()
        cfg = _config_alembic()
        with self.eng.connect() as con:  # como las dejaba la app de antes: admiten vacíos y sin índice
            con.exec_driver_sql("DROP INDEX ix_proyecto_es_plantilla")
            for tabla, columna, tipo in [("proyecto", "es_plantilla", "BOOLEAN DEFAULT FALSE"), ("biblioteca", "prioridad", "INTEGER DEFAULT 100")]:
                con.exec_driver_sql(f"ALTER TABLE {tabla} DROP COLUMN {columna}")
                con.exec_driver_sql(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}")
            con.exec_driver_sql("UPDATE proyecto SET es_plantilla = NULL")
            con.exec_driver_sql("UPDATE alembic_version SET version_num = '0030'")
            con.commit()

        migrar(self.eng)

        self.assertEqual(_diferencias(self.eng), [])
        self.assertEqual(self._conteos(), {"proyecto": 1, "modulo": 1, "item": 1})
        with self.eng.connect() as con:
            self.assertEqual(con.execute(text("SELECT es_plantilla FROM proyecto")).scalar_one(), 0)

    def test_hay_una_sola_cabeza(self):
        """Dos migraciones creadas en paralelo dejan dos «cabezas» y alembic upgrade head falla."""
        self.assertEqual(len(ScriptDirectory.from_config(_config_alembic()).get_heads()), 1)


if __name__ == "__main__":
    unittest.main()
