"""Frases de «de dónde viene» la cantidad y el precio de una línea (tooltips)."""
import unittest
from decimal import Decimal as D
from types import SimpleNamespace as NS

from app.services import origen


def _l(**kw):
    base = dict(cantidad=D("2"), precio_unitario=D("10"), origen_rendimiento="biblioteca", origen_dato="ambos", confianza="exacta",
                estimacion=None, fuente=None, recurso=None)
    base.update(kw)
    return NS(**base)


class TestOrigen(unittest.TestCase):
    def test_cantidad_pendiente(self):
        self.assertIn("Sin dato", origen.origen_cantidad(_l(cantidad=None)))

    def test_cantidad_del_apu_de_la_biblioteca(self):
        self.assertIn("«MESON»", origen.origen_cantidad(_l(), "MESON"))

    def test_cantidad_tomada_de_otro_apu_cita_la_nota(self):
        t = origen.origen_cantidad(_l(origen_rendimiento="similar", fuente="Especificaciones, p. 3 · Cantidad tomada del APU «X» de tu biblioteca: es una suposición, revísala."))
        self.assertTrue(t.startswith("Cantidad tomada del APU «X»"))

    def test_cantidad_estimada_y_manual(self):
        est = '{"cantidad": {"clase": "estimada", "nota": "Mediana de 3 APU"}}'
        self.assertIn("Mediana de 3 APU", origen.origen_cantidad(_l(estimacion=est)))
        self.assertIn("escribiste", origen.origen_cantidad(_l(origen_rendimiento="manual")))

    def test_precio_de_la_persona(self):
        self.assertIn("escribiste", origen.origen_precio(_l(confianza=None)))

    def test_precio_de_la_biblioteca_con_sus_notas(self):
        t = origen.origen_precio(_l(confianza="supuesta", recurso=NS(nombre="ESPECIALISTA", biblioteca_id=None),
                                    fuente="Especificaciones, p. 2 · «Plomero» se tomó como «ESPECIALISTA» (nombre más completo)."))
        self.assertIn("«ESPECIALISTA» de tu biblioteca", t)
        self.assertIn("nombre más completo", t)
        self.assertNotIn("Especificaciones", t)

    def test_precio_sin_dato_y_estimado(self):
        self.assertIn("Sin precio", origen.origen_precio(_l(precio_unitario=None)))
        est = '{"precio": {"clase": "estimada", "nota": "Mediana de 4 líneas"}}'
        self.assertIn("Mediana de 4 líneas", origen.origen_precio(_l(estimacion=est, confianza="estimada")))


if __name__ == "__main__":
    unittest.main()
