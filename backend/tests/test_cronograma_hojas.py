"""PDF del cronograma en varios papeles y repartido en hojas cuando el plazo es largo."""
import io
import unittest

from tests.test_cronograma_pdf import HAY, _datos, _proyecto, _texto

if HAY:
    import pdfplumber
    from app.exportadores.pdf_cronograma import PAPELES, _tramos, exportar_cronograma_pdf
    from app.services.cronograma import calcular_cronograma, calendario_de, con_referencia


def _pdf(datos, papel="carta", escala="auto", extra=8):
    crono = calcular_cronograma(_proyecto(extra=extra), datos).model_dump(mode="json")
    semana, feriados = calendario_de(con_referencia(datos))
    return exportar_cronograma_pdf({"nombre": "B1", "entidad": "GAD"}, crono, "Mi empresa", False,
                                   [f.isoformat() for f in sorted(feriados)], datos.tipo_plazo, sorted(semana), papel, escala)


def _paginas(pdf):
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return [(round(p.width), round(p.height)) for p in doc.pages]


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestReparto(unittest.TestCase):
    def test_los_tramos_cubren_todos_los_dias_sin_huecos_ni_pasarse_de_la_capacidad(self):
        for total, c1, cn in [(10, 50, 80), (120, 100, 170), (348, 105, 176), (1000, 90, 150), (5, 1, 1)]:
            t = _tramos(total, c1, cn)
            self.assertEqual(t[0][0], 1)
            self.assertEqual(t[-1][1], total)
            for (_, a_fin), (b_ini, _) in zip(t, t[1:]):
                self.assertEqual(b_ini, a_fin + 1)
            self.assertLessEqual(t[0][1] - t[0][0] + 1, c1)
            for a, b in t[1:]:
                self.assertLessEqual(b - a + 1, cn)

    def test_un_plazo_corto_cabe_en_una_sola_hoja(self):
        self.assertEqual(len(_paginas(_pdf(_datos(), extra=1))), 1)

    def test_un_plazo_largo_se_reparte_en_varias_hojas_y_las_une_con_avisos(self):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=10)
        paginas = _paginas(_pdf(datos))
        self.assertGreater(len(paginas), 1)
        texto = _texto(_pdf(datos))
        self.assertIn("Continúa en la hoja siguiente", texto)
        self.assertIn("Viene de la hoja anterior", texto)

    def test_una_hoja_comprime_todo_el_plazo_en_una_pagina(self):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=10)
        self.assertEqual(len(_paginas(_pdf(datos, escala="una_hoja"))), 1)

    def test_el_papel_mas_grande_necesita_menos_hojas(self):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=10)
        self.assertLessEqual(len(_paginas(_pdf(datos, "a3"))), len(_paginas(_pdf(datos, "carta"))))

    def test_cada_papel_sale_con_su_tamano_y_apaisado(self):
        datos = _datos()
        for papel, (w, h) in PAPELES.items():
            ancho, alto = _paginas(_pdf(datos, papel, extra=1))[0]
            self.assertEqual((ancho, alto), (round(max(w, h)), round(min(w, h))), papel)

    def test_la_escala_por_dias_usa_mas_hojas_que_por_semanas(self):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=10)
        self.assertGreaterEqual(len(_paginas(_pdf(datos, escala="dias"))), len(_paginas(_pdf(datos, escala="semanas"))))

    def test_papel_o_escala_desconocidos_no_rompen_el_pdf(self):
        self.assertEqual(len(_paginas(_pdf(_datos(), papel="inventado", escala="inventada", extra=1))), 1)


if __name__ == "__main__":
    unittest.main()
