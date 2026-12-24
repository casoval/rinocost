"""Incidencia / Pareto y vistas de columnas guardadas."""
import unittest
from decimal import Decimal as D

from app.costos import incidencia
from tests.test_vista_columnas import HAY, Aislamiento, ConVista


class Incidencia(unittest.TestCase):
    def test_porcentajes_pareto_y_clases(self):
        items, pesos = incidencia.calcular([[D(10), D(80)], [D(6), None, D(4)]])
        self.assertEqual(pesos, ["90.00", "10.00"])
        self.assertEqual(items[0][1], {"inc_modulo": "88.89", "inc_proyecto": "80.00", "inc_acumulada": "80.00", "abc": "A"})
        self.assertEqual((items[0][0]["inc_acumulada"], items[0][0]["abc"]), ("90.00", "B"))
        self.assertEqual((items[1][0]["inc_acumulada"], items[1][0]["abc"]), ("96.00", "B"))
        self.assertEqual((items[1][2]["inc_acumulada"], items[1][2]["abc"]), ("100.00", "C"))
        self.assertEqual(items[1][1], {})  # sin total no se inventa nada

    def test_sin_total_no_divide_por_cero(self):
        self.assertEqual(incidencia.calcular([[None], []]), ([[{}], []], [None, None]))


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Vistas(ConVista):
    def test_el_proyecto_trae_el_analisis(self):
        p = self.get()
        self.assertEqual([m["incidencia"] for m in p["modulos"]], ["66.67", "33.33"])
        self.assertEqual(p["modulos"][0]["items"][0]["analisis"]["inc_modulo"], "50.00")

    def test_el_excel_y_el_pdf_llevan_el_analisis(self):
        import io
        from openpyxl import load_workbook
        from pypdf import PdfReader
        self.poner([{"id": "descripcion"}, {"id": "total"}, {"id": "inc_proyecto", "visible": True}, {"id": "abc", "visible": True}])
        r = self.c.post(f"/proyectos/{self.pid}/exportar", json={})
        self.assertEqual(r.status_code, 200, r.text[:200])
        hoja = load_workbook(io.BytesIO(r.content))["Mi presupuesto"]
        valores = [c for fila in hoja.iter_rows(values_only=True) for c in fila]
        self.assertIn("Incidencia en el proyecto", valores)
        self.assertIn(33.33, valores)
        r = self.c.get(f"/proyectos/{self.pid}/pdf/tabla")
        texto = " ".join(PdfReader(io.BytesIO(r.content)).pages[0].extract_text().split())
        self.assertIn("33,33 %", texto)
        self.assertIn("100,00 %", texto)

    def test_guardar_y_aplicar_en_otro_proyecto(self):
        prov = self.columna("Proveedor", "texto")
        self.columna("Nota", "texto")
        self.poner([{"id": "abc", "visible": True}, {"id": "x:" + prov["clave"], "visible": True, "ancho": 220},
                    {"id": "descripcion"}, {"id": "total", "ancho": 150}, {"id": "cantidad", "visible": False}])
        r = self.c.post("/vistas-columnas", json={"nombre": "Costos", "proyecto_id": self.pid})
        self.assertEqual(r.status_code, 201, r.text)
        vid = r.json()["id"]
        otro = self.c.post("/proyectos", json={"nombre": "Otra"}).json()["id"]
        r = self.c.post(f"/proyectos/{otro}/columnas", json={"titulo": "Nota", "tipo": "texto"})
        self.assertEqual(r.status_code, 201, r.text)
        out = self.c.post(f"/vistas-columnas/{vid}/aplicar", json={"proyecto_id": otro}).json()
        self.assertIn("Proveedor", out["avisos"][0])
        v = {e["id"]: e for e in out["vista_columnas"]}
        self.assertEqual([e["id"] for e in out["vista_columnas"]][:3], ["abc", "descripcion", "total"])
        self.assertEqual((v["abc"]["visible"], v["cantidad"]["visible"], v["total"]["ancho"]), (True, False, 150))
        self.assertEqual(out["columnas"][0]["config"]["visible"], True)  # «Nota» se veía en la vista guardada

    def test_el_mismo_nombre_reemplaza_y_se_borra(self):
        a = self.c.post("/vistas-columnas", json={"nombre": "Cliente", "proyecto_id": self.pid}).json()
        b = self.c.post("/vistas-columnas", json={"nombre": "  cliente ", "proyecto_id": self.pid}).json()
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(self.c.get("/vistas-columnas").json()), 1)
        self.assertEqual(self.c.delete(f"/vistas-columnas/{a['id']}").status_code, 204)
        self.assertEqual(self.c.get("/vistas-columnas").json(), [])
        self.assertEqual(self.c.post("/vistas-columnas", json={"nombre": " ", "proyecto_id": self.pid}).status_code, 422)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class VistasDeOtraPersona(Aislamiento):
    def test_no_se_ven_ni_se_tocan(self):
        self._como(1)
        pid = self.c.post("/proyectos", json={"nombre": "Mío"}).json()["id"]
        vid = self.c.post("/vistas-columnas", json={"nombre": "Privada", "proyecto_id": pid}).json()["id"]
        self._como(2)
        self.assertEqual(self.c.get("/vistas-columnas").json(), [])
        self.assertEqual(self.c.delete(f"/vistas-columnas/{vid}").status_code, 404)
        otro = self.c.post("/proyectos", json={"nombre": "Suyo"}).json()["id"]
        self.assertEqual(self.c.post(f"/vistas-columnas/{vid}/aplicar", json={"proyecto_id": otro}).status_code, 404)
        self.assertEqual(self.c.post("/vistas-columnas", json={"nombre": "x", "proyecto_id": pid}).status_code, 404)
