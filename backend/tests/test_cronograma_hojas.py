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


def _pdf2(datos, papel="carta", escala="auto", extra=8, orientacion="auto", repetir=True):
    crono = calcular_cronograma(_proyecto(extra=extra), datos).model_dump(mode="json")
    semana, feriados = calendario_de(con_referencia(datos))
    pdf = exportar_cronograma_pdf({"nombre": "B1", "entidad": "GAD"}, crono, "Mi empresa", False,
                                  [f.isoformat() for f in sorted(feriados)], datos.tipo_plazo, sorted(semana), papel, escala,
                                  orientacion, repetir)
    return pdf, crono


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestOrientacionYPegado(unittest.TestCase):
    def test_horizontal_y_vertical_salen_con_la_forma_pedida_en_todos_los_papeles(self):
        datos = _datos()
        for papel in PAPELES:
            ancho, alto = _paginas(_pdf2(datos, papel, extra=1, orientacion="horizontal")[0])[0]
            self.assertGreater(ancho, alto, papel)
            ancho, alto = _paginas(_pdf2(datos, papel, extra=1, orientacion="vertical")[0])[0]
            self.assertLess(ancho, alto, papel)

    def test_el_plan_anuncia_exactamente_lo_que_se_imprime(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        for datos, extra in ((_datos(), 1), (_datos(personas_por_defecto=1, rendimiento_pct=10), 8), (_datos(), 40)):
            for papel in ("carta", "a3"):
                for orient in ("auto", "horizontal", "vertical"):
                    for escala in ("auto", "una_hoja", "semanas", "dias"):
                        for repetir in (True, False):
                            pdf, crono = _pdf2(datos, papel, escala, extra, orient, repetir)
                            plan = plan_cronograma_pdf(crono, papel, orient, escala, repetir)
                            paginas = _paginas(pdf)
                            msg = (papel, orient, escala, repetir, extra)
                            self.assertEqual(plan["hojas"], len(paginas), msg)
                            self.assertEqual(plan["hojas"], plan["columnas"] * plan["filas"], msg)
                            ancho, alto = paginas[0]
                            self.assertEqual(plan["orientacion"], "vertical" if alto > ancho else "horizontal", msg)

    def test_auto_elige_la_orientacion_que_usa_menos_hojas_y_en_empate_la_horizontal(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        for datos, extra in ((_datos(), 1), (_datos(), 40), (_datos(personas_por_defecto=1, rendimiento_pct=10), 8)):
            crono = calcular_cronograma(_proyecto(extra=extra), datos).model_dump(mode="json")
            h = plan_cronograma_pdf(crono, "carta", "horizontal", "auto")["hojas"]
            v = plan_cronograma_pdf(crono, "carta", "vertical", "auto")["hojas"]
            a = plan_cronograma_pdf(crono, "carta", "auto", "auto")
            self.assertLessEqual(a["hojas"], h)
            self.assertIn(a["hojas"], (h, v))
            if v >= h:
                self.assertEqual(a["orientacion"], "horizontal")

    def test_con_muchas_actividades_la_vertical_cabe_en_menos_hojas_de_alto(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        crono = calcular_cronograma(_proyecto(extra=60), _datos()).model_dump(mode="json")
        h = plan_cronograma_pdf(crono, "carta", "horizontal", "semanas")
        v = plan_cronograma_pdf(crono, "carta", "vertical", "semanas")
        self.assertLess(v["filas"], h["filas"])  # más renglones por hoja en vertical

    def test_sin_repetir_nombres_las_hojas_de_continuacion_son_solo_gantt_y_hacen_falta_menos_hojas(self):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=10)
        con, _ = _pdf2(datos, escala="semanas", repetir=True)
        sin, _ = _pdf2(datos, escala="semanas", repetir=False)
        self.assertLessEqual(len(_paginas(sin)), len(_paginas(con)))
        with pdfplumber.open(io.BytesIO(con)) as d1, pdfplumber.open(io.BytesIO(sin)) as d2:
            self.assertGreater(len(d1.pages), 1)
            self.assertIn("Nombre de tarea", d1.pages[1].extract_text())
            self.assertNotIn("Nombre de tarea", d2.pages[1].extract_text())
            self.assertIn("Nombre de tarea", d2.pages[0].extract_text())  # la primera siempre lleva la tabla

    def test_cada_hoja_dice_su_columna_y_su_fila_para_armar_el_panel(self):
        pdf, _ = _pdf2(_datos(personas_por_defecto=1, rendimiento_pct=10), escala="semanas")
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            self.assertGreater(len(doc.pages), 2)
            for n, pagina in enumerate(doc.pages, 1):
                texto = " ".join(pagina.extract_text().split())
                self.assertIn(f"Página {n} de {len(doc.pages)}", texto)
                self.assertIn(f"columna {n} de {len(doc.pages)}", texto)
                self.assertIn("fila 1 de 1", texto)

    def test_la_leyenda_y_las_notas_caben_dentro_de_una_hoja_vertical(self):
        pdf, _ = _pdf2(_datos(), "carta", extra=1, orientacion="vertical")
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            pagina = doc.pages[0]
            for palabra in pagina.extract_words():
                self.assertGreaterEqual(palabra["x0"], 0, palabra["text"])
                self.assertLessEqual(palabra["x1"], pagina.width + 0.5, palabra["text"])

    def test_orientacion_desconocida_no_rompe_el_pdf_y_el_esquema_la_rechaza(self):
        from pydantic import ValidationError
        from app.schemas import CronogramaPdfIn
        pdf, _ = _pdf2(_datos(), extra=1, orientacion="diagonal")
        self.assertEqual(len(_paginas(pdf)), 1)
        ancho, alto = _paginas(pdf)[0]
        self.assertGreater(ancho, alto)  # una orientación desconocida cae en horizontal
        with self.assertRaises(ValidationError):
            CronogramaPdfIn(orientacion="diagonal")
        self.assertEqual(CronogramaPdfIn().orientacion, "horizontal")  # el valor por defecto no cambia lo que ya salía
        self.assertTrue(CronogramaPdfIn().repetir_nombres)
