"""Más tipos de letra, más diseños predeterminados, Borrador más tenue y el diseño aplicado al cronograma (PDF)."""
import io
import typing
import unittest

import pdfplumber

from app.exportadores.diseno import FUENTES, PREDEFINIDOS, DisenoDef, Letra, predefinido
from app.exportadores.excel import exportar_xlsx
from app.exportadores.pdf import _fuentes, exportar_b1_pdf
from app.exportadores.pdf_cronograma import exportar_cronograma_pdf, extra_superior, plan_cronograma_pdf
from app.services.cronograma import calcular_cronograma, calendario_de, con_referencia
from tests.test_configuracion_disenos import EMPRESA, con_diseno, imagen
from tests.test_cronograma_pdf import _datos, _proyecto, _texto
from tests.test_exportar_excel import proyecto as proyecto_xlsx
from tests.test_exportar_pdf import proyecto, texto


def _crono(extra=0):
    datos = _datos()
    crono = calcular_cronograma(_proyecto(extra=extra), datos).model_dump(mode="json")
    semana, feriados = calendario_de(con_referencia(datos))
    return crono, [f.isoformat() for f in sorted(feriados)], sorted(semana)


def _pdf_crono(diseno=None, empresa=EMPRESA, extra=0, **kw):
    crono, feriados, semana = _crono(extra)
    return exportar_cronograma_pdf({"nombre": "Obra Norte", "entidad": "GAD"}, crono, "Mi empresa", False, feriados, "calendario",
                                   semana, diseno=diseno, datos_empresa=empresa, **kw)


def _marca(pdf: bytes) -> str:
    """Letras de la marca de agua: va en diagonal, así que el texto normal no la reconoce como palabra; se juntan los caracteres girados."""
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return "".join(c["text"] for p in doc.pages for c in p.chars if abs(c["matrix"][1]) > 0.01)


def _luminancia(color: str) -> float:
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contraste(a: str, b: str) -> float:
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class TestLetras(unittest.TestCase):
    def test_la_lista_de_letras_y_el_tipo_coinciden(self):
        self.assertEqual(set(typing.get_args(Letra)), set(FUENTES))
        self.assertGreaterEqual(len(FUENTES), 10)
        for clave, (titulo, excel, reserva) in FUENTES.items():
            self.assertTrue(titulo and excel)
            self.assertIn(reserva, ("sans", "serif", "mono"))

    def test_cada_letra_da_un_pdf_y_un_excel_con_su_nombre(self):
        from openpyxl import load_workbook
        for clave, (_, nombre_excel, _) in FUENTES.items():
            d = con_diseno(letra=clave)
            self.assertIn("PRESUPUESTO", texto(exportar_b1_pdf(proyecto(), diseno=d, empresa=EMPRESA)), clave)
            self.assertIn("Obra Norte", _texto(_pdf_crono(d)), clave)
            ws = load_workbook(io.BytesIO(exportar_xlsx(proyecto_xlsx(), solo="b1", diseno=d, empresa=EMPRESA)))["Formulario B-1"]
            self.assertEqual(ws["A1"].font.name, nombre_excel, clave)

    def test_una_letra_que_no_esta_en_el_equipo_usa_su_familia_de_reserva(self):
        for clave, (_, _, reserva) in FUENTES.items():
            normal, negrita, cursiva, _ = _fuentes(clave)
            self.assertTrue(normal and negrita and cursiva)
            self.assertNotEqual(normal, "")
        self.assertEqual(_fuentes("georgia")[:3], _fuentes("serif")[:3]) if not __import__("os").path.exists("C:/Windows/Fonts/georgia.ttf") else None


class TestDisenosPredefinidos(unittest.TestCase):
    def test_hay_varios_disenos_nuevos_y_el_clasico_sigue_primero(self):
        claves = list(PREDEFINIDOS)
        self.assertEqual(claves[0], "clasico")
        for nuevo in ("licitacion", "ejecutivo", "elegante", "ingenieria", "obra_verde", "tecnico", "minimalista", "alto_contraste", "confidencial"):
            self.assertIn(nuevo, claves)
        self.assertGreaterEqual(len(claves), 12)
        self.assertEqual(len({v[0] for v in PREDEFINIDOS.values()}), len(PREDEFINIDOS))  # sin nombres repetidos

    def test_todos_son_legibles_y_dan_pdf_y_excel(self):
        for clave, (nombre, descripcion, d) in PREDEFINIDOS.items():
            self.assertTrue(nombre and descripcion)
            DisenoDef.model_validate(d.model_dump())
            self.assertGreaterEqual(_contraste(d.color_principal, d.color_texto_banda), 4.5, clave)  # la banda se lee
            self.assertGreaterEqual(_contraste(d.color_cabecera_tabla, d.color_texto), 7, clave)   # la cabecera se lee
            self.assertGreaterEqual(_contraste(d.color_modulo, d.color_texto), 7, clave)
            self.assertGreaterEqual(_contraste(d.color_fondo_pagina, d.color_texto), 7, clave)
            self.assertIn("PRESUPUESTO", texto(exportar_b1_pdf(proyecto(), diseno=d, empresa=EMPRESA)), clave)
            self.assertTrue(exportar_xlsx(proyecto_xlsx(), diseno=d, empresa=EMPRESA).startswith(b"PK"), clave)
            self.assertTrue(_pdf_crono(d).startswith(b"%PDF"), clave)

    def test_las_barras_del_cronograma_no_se_confunden_con_la_ruta_critica_roja(self):
        for clave, (_, _, d) in PREDEFINIDOS.items():
            r, g, b = (int(d.color_barra[i:i + 2], 16) for i in (1, 3, 5))
            self.assertFalse(r > 150 and g < 90 and b < 90, f"{clave}: barra roja")

    def test_el_borrador_es_mas_tenue_que_antes(self):
        m = predefinido("borrador").marca_agua
        self.assertEqual(m.tipo, "texto")
        self.assertEqual(m.texto, "BORRADOR")
        self.assertLessEqual(m.opacidad, 0.08)
        self.assertGreaterEqual(m.opacidad, 0.03)
        self.assertLess(m.opacidad, MarcaAguaPorDefecto().opacidad)
        self.assertIn("BORRADOR", _marca(exportar_b1_pdf(proyecto(), diseno=predefinido("borrador"))))


    def test_la_transparencia_de_la_marca_de_agua_se_aplica_de_verdad(self):
        # reportlab: setFillColor devuelve la transparencia a 1; la marca debe dibujarse con la opacidad del diseño
        pdf = exportar_b1_pdf(proyecto(), diseno=predefinido("borrador"))
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            estados = doc.pages[0].page_obj.resources["ExtGState"]
            contenido = b"".join(c.get_data() for c in doc.pages[0].page_obj.contents)
        alfas = {n: float(v["ca"]) for n, v in estados.items()}
        usados = [alfas[n.decode()] for n in __import__("re").findall(rb"/(\w+) gs", contenido) if n.decode() in alfas]
        texto_marca = contenido.index(b"(BORRADOR)")
        ultimo_gs = __import__("re").findall(rb"/(\w+) gs", contenido[:texto_marca])[-1].decode()
        self.assertAlmostEqual(alfas[ultimo_gs], 0.07, places=3)
        self.assertIn(0.07, usados)


def MarcaAguaPorDefecto():
    from app.exportadores.diseno import MarcaAgua
    return MarcaAgua()


class TestDisenoEnElCronograma(unittest.TestCase):
    def test_con_diseno_lleva_encabezado_pie_y_variables(self):
        d = con_diseno(encabezado={"izquierda": "{empresa}", "derecha": "{formulario} · {proyecto}"},
                       pie={"izquierda": "Tel. {telefonos}", "derecha": "Página {pagina} de {paginas}", "linea": False})
        t = _texto(_pdf_crono(d))
        for esperado in ("Constructora Rino S.R.L.", "Cronograma · Obra Norte", "Tel. 2-2441122 / 70712345", "Página 1 de 1"):
            self.assertIn(esperado, t)

    def test_la_marca_de_agua_y_el_logo_salen_en_el_cronograma(self):
        d = con_diseno(logo="izquierda", marca_agua={"tipo": "texto", "texto": "BORRADOR", "opacidad": 0.07})
        pdf = _pdf_crono(d)
        self.assertIn("BORRADOR", _marca(pdf))
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            self.assertEqual(len(doc.pages[0].images), 1)
        sin_logo = _pdf_crono(d, empresa={**EMPRESA, "logo": None})
        with pdfplumber.open(io.BytesIO(sin_logo)) as doc:
            self.assertEqual(len(doc.pages[0].images), 0)

    def test_sin_diseno_sale_el_cronograma_de_siempre(self):
        t = _texto(_pdf_crono(None, empresa=None))
        self.assertIn("Mi empresa", t)
        self.assertNotIn("Cronograma · Obra Norte", t)

    def test_el_logo_quita_alto_a_las_hojas_y_el_plan_lo_sabe(self):
        d = predefinido("moderno")
        extra = extra_superior(d, True)
        self.assertGreater(extra, 0)
        self.assertEqual(extra_superior(d, False), 0)
        self.assertEqual(extra_superior(None, True), 0)
        self.assertEqual(extra_superior(predefinido("clasico"), True), 0)  # sin logo en el diseño
        crono, _, _ = _crono(extra=40)
        con = plan_cronograma_pdf(crono, "carta", "horizontal", "auto", True, extra)
        sin = plan_cronograma_pdf(crono, "carta", "horizontal", "auto", True, 0)
        self.assertLessEqual(con["filas_por_hoja"], sin["filas_por_hoja"])
        self.assertGreaterEqual(con["hojas"], sin["hojas"])

    def test_varias_hojas_dicen_como_armarlas_aun_sin_pie(self):
        d = con_diseno(pie={"mostrar": False})
        t = _texto(_pdf_crono(d, extra=60))
        self.assertIn("Página 1 de", t)
        self.assertIn("fila 1 de", t)

    def test_el_fondo_de_hoja_se_aplica(self):
        d = con_diseno(color_fondo_pagina="#FFFCF5")
        with pdfplumber.open(io.BytesIO(_pdf_crono(d))) as doc:
            self.assertTrue(any(r.get("non_stroking_color") for r in doc.pages[0].rects))


class TestExcelCronogramaConDiseno(unittest.TestCase):
    def test_las_barras_del_cronograma_en_excel_toman_el_color_del_diseno(self):
        from openpyxl import load_workbook
        crono, _, _ = _crono()
        d = con_diseno(color_barra="#2F7D4A", letra="georgia")
        ws = load_workbook(io.BytesIO(exportar_xlsx(proyecto_xlsx(), cronograma=crono, diseno=d, empresa=EMPRESA)))["Cronograma"]
        colores = {c.fill.fgColor.rgb for fila in ws.iter_rows() for c in fila if c.fill.fill_type == "solid"}
        self.assertIn("002F7D4A", colores)
        self.assertNotIn("0064B5F6", colores)
        ws0 = load_workbook(io.BytesIO(exportar_xlsx(proyecto_xlsx(), cronograma=crono)))["Cronograma"]  # sin diseño: el azul de siempre
        self.assertIn("0064B5F6", {c.fill.fgColor.rgb for fila in ws0.iter_rows() for c in fila if c.fill.fill_type == "solid"})


class TestApiCronogramaConDiseno(unittest.TestCase):
    def setUp(self):
        from tests import test_exportar_pdf as _pdf
        self._pdf = _pdf
        _pdf.TestApiPdf.setUp(self)

    def tearDown(self):
        self._pdf.TestApiPdf.tearDown(self)

    def _post(self, ruta="pdf", **kw):
        return self.cliente.post(f"/proyectos/{self.pid}/cronograma/{ruta}", json={"fecha_inicio": "2026-12-07", **kw})

    def test_pdf_con_diseno_predefinido_y_propio(self):
        r = self._post(diseno="predefinido:borrador")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("BORRADOR", _marca(r.content))
        self.assertEqual(_marca(self._post().content), "")  # sin diseño: el de siempre
        self.assertEqual(self._post(diseno="propio:999").status_code, 404)
        self.assertEqual(self._post(diseno="predefinido:nada").status_code, 404)

    def test_con_el_cronograma_ya_calculado_no_se_vuelve_a_calcular(self):
        from unittest import mock
        calculado = self.cliente.post(f"/proyectos/{self.pid}/cronograma", json={"fecha_inicio": "2026-12-07"}).json()
        sin = self._post("pdf")
        with mock.patch("app.services.cronograma.calcular_cronograma", side_effect=AssertionError("no debe recalcular")):
            pdf = self._post("pdf", cronograma=calculado)
            plan = self._post("pdf/plan", cronograma=calculado)
            self.assertEqual(pdf.status_code, 200, pdf.text)
            self.assertEqual(plan.status_code, 200, plan.text)
        self.assertEqual(_texto(pdf.content), _texto(sin.content))  # sale lo mismo que calculando de nuevo
        self.assertEqual(plan.json()["hojas"], self._post("pdf/plan").json()["hojas"])
        self.assertEqual(self._post("pdf", cronograma={"basura": 1}).status_code, 422)  # un cronograma mal formado se rechaza

    def test_el_contratista_sale_de_configuracion_aunque_no_se_mande(self):
        self.assertEqual(self.cliente.put("/configuracion/empresa", json={"nombre": "Constructora Rino SRL"}).status_code, 200)
        for cuerpo in ({}, {"diseno": "predefinido:moderno"}):
            t = " ".join(_texto(self._post("pdf", **cuerpo).content).split())
            self.assertIn("Constructora Rino SRL", t, cuerpo)
        self.assertIn("Contratista: Constructora Rino SRL", " ".join(_texto(self._post("pdf").content).split()))

    def test_el_plan_acepta_el_diseno(self):
        r = self._post("pdf/plan", diseno="predefinido:moderno")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(r.json()["hojas"], 1)
        self.assertEqual(self._post("pdf/plan", diseno="propio:999").status_code, 404)


if __name__ == "__main__":
    unittest.main()


class TestVistaPreviaCronograma(unittest.TestCase):
    def setUp(self):
        from tests.test_configuracion_disenos import TestServiciosYApi as TestApi
        self._t = TestApi
        TestApi.setUp(self)

    def tearDown(self):
        self._t.tearDown(self)

    def test_la_vista_previa_del_cronograma_usa_el_diseno_que_se_edita(self):
        d = con_diseno(marca_agua={"tipo": "texto", "texto": "COPIA", "opacidad": 0.07}, encabezado={"izquierda": "{formulario} · {proyecto}"}).model_dump()
        r = self.c.post("/disenos/vista-previa", json={"definicion": d, "formulario": "cronograma"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        t = _texto(r.content)
        self.assertIn("CRONOGRAMA DE ACTIVIDADES", t)
        self.assertIn("Cronograma · Vivienda unifamiliar (ejemplo)", t)
        self.assertIn("COPIA", _marca(r.content))
        self.assertEqual(self.c.post("/disenos/vista-previa", json={"definicion": d, "formulario": "cronograma", "proyecto_id": 99999}).status_code, 404)
        malo = self.c.post("/disenos/vista-previa", json={"definicion": {"color_principal": "rojo"}, "formulario": "cronograma"})
        self.assertEqual(malo.status_code, 422)
