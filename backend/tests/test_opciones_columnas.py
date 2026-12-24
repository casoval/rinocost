"""Opciones de las columnas propias: duplicar, insertar junto a otra, presentación (unidad, color, descripción), totales extra y exportación."""
import io
import unittest
from decimal import Decimal

from openpyxl import load_workbook
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.pruebas import usuario_de_prueba
from app.db.base import Base
from app.db.session import get_db
from app.exportadores.moneda_doc import convertir_proyecto
from app.main import app
from app.services import unidades
from tests.test_ajuste import _armar


class TestOpciones(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        S = sessionmaker(bind=e, expire_on_commit=False)
        with S() as db:
            unidades.sembrar(db)
            self.pid = _armar(db).id

        def get_db_():
            db = S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        self.addCleanup(app.dependency_overrides.clear)
        usuario_de_prueba(app)
        self.c = TestClient(app)

    def proyecto(self):
        return self.c.get(f"/proyectos/{self.pid}").json()

    def crear(self, titulo, tipo="numero", **extra):
        config = extra.pop("config", None)
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": tipo, "config": config, **extra})
        self.assertEqual(r.status_code, 201, r.text)
        return next(c for c in r.json()["columnas"] if c["titulo"] == titulo)

    def poner(self, col, *valores):
        items = [it for m in self.proyecto()["modulos"] for it in m["items"]]
        for it, v in zip(items, valores):
            self.assertEqual(self.c.patch(f"/proyectos/items/{it['id']}/extras", json={"valores": {col["clave"]: v}}).status_code, 200)

    def ids(self):
        return [e["id"] for e in self.proyecto()["vista_columnas"]]

    def test_presentacion_se_guarda_y_se_quita(self):
        col = self.crear("Peso", config={"unidad": " kg ", "color": "azul", "descripcion": "Peso total", "exportar": False})
        self.assertEqual((col["config"]["unidad"], col["config"]["color"], col["config"]["exportar"]), ("kg", "azul", False))
        r = self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": {"unidad": "", "color": "", "descripcion": "", "exportar": True}})
        limpio = r.json()["columnas"][0]["config"]
        self.assertFalse({"unidad", "color", "descripcion", "exportar"} & set(limpio), limpio)
        for mala in ({"color": "fucsia"}, {"unidad": "x" * 13}, {"exportar": "no"}):
            self.assertEqual(self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": mala}).status_code, 422, mala)

    def test_totales_minimo_maximo_contar(self):
        col = self.crear("Costo", "moneda")
        self.poner(col, "5", "2", "9")
        for modo, esperado in (("minimo", "2.00"), ("maximo", "9.00"), ("contar", "3")):
            self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": {"total": modo}})
            self.assertEqual(self.proyecto()["totales_extras"][col["clave"]], esperado, modo)

    def test_el_total_de_dinero_cambia_de_moneda_y_el_conteo_no(self):
        col = self.crear("Costo", "moneda")
        self.poner(col, "70", "70")
        p = self.proyecto()
        self.assertEqual(convertir_proyecto(p, "USD", "7")["totales_extras"][col["clave"]], "20")
        self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": {"total": "contar"}})
        self.assertEqual(convertir_proyecto(self.proyecto(), "USD", "7")["totales_extras"][col["clave"]], "2")

    def test_duplicar_copia_valores_y_queda_al_lado(self):
        a = self.crear("A", config={"unidad": "m"})
        self.crear("B")
        self.poner(a, "4")
        for titulo in ("A (copia)", "A (copia 2)"):
            r = self.c.post(f"/proyectos/columnas/{a['id']}/duplicar")
            self.assertEqual(r.status_code, 201, r.text)
            copia = next(c for c in r.json()["columnas"] if c["titulo"] == titulo)
            self.assertEqual((copia["config"]["unidad"], copia["en_uso"]), ("m", 1))
        ids = self.ids()
        k = ids.index("x:" + a["clave"])
        titulos = {"x:" + c["clave"]: c["titulo"] for c in self.proyecto()["columnas"]}
        self.assertEqual([titulos[i] for i in ids[k:]], ["A", "A (copia 2)", "A (copia)", "B"])

    def test_insertar_junto_a_una_integrada(self):
        col = self.crear("Nota", "texto", junto_a="unidad", lado="izquierda")
        ids = self.ids()
        self.assertEqual(ids.index("x:" + col["clave"]) + 1, ids.index("unidad"))
        otra = self.crear("Otra", "texto", junto_a="no-existe")
        self.assertEqual(self.ids()[-1], "x:" + otra["clave"])

    def test_excel_respeta_exportar_color_y_unidad(self):
        oculta = self.crear("Interna", config={"exportar": False})
        peso = self.crear("Peso", config={"unidad": "kg", "color": "verde", "descripcion": "Con desperdicio", "total": "maximo"})
        self.poner(oculta, "1")
        self.poner(peso, "3", "8")
        libro = load_workbook(io.BytesIO(self.c.post(f"/proyectos/{self.pid}/exportar", json={}).content))
        hoja = libro["Mi presupuesto"]
        cabeceras = {c.value: c for c in hoja[5] if c.value}
        self.assertNotIn("Interna", cabeceras)
        cab = cabeceras["Peso"]
        self.assertEqual((cab.fill.fgColor.rgb[-6:], cab.comment.text), ("C9E9C0", "Con desperdicio"))
        self.assertIn('" kg"', hoja.cell(7, cab.column).number_format)
        r = self.c.get(f"/proyectos/{self.pid}/pdf/tabla")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.content), 1000)


if __name__ == "__main__":
    unittest.main()
