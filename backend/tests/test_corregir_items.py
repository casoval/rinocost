import unittest
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.services import proyectos as srv


class CorregirYCodigo(unittest.TestCase):
    def test_corregir_restaurar_y_codigo(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            p = srv.crear_vacio(db, "Prueba")
            m = srv.crear_modulo(db, p, "General")
            it = srv.crear_item(db, m.id, "Excavacion", "m3", "12,50")
            with self.assertRaises(ValueError):
                srv.fijar_codigo(db, it.id, "003")  # propuesta física
            srv.editar_datos(db, p, {"modalidad": "virtual", "cuce": "26-1"})
            self.assertEqual(srv.fijar_codigo(db, it.id, "003").codigo, "003")
            it.bloqueado = True
            db.commit()
            srv.corregir_item(db, it.id, {"cantidad": "20"})
            srv.corregir_item(db, it.id, {"descripcion": "Excavación"})
            srv.restaurar_item(db, it.id, "cantidad")
            self.assertEqual((it.descripcion, it.cantidad), ("Excavación", Decimal("12.5")))
            srv.restaurar_item(db, it.id)
            self.assertEqual((it.descripcion, it.cantidad, it.original), ("Excavacion", Decimal("12.5"), None))
