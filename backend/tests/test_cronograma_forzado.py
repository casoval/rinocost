"""Aviso al forzar el tiempo de la obra (rendimiento distinto del de los APU, o plazo que obliga a sumar gente)."""
import unittest
from decimal import Decimal as D

from tests.test_cronograma_pdf import HAY, _datos, _proyecto

if HAY:
    from app.services.cronograma import calcular_cronograma


def _con_precios(p, precio="10"):
    for m in p.modulos:
        for it in m.items:
            for l in it.apu.lineas:
                l.precio_unitario = D(precio)
    return p


def _titulos(out):
    return [a.titulo for a in out.forzado.alertas]


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestAvisoForzado(unittest.TestCase):
    def test_sin_forzar_no_hay_aviso(self):
        self.assertIsNone(calcular_cronograma(_proyecto(), _datos()).forzado)
        self.assertIsNone(calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=300)).forzado)

    def test_bajar_el_rendimiento_avisa_que_el_presupuesto_no_lo_cubre(self):
        out = calcular_cronograma(_con_precios(_proyecto()), _datos(objetivo="cumplir_plazo", plazo_maximo=300, rendimiento_pct=50))
        self.assertIsNotNone(out.forzado)
        alta = next(a for a in out.forzado.alertas if a.nivel == "alta")
        self.assertIn("no cubre", alta.titulo)
        self.assertIn("100 %", alta.detalle)
        self.assertIn("Bs", alta.detalle)  # estima cuánto costaría de más
        conceptos = [c.concepto for c in out.forzado.cambios]
        self.assertIn("Rendimiento de la mano de obra", conceptos)
        self.assertIn("Horas-hombre del cronograma", conceptos)

    def test_recomienda_volver_al_100_y_usar_el_margen(self):
        out = calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=300, rendimiento_pct=50))
        r = next(x for x in out.forzado.recomendaciones if x.rendimiento == 100)
        self.assertIn("margen", r.titulo.lower())

    def test_sin_precios_igual_avisa_aunque_no_pueda_decir_cuanto(self):
        out = calcular_cronograma(_proyecto(), _datos(rendimiento_pct=60))
        self.assertIn("no cubre", out.forzado.alertas[0].titulo)

    def test_un_rendimiento_mayor_al_de_los_apu_se_marca_como_optimista(self):
        out = calcular_cronograma(_proyecto(), _datos(rendimiento_pct=150))
        self.assertTrue(any("superior" in t.lower() for t in _titulos(out)))

    def test_un_plazo_imposible_dice_que_no_se_cumple_y_da_el_minimo(self):
        out = calcular_cronograma(_proyecto(extra=6), _datos(objetivo="cumplir_plazo", plazo_maximo=1))
        self.assertIs(out.cumple_plazo, False)
        self.assertEqual(out.forzado.titulo, "El tiempo pedido no se puede cumplir")
        alta = out.forzado.alertas[0]
        self.assertIn("No se alcanza", alta.titulo)
        self.assertIn(str(out.plazo_info.mas_corto), alta.detalle)
        self.assertTrue(any(r.plazo == out.plazo_info.mas_corto for r in out.forzado.recomendaciones))

    def test_un_plazo_que_obliga_a_sumar_gente_lo_dice_y_ofrece_el_equilibrado(self):
        p = _proyecto(extra=6)
        info = calcular_cronograma(p, _datos(objetivo="cumplir_plazo", plazo_maximo=100)).plazo_info
        plazo = (info.mas_corto + info.mas_largo) // 2
        out = calcular_cronograma(p, _datos(objetivo="cumplir_plazo", plazo_maximo=plazo))
        self.assertTrue(out.cumple_plazo)
        self.assertTrue(any("mucha gente" in t for t in _titulos(out)))
        self.assertTrue(any(c.concepto == "Personas a la vez (máx.)" for c in out.forzado.cambios))
        self.assertTrue(any(r.objetivo == "equilibrado" for r in out.forzado.recomendaciones))

    def test_cada_recomendacion_dice_que_cambiar(self):
        out = calcular_cronograma(_proyecto(extra=6), _datos(objetivo="cumplir_plazo", plazo_maximo=1))
        for r in out.forzado.recomendaciones:
            self.assertTrue(r.plazo or r.rendimiento or r.objetivo, r.titulo)


if __name__ == "__main__":
    unittest.main()
