import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.services import editor_biblioteca as ed
from app.services import llevar
from app.services import proyectos as srv


class Correlativos(unittest.TestCase):
    def test_patron_y_guardar_desde_proyecto(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            b = ed.crear_biblioteca(db, "B")
            self.assertIsNone(ed.crear_apu(db, b, "Sin patrón").codigo)
            ed.crear_apu(db, b, "Uno", codigo="cod-0001")
            self.assertEqual(ed.crear_apu(db, b, "Dos").codigo, "cod-0002")
            p = srv.crear_vacio(db, "P")
            m = srv.crear_modulo(db, p, "M")
            it = srv.crear_item(db, m.id, "Excavación", "m3")
            llevar.aplicar(db, p, b, {it.id: "crear"}, {})
            self.assertEqual(llevar.revisar(p, b, [it.id])["items"][0]["estado"], "existe")
            self.assertEqual(it.codigo_interno, "cod-0003")
