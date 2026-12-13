import unittest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.services import editor_biblioteca as ed
from app.services import proyectos as srv


class CodigoGrupoFechas(unittest.TestCase):
    def test_biblioteca_y_sicoes(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            b = ed.crear_biblioteca(db, "B")
            r = ed.crear_recurso(db, b, "material", "Cemento", "kg", "1", fecha=date(2026, 3, 1))
            ed.actualizar_recurso(db, r, extra={"codigo": "C-1", "grupo": "Aglomerantes"})
            self.assertEqual((r.codigo, r.fecha_cotizacion), ("C-1", date(2026, 3, 1)))
            ed.actualizar_recurso(db, r, precio="2", cambiar_precio=True)
            self.assertEqual(r.fecha_cotizacion, date.today())
            p = srv.crear_vacio(db, "P")
            srv.editar_datos(db, p, {"modalidad": "virtual"})
            m = srv.crear_modulo(db, p, "M")
            it = srv.crear_item(db, m.id, "Item", "m3", codigo="003")
            self.assertEqual(it.codigo, "003")
            self.assertEqual(srv.editar_item(db, it.id, {"codigo": "004"}).codigo, "004")
