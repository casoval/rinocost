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
        crono = calcular_cronograma(_proyecto(extra=160), _datos()).model_dump(mode="json")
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


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestTodoEnUnaHoja(unittest.TestCase):
    """«Todo en una hoja» debe SER una hoja: se reduce todo el contenido (no solo el ancho) hasta un límite legible."""

    def _una_hoja(self, extra, papel="carta", orientacion="horizontal"):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        pdf, crono = _pdf2(_datos(), papel, "una_hoja", extra, orientacion, True)
        return pdf, plan_cronograma_pdf(crono, papel, orientacion, "una_hoja", True)

    def test_si_las_filas_no_caben_se_reduce_el_contenido_y_sale_una_sola_hoja(self):
        for papel in ("carta", "a4", "a3"):
            for orient in ("horizontal", "vertical"):
                for extra in (1, 26, 40, 60):  # 26 ≈ el caso que se salía a una segunda página por 2 filas
                    pdf, plan = self._una_hoja(extra, papel, orient)
                    msg = (papel, orient, extra, plan)
                    self.assertEqual(len(_paginas(pdf)), 1, msg)
                    self.assertEqual(plan["hojas"], 1, msg)
                    self.assertLessEqual(plan["texto_pct"], 100)
                    self.assertGreaterEqual(plan["texto_pct"], 45)

    def test_todas_las_filas_siguen_apareciendo_y_nada_se_sale_de_la_hoja(self):
        pdf, plan = self._una_hoja(26)
        self.assertLess(plan["texto_pct"], 100)  # hizo falta reducir
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            pagina = doc.pages[0]
            texto = pagina.extract_text()
            self.assertIn("FIN DE OBRA", texto)  # la última fila ya no cae a otra hoja
            for w in pagina.extract_words():
                self.assertGreaterEqual(w["x0"], -0.5, w["text"])
                self.assertLessEqual(w["x1"], pagina.width + 0.5, w["text"])
                self.assertGreaterEqual(w["top"], -0.5, w["text"])
                self.assertLessEqual(w["bottom"], pagina.height + 0.5, w["text"])

    def test_si_ya_cabe_no_se_reduce_nada(self):
        _, plan = self._una_hoja(1)
        self.assertEqual(plan["texto_pct"], 100)

    def test_el_tamano_de_la_hoja_no_cambia_solo_el_contenido(self):
        pdf, _ = self._una_hoja(26)
        self.assertEqual(_paginas(pdf)[0], (792.0, 612.0))

    def test_hay_un_limite_legible_y_mas_alla_se_reparte(self):
        pdf, plan = self._una_hoja(700)
        self.assertEqual(plan["texto_pct"], 45)
        self.assertGreater(plan["hojas"], 1)
        self.assertEqual(plan["hojas"], len(_paginas(pdf)))

    def test_las_otras_escalas_reducen_poco_para_que_las_filas_entren_en_el_alto(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        crono = calcular_cronograma(_proyecto(extra=26), _datos()).model_dump(mode="json")
        for escala in ("semanas", "dias"):
            p = plan_cronograma_pdf(crono, "carta", "horizontal", escala)
            self.assertGreaterEqual(p["texto_pct"], 74, escala)
            self.assertEqual(p["filas"], 1, escala)  # sin hojas «a medias» con 2 filas

    def test_automatica_solo_usa_una_hoja_si_la_reduccion_es_leve(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        corto = calcular_cronograma(_proyecto(extra=1), _datos()).model_dump(mode="json")
        largo = calcular_cronograma(_proyecto(extra=60), _datos()).model_dump(mode="json")
        a = plan_cronograma_pdf(corto, "carta", "horizontal", "auto")
        self.assertEqual((a["escala"], a["texto_pct"]), ("una_hoja", 100))
        b = plan_cronograma_pdf(largo, "carta", "horizontal", "auto")
        self.assertEqual(b["escala"], "semanas")  # reducir tanto ya no «se lee bien»: mejor varias hojas
        self.assertGreaterEqual(b["texto_pct"], 74)  # por semanas solo reduce lo justo (hasta ~74 %) para que las filas entren en el alto


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestEscalasFijas(unittest.TestCase):
    def test_con_plazo_corto_la_escala_fija_usa_solo_parte_del_ancho_y_una_hoja_lo_aprovecha(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        crono = calcular_cronograma(_proyecto(extra=6), _datos(personas_por_defecto=1)).model_dump(mode="json")
        una = plan_cronograma_pdf(crono, "carta", "horizontal", "una_hoja")
        sem = plan_cronograma_pdf(crono, "carta", "horizontal", "semanas")
        dias = plan_cronograma_pdf(crono, "carta", "horizontal", "dias")
        self.assertEqual(una["gantt_ocupa_pct"], 100)  # se estira al ancho de la hoja
        self.assertLess(sem["gantt_ocupa_pct"], 100)  # la semana mide 70 pt: un plazo corto no llena el ancho
        self.assertEqual(sem["puntos_por_dia"], 10.0)  # una sola hoja: escala mínima
        self.assertGreaterEqual(dias["puntos_por_dia"], 24.0)  # por días: mínimo 24 pt, y se estira para llenar las hojas
        self.assertGreater(una["puntos_por_dia"], 0)

    def test_por_semanas_y_por_dias_reparten_el_gantt_en_varias_hojas_de_ancho_y_se_lee_cada_dia(self):
        from app.exportadores.pdf_cronograma import plan_cronograma_pdf
        # ~45 días: con la escala fija no caben en el ancho de una hoja carta, así que el Gantt sigue en más hojas (con más detalle)
        crono = calcular_cronograma(_proyecto(extra=26), _datos(personas_por_defecto=1, rendimiento_pct=40)).model_dump(mode="json")
        self.assertGreaterEqual(crono["dias_calendario"], 40)
        sem = plan_cronograma_pdf(crono, "carta", "horizontal", "semanas")
        dias = plan_cronograma_pdf(crono, "carta", "horizontal", "dias")
        una = plan_cronograma_pdf(crono, "carta", "horizontal", "una_hoja")
        self.assertGreater(sem["columnas"], 1)
        self.assertGreater(dias["columnas"], sem["columnas"])  # por días: más detalle, más hojas
        self.assertEqual(una["columnas"], 1)
        self.assertLess(sem["dias_por_hoja"], crono["dias_calendario"])

    def test_la_escala_por_semanas_rotula_semana_y_fecha_y_por_dias_numera_cada_dia(self):
        crono_pdf, _ = _pdf2(_datos(personas_por_defecto=1, rendimiento_pct=40), escala="semanas", extra=26)
        with pdfplumber.open(io.BytesIO(crono_pdf)) as doc:
            t = " ".join((p.extract_text() or "") for p in doc.pages)
        self.assertRegex(t, r"Sem 1 · 07/12")
        self.assertNotRegex(t, r"\b8 9 10 11 12 13\b")  # no numera cada día en «semanas»
        dias_pdf, _ = _pdf2(_datos(personas_por_defecto=1, rendimiento_pct=40), escala="dias", extra=26)
        with pdfplumber.open(io.BytesIO(dias_pdf)) as doc:
            t = " ".join((p.extract_text() or "") for p in doc.pages)
        self.assertRegex(t, r"\b8 9 10 11 12 13\b")


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestUnaHojaConLogo(unittest.TestCase):
    def test_el_espacio_del_logo_tambien_se_reduce_para_que_todo_entre_en_una_hoja(self):
        from app.exportadores.pdf_cronograma import _disenar
        for extra_top in (0, 25, 60):
            for filas in (20, 34, 66):
                d = _disenar("carta", "horizontal", "una_hoja", 40, filas, True, extra_top)
                self.assertEqual(d["hojas"], 1, (extra_top, filas))
                self.assertGreaterEqual(d["cap1"], filas, (extra_top, filas))
        sin = _disenar("carta", "horizontal", "una_hoja", 40, 34, True, 0)["zoom"]
        con = _disenar("carta", "horizontal", "una_hoja", 40, 34, True, 60)["zoom"]
        self.assertGreater(con, sin)  # con logo hace falta reducir más


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestHojasParaPegar(unittest.TestCase):
    """Las hojas de un mismo renglón se pegan de lado: deben quedar alineadas y las que continúan llevar solo el Gantt."""

    def _paginas_pdf(self, escala, repetir, extra=26):
        pdf, _ = _pdf2(_datos(personas_por_defecto=1, rendimiento_pct=40), "carta", escala, extra, "horizontal", repetir)
        return pdfplumber.open(io.BytesIO(pdf))

    def test_la_escala_y_las_filas_quedan_a_la_misma_altura_en_todas_las_hojas(self):
        for escala in ("semanas", "dias"):
            for repetir in (True, False):
                with self._paginas_pdf(escala, repetir) as doc:
                    self.assertGreaterEqual(len(doc.pages), 2, (escala, repetir))
                    tops = {round(next(w["top"] for w in p.extract_words() if w["text"].startswith("Semana") or w["text"].startswith("Sem")), 1)
                            for p in doc.pages}
                    self.assertEqual(len(tops), 1, (escala, repetir, tops))  # la fila de semanas está a la misma altura en todas
                    # el marco de la tabla/Gantt (el rectángulo más alto) termina a la misma altura en todas
                    bajos = {round(max(r["bottom"] for r in p.rects), 0) for p in doc.pages}
                    self.assertLessEqual(len(bajos), 2, (escala, repetir, bajos))

    def test_sin_repetir_nombres_las_hojas_que_continuan_son_solo_gantt_a_todo_el_ancho(self):
        with self._paginas_pdf("dias", False) as doc:
            primera, resto = doc.pages[0].extract_text(), [p.extract_text() for p in doc.pages[1:]]
            self.assertIn("Nombre de tarea", primera)
            for t in resto:
                self.assertNotIn("Nombre de tarea", t)
                self.assertNotIn("DEMOLICION", t)
            # ninguna hoja queda «a medias» de alto: todas las filas entran en el alto de una hoja
            self.assertIn("FIN DE OBRA", primera)  # todas las filas están en esa hoja
            self.assertNotIn("fila 2 de", " ".join(" ".join(t.split()) for t in [primera] + resto))

    def test_las_hojas_que_continuan_llevan_el_rotulo_de_pegar_y_ocupan_el_alto_del_titulo(self):
        with self._paginas_pdf("semanas", False) as doc:
            t = " ".join(doc.pages[1].extract_text().split())
            self.assertIn("columna 2 de", t)
            self.assertIn("Viene de la hoja anterior", t)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestPrimerasHojasLlenas(unittest.TestCase):
    """Se prioriza llenar las primeras hojas; la última lleva lo que sobre, aunque quede espacio en blanco."""

    def test_las_primeras_hojas_van_llenas_y_solo_la_ultima_queda_corta(self):
        from app.exportadores.pdf_cronograma import _tramos_llenas
        for total in (1, 17, 33, 45, 63, 90, 200):
            for cap1, capn in ((14, 30), (23, 70), (5, 5), (100, 300)):
                t = _tramos_llenas(total, cap1, capn)
                msg = (total, cap1, capn, t)
                self.assertEqual(t[0][0], 1, msg)
                self.assertEqual(t[-1][1], total, msg)
                for (_, fin), (ini, _) in zip(t, t[1:]):
                    self.assertEqual(ini, fin + 1, msg)
                self.assertEqual(t[0][1] - t[0][0] + 1, min(total, cap1), msg)  # la primera, con todo lo que cabe
                for ini, fin in t[1:-1]:
                    self.assertEqual(fin - ini + 1, capn, msg)  # las del medio, también llenas
                for ini, fin in t[1:]:
                    self.assertLessEqual(fin - ini + 1, capn, msg)

    def test_la_escala_no_se_estira_y_la_primera_hoja_se_llena(self):
        from app.exportadores.pdf_cronograma import DPX_DIAS, DPX_SEMANAS, plan_cronograma_pdf
        crono = calcular_cronograma(_proyecto(extra=26), _datos(personas_por_defecto=1, rendimiento_pct=40)).model_dump(mode="json")
        for escala, dpx in (("semanas", DPX_SEMANAS), ("dias", DPX_DIAS)):
            p = plan_cronograma_pdf(crono, "carta", "horizontal", escala, False)
            self.assertAlmostEqual(p["puntos_por_dia"], dpx, places=1)  # la escala es la fija, sin estirar
            self.assertGreater(p["columnas"], 1)
        pdf, _ = _pdf2(_datos(personas_por_defecto=1, rendimiento_pct=40), "carta", "dias", 26, "horizontal", False)
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            ultimo = " ".join(doc.pages[-1].extract_text().split())
            self.assertIn(f"días {1 + 0}", " ".join(doc.pages[0].extract_text().split()))  # la primera hoja empieza en el día 1
            self.assertRegex(ultimo, r"columna \d+ de \d+")


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestEscalaPorMeses(unittest.TestCase):
    def _crono(self, con_fecha=True, lento=15):
        datos = _datos(personas_por_defecto=1, rendimiento_pct=lento)
        if not con_fecha:
            datos = datos.model_copy(update={"fecha_inicio": None})
        return calcular_cronograma(_proyecto(extra=12), datos).model_dump(mode="json"), datos

    def _pdf(self, con_fecha=True):
        from app.services.cronograma import calendario_de, con_referencia
        crono, datos = self._crono(con_fecha)
        semana, feriados = calendario_de(con_referencia(datos))
        return exportar_cronograma_pdf({"nombre": "B1", "entidad": "GAD"}, crono, "Mi empresa", False, [f.isoformat() for f in sorted(feriados)],
                                       datos.tipo_plazo, sorted(semana), "carta", "meses", "horizontal", False), crono

    def test_por_meses_usa_una_escala_chica_y_reparte_las_obras_largas_en_hojas(self):
        from app.exportadores.pdf_cronograma import DPX_MESES, plan_cronograma_pdf
        crono, _ = self._crono()
        self.assertGreater(crono["dias_calendario"], 150)
        p = plan_cronograma_pdf(crono, "carta", "horizontal", "meses", False)
        self.assertEqual(p["escala"], "meses")
        self.assertAlmostEqual(p["puntos_por_dia"], DPX_MESES, places=1)
        self.assertGreater(p["columnas"], 1)
        semanas = plan_cronograma_pdf(crono, "carta", "horizontal", "semanas", False)
        self.assertLess(p["columnas"], semanas["columnas"])  # el mes resume más plazo por hoja que la semana

    def test_con_fecha_rotula_cada_mes_y_el_ano(self):
        pdf, crono = self._pdf(True)
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            t = " ".join((p.extract_text() or "") for p in doc.pages)
        for esperado in ("dic", "ene", "feb", "mar", "2026", "2027"):
            self.assertIn(esperado, t)
        self.assertNotIn("Semana 1", t)  # no es la escala por semanas

    def test_sin_fecha_son_meses_de_30_dias(self):
        pdf, _ = self._pdf(False)
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            t = " ".join((p.extract_text() or "") for p in doc.pages)
        self.assertIn("Meses de 30 días", t)
        self.assertRegex(t, r"Mes 1|M1")
        self.assertRegex(t, r"Mes 2|M2")

    def test_la_api_acepta_la_escala_meses(self):
        from app.schemas import CronogramaPdfIn, PlanPdfOut
        self.assertEqual(CronogramaPdfIn(escala="meses").escala, "meses")
        with self.assertRaises(Exception):
            CronogramaPdfIn(escala="años")
