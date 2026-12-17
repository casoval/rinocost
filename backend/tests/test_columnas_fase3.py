"""Colores según condiciones y conjuntos de columnas reutilizables."""
import io
import unittest

from test_columnas import HAY, Base_

if HAY:
    from openpyxl import load_workbook

    from app.auth.pruebas import usuario_de_prueba
    from app.db import alcance
    from app.db.session import get_db
    from app.main import app


class Reglas(Base_):
    def test_se_validan_y_normalizan(self):
        c = self.columna("Costo", "numero", reglas=[{"op": "entre", "valor": "10", "valor2": "2,5", "color": "rojo"}])
        self.assertEqual(c["config"]["reglas"], [{"op": "entre", "color": "rojo", "valor": "2.5", "valor2": "10"}])
        for mala in ([{"op": "contiene", "valor": "a", "color": "rojo"}], [{"op": "mayor", "valor": "x", "color": "rojo"}],
                     [{"op": "mayor", "valor": "1", "color": "morado"}], [{"op": "mayor", "valor": "1", "color": "rojo"}] * 6):
            r = self.c.patch(f"/proyectos/columnas/{c['id']}", json={"config": {"reglas": mala}})
            self.assertEqual(r.status_code, 422, mala)

    def test_editar_otra_cosa_las_conserva_y_lista_vacia_las_quita(self):
        c = self.columna("Nota", "texto", reglas=[{"op": "contiene", "valor": "ojo", "color": "verde"}])
        url = f"/proyectos/columnas/{c['id']}"
        self.assertEqual(len(self.c.patch(url, json={"titulo": "Notas"}).json()["columnas"][0]["config"]["reglas"]), 1)
        self.assertNotIn("reglas", self.c.patch(url, json={"config": {"reglas": []}}).json()["columnas"][0]["config"])

    def test_el_excel_lleva_los_mismos_colores(self):
        self.columna("Avance", "porcentaje", reglas=[{"op": "mayor", "valor": "50", "color": "verde"}])
        self.columna("Estado", "lista", opciones=["Listo"], reglas=[{"op": "igual", "valor": 'Li"sto', "color": "azul"}])
        wb = load_workbook(io.BytesIO(self.c.post(f"/proyectos/{self.pid}/exportar", json={}).content))
        formulas = [r.formula[0] for rango in wb["Mi presupuesto"].conditional_formatting for r in rango.rules]
        self.assertTrue(any(f.endswith(">0.5)") for f in formulas), formulas)
        self.assertTrue(any('="Li""sto"' in f for f in formulas), formulas)


class Conjuntos(Base_):
    def _otro_proyecto(self):
        return self.c.post("/proyectos", json={"nombre": "Otra"}).json()["id"]

    def _guardar(self, nombre="Licitación"):
        return self.c.post("/conjuntos-columnas", json={"nombre": nombre, "proyecto_id": self.pid})

    def _aplicar(self, cid, pid):
        r = self.c.post(f"/conjuntos-columnas/{cid}/aplicar", json={"proyecto_id": pid})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_guarda_definiciones_sin_valores_y_respeta_dependencias(self):
        base = self.columna("Base", "numero", reglas=[{"op": "mayor", "valor": "1", "color": "rojo"}])
        self.columna("Doble", "formula", formula="[Base]*2")
        self.c.patch(f"/proyectos/items/{self.items[0]}/extras", json={"valores": {base["clave"]: "7"}})
        cid = self._guardar().json()["id"]
        otro = self._otro_proyecto()
        r = self._aplicar(cid, otro)
        self.assertEqual(sorted(r["agregadas"]), ["Base", "Doble"])
        self.assertEqual([c["en_uso"] for c in r["proyecto"]["columnas"]], [0, 0])
        self.assertEqual(r["proyecto"]["columnas"][0]["config"]["reglas"][0]["color"], "rojo")
        otra_vez = self._aplicar(cid, otro)
        self.assertEqual(otra_vez["agregadas"], [])
        self.assertEqual(len(otra_vez["avisos"]), 2)

    def test_nombre_repetido_y_proyecto_sin_columnas(self):
        self.assertEqual(self._guardar().status_code, 422)
        self.columna("A", "texto")
        self.assertEqual(self._guardar().status_code, 201)
        self.assertEqual(self._guardar("LICITACIÓN").status_code, 422)

    def test_cada_persona_ve_solo_sus_conjuntos(self):
        def como(uid):
            def db_de():
                db = self.S()
                alcance.fijar(db, uid)
                try:
                    yield db
                finally:
                    db.close()
            app.dependency_overrides[get_db] = db_de
            usuario_de_prueba(app, id=uid)
        como(1)
        self.pid = self._otro_proyecto()
        self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "A", "tipo": "texto"})
        cid = self._guardar().json()["id"]
        como(2)
        suyo = self._otro_proyecto()
        self.assertEqual(self.c.get("/conjuntos-columnas").json(), [])
        self.assertEqual(self.c.delete(f"/conjuntos-columnas/{cid}").status_code, 404)
        self.assertEqual(self.c.post(f"/conjuntos-columnas/{cid}/aplicar", json={"proyecto_id": suyo}).status_code, 404)
        self.assertEqual(self.c.post("/conjuntos-columnas", json={"nombre": "B", "proyecto_id": self.pid}).status_code, 404)
        como(1)
        self.assertEqual(len(self.c.get("/conjuntos-columnas").json()), 1)


del Base_

if __name__ == "__main__":
    unittest.main()
