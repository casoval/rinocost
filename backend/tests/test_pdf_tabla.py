"""PDF «Mi presupuesto» (la tabla según la vista) y anchos de columna guardados en la vista."""
import io
import unittest

from pypdf import PdfReader

from app.exportadores.pdf_tabla import exportar_tabla_pdf

try:
    from test_vista_columnas import HAY, ConVista
except ImportError:
    from tests.test_vista_columnas import HAY, ConVista



def _proyecto(visibles, columnas=(), extra=None):
    ids = list(visibles)
    if "descripcion" not in ids:
        ids.insert(0, "descripcion")
    item = {"numero": 1, "etiqueta": "1", "descripcion": "Muro de ladrillo", "unidad": "m2", "cantidad": "100", "cantidad_texto": "100",
            "precio_unitario": "62.50", "total": "6250.00", "costos_unitarios": {"materiales": "44"}, "costos_parciales": {"materiales": "4400"},
            "extras": {"prov": "Ferretería Sur"}, "calculados": {}}
    item.update(extra or {})
    return {"nombre": "Obra", "columnas": list(columnas), "vista_columnas": [{"id": i, "visible": True} for i in ids]
            + [{"id": i, "visible": False} for i in ("n", "unidad", "cantidad", "precio", "total") if i not in ids],
            "numeracion": {}, "total": "6250.00", "totales_costos": {"materiales": "4400"}, "totales_extras": {},
            "modulos": [{"codigo": "M01", "nombre": "Obra gruesa", "items": [item], "total": "6250.00",
                         "totales_costos": {"materiales": "4400"}, "totales_extras": {}}]}


def _texto(pdf: bytes) -> str:
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages).split())


PROV = {"clave": "prov", "titulo": "Proveedor", "tipo": "texto", "config": {"ancho": 160}}


class TestPdfTabla(unittest.TestCase):
    def test_solo_las_visibles_y_en_su_orden(self):
        t = _texto(exportar_tabla_pdf(_proyecto(["x:prov", "n", "descripcion", "parcial_materiales"], [PROV])))
        self.assertLess(t.index("Proveedor"), t.index("Descripción"))
        self.assertIn("Ferretería Sur", t)
        self.assertIn("4.400,00", t)
        self.assertNotIn("Formulario B-1 ·", t)
        self.assertNotIn("Cantidad", t)
        self.assertNotIn("Precio unitario", t)

    def test_totales_de_modulo_y_proyecto(self):
        t = _texto(exportar_tabla_pdf(_proyecto(["n", "descripcion", "total"])))
        self.assertIn("Subtotal M01", t)
        self.assertIn("TOTAL GENERAL", t)
        self.assertEqual(t.count("6.250,00"), 3)  # el ítem, el subtotal y el total

    def test_muchas_columnas_se_parten_repitiendo_la_descripcion(self):
        from app.services.vista_columnas import INTEGRADAS
        t = _texto(exportar_tabla_pdf(_proyecto(INTEGRADAS), orientacion="vertical"))
        self.assertIn("sección 2 de", t)
        self.assertGreaterEqual(t.count("Muro de ladrillo"), 2)
        self.assertIn("Impuestos (parcial)", t)

    def test_sin_dato_queda_vacio(self):
        t = _texto(exportar_tabla_pdf(_proyecto(["n", "descripcion", "utilidad"], extra={"costos_unitarios": {}})))
        self.assertNotIn("0,00", t.split("Muro de ladrillo")[1].split("Hoja de trabajo")[0])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAY, "Faltan dependencias.")
class AnchosYRuta(ConVista):
    def anchos(self):
        return {e["id"]: e.get("ancho") for e in self.get()["vista_columnas"] if e.get("ancho")}

    def test_el_ancho_se_guarda_se_conserva_se_acota_y_se_quita(self):
        self.poner([{"id": "precio", "ancho": 150}, {"id": "n", "ancho": 5}, {"id": "total", "ancho": 4000}])
        self.assertEqual(self.anchos(), {"precio": 150, "n": 40, "total": 600})
        self.poner([{"id": "precio", "visible": False}])  # sin decir el ancho: se queda
        self.assertEqual(self.anchos()["precio"], 150)
        self.poner([{"id": "precio", "ancho": None}])
        self.assertNotIn("precio", self.anchos())
        self.poner([])  # restablecer
        self.assertEqual(self.anchos(), {})

    def test_el_ancho_de_una_propia_vive_en_su_columna(self):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "Proveedor", "tipo": "texto"})
        clave = r.json()["columnas"][0]["clave"]
        out = self.poner([{"id": f"x:{clave}", "ancho": 20}])
        self.assertEqual(out["columnas"][0]["config"]["ancho"], 60)
        self.assertEqual(self.get()["columnas"][0]["config"]["ancho"], 60)

    def test_la_ruta_del_pdf(self):
        r = self.c.get(f"/proyectos/{self.pid}/pdf/tabla")
        self.assertEqual(r.status_code, 200, r.text[:200])
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(self.c.get("/proyectos/99999/pdf/tabla").status_code, 404)
