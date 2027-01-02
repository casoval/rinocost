from tests.test_editor_biblioteca_db import Base_


class TestEditarUnidad(Base_):
    def test_editar_la_propia_y_no_la_predefinida(self):
        u = self.c.post("/unidades", json={"tipo": "material", "simbolo": "rolo"}).json()
        r = self.c.patch(f"/unidades/{u['id']}", json={"tipo": "material", "simbolo": "rolo grande", "nombre": "Rollo"})
        self.assertEqual((r.status_code, r.json()["simbolo"]), (200, "rolo grande"))
        fija = next(x for x in self.c.get("/unidades").json() if x["predefinida"])
        self.assertEqual(self.c.patch(f"/unidades/{fija['id']}", json={"tipo": fija["tipo"], "simbolo": "zz"}).status_code, 422)
