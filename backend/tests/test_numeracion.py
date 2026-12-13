import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.services import proyectos as srv


class Numeracion(unittest.TestCase):
    def test_estandar_y_configurada(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            p = srv.crear_vacio(db, "P")
            for nombre in ("A", "B"):
                srv.crear_item(db, srv.crear_modulo(db, p, nombre).id, "x", "m2")
            db.expire_all()
            o = srv.a_proyecto_out(p)
            self.assertEqual([(m.codigo, m.items[0].etiqueta) for m in o.modulos], [("M01", "1"), ("M02", "2")])
            srv.mover_modulo(db, p.modulos[1].id, "arriba")
            db.expire_all()
            self.assertEqual([(m.codigo, m.nombre) for m in srv.a_proyecto_out(p).modulos], [("M01", "B"), ("M02", "A")])
            p.numeracion = {"modulo": "Mod-01", "items": "por_modulo"}
            o = srv.a_proyecto_out(p)
            self.assertEqual([(m.codigo, m.items[0].etiqueta) for m in o.modulos], [("Mod-01", "1.1"), ("Mod-02", "2.1")])
