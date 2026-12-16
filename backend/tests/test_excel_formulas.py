"""El Excel exportado con fórmulas vivas calcula LO MISMO que la aplicación.

Se exporta un proyecto con APU real y 24 columnas fórmula, LibreOffice abre el archivo y recalcula todo, y se compara celda por celda con lo
que devolvió la API (también los subtotales y el total general). Se omite sola si LibreOffice (`soffice`) no está instalado.

Por qué existe: dos errores de traducción solo se ven así. (1) Un SUBTOTAL escrito DENTRO de la fórmula de cada ítem hace que los SUBTOTAL de
la hoja ignoren esas celdas. (2) `=A1` sobre una celda vacía muestra 0 en Excel y vacío en la aplicación."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
HAY = bool(SOFFICE) and all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from decimal import Decimal

    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.session import get_db
    from app.auth.pruebas import usuario_de_prueba
    from app.main import app
    from app.services import unidades
    from tests.test_ajuste import _armar

# (título, fórmula, opciones). 6 columnas propias + 24 fórmulas = 30, el máximo por proyecto.
FORMULAS = [
    ("T2", "[Total]*2", {"total": "suma"}),
    ("Incid", "[Total]/SUMA.PROYECTO([Total])*100", {"formato": "porcentaje", "total": "suma"}),
    ("IncidMod", "[Total]/SUMA.MODULO([Total])*100", {}),
    ("MOpct", "SI.ERROR([Mano de obra]/[Costo directo]*100; 0)", {}),
    ("MatEq", "[Materiales]+[Equipo]", {}),
    ("CD", "[Costo directo]", {}),                                   # solo una referencia: un APU vacío NO debe verse como 0
    ("Cond", "SI([Estado]=\"Comprado\"; [Total]; 0)", {"total": "suma"}),
    ("Etq", "[Estado]&\" / \"&SI([Revisado]; \"ok\"; \"falta\")", {}),
    ("PctTot", "[Avance]%*[Total]", {}),
    ("Rnd", "REDONDEAR([Precio unitario]/3; 2)", {}),
    ("EntRes", "ENTERO([Cantidad]/7)+RESIDUO([Cantidad]; 7)", {}),
    ("MaxMin", "MAX.MODULO([Total])-MIN.PROYECTO([Total])", {}),
    ("Prom", "PROMEDIO.PROYECTO([Total])+PROMEDIO.MODULO([Total])", {"total": "promedio", "decimales": 3}),
    ("Cadena", "[T2]+[Incid]", {}),
    ("Logica", "Y([Total]>100; NO([Revisado]))", {}),
    ("SinElse", "SI([Total]>5000; 1)", {}),
    ("Div", "1/[Costo real]", {"total": "suma"}),                    # da #DIV/0! en los ítems con costo 0 o vacío
    ("DivOk", "SI.ERROR(1/[Costo real]; -1)", {"total": "suma"}),
    ("Pot", "POTENCIA(2; 3)+RAIZ(16)+ABS(-2,5)", {}),
    ("Mayus", "MAYUSCULA([Notas])", {}),
    ("SumaFun", "SUMA([Total]; [Cantidad]; 5)+PROMEDIO([Total]; [Cantidad])+MAX([Total]; 1)+MIN([Total]; 1)", {}),
    ("CuentaCosto", "CONTAR.PROYECTO([Costo real])+CONTAR([Costo real]; 1)", {}),
    ("Blanco", "SI(ESBLANCO([Costo real]); \"sin dato\"; \"con dato\")", {}),
    ("ConFecha", "SI([Cotizado]=\"2026-03-15\"; \"ese día\"; \"otro\")", {}),   # cita una fecha: Excel no la calcula, se exporta con sus valores
]


def _igual(app_v, lo, decimales=None):
    """¿Coincide lo de la aplicación con lo que recalculó LibreOffice? (los números, con la tolerancia del redondeo que se ve en pantalla)"""
    if isinstance(app_v, dict):
        return str(lo) == app_v["error"] if "error" in app_v else (lo or "") == app_v["texto"]
    if app_v is None:
        return lo in (None, "")
    if isinstance(app_v, bool):
        return lo == app_v
    margen = Decimal(1).scaleb(-decimales) / 2 if decimales is not None else Decimal("0.00001")
    return lo is not None and not isinstance(lo, str) and abs(Decimal(app_v) - Decimal(str(lo))) <= margen + abs(Decimal(app_v)) * Decimal("1e-9")


@unittest.skipUnless(HAY, "Hace falta LibreOffice (soffice) para recalcular el Excel.")
class TestExcelContraLibreOffice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        S = sessionmaker(bind=e, expire_on_commit=False)
        with S() as db:
            unidades.sembrar(db)
            cls.pid = _armar(db).id

        def get_db_():
            db = S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        cls.c = TestClient(app)
        c, pid = cls.c, cls.pid

        def col(titulo, tipo, **cfg):
            r = c.post(f"/proyectos/{pid}/columnas", json={"titulo": titulo, "tipo": tipo, "config": cfg or None})
            assert r.status_code == 201, r.text
            return r.json()["columnas"][-1]
        costo = col("Costo real", "moneda")
        estado = col("Estado", "lista", opciones=["Pendiente", "Comprado"])
        ok, avance, notas, fecha = col("Revisado", "casilla"), col("Avance", "porcentaje"), col("Notas", "texto"), col("Cotizado", "fecha")
        valores = {
            "Muro": {costo["clave"]: "4", estado["clave"]: "Comprado", ok["clave"]: True, avance["clave"]: "40", notas["clave"]: "ladrillo visto", fecha["clave"]: "2026-03-15"},
            "Piso": {costo["clave"]: "2,5", estado["clave"]: "Pendiente", avance["clave"]: "75", notas["clave"]: "con malla"},
            "Pintura": {costo["clave"]: "0"},
        }
        for m in c.get(f"/proyectos/{pid}").json()["modulos"]:
            for it in m["items"]:
                if it["descripcion"] in valores:
                    assert c.patch(f"/proyectos/items/{it['id']}/extras", json={"valores": valores[it["descripcion"]]}).status_code == 200
        cls.claves = {}
        for titulo, formula, cfg in FORMULAS:
            r = c.post(f"/proyectos/{pid}/columnas", json={"titulo": titulo, "tipo": "formula", "config": {"formula": formula, **cfg}})
            assert r.status_code == 201, (titulo, r.text)
            cls.claves[titulo] = r.json()["columnas"][-1]["clave"]
        assert c.patch(f"/proyectos/columnas/{costo['id']}", json={"config": {"visible": False}}).status_code == 200  # oculta, pero la usan fórmulas visibles
        cls.proy = c.get(f"/proyectos/{pid}").json()

        tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, tmp, True)
        cls.addClassCleanup(app.dependency_overrides.clear)
        origen = os.path.join(tmp, "e.xlsx")
        with open(origen, "wb") as f:
            f.write(c.post(f"/proyectos/{pid}/exportar", json={}).content)
        salida = os.path.join(tmp, "recalculado")
        os.makedirs(salida)
        r = subprocess.run([SOFFICE, f"-env:UserInstallation=file://{tmp}/perfil", "--headless", "--convert-to", "xlsx", "--outdir", salida, origen],
                           capture_output=True, text=True, timeout=180)
        assert r.returncode == 0, r.stderr
        cls.formulas = load_workbook(origen)["Mi presupuesto"]
        cls.calculado = load_workbook(os.path.join(salida, "e.xlsx"), data_only=True)["Mi presupuesto"]
        cls.enc = {str(c.value): c.column for c in cls.formulas[5] if c.value}
        cls.filas = {}
        for row in cls.calculado.iter_rows(min_row=6):
            if isinstance(row[1].value, str):
                cls.filas[row[1].value] = row[0].row

    def test_cada_celda_calculada_coincide_con_la_aplicacion(self):
        malas = []
        for m in self.proy["modulos"]:
            for it in m["items"]:
                fila = self.filas[it["descripcion"]]
                for titulo, clave in self.claves.items():
                    if titulo == "ConFecha":
                        continue
                    lo = self.calculado.cell(fila, self.enc[titulo]).value
                    if not _igual(it["calculados"][clave], lo):
                        malas.append(f"{it['descripcion']} · {titulo}: app={it['calculados'][clave]!r} LibreOffice={lo!r} · {self.formulas.cell(fila, self.enc[titulo]).value}")
        self.assertEqual(malas, [], "\n" + "\n".join(malas))

    def test_los_subtotales_y_el_total_general_coinciden(self):
        malas = []
        pedidas = {t: c for t, c in self.claves.items() if t in ("T2", "Incid", "Cond", "Prom", "Div", "DivOk")}
        dec = {"Prom": 3}
        for etiqueta, totales in [(f"Subtotal {m['codigo']}", m["totales_extras"]) for m in self.proy["modulos"]] + [("TOTAL GENERAL", self.proy["totales_extras"])]:
            for titulo, clave in pedidas.items():
                lo = self.calculado.cell(self.filas[etiqueta], self.enc[titulo]).value
                if not _igual(totales.get(clave), lo, dec.get(titulo, 2)):
                    malas.append(f"{etiqueta} · {titulo}: app={totales.get(clave)!r} LibreOffice={lo!r}")
        self.assertEqual(malas, [], "\n" + "\n".join(malas))

    def test_un_error_no_se_tapa_en_el_total(self):
        self.assertEqual(self.calculado.cell(self.filas["TOTAL GENERAL"], self.enc["Div"]).value, "#DIV/0!")
        self.assertIn("error", self.proy["totales_extras"][self.claves["Div"]])

    def test_la_columna_que_cita_una_fecha_sale_con_sus_valores_y_un_aviso(self):
        c = next(c for c in self.formulas[5] if c.value == "ConFecha")
        self.assertIsNotNone(c.comment)
        self.assertIn("valores", c.comment.text)
        self.assertEqual(self.calculado.cell(self.filas["Muro"], c.column).value, "ese día")
        self.assertFalse(str(self.formulas.cell(self.filas["Muro"], c.column).value).startswith("="))

    def test_columnas_auxiliares_del_apu_ocultas_y_la_oculta_por_la_persona_tambien(self):
        auxiliares = [k for k in self.enc if "auxiliar" in k]
        self.assertEqual(len(auxiliares), 4)
        for k in auxiliares + ["Costo real"]:
            letra = self.formulas.cell(5, self.enc[k]).column_letter
            self.assertTrue(self.formulas.column_dimensions[letra].hidden, k)


if __name__ == "__main__":
    unittest.main()
