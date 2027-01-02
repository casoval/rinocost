import unittest
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Apu, ApuLinea, Proyecto
from app.services import apu as apu_srv, recursos_proyecto


class TestRecursosLista(unittest.TestCase):
    def setUp(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        self.db = Session(motor)
        self.p = Proyecto(nombre="P")
        self.db.add(self.p)
        self.db.flush()
        apu = Apu(proyecto_id=self.p.id, nombre="A")
        apu.lineas = [ApuLinea(tipo="material", descripcion=n, unidad=u, cantidad=c, precio_unitario=pr)
                      for n, u, c, pr in (("Cemento", "kg", 100, 1), ("Cemento IP-30", "bolsa", 2, 60))]
        self.db.add(apu)
        self.db.commit()
        self.apu = apu
        self.claves = [apu_srv.clave_recurso("material", l.descripcion) for l in apu.lineas]

    def test_unificar_convierte_y_conserva_el_importe(self):
        recursos_proyecto.editar(self.db, self.p, self.claves, nombre="Cemento", unidad="kg",
                                 precio_de=self.claves[0], factores={self.claves[1]: "50"})
        l = self.apu.lineas[1]
        self.assertEqual((l.descripcion, Decimal(l.cantidad), Decimal(l.precio_unitario)), ("Cemento", 100, 1))

    def test_no_renombra_encima_de_otro_sin_unificar(self):
        with self.assertRaises(ValueError):
            recursos_proyecto.editar(self.db, self.p, self.claves[1:], nombre="cemento")

    def test_quitar(self):
        recursos_proyecto.editar(self.db, self.p, self.claves[1:], quitar=True)
        self.assertEqual(len(self.apu.lineas), 1)

    def test_la_unidad_queda_como_se_escribe(self):
        recursos_proyecto.editar(self.db, self.p, self.claves[:1], unidad="pza")
        self.assertEqual(self.apu.lineas[0].unidad, "pza")
