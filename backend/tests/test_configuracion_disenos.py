"""Datos de la empresa (con logo) y diseños de los formularios B-1 y B-2: servicio, API, PDF y Excel."""
import io
import unittest

import pdfplumber
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.auth.pruebas import usuario_de_prueba
from app.exportadores.diseno import PREDEFINIDOS, DisenoDef, contexto_texto, predefinido, rellenar
from app.exportadores.excel import exportar_xlsx
from app.exportadores.pdf import exportar_b1_pdf, exportar_b2_item_pdf, exportar_b2_pdf
from app.main import app
from app.services import configuracion as srv
from tests.test_exportar_excel import proyecto as proyecto_xlsx
from tests.test_exportar_pdf import proyecto, texto


def imagen(formato="PNG", tam=(120, 60), color=(200, 30, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", tam, color).save(buf, formato)
    return buf.getvalue()


EMPRESA = {"nombre": "Constructora Rino S.R.L.", "nit": "1023456019", "direccion": "Av. Arce 2345", "ciudad": "La Paz, Bolivia",
           "telefonos": ["2-2441122", "70712345"], "correo": "info@rino.bo", "sitio_web": "rino.bo", "eslogan": "Construimos confianza",
           "representante": "Ing. Carla Mamani", "cargo": "Gerente", "registro_profesional": "CIB 12345", "logo": imagen()}


def con_diseno(**cambios) -> DisenoDef:
    return DisenoDef.model_validate({**predefinido("clasico").model_dump(), **cambios})


def paginas(pdf: bytes) -> list:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return [(p.extract_text() or "", len(p.images)) for p in doc.pages]


class TestDisenoDef(unittest.TestCase):
    def test_los_predefinidos_son_validos_y_el_clasico_es_el_de_siempre(self):
        self.assertTrue({"clasico", "sobrio", "moderno", "borrador"} <= set(PREDEFINIDOS))
        for codigo in PREDEFINIDOS:
            DisenoDef.model_validate(predefinido(codigo).model_dump())
        d = predefinido("clasico")
        self.assertEqual((d.letra, d.tamano, d.color_principal, d.margen_mm, d.logo, d.firma), ("sans", 8, "#1F3864", 12.7, "ninguno", False))

    def test_rechaza_valores_fuera_de_rango(self):
        for malo in ({"color_principal": "azul"}, {"color_texto": "#12345"}, {"tamano": 40}, {"letra": "comic"},
                     {"margen_mm": 0}, {"marca_agua": {"tipo": "texto", "opacidad": 2}}, {"logo": "arriba"}):
            with self.assertRaises(ValidationError, msg=str(malo)):
                DisenoDef.model_validate(malo)

    def test_variables_de_texto(self):
        ctx = contexto_texto(EMPRESA, {"nombre": "Obra X"}, "b2")
        self.assertEqual(rellenar("{empresa} · {formulario} · {proyecto}", ctx), "Constructora Rino S.R.L. · Formulario B-2 · Obra X")
        self.assertEqual(rellenar("Tel. {telefonos}", ctx), "Tel. 2-2441122 / 70712345")
        self.assertEqual(rellenar("{desconocida} {nit}", ctx), "{desconocida} 1023456019")  # lo desconocido queda tal cual
        self.assertEqual(rellenar("{nit.__class__}", ctx), "{nit.__class__}")  # nada de atributos: no es str.format
        self.assertEqual(rellenar("{web}", contexto_texto(None, {"nombre": "X"}, "b1")), "")  # sin empresa: vacío, sin romper


class TestPdfConDiseno(unittest.TestCase):
    def test_encabezado_y_pie_con_datos_de_la_empresa(self):
        d = con_diseno(encabezado={"izquierda": "{empresa}", "derecha": "{proyecto}"}, pie={"izquierda": "{direccion} · Tel. {telefonos}",
                                                                                          "derecha": "Página {pagina} de {paginas}"})
        t = texto(exportar_b1_pdf(proyecto(), diseno=d, empresa=EMPRESA))
        for esperado in ("Constructora Rino S.R.L.", "Obra de prueba", "Av. Arce 2345 · Tel. 2-2441122 / 70712345", "Página 1 de 1"):
            self.assertIn(esperado, t)

    def test_total_de_paginas_correcto_en_un_documento_largo(self):
        p = proyecto()
        p["modulos"][0]["items"] = [dict(p["modulos"][0]["items"][0], numero=n, id=n) for n in range(1, 120)]
        pdf = exportar_b1_pdf(p, diseno=con_diseno(pie={"derecha": "Hoja {pagina} de {paginas}"}), empresa=EMPRESA)
        hojas = paginas(pdf)
        self.assertGreater(len(hojas), 2)
        for i, (t, _) in enumerate(hojas, start=1):
            self.assertIn(f"Hoja {i} de {len(hojas)}", t)

    def test_logo_en_el_encabezado_solo_si_se_pide_y_hay_logo(self):
        con = exportar_b1_pdf(proyecto(), diseno=con_diseno(logo="izquierda"), empresa=EMPRESA)
        self.assertEqual(paginas(con)[0][1], 1)
        self.assertEqual(paginas(exportar_b1_pdf(proyecto(), diseno=con_diseno(), empresa=EMPRESA))[0][1], 0)  # diseño sin logo
        sin_logo = {**EMPRESA, "logo": None}
        self.assertEqual(paginas(exportar_b1_pdf(proyecto(), diseno=con_diseno(logo="derecha"), empresa=sin_logo))[0][1], 0)
        roto = {**EMPRESA, "logo": b"no soy una imagen"}
        self.assertIn("FORMULARIO B-1", texto(exportar_b1_pdf(proyecto(), diseno=con_diseno(logo="centro"), empresa=roto)))  # no falla

    def test_marca_de_agua_de_texto_y_de_logo(self):
        d = con_diseno(marca_agua={"tipo": "texto", "texto": "COPIA {empresa}", "orientacion": "horizontal"})
        self.assertIn("COPIA", texto(exportar_b1_pdf(proyecto(), diseno=d, empresa=EMPRESA)))
        self.assertNotIn("BORRADOR", texto(exportar_b1_pdf(proyecto(), diseno=con_diseno(), empresa=EMPRESA)))
        d2 = con_diseno(marca_agua={"tipo": "logo", "orientacion": "horizontal"})
        self.assertEqual(paginas(exportar_b1_pdf(proyecto(), diseno=d2, empresa=EMPRESA))[0][1], 1)

    def test_bloque_de_firma_con_los_datos_del_proponente(self):
        t = texto(exportar_b1_pdf(proyecto(), diseno=con_diseno(firma=True), empresa=EMPRESA))
        for esperado in ("DATOS DEL PROPONENTE", "NIT: 1023456019", "Ing. Carla Mamani", "CIB 12345", "Firma y sello del proponente"):
            self.assertIn(esperado, t)
        self.assertNotIn("DATOS DEL PROPONENTE", texto(exportar_b1_pdf(proyecto(), diseno=con_diseno(), empresa=EMPRESA)))
        self.assertIn("Complete los datos de la empresa", texto(exportar_b1_pdf(proyecto(), diseno=con_diseno(firma=True))))

    def test_letras_colores_y_fondo(self):
        d = con_diseno(letra="serif", tamano=10, color_principal="#AA0000", color_fondo_pagina="#FFF8E1", filas_alternas=True)
        with pdfplumber.open(io.BytesIO(exportar_b2_pdf(proyecto(), diseno=d, empresa=EMPRESA))) as doc:
            fuentes = {c["fontname"].split("+")[-1] for c in doc.pages[0].chars}
            self.assertTrue(any("Serif" in f or "Times" in f for f in fuentes), fuentes)
            self.assertTrue(any(r["non_stroking_color"] is not None and tuple(round(x, 2) for x in r["non_stroking_color"]) == (0.67, 0.0, 0.0)
                                for r in doc.pages[0].rects), "falta el color principal en las bandas")
            self.assertGreater(max(c["size"] for c in doc.pages[0].chars if c["text"] == "F"), 9.9)  # título 11 pt
        for papel in ("carta", "oficio", "doble_carta"):  # y todo sigue cabiendo en cualquier hoja
            for ori in ("vertical", "horizontal"):
                self.assertIn("TOTAL PRECIO UNITARIO", texto(exportar_b2_pdf(proyecto(), papel, ori, d, EMPRESA)))

    def test_hoja_de_un_item_conserva_el_item_en_el_encabezado(self):
        p = proyecto()
        t = texto(exportar_b2_item_pdf(p, p["modulos"][0]["items"][0], diseno=predefinido("clasico"), empresa=EMPRESA))
        self.assertIn("ítem 1", t)

    def test_los_predefinidos_generan_b1_y_b2(self):
        for codigo in PREDEFINIDOS:
            for exportar in (exportar_b1_pdf, exportar_b2_pdf):
                with self.subTest(diseno=codigo, exportar=exportar.__name__):
                    self.assertTrue(exportar(proyecto(), "a4", "horizontal", predefinido(codigo), EMPRESA).startswith(b"%PDF"))


class TestExcelConDiseno(unittest.TestCase):
    def libro(self, **kw):
        from openpyxl import load_workbook
        return load_workbook(io.BytesIO(exportar_xlsx(proyecto_xlsx(), **kw)))

    def test_letra_tamano_y_colores(self):
        d = con_diseno(letra="serif", tamano=10, color_principal="#AA0000", color_cabecera_tabla="#FFE0E0")
        ws = self.libro(diseno=d, empresa=EMPRESA)["Formulario B-1"]
        self.assertEqual(ws["A5"].font.name, "Times New Roman")  # encabezado de la tabla
        self.assertEqual(ws["A5"].fill.fgColor.rgb, "00AA0000")
        self.assertEqual(ws["B8"].font.name, "Times New Roman")
        self.assertEqual(ws["A1"].font.sz, 17.5)  # título 14 × (10 / 8)

    def test_sin_diseno_el_excel_es_el_de_siempre(self):
        ws = self.libro()["Formulario B-1"]
        self.assertEqual(ws["A5"].fill.fgColor.rgb, "001D4F91")
        self.assertEqual(ws["A1"].font.sz, 14)
        self.assertEqual(ws.oddFooter.center.text, "Hoja &P de &N")
        self.assertEqual(len(ws._images), 0)

    def test_encabezado_pie_logo_y_datos_de_la_empresa(self):
        d = con_diseno(logo="izquierda", encabezado={"izquierda": "{empresa} & Cía", "derecha": "{formulario}"},
                       pie={"izquierda": "{telefonos}", "derecha": "Pág. {pagina}/{paginas}"})
        libro = self.libro(diseno=d, empresa=EMPRESA, solo="b1")
        ws = libro["Formulario B-1"]
        self.assertEqual(ws.oddHeader.left.text, "Constructora Rino S.R.L. && Cía")  # el & se escribe && en Excel
        self.assertEqual(ws.oddHeader.right.text, "Formulario B-1")
        self.assertEqual(ws.oddFooter.right.text, "Pág. &P/&N")
        self.assertEqual(len(ws._images), 1)
        # con logo: el logo va en la última columna (G) y el texto en la anterior (F), para que no se tapen
        self.assertEqual(ws["F1"].value, "Constructora Rino S.R.L.")
        self.assertIn("NIT 1023456019", ws["F2"].value)
        self.assertIsNone(ws["G1"].value)
        img = ws._images[0]
        self.assertEqual(img.anchor._from.col, 6)  # columna G
        self.assertLessEqual(img.width, ws.column_dimensions["G"].width * 7 + 5)  # no se sale de la tabla
        self.assertFalse(ws.oddFooter.center.text)  # el pie lo manda el diseño, no «Hoja X de Y»

    def test_sin_logo_el_texto_de_la_empresa_va_en_la_ultima_columna(self):
        libro = self.libro(diseno=con_diseno(logo="ninguno", color_principal="#0F766E"), empresa=EMPRESA, solo="b1")
        ws = libro["Formulario B-1"]
        self.assertEqual(len(ws._images), 0)
        self.assertEqual(ws["G1"].value, "Constructora Rino S.R.L.")


class TestServiciosYApi(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        self.Sesion = sessionmaker(bind=engine, expire_on_commit=False)
        self.db = self.Sesion()

        def sesion():
            s = self.Sesion()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = sesion

        usuario_de_prueba(app)
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        self.db.close()

    # ---- empresa
    def test_empresa_nace_vacia_y_se_actualiza(self):
        self.assertEqual(self.c.get("/configuracion/empresa").json()["nombre"], "")
        r = self.c.put("/configuracion/empresa", json={"nombre": "  Rino SRL ", "telefonos": ["2-111", " ", "7071 2345", ""], "cargo": "Gerente"})
        self.assertEqual(r.status_code, 200, r.text)
        e = r.json()
        self.assertEqual((e["nombre"], e["telefonos"], e["cargo"], e["tiene_logo"]), ("Rino SRL", ["2-111", "7071 2345"], "Gerente", False))
        self.c.put("/configuracion/empresa", json={"correo": "a@b.bo"})  # un cambio parcial no borra lo demás
        e = self.c.get("/configuracion/empresa").json()
        self.assertEqual((e["nombre"], e["correo"]), ("Rino SRL", "a@b.bo"))
        self.assertEqual(self.c.put("/configuracion/empresa", json={"nombre": "x" * 300}).status_code, 422)

    def test_logo_png_y_jpg_se_guardan_y_se_devuelven(self):
        for formato, tipo in (("PNG", "image/png"), ("JPEG", "image/jpeg")):
            r = self.c.put("/configuracion/empresa/logo", files={"archivo": ("logo.x", imagen(formato), "application/octet-stream")})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(r.json()["tiene_logo"])
            g = self.c.get("/configuracion/empresa/logo")
            self.assertEqual((g.status_code, g.headers["content-type"]), (200, tipo))
            self.assertEqual(Image.open(io.BytesIO(g.content)).size, (120, 60))
        self.assertFalse(self.c.delete("/configuracion/empresa/logo").json()["tiene_logo"])
        self.assertEqual(self.c.get("/configuracion/empresa/logo").status_code, 404)

    def test_logo_invalido_se_rechaza(self):
        casos = {"texto": b"hola, esto no es una imagen", "vacio": b"", "grande": imagen("PNG", (4100, 10)),
                 "pesado": b"\x89PNG\r\n\x1a\n" + b"0" * 1_100_000}
        for nombre, contenido in casos.items():
            r = self.c.put("/configuracion/empresa/logo", files={"archivo": (f"{nombre}.png", contenido, "image/png")})
            self.assertEqual(r.status_code, 422, nombre)
        gif = io.BytesIO()
        Image.new("P", (10, 10)).save(gif, "GIF")
        self.assertEqual(self.c.put("/configuracion/empresa/logo", files={"archivo": ("a.gif", gif.getvalue(), "image/gif")}).status_code, 422)
        self.assertFalse(self.c.get("/configuracion/empresa").json()["tiene_logo"])

    # ---- diseños
    def test_listar_incluye_predefinidos_y_variables(self):
        r = self.c.get("/disenos").json()
        self.assertEqual([d["clave"] for d in r["disenos"]], [f"predefinido:{c}" for c in PREDEFINIDOS])
        self.assertIn("telefonos", [v["nombre"] for v in r["variables"]])

    def test_guardar_actualizar_y_borrar_un_diseno_propio(self):
        definicion = con_diseno(color_principal="#005500", firma=True).model_dump()
        r = self.c.post("/disenos", json={"nombre": "Mi diseño", "definicion": definicion})
        self.assertEqual(r.status_code, 201, r.text)
        d = r.json()
        self.assertEqual((d["clave"], d["propio"], d["definicion"]["color_principal"]), (f"propio:{d['id']}", True, "#005500"))
        self.assertEqual(self.c.post("/disenos", json={"nombre": "Mi diseño", "definicion": definicion}).status_code, 422)  # repetido
        self.assertEqual(self.c.post("/disenos", json={"nombre": "Sobrio", "definicion": definicion}).status_code, 422)  # nombre de la app
        self.assertEqual(self.c.post("/disenos", json={"nombre": " ", "definicion": definicion}).status_code, 422)
        self.assertEqual(self.c.post("/disenos", json={"nombre": "Malo", "definicion": {"color_principal": "rojo"}}).status_code, 422)
        definicion["tamano"] = 9.5
        r = self.c.put(f"/disenos/{d['id']}", json={"nombre": "Mi diseño 2", "definicion": definicion})
        self.assertEqual((r.status_code, r.json()["nombre"], r.json()["definicion"]["tamano"]), (200, "Mi diseño 2", 9.5))
        self.assertEqual(self.c.put("/disenos/999", json={"nombre": "x", "definicion": definicion}).status_code, 404)
        self.assertEqual(self.c.delete(f"/disenos/{d['id']}").status_code, 204)
        self.assertEqual(self.c.delete(f"/disenos/{d['id']}").status_code, 404)
        self.assertEqual(len(self.c.get("/disenos").json()["disenos"]), len(PREDEFINIDOS))

    def test_resolver(self):
        self.assertEqual(srv.resolver_diseno(self.db, None), predefinido("clasico"))
        self.assertEqual(srv.resolver_diseno(self.db, "predefinido:sobrio").letra, "serif")
        for malo in ("predefinido:nada", "propio:77", "otro:1", "propio:x"):
            with self.assertRaises(LookupError):
                srv.resolver_diseno(self.db, malo)

    # ---- vista previa y formularios con diseño
    def test_vista_previa_con_ejemplo_y_con_empresa(self):
        self.c.put("/configuracion/empresa", json={"nombre": "Rino SRL"})
        d = con_diseno(encabezado={"izquierda": "{empresa}"}).model_dump()
        for formulario in ("b1", "b2"):
            r = self.c.post("/disenos/vista-previa", json={"definicion": d, "formulario": formulario, "papel": "oficio", "orientacion": "horizontal"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.headers["content-type"], "application/pdf")
            t = texto(r.content)
            self.assertIn("Rino SRL", t)
            self.assertIn(f"FORMULARIO B-{formulario[-1]}", t)
            self.assertIn("Vivienda unifamiliar (ejemplo)" if formulario == "b1" else "CONTRAPISO", t)
        self.assertEqual(self.c.post("/disenos/vista-previa", json={"definicion": {"letra": "x"}}).status_code, 422)
        self.assertEqual(self.c.post("/disenos/vista-previa", json={"definicion": d, "proyecto_id": 999}).status_code, 404)

    def test_pdf_y_excel_de_un_proyecto_usan_el_diseno_elegido(self):
        from app.importers.b1_parser import ItemB1, ModuloB1, ResultadoB1
        from app.services import proyectos as proy
        item = ItemB1(numero=1, descripcion="RETIRO", descripcion_original="RETIRO", unidad="m²", unidad_normalizada="m2",
                      cantidad=__import__("decimal").Decimal("10"), cantidad_texto="10,00", orden=1, pagina=1, modulo_codigo="M01")
        p = proy.crear_desde_b1(self.db, ResultadoB1(modulos=[ModuloB1("M01", "PRELIMINARES", 1, [item])], alertas=[], estrategia="x"),
                                "Demo", "demo.pdf")
        proy.actualizar_precio(self.db, p.modulos[0].items[0].id, "12.50")
        self.c.put("/configuracion/empresa", json={"nombre": "Rino SRL", "telefonos": ["2-2441122"]})
        g = self.c.post("/disenos", json={"nombre": "Con empresa", "definicion": con_diseno(
            encabezado={"izquierda": "{empresa}"}, marca_agua={"tipo": "texto", "texto": "COPIA", "orientacion": "horizontal"}).model_dump()}).json()
        r = self.c.get(f"/proyectos/{p.id}/pdf/b1", params={"diseno": g["clave"]})
        self.assertEqual(r.status_code, 200, r.text)
        t = texto(r.content)
        self.assertIn("Rino SRL", t)
        self.assertIn("COPIA", t)
        self.assertNotIn("COPIA", texto(self.c.get(f"/proyectos/{p.id}/pdf/b1").content))  # sin diseño: el Clásico
        self.assertEqual(self.c.get(f"/proyectos/{p.id}/pdf/b1", params={"diseno": "propio:999"}).status_code, 404)
        self.assertEqual(self.c.get(f"/proyectos/items/{p.modulos[0].items[0].id}/pdf-b2", params={"diseno": g["clave"]}).status_code, 200)
        x = self.c.post(f"/proyectos/{p.id}/exportar", json={"solo": "b1", "diseno": "predefinido:sobrio"})
        self.assertEqual(x.status_code, 200, x.text)
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(x.content))["Formulario B-1"]
        self.assertEqual(ws["A1"].font.name, "Times New Roman")
        self.assertEqual(ws.oddHeader.left.text, "Rino SRL")
        self.assertEqual(self.c.post(f"/proyectos/{p.id}/exportar", json={"diseno": "propio:999"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
