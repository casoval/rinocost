"""La hoja «Mi presupuesto» del Excel sigue la vista de columnas del proyecto: las que se ven y en su orden (también las de costos), con subtotales vivos.
Se recalcula con LibreOffice y se compara celda por celda con lo que devuelve la aplicación."""
import importlib.util
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from copy import deepcopy
from decimal import Decimal

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth.pruebas import usuario_de_prueba
    from app.db.base import Base
    from app.db.models import ColumnaProyecto
    from app.db.session import get_db
    from app.exportadores import moneda_doc
    from app.exportadores.excel import exportar_xlsx
    from app.main import app
    from app.services import unidades
    from tests.test_ajuste import _armar

VISIBLES = ["n", "descripcion", "total", "precio", "b2_mano_obra", "parcial_b2_mano_obra", "parcial_directo", "utilidad"]
TITULOS_VISIBLES = ["Ítem", "Descripción", "Precio Total", "Precio Unitario", "Total mano de obra (B-2)", "Total mano de obra B-2 (parcial)", "Costo directo (parcial)",
                    "Utilidad", "Doble utilidad", "Total más 10", "Cantidad por dos"]


def entorno():
    """Un cliente con un proyecto de prueba que tiene APU reales (Muro ×100, Piso ×50, Pintura ×200 y «Global» sin APU)."""
    e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(e)
    S = sessionmaker(bind=e, expire_on_commit=False)
    with S() as db:
        unidades.sembrar(db)
        pid = _armar(db).id

    def get_db_():
        db = S()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = get_db_
    usuario_de_prueba(app)
    return TestClient(app), pid, S


def poner_vista(c, pid, visibles, claves_propias=()):
    """Deja visibles SOLO `visibles` (ids integrados, en ese orden) y luego las propias indicadas; el resto, ocultas."""
    p = c.get(f"/proyectos/{pid}").json()
    todos = [e["id"] for e in p["vista_columnas"]]
    pedidos = list(visibles) + ["x:" + k for k in claves_propias]
    entradas = [{"id": i, "visible": True} for i in pedidos] + [{"id": i, "visible": False} for i in todos if i not in pedidos and i != "descripcion"]
    r = c.put(f"/proyectos/{pid}/vista-columnas", json={"columnas": entradas})
    assert r.status_code == 200, r.text


def formula(c, pid, titulo, texto):
    r = c.post(f"/proyectos/{pid}/columnas", json={"titulo": titulo, "tipo": "formula", "config": {"formula": texto, "decimales": 2}})
    assert r.status_code == 201, r.text
    return r.json()["columnas"][-1]["clave"]


def a_float(v):
    return None if v in (None, "") else float(v)


@unittest.skipUnless(HAY and SOFFICE, "Faltan dependencias o LibreOffice.")
class ExcelSegunLaVista(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.dependency_overrides.clear)
        c, pid, _ = entorno()
        cls.c, cls.pid = c, pid
        claves = [formula(c, pid, "Doble utilidad", "[Utilidad]*2"), formula(c, pid, "Total más 10", "[Total]*1.1"), formula(c, pid, "Cantidad por dos", "[Cantidad]*2")]
        poner_vista(c, pid, VISIBLES, claves)
        cls.claves = claves
        cls.proy = c.get(f"/proyectos/{pid}").json()
        tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, tmp, True)
        origen = os.path.join(tmp, "e.xlsx")
        with open(origen, "wb") as f:
            f.write(c.post(f"/proyectos/{pid}/exportar", json={}).content)
        salida = os.path.join(tmp, "recalculado")
        os.makedirs(salida)
        r = subprocess.run([SOFFICE, f"-env:UserInstallation=file://{tmp}/perfil", "--headless", "--convert-to", "xlsx", "--outdir", salida, origen],
                           capture_output=True, text=True, timeout=180)
        assert r.returncode == 0, r.stderr
        cls.wf = load_workbook(origen)["Mi presupuesto"]
        cls.wv = load_workbook(os.path.join(salida, "e.xlsx"), data_only=True)["Mi presupuesto"]
        cls.col = {str(x.value): x.column for x in cls.wf[5] if x.value}
        cls.fila = {row[1].value: row[0].row for row in cls.wv.iter_rows(min_row=6) if isinstance(row[1].value, str)}
        cls.items = {i["descripcion"]: i for m in cls.proy["modulos"] for i in m["items"]}

    def visible(self, titulo):
        return self.col[titulo]

    def v(self, titulo, fila):
        return self.wv.cell(self.fila[fila], self.col[titulo]).value

    def test_los_encabezados_son_los_de_la_vista_y_en_su_orden(self):
        a_la_vista = [str(x.value) for x in self.wf[5] if x.value and not self.wf.column_dimensions[x.column_letter].hidden]
        self.assertEqual(a_la_vista, TITULOS_VISIBLES)

    def test_lo_que_una_formula_necesita_va_oculto_y_marcado_como_auxiliar(self):
        ocultas = [str(x.value) for x in self.wf[5] if x.value and self.wf.column_dimensions[x.column_letter].hidden]
        self.assertIn("Cantidad (auxiliar)", ocultas)                       # la vista la oculta, pero el total y una fórmula la usan
        self.assertIn("Utilidad (por unidad, auxiliar)", ocultas)           # el valor exacto del APU para la fórmula
        self.assertNotIn("Unidad", [str(x.value) for x in self.wf[5]])      # nadie la usa: no está
        self.assertNotIn("Unidad (auxiliar)", ocultas)

    def test_las_columnas_de_costos_muestran_lo_que_calculo_la_aplicacion(self):
        for nombre in ("Muro", "Piso", "Pintura"):
            it = self.items[nombre]
            self.assertAlmostEqual(self.v("Total mano de obra (B-2)", nombre), float(it["costos_unitarios"]["b2_mano_obra"]), places=2)
            self.assertAlmostEqual(self.v("Total mano de obra B-2 (parcial)", nombre), float(it["costos_parciales"]["b2_mano_obra"]), places=2)
            self.assertAlmostEqual(self.v("Costo directo (parcial)", nombre), float(it["costos_parciales"]["directo"]), places=2)
            self.assertAlmostEqual(self.v("Utilidad", nombre), float(it["costos_unitarios"]["utilidad"]), places=2)
        self.assertIsNone(self.v("Utilidad", "Global"))   # sin APU: vacío, nunca un número inventado

    def test_el_precio_total_se_recalcula_igual_que_en_la_aplicacion(self):
        for nombre in ("Muro", "Piso", "Pintura"):
            self.assertAlmostEqual(self.v("Precio Total", nombre), float(self.items[nombre]["total"]), places=2)

    def test_los_subtotales_y_el_total_general_son_vivos_y_coinciden_con_el_servidor(self):
        m1, m2 = self.proy["modulos"]
        filas = {str(row[1].value): row[0].row for row in self.wv.iter_rows(min_row=6) if row[1].value}
        for etiqueta, tot in ((f"Subtotal {m1['codigo']}", m1["totales_costos"]), (f"Subtotal {m2['codigo']}", m2["totales_costos"]), ("TOTAL GENERAL", self.proy["totales_costos"])):
            r = filas[etiqueta]
            self.assertAlmostEqual(self.wv.cell(r, self.col["Total mano de obra B-2 (parcial)"]).value, float(tot["b2_mano_obra"]), places=2, msg=etiqueta)
            self.assertAlmostEqual(self.wv.cell(r, self.col["Costo directo (parcial)"]).value, float(tot["directo"]), places=2, msg=etiqueta)
        self.assertAlmostEqual(self.wv.cell(filas["TOTAL GENERAL"], self.col["Precio Total"]).value, float(self.proy["total"]), places=2)
        formulas = [str(c.value) for f in self.wf.iter_rows(min_row=6) for c in f if isinstance(c.value, str) and c.value.startswith("=SUBTOTAL(9,")]
        self.assertGreaterEqual(len(formulas), 3 * 3)   # total + 2 parciales, en dos módulos y el total general (no son valores pegados)
        # los costos «por unidad» no se suman: no hay subtotal en esas columnas
        r = filas[f"Subtotal {m1['codigo']}"]
        self.assertIsNone(self.wv.cell(r, self.col["Total mano de obra (B-2)"]).value)
        self.assertIsNone(self.wv.cell(r, self.col["Utilidad"]).value)

    def test_las_formulas_dan_lo_mismo_que_la_aplicacion_aunque_citen_columnas_ocultas(self):
        titulos = dict(zip(self.claves, ("Doble utilidad", "Total más 10", "Cantidad por dos")))
        for clave, titulo in titulos.items():
            for nombre, it in self.items.items():
                esperado = it["calculados"].get(clave)
                obtenido = self.v(titulo, nombre)
                if esperado is None:
                    self.assertIn(obtenido, (None, ""), (titulo, nombre))
                else:
                    self.assertAlmostEqual(float(obtenido), float(esperado), delta=0.005, msg=(titulo, nombre))
        # y son fórmulas de Excel vivas, no valores
        self.assertTrue(str(self.wf.cell(self.fila["Muro"], self.col["Doble utilidad"]).value).startswith("="))

    def test_se_fijan_solo_las_columnas_que_abren_la_hoja(self):
        self.assertEqual(self.wf.freeze_panes, "C6")   # Ítem y Descripción abren la hoja


@unittest.skipUnless(HAY, "Faltan dependencias.")
class OtrasVistasDelExcel(unittest.TestCase):
    def setUp(self):
        self.c, self.pid, self.S = entorno()
        self.addCleanup(app.dependency_overrides.clear)

    def hoja(self, solo=None):
        r = self.c.post(f"/proyectos/{self.pid}/exportar", json={"solo": solo} if solo else {})
        self.assertEqual(r.status_code, 200, r.text)
        wb = load_workbook(io.BytesIO(r.content))
        return wb["Mi presupuesto"] if "Mi presupuesto" in wb.sheetnames else None

    def test_con_la_vista_de_siempre_y_sin_columnas_propias_no_hay_hoja(self):
        self.assertIsNone(self.hoja())

    def test_solo_reordenar_las_fijas_ya_crea_la_hoja(self):
        poner_vista(self.c, self.pid, ["n", "descripcion", "cantidad", "unidad", "precio", "total"])
        ws = self.hoja()
        self.assertEqual([c.value for c in ws[5]], ["Ítem", "Descripción", "Cantidad", "Unidad", "Precio Unitario", "Precio Total"])

    def test_ocultar_una_fija_la_saca_de_la_hoja(self):
        poner_vista(self.c, self.pid, ["n", "descripcion", "cantidad", "precio", "total"])
        ws = self.hoja()
        self.assertEqual([c.value for c in ws[5] if c.value], ["Ítem", "Descripción", "Cantidad", "Precio Unitario", "Precio Total"])  # sin «Unidad»

    def test_el_formulario_b1_y_el_b2_no_cambian_con_la_vista(self):
        poner_vista(self.c, self.pid, ["total", "descripcion", "parcial_directo"])
        for solo in ("b1", "b2"):
            self.assertIsNone(self.hoja(solo), solo)

    def test_si_otra_columna_abre_la_hoja_no_se_inmoviliza_nada(self):
        poner_vista(self.c, self.pid, ["total", "n", "descripcion"])
        self.assertEqual(self.hoja().freeze_panes, "A6")

    def test_la_descripcion_sola_al_principio_se_inmoviliza(self):
        poner_vista(self.c, self.pid, ["descripcion", "n", "total"])
        self.assertEqual(self.hoja().freeze_panes, "B6")

    def test_sin_el_item_solo_la_descripcion(self):
        poner_vista(self.c, self.pid, ["descripcion", "total", "parcial_directo"])
        ws = self.hoja()
        self.assertEqual(ws.freeze_panes, "B6")
        a_la_vista = [c.value for c in ws[5] if c.value and not ws.column_dimensions[c.column_letter].hidden]
        self.assertEqual(a_la_vista, ["Descripción", "Precio Total", "Costo directo (parcial)"])
        # el Precio Total se calcula con Cantidad y Precio: están, pero ocultas y marcadas
        ocultas = [c.value for c in ws[5] if c.value and ws.column_dimensions[c.column_letter].hidden]
        self.assertEqual(ocultas, ["Cantidad (auxiliar)", "Precio Unitario (auxiliar)"])

    def test_una_columna_con_total_antes_de_la_descripcion_tambien_se_suma(self):
        poner_vista(self.c, self.pid, ["parcial_directo", "descripcion", "total"])
        ws = self.hoja()
        fila = next(f for f in ws.iter_rows(min_row=6) if f[1].value == "TOTAL GENERAL")
        self.assertTrue(str(fila[0].value).startswith("=SUBTOTAL(9,"))

    def test_en_otra_moneda_los_costos_salen_en_esa_moneda(self):
        poner_vista(self.c, self.pid, ["n", "descripcion", "total", "parcial_directo", "b2_mano_obra"])
        p = self.c.get(f"/proyectos/{self.pid}").json()
        usd = moneda_doc.convertir_proyecto(deepcopy(p), "USD", "6.96")
        wb = load_workbook(io.BytesIO(exportar_xlsx(usd, solo=None)))
        ws = wb["Mi presupuesto"]
        col = {str(c.value): c.column for c in ws[5] if c.value}
        fila = next(f for f in ws.iter_rows(min_row=6) if f[1].value == "Muro")[0].row
        en_bs = float(next(i for m in p["modulos"] for i in m["items"] if i["descripcion"] == "Muro")["costos_parciales"]["directo"])
        en_usd = ws.cell(fila, col["Costo directo (parcial)"]).value
        self.assertAlmostEqual(en_usd * 6.96, en_bs, delta=en_bs * 0.001)   # convertido, no los bolivianos con otro símbolo
        self.assertLess(en_usd, en_bs)

    def test_una_columna_propia_que_ya_se_llamaba_utilidad_sigue_siendo_la_del_usuario_en_el_excel(self):
        base = formula(self.c, self.pid, "Margen", "7")
        with self.S() as db:
            db.query(ColumnaProyecto).filter_by(clave=base).one().titulo = "Utilidad"
            db.commit()
        doble = formula(self.c, self.pid, "Doble", "[Utilidad]*2")
        poner_vista(self.c, self.pid, ["n", "descripcion", "total"], [base, doble])
        ws = self.hoja()
        titulos = [str(c.value) for c in ws[5] if c.value]
        self.assertNotIn("Utilidad (por unidad, auxiliar)", titulos)   # no se pide al APU: la columna es del usuario
        col_util = next(c.column_letter for c in ws[5] if c.value == "Utilidad")
        fila = next(f for f in ws.iter_rows(min_row=6) if f[1].value == "Muro")[0].row
        celda = next(c for c in ws[fila] if c.column == next(x.column for x in ws[5] if x.value == "Doble")).value
        self.assertIn(f"{col_util}{fila}", str(celda))


if __name__ == "__main__":
    unittest.main()
