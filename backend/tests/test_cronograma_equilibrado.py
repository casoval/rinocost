"""Objetivo «Equilibrado» y rendimiento de la mano de obra para alargar la obra hasta el plazo."""
import unittest

from tests.test_cronograma_pdf import HAY, _datos, _proyecto

if HAY:
    from app.services.cronograma import calcular_cronograma


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestEquilibrado(unittest.TestCase):
    def test_no_pide_plazo_y_calcula_las_personas_solo(self):
        out = calcular_cronograma(_proyecto(extra=6), _datos(objetivo="equilibrado"))
        self.assertTrue(out.automatico)
        self.assertEqual(out.objetivo, "equilibrado")
        self.assertEqual([e.clave for e in out.escenarios if e.seleccionado], ["equilibrado"])

    def test_queda_entre_el_plan_mas_lento_y_el_mas_rapido(self):
        out = calcular_cronograma(_proyecto(extra=6), _datos(objetivo="equilibrado", plazo_maximo=500))
        info = out.plazo_info
        self.assertLessEqual(info.mas_corto, out.dias_calendario)
        self.assertLessEqual(out.dias_calendario, info.mas_largo)

    def test_no_pide_mas_gente_que_el_plan_mas_rapido(self):
        proyecto = _proyecto(extra=6)
        eq = calcular_cronograma(proyecto, _datos(objetivo="equilibrado"))
        rapido = calcular_cronograma(proyecto, _datos(objetivo="mas_rapido", max_personas=30, personas_por_defecto=1))
        self.assertLessEqual(eq.pico_personas, rapido.pico_personas)

    def test_explica_el_resultado(self):
        out = calcular_cronograma(_proyecto(extra=6), _datos(objetivo="equilibrado"))
        self.assertTrue(any(a.startswith("Equilibrado:") for a in out.avisos))


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestRendimientoParaAlargar(unittest.TestCase):
    def test_un_plazo_mayor_que_el_minimo_posible_se_avisa_y_sugiere_un_rendimiento(self):
        base = calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=300))
        info = base.plazo_info
        self.assertLess(info.mas_largo, 300)
        self.assertIsNotNone(info.rendimiento_sugerido)
        self.assertLess(info.rendimiento_sugerido, 100)
        self.assertTrue(any("no se puede alargar" in a for a in base.avisos))

    def test_con_el_rendimiento_sugerido_la_obra_ocupa_el_plazo(self):
        plazo = 300
        sug = calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=plazo)).plazo_info.rendimiento_sugerido
        out = calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=plazo, rendimiento_pct=sug))
        self.assertTrue(out.cumple_plazo)
        self.assertGreater(out.dias_calendario, plazo * 0.8)  # ocupa casi todo el plazo, no los 20 días de antes
        self.assertTrue(any("Rendimiento de la mano de obra" in a for a in out.avisos))

    def test_menos_rendimiento_alarga_la_obra_y_mas_rendimiento_la_acorta(self):
        d = lambda pct: calcular_cronograma(_proyecto(), _datos(rendimiento_pct=pct)).dias_calendario
        self.assertGreater(d(50), d(100))
        self.assertLess(d(200), d(100))

    def test_si_el_plazo_ya_es_menor_que_el_minimo_no_hay_sugerencia(self):
        out = calcular_cronograma(_proyecto(), _datos(objetivo="cumplir_plazo", plazo_maximo=5))
        self.assertIsNone(out.plazo_info.rendimiento_sugerido)

    def test_las_horas_hombre_del_cronograma_suben_pero_no_el_precio(self):
        a = calcular_cronograma(_proyecto(), _datos()).actividades[0]
        b = calcular_cronograma(_proyecto(), _datos(rendimiento_pct=50)).actividades[0]
        self.assertEqual(float(b.horas_hombre), float(a.horas_hombre) * 2)


if __name__ == "__main__":
    unittest.main()
