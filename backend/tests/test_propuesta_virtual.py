"""Propuesta virtual (SICOES/RUPE): lector del Formulario 100, proyecto con códigos y archivos para importar al RUPE."""
import importlib.util
import io
import os
import unittest
import zipfile

from openpyxl import Workbook, load_workbook

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth.pruebas import usuario_de_prueba
    from app.db.base import Base
    from app.db.session import get_db
    from app.importers.form100_parser import parse_form100
    from app.main import app
    from app.services import unidades


def form100(filas=None, cuce="CUCE: 26-0389-00-1698236-2-1", cabecera=True) -> bytes:
    """Excel como el que baja el SICOES (hoja «Volúmenes»)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Volúmenes"
    ws["A1"], ws["A2"], ws["A3"] = "VOLÚMENES DE OBRA", "DESCRIPCIÓN DEL PROCESO: CONSTRUCCION - PRUEBA", cuce
    if cabecera:
        for i, t in enumerate(["#", "Código", "Descripción", "Unidad", "Cantidad"], start=1):
            ws.cell(4, i, t)
    filas = filas if filas is not None else [
        (1, 1045596, "INSTALACION DE FAENAS", "GLB", 1.0),
        (2, 1045599, "EXCAVACIÓN MANUAL (0-2 M) TERRENO SEMIDURO", "M3", 49.13),
        (3, 1045600, "ESTUDIO DE SUELOS", "GBL", 1.0),
    ]
    for r, fila in enumerate(filas, start=5):
        for c, v in enumerate(fila, start=1):
            ws.cell(r, c, v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@unittest.skipUnless(HAY, "Faltan dependencias.")
class LectorForm100(unittest.TestCase):
    def test_lee_items_codigos_y_encabezado(self):
        r = parse_form100(form100())
        self.assertEqual(r.cuce, "26-0389-00-1698236-2-1")
        self.assertEqual(r.proceso, "CONSTRUCCION - PRUEBA")
        self.assertEqual([i.codigo for i in r.items()], ["1045596", "1045599", "1045600"])
        self.assertEqual(str(r.items()[1].cantidad), "49.13")  # sin ruido binario
        self.assertEqual(r.items()[2].unidad_normalizada, "glb")  # GBL
        self.assertEqual(r.alertas, [])

    def test_alertas(self):
        r = parse_form100(form100([
            (1, 111, "A", "M2", 1), (2, 111, "B", "M2", 1), (4, None, "C", "", "x"), (5, 222, "D", "M3", 0)]))
        codigos = {a.codigo for a in r.alertas}
        self.assertTrue({"codigo_duplicado", "codigo_faltante", "unidad_vacia", "cantidad_invalida", "cantidad_cero", "numeracion_salteada"} <= codigos)

    def test_sin_cabecera(self):
        r = parse_form100(form100(cabecera=False))
        self.assertEqual([a.codigo for a in r.alertas], ["sin_cabecera"])

    @unittest.skipUnless(os.environ.get("FORM100_XLSX"), "Define FORM100_XLSX con el Excel real del SICOES.")
    def test_archivo_real(self):
        r = parse_form100(os.environ["FORM100_XLSX"])
        self.assertEqual(r.total_items, 131)
        self.assertEqual(r.items()[0].codigo, "1045596")
        self.assertEqual(r.cuce, "26-0389-00-1698236-2-1")
        self.assertFalse([a for a in r.alertas if a.nivel == "error"])


@unittest.skipUnless(HAY, "Faltan dependencias.")
class ApiPropuestaVirtual(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        with self.S() as db:
            unidades.sembrar(db)

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def importar(self, contenido=None, nombre="Obra virtual"):
        r = self.c.post("/proyectos/importar-form100", data={"nombre": nombre},
                        files={"archivo": ("VolumenesItem.xlsx", contenido or form100(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def linea(self, item_id, tipo, nombre, unidad, cant, precio):
        r = self.c.post(f"/proyectos/items/{item_id}/lineas", json={"tipo": tipo, "descripcion": nombre, "unidad": unidad, "cantidad": cant, "precio_unitario": precio})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def armado(self):
        p = self.importar()
        items = p["modulos"][0]["items"]
        self.linea(items[0]["id"], "mano_obra", "Albañil", "hr", "4,5", "18")
        self.linea(items[0]["id"], "material", "Clavos", "kg", "0,5", "10,3")
        self.linea(items[1]["id"], "mano_obra", "Albañil", "hr", "2", "18")
        self.linea(items[1]["id"], "equipo", "Volqueta", "hr", "0,1", "120")
        self.linea(items[2]["id"], "mano_obra", "Peón", "hr", "1", "10")
        return self.c.get(f"/proyectos/{p['id']}").json()

    def test_importar_guarda_modalidad_cuce_y_codigos(self):
        p = self.importar()
        self.assertEqual(p["modalidad"], "virtual")
        self.assertEqual(p["cuce"], "26-0389-00-1698236-2-1")
        self.assertEqual([i["codigo"] for i in p["modulos"][0]["items"]], ["1045596", "1045599", "1045600"])
        self.assertEqual(self.c.get("/proyectos").json()[0]["modalidad"], "virtual")

    def test_nombre_sale_del_proceso_si_no_se_da(self):
        r = self.c.post("/proyectos/importar-form100", files={"archivo": ("v.xlsx", form100(), "application/octet-stream")})
        self.assertEqual(r.json()["nombre"], "CONSTRUCCION - PRUEBA")

    def test_rechaza_pdf_y_excel_ajeno(self):
        r = self.c.post("/proyectos/importar-form100", files={"archivo": ("b1.pdf", b"%PDF", "application/pdf")})
        self.assertEqual(r.status_code, 400)
        wb = Workbook(); wb.active["A1"] = "hola"; b = io.BytesIO(); wb.save(b)
        r = self.c.post("/proyectos/importar-form100", files={"archivo": ("x.xlsx", b.getvalue(), "application/octet-stream")})
        self.assertEqual(r.status_code, 422)

    def test_duplicar_conserva_codigos(self):
        p = self.importar()
        d = self.c.post(f"/proyectos/{p['id']}/duplicar").json()
        self.assertEqual(d["modalidad"], "virtual")
        self.assertEqual(d["modulos"][0]["items"][0]["codigo"], "1045596")

    def test_verificacion_detecta_items_sin_apu(self):
        p = self.importar()
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertFalse(v["listo"])
        self.assertEqual(sum(1 for x in v["problemas"] if x["codigo"] == "item_sin_apu"), 3)
        r = self.c.get(f"/proyectos/{p['id']}/rupe/cantidades")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.c.get(f"/proyectos/{p['id']}/rupe/cantidades?forzar=true").status_code, 200)

    def test_archivos_con_la_estructura_del_rupe(self):
        p = self.armado()
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertTrue(v["listo"], v["problemas"])
        self.assertEqual(v["recursos"], {"material": 1, "mano_obra": 2, "equipo": 1})

        ws = load_workbook(io.BytesIO(self.c.get(f"/proyectos/{p['id']}/rupe/b3_mano_obra").content)).active
        self.assertEqual(ws["B1"].value, "MANO DE OBRA")
        self.assertEqual([c.value for c in ws[2][:4]], ["Nº", "DESCRIPCIÓN", "UNIDAD", "PRECIO UNITARIO"])
        self.assertEqual([c.value for c in ws[3][:4]], [1, "Albañil", "Hora", 18])   # «hr» → «Hora», como el ejemplo del RUPE
        self.assertEqual([c.value for c in ws[4][:4]], [2, "Peón", "Hora", 10])
        self.assertEqual(ws["A5"].value, "*")
        self.assertTrue(ws["A6"].value.startswith("Nota.-"))

        libro = load_workbook(io.BytesIO(self.c.get(f"/proyectos/{p['id']}/rupe/cantidades").content))
        self.assertEqual(libro.sheetnames, ["PPTO. MATERIALES", "PPTO. MANO DE OBRA", "PPTO. MAQUINARIA Y EQUIPO"])
        mo = libro["PPTO. MANO DE OBRA"]
        self.assertEqual(mo["B1"].value, "MANO DE OBRA-INSUMOS")
        self.assertEqual((mo["A3"].value, mo["B3"].value), (">1045596", "INSTALACION DE FAENAS"))
        self.assertEqual([c.value for c in mo[4][:6]], [1, "Albañil", "Hora", 4.5, 18, 81])
        self.assertEqual(mo["A5"].value, ">1045599")
        self.assertEqual([c.value for c in mo[6][:6]], [1, "Albañil", "Hora", 2, 18, 36])
        self.assertEqual(mo["A9"].value, "*")
        eq = libro["PPTO. MAQUINARIA Y EQUIPO"]  # solo los ítems que tienen equipo
        self.assertEqual([eq["A3"].value, eq["A4"].value], [">1045599", 1])
        self.assertEqual(eq["F4"].value, 12)

    def test_precio_distinto_del_mismo_recurso_es_error(self):
        p = self.importar()
        items = p["modulos"][0]["items"]
        self.linea(items[0]["id"], "mano_obra", "Albañil", "hr", "1", "18")
        self.linea(items[1]["id"], "mano_obra", "Albañil", "hr", "1", "20")
        self.linea(items[2]["id"], "mano_obra", "Peón", "hr", "1", "10")
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertIn("precio_distinto", [x["codigo"] for x in v["problemas"]])
        self.assertFalse(v["listo"])

    def test_conflicto_trae_los_datos_para_corregirlo(self):
        p = self.importar()
        it = p["modulos"][0]["items"]
        self.linea(it[0]["id"], "mano_obra", "Albañil", "hr", "1", "18")
        self.linea(it[1]["id"], "mano_obra", "ALBAÑIL", "hr", "1", "20")
        self.linea(it[2]["id"], "mano_obra", "Peón", "hr", "1", "10")
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        c = next(x for x in v["problemas"] if x["codigo"] == "precio_distinto")
        self.assertEqual([q["precio"] for q in c["datos"]["precios"]], ["18.00000", "20.00000"])
        self.assertEqual(c["datos"]["precios"][1]["items"], [2])
        # con la clave que viene en el aviso se corrige de una vez, con el endpoint de siempre
        r = self.c.post(f"/proyectos/{p['id']}/precio-recurso", json={"clave": c["datos"]["clave"], "precio_unitario": "18"})
        self.assertEqual(r.status_code, 200, r.text)
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertNotIn("precio_distinto", [x["codigo"] for x in v["problemas"]])
        self.assertTrue(v["listo"] or all(x["codigo"] == "item_sin_apu" for x in v["problemas"] if x["nivel"] == "error"))

    def test_mismo_recurso_en_dos_unidades_es_error(self):
        p = self.importar()
        it = p["modulos"][0]["items"]
        self.linea(it[0]["id"], "material", "Cemento", "kg", "1", "1,5")
        self.linea(it[1]["id"], "material", "Cemento", "bolsa", "1", "75")
        self.linea(it[2]["id"], "mano_obra", "Peón", "hr", "1", "10")
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertIn("recurso_repetido", [x["codigo"] for x in v["problemas"] if x["nivel"] == "error"])

    def test_el_nombre_de_cantidades_es_el_del_b3(self):
        p = self.importar()
        it = p["modulos"][0]["items"]
        self.linea(it[0]["id"], "mano_obra", "Albañil", "hr", "1", "18")
        self.linea(it[1]["id"], "mano_obra", "ALBAÑIL", "hr", "2", "18")
        self.linea(it[2]["id"], "mano_obra", "Peón", "hr", "1", "10")
        libro = load_workbook(io.BytesIO(self.c.get(f"/proyectos/{p['id']}/rupe/cantidades?forzar=true").content))
        nombres = {c.value for c in libro["PPTO. MANO DE OBRA"]["B"]}
        self.assertIn("Albañil", nombres)
        self.assertNotIn("ALBAÑIL", nombres)

    def test_linea_pendiente_es_error(self):
        p = self.importar()
        it = p["modulos"][0]["items"]
        self.linea(it[0]["id"], "mano_obra", "Albañil", "hr", None, "18")
        v = self.c.get(f"/proyectos/{p['id']}/rupe/verificacion").json()
        self.assertIn("linea_pendiente", [x["codigo"] for x in v["problemas"]])

    def test_zip_y_control(self):
        p = self.armado()
        z = zipfile.ZipFile(io.BytesIO(self.c.get(f"/proyectos/{p['id']}/rupe/todo").content))
        self.assertEqual(sorted(z.namelist()), ["B3-MANO_DE_OBRA.xlsx", "B3-MAQUINARIA_Y_EQUIPO.xlsx", "B3-MATERIALES.xlsx", "CONTROL_PRESUPUESTO.xlsx", "FORM_CANTIDADES.xlsx"])
        ctl = load_workbook(io.BytesIO(z.read("CONTROL_PRESUPUESTO.xlsx")))
        self.assertEqual(ctl.sheetnames, ["Factores de incidencia", "Precios por ítem", "Revisión"])
        precios = ctl["Precios por ítem"]
        fila = [c.value for c in precios[4]]
        self.assertEqual(fila[0], "1045596")
        # el precio del ítem 1 con el B-2 de Bolivia coincide con el que calculó la app (diferencia 0)
        self.assertEqual(fila[10], fila[12])
        self.assertEqual(fila[13], 0)

    def test_archivo_inexistente(self):
        p = self.importar()
        self.assertEqual(self.c.get(f"/proyectos/{p['id']}/rupe/nada").status_code, 404)


if __name__ == "__main__":
    unittest.main()
