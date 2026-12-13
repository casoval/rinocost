import unittest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Apu, ApuLinea


class FechaPrecio(unittest.TestCase):
    def test_solo_cambia_con_el_precio(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            l = ApuLinea(tipo="material", descripcion="Cemento", unidad="kg", precio_unitario=1, fecha_precio=date(2026, 1, 1))
            db.add(Apu(nombre="x", nombre_normalizado="x", unidad="m3", unidad_normalizada="m3", lineas=[l]))
            db.commit()
            l.cantidad = 2
            db.commit()
            self.assertEqual(l.fecha_precio, date(2026, 1, 1))
            l.precio_unitario = 3
            db.commit()
            self.assertEqual(l.fecha_precio, date.today())
