import unittest
from types import SimpleNamespace as N
from app.services import reajuste

def proyecto():
    l = N(tipo="material", descripcion="Cemento", unidad="kg", cantidad=350, precio_unitario="1.20")
    it = N(id=1, numero=1, descripcion="Hormigón", cantidad=250, precio_unitario="900", apu=N(lineas=[l]))
    return N(modulos=[N(items=[it])])

class Reajuste(unittest.TestCase):
    def datos(self, plazo):
        k = reajuste.apu_srv.clave_recurso("material", "Cemento")
        return {"plazo": plazo, "saldos": {"1": "100"}, "precios": {k: {"actual": "1,50"}}}
    def test_diferencia(self):
        r = reajuste.calcular(proyecto(), self.datos(540))
        self.assertEqual((r["metodo"], r["total"]), ("diferencia", "10500.00"))
        self.assertTrue(reajuste.excel("p", r))
    def test_normativa_especifica(self):
        r = reajuste.calcular(proyecto(), {**self.datos(540), "normativa_especifica": True})
        self.assertIn("Quinta", r["avisos"][0])
        self.assertEqual(r["total"], "10500.00")
    def test_polinomica(self):
        r = reajuste.calcular(proyecto(), self.datos(541))
        self.assertEqual(r["metodo"], "polinomica")
        self.assertGreater(float(r["coeficiente"]), 1)
