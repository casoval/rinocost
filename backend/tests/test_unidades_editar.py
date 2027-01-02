from tests.test_editor_biblioteca_db import Base_


class TestEditarUnidad(Base_):
    def test_editar_la_propia_y_no_la_predefinida(self):
        u = self.c.post("/unidades", json={"tipo": "material", "simbolo": "rolo"}).json()
        r = self.c.patch(f"/unidades/{u['id']}", json={"tipo": "material", "simbolo": "rolo grande", "nombre": "Rollo"})
        self.assertEqual((r.status_code, r.json()["simbolo"]), (200, "rolo grande"))
        fija = next(x for x in self.c.get("/unidades").json() if x["predefinida"])
        self.assertEqual(self.c.patch(f"/unidades/{fija['id']}", json={"tipo": fija["tipo"], "simbolo": "zz"}).status_code, 422)

    def test_muestra_las_unidades_tal_como_estan_y_protege_las_usadas(self):
        from app.db.models import Recurso
        bid = self.bib()
        u = self.c.post("/unidades", json={"tipo": "mano_obra", "simbolo": "turno"}).json()
        with self.S() as db:
            for nombre, unidad in (("Peón", "h"), ("Albañil", "turno")):
                db.add(Recurso(biblioteca_id=bid, tipo="mano_obra", nombre=nombre, nombre_normalizado=nombre, unidad=unidad))
            db.commit()
        self.assertEqual(self.c.delete(f"/unidades/{u['id']}").status_code, 422)
        self.assertEqual(self.c.patch(f"/unidades/{u['id']}", json={"tipo": "mano_obra", "simbolo": "otro"}).status_code, 422)
        self.assertEqual(self.c.patch(f"/unidades/{u['id']}", json={"tipo": "mano_obra", "simbolo": "turno", "nombre": "Turno"}).status_code, 200)
        lista = self.c.get("/unidades?tipo=mano_obra").json()
        usos = {x["simbolo"]: x["usos"] for x in lista}
        self.assertEqual((usos["h"], usos["Hr"], usos["turno"]), (1, 0, 1))
