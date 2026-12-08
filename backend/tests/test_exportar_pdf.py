import io
import unittest
from decimal import Decimal

import pdfplumber
from fastapi.testclient import TestClient

from app.costos import obtener_predefinido
from app.exportadores.pdf import _cant, _num, exportar_b1_pdf, exportar_b2_pdf


def linea(tipo, desc, unidad, cant, precio):
    return {"tipo": tipo, "descripcion": desc, "unidad": unidad, "cantidad": cant, "precio_unitario": precio}


def proyecto():
    completo = {"lineas": [
        linea("material", "Cemento portland", "kg", "7.5", "1.3"), linea("mano_obra", "Albañil", "h", "0.8", "18"),
        linea("equipo", "Mezcladora", "h", "0.1", "35")]}
    incompleto = {"lineas": [linea("mano_obra", "Peón", "h", "0.8", None)]}
    items = [
        {"id": 1, "numero": 1, "descripcion": "CONTRAPISO", "unidad": "m²", "cantidad": "10.0000", "cantidad_texto": "10,00",
         "precio_unitario": "200.00", "total": "2000.00", "apu": completo},
        {"id": 2, "numero": 2, "descripcion": "REVOQUE", "unidad": "m²", "cantidad": "5", "cantidad_texto": "5",
         "precio_unitario": None, "total": None, "apu": incompleto},
        {"id": 3, "numero": 3, "descripcion": "MESÓN Ø 3/4\"", "unidad": "pza", "cantidad": "1", "cantidad_texto": "1",
         "precio_unitario": "250.00", "total": "250.00", "apu": None},
    ]
    return {"nombre": "Obra de prueba", "total": "2250.00", "modelo_costos": obtener_predefinido("bolivia_b2").a_dict(),
            "modulos": [{"id": 1, "codigo": "M01", "nombre": "PRELIMINARES", "items": items}]}


def texto(pdf: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return "\n".join(p.extract_text() or "" for p in doc.pages)


class TestFormatoNumeros(unittest.TestCase):
    def test_formato_boliviano(self):
        self.assertEqual(_num("420434.65"), "420.434,65")
        self.assertEqual(_num("0.5"), "0,50")
        self.assertEqual(_num(None), "—")
        self.assertEqual(_cant("10.0000"), "10,00")
        self.assertEqual(_cant("1234.5"), "1.234,50")
        self.assertEqual(_cant("0.045"), "0,045")
        self.assertEqual(_cant(None, "s/c"), "s/c")


class TestPdfB1(unittest.TestCase):
    def test_contiene_el_formato_del_dbc(self):
        pdf = exportar_b1_pdf(proyecto())
        self.assertTrue(pdf.startswith(b"%PDF"))
        t = texto(pdf)
        for esperado in ("FORMULARIO B-1", "PRESUPUESTO POR ÍTEMS Y GENERAL DE LA OBRA", "(En bolivianos)",
                         "Precio Unitario (Literal)", "PRECIO TOTAL (Numeral)", "PRECIO TOTAL (Literal)",
                         "2.250,00", "Dos mil doscientos cincuenta 00/100 Bolivianos", "Doscientos cincuenta 00/100", "CONTRAPISO"):
            self.assertIn(esperado, t)

    def test_avisa_si_faltan_precios(self):
        self.assertIn("1 ítem(s) todavía no tienen precio", texto(exportar_b1_pdf(proyecto())))

    def test_muchos_items_paginan(self):
        p = proyecto()
        p["modulos"][0]["items"] = [dict(p["modulos"][0]["items"][0], id=i, numero=i) for i in range(1, 121)]
        with pdfplumber.open(io.BytesIO(exportar_b1_pdf(p))) as doc:
            self.assertGreater(len(doc.pages), 2)
            self.assertIn("Descripción Unidad Cantidad", doc.pages[1].extract_text())  # el encabezado se repite


class TestPdfB2(unittest.TestCase):
    def test_estructura_y_precio_adoptado(self):
        t = texto(exportar_b2_pdf(proyecto()))
        for esperado in ("FORMULARIO B-2", "ANÁLISIS DE PRECIOS UNITARIOS", "DATOS GENERALES", "1. MATERIALES",
                         "2. MANO DE OBRA", "SUBTOTAL MANO DE OBRA", "CARGAS SOCIALES = 55,00%",
                         "3. EQUIPO, MAQUINARIA Y HERRAMIENTAS", "6. IMPUESTOS", "TOTAL PRECIO UNITARIO ADOPTADO",
                         "Bolivianos"):
            self.assertIn(esperado, t)

    def test_precio_coincide_con_el_motor(self):
        from app.exportadores.pdf import _calcular_exacto
        p = proyecto()
        esperado = _num(_calcular_exacto(p["modelo_costos"], p["modulos"][0]["items"][0]["apu"]).precio)
        self.assertIn(esperado, texto(exportar_b2_pdf(p)))

    def test_incompleto_no_inventa_precio(self):
        t = texto(exportar_b2_pdf(proyecto()))
        self.assertIn("no se puede calcular hasta completarlas", t)

    def test_items_sin_apu_se_listan(self):
        t = texto(exportar_b2_pdf(proyecto()))
        self.assertIn("ÍTEMS SIN ANÁLISIS DE PRECIOS", t)
        self.assertIn("3. MESÓN", t)

    def test_sin_ningun_apu(self):
        p = proyecto()
        for it in p["modulos"][0]["items"]:
            it["apu"] = None
        self.assertIn("Todavía no hay ítems con análisis de precios", texto(exportar_b2_pdf(p)))

    def test_proyecto_sin_modelo_usa_costo_directo(self):
        p = proyecto()
        p["modelo_costos"] = None
        t = texto(exportar_b2_pdf(p))
        self.assertIn("1. MATERIALES", t)
        self.assertNotIn("CARGAS SOCIALES", t)


# (ancho, alto) en puntos con la hoja en vertical: carta 8,5×11", A4, oficio 8,5×13" (21,6×33 cm) y doble carta 11×17".
MEDIDAS = {"carta": (612, 792), "a4": (595.28, 841.89), "oficio": (612, 936), "doble_carta": (792, 1224)}


def medidas_paginas(pdf: bytes) -> set[tuple[float, float]]:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return {(round(float(p.width), 1), round(float(p.height), 1)) for p in doc.pages}


def esperada(papel: str, orientacion: str) -> tuple[float, float]:
    ancho, alto = MEDIDAS[papel]
    return (round(alto, 1), round(ancho, 1)) if orientacion == "horizontal" else (round(ancho, 1), round(alto, 1))


class TestPapelYOrientacionPdf(unittest.TestCase):
    """B-1 y B-2 en carta, A4, oficio y doble carta, en vertical y horizontal."""

    def test_por_defecto_es_carta_vertical(self):
        for exportar in (exportar_b1_pdf, exportar_b2_pdf):
            self.assertEqual(medidas_paginas(exportar(proyecto())), {(612.0, 792.0)})

    def test_todas_las_combinaciones_de_papel_y_orientacion(self):
        for papel in MEDIDAS:
            for orientacion in ("vertical", "horizontal"):
                for nombre, exportar in (("B-1", exportar_b1_pdf), ("B-2", exportar_b2_pdf)):
                    with self.subTest(formulario=nombre, papel=papel, orientacion=orientacion):
                        pdf = exportar(proyecto(), papel, orientacion)
                        self.assertEqual(medidas_paginas(pdf), {esperada(papel, orientacion)})

    def test_hoja_b2_de_un_item_respeta_papel_y_orientacion(self):
        from app.exportadores.pdf import exportar_b2_item_pdf
        p = proyecto()
        pdf = exportar_b2_item_pdf(p, p["modulos"][0]["items"][0], "oficio", "horizontal")
        self.assertEqual(medidas_paginas(pdf), {(936.0, 612.0)})
        self.assertIn("1. MATERIALES", texto(pdf))

    def test_el_contenido_no_cambia_ni_se_recorta(self):
        base_b1, base_b2 = texto(exportar_b1_pdf(proyecto())), texto(exportar_b2_pdf(proyecto()))
        for papel in MEDIDAS:
            for orientacion in ("vertical", "horizontal"):
                with self.subTest(papel=papel, orientacion=orientacion):
                    b1 = texto(exportar_b1_pdf(proyecto(), papel, orientacion))
                    b2 = texto(exportar_b2_pdf(proyecto(), papel, orientacion))
                    for esperado in ("2.250,00", "Dos mil doscientos cincuenta 00/100 Bolivianos", "CONTRAPISO", "Página 1"):
                        self.assertIn(esperado, b1)
                    for esperado in ("1. MATERIALES", "TOTAL PRECIO UNITARIO ADOPTADO", "Cemento portland", "Página 1"):
                        self.assertIn(esperado, b2)
                    self.assertEqual(b1.count("FORMULARIO B-1"), base_b1.count("FORMULARIO B-1"))
                    self.assertEqual(b2.count("FORMULARIO B-2"), base_b2.count("FORMULARIO B-2"))

    def test_las_tablas_ocupan_el_ancho_de_la_hoja_sin_pasarse_del_margen(self):
        for papel in MEDIDAS:
            for orientacion in ("vertical", "horizontal"):
                with self.subTest(papel=papel, orientacion=orientacion):
                    ancho, _ = esperada(papel, orientacion)
                    for exportar in (exportar_b1_pdf, exportar_b2_pdf):
                        with pdfplumber.open(io.BytesIO(exportar(proyecto(), papel, orientacion))) as doc:
                            xs = [c["x1"] for p in doc.pages for c in p.chars if c["text"].strip()]
                        self.assertLessEqual(max(xs), ancho - 36 + 0.5)  # nada pasa del margen derecho de 0,5"

    def test_b1_largo_en_horizontal_sigue_paginando_con_encabezado_repetido(self):
        p = proyecto()
        item = p["modulos"][0]["items"][0]
        p["modulos"][0]["items"] = [dict(item, numero=n, id=n) for n in range(1, 80)]
        with pdfplumber.open(io.BytesIO(exportar_b1_pdf(p, "carta", "horizontal"))) as doc:
            self.assertGreater(len(doc.pages), 1)  # el B-1 largo sigue paginando (con encabezado repetido)
            self.assertIn("Ítem", doc.pages[1].extract_text())

    def test_valores_no_validos(self):
        with self.assertRaises(ValueError):
            exportar_b1_pdf(proyecto(), "folio")
        with self.assertRaises(ValueError):
            exportar_b2_pdf(proyecto(), "carta", "diagonal")


class TestApiPdf(unittest.TestCase):
    """Endpoints reales con una base SQLite en memoria."""

    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.db.base import Base
        from app.db.session import get_db
        from app.auth.pruebas import usuario_de_prueba
        from app.importers.b1_parser import ItemB1, ModuloB1, ResultadoB1
        from app.main import app
        from app.services import proyectos as srv

        engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        self.Sesion = sessionmaker(bind=engine, expire_on_commit=False)
        db = self.Sesion()
        item = ItemB1(numero=1, descripcion="RETIRO DE CIELO", descripcion_original="RETIRO DE CIELO", unidad="m²",
                      unidad_normalizada="m2", cantidad=Decimal("10"), cantidad_texto="10,00", orden=1, pagina=1,
                      modulo_codigo="M01")
        self.proyecto = srv.crear_desde_b1(db, ResultadoB1(modulos=[ModuloB1("M01", "PRELIMINARES", 1, [item])], alertas=[],
                                                          estrategia="demo"), "Demo PDF", "demo.pdf")
        srv.actualizar_precio(db, self.proyecto.modulos[0].items[0].id, "12.50")
        self.pid = self.proyecto.id

        def sesion():
            s = self.Sesion()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = sesion

        usuario_de_prueba(app)
        self.app, self.get_db = app, get_db
        self.cliente = TestClient(app)

    def tearDown(self):
        self.app.dependency_overrides.pop(self.get_db, None)

    def test_pdf_b1(self):
        r = self.cliente.get(f"/proyectos/{self.pid}/pdf/b1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        self.assertIn("formulario-B1-Demo_PDF.pdf", r.headers["content-disposition"])
        t = texto(r.content)
        self.assertIn("125,00", t)  # 10 × 12,50
        self.assertIn("Doce 50/100 Bolivianos", t)

    def test_pdf_b2_sin_apu_no_falla(self):
        r = self.cliente.get(f"/proyectos/{self.pid}/pdf/b2")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Todavía no hay ítems con análisis de precios", texto(r.content))

    def test_formulario_invalido(self):
        self.assertEqual(self.cliente.get(f"/proyectos/{self.pid}/pdf/b3").status_code, 422)

    def test_pdf_con_papel_y_orientacion(self):
        for formulario in ("b1", "b2"):
            r = self.cliente.get(f"/proyectos/{self.pid}/pdf/{formulario}", params={"papel": "doble_carta", "orientacion": "horizontal"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(medidas_paginas(r.content), {(1224.0, 792.0)})
        r = self.cliente.get(f"/proyectos/{self.pid}/pdf/b1", params={"papel": "oficio"})
        self.assertEqual(medidas_paginas(r.content), {(612.0, 936.0)})  # sin orientación: vertical

    def test_pdf_del_item_con_papel_y_orientacion(self):
        item_id = self.proyecto.modulos[0].items[0].id
        r = self.cliente.get(f"/proyectos/items/{item_id}/pdf-b2", params={"papel": "a4", "orientacion": "horizontal"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(medidas_paginas(r.content), {(841.9, 595.3)})

    def test_papel_u_orientacion_invalidos(self):
        for params in ({"papel": "folio"}, {"orientacion": "diagonal"}, {"papel": "tabloide"}):
            self.assertEqual(self.cliente.get(f"/proyectos/{self.pid}/pdf/b1", params=params).status_code, 422, params)
        item_id = self.proyecto.modulos[0].items[0].id
        self.assertEqual(self.cliente.get(f"/proyectos/items/{item_id}/pdf-b2", params={"papel": "folio"}).status_code, 422)

    def test_excel_con_papel_y_orientacion(self):
        from openpyxl import load_workbook
        esperado = {"carta": "1", "a4": "9", "oficio": "14", "doble_carta": "3"}
        for papel, codigo in esperado.items():
            r = self.cliente.post(f"/proyectos/{self.pid}/exportar", json={"solo": "b1", "papel": papel, "orientacion": "horizontal"})
            self.assertEqual(r.status_code, 200, r.text)
            ws = load_workbook(io.BytesIO(r.content))["Formulario B-1"]
            self.assertEqual(str(ws.page_setup.paperSize), codigo)
            self.assertEqual(ws.page_setup.orientation, "landscape")
        for malo in ({"papel": "folio"}, {"orientacion": "diagonal"}):
            self.assertEqual(self.cliente.post(f"/proyectos/{self.pid}/exportar", json=malo).status_code, 422)

    def test_excel_sin_opciones_conserva_el_comportamiento_anterior(self):
        from openpyxl import load_workbook
        r = self.cliente.post(f"/proyectos/{self.pid}/exportar", json={})
        libro = load_workbook(io.BytesIO(r.content))
        self.assertEqual({str(h.page_setup.paperSize) for h in libro.worksheets}, {"1"})
        self.assertEqual(libro["Formulario B-1"].page_setup.orientation, "portrait")
        self.assertEqual(libro["Análisis de precios"].page_setup.orientation, "landscape")

    def test_proyecto_inexistente(self):
        self.assertEqual(self.cliente.get("/proyectos/9999/pdf/b1").status_code, 404)

    def test_excel_solo_b1_y_solo_b2(self):
        from openpyxl import load_workbook
        for solo, hojas in (("b1", ["Formulario B-1"]), ("b2", ["Análisis de precios"]), (None, None)):
            r = self.cliente.post(f"/proyectos/{self.pid}/exportar", json={"solo": solo})
            self.assertEqual(r.status_code, 200, r.text)
            nombres = load_workbook(io.BytesIO(r.content)).sheetnames
            if hojas:
                self.assertEqual(nombres, hojas)
            else:
                self.assertGreater(len(nombres), 2)

    def test_excel_solo_invalido(self):
        self.assertEqual(self.cliente.post(f"/proyectos/{self.pid}/exportar", json={"solo": "b9"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
