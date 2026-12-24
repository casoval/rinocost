"""La respuesta corta al editar una línea (?parcial=true) debe coincidir con lo que daría pedir el proyecto entero."""
import unittest

from test_proyecto_en_blanco import HAY, Base_  # mismo arranque: API con base en memoria

if HAY:
    from app.db.models import ApuLinea


class TestLineaParcial(Base_):
    def setUp(self):
        super().setUp()
        self.p = self.nuevo()
        mid = self.modulo(self.p["id"])["id"]
        self.items = []
        for nombre in ("MURO", "LOSA", "ZAPATA"):
            self.items.append(self.item(mid, nombre).json()["modulos"][0]["items"][-1]["id"])
        for iid, recurso in zip(self.items, ("Cemento", "Cemento", "Arena")):
            r = self.c.post(f"/proyectos/items/{iid}/lineas",
                            json={"tipo": "material", "descripcion": recurso, "unidad": "kg", "cantidad": "2", "precio_unitario": "10"})
            self.assertEqual(r.status_code, 200, r.text)

    def proyecto(self):
        return self.c.get(f"/proyectos/{self.p['id']}").json()

    def linea(self, item_id):
        return next(i for m in self.proyecto()["modulos"] for i in m["items"] if i["id"] == item_id)["apu"]["lineas"][0]["id"]

    def comprobar(self, r, esperados):
        self.assertEqual(r.status_code, 200, r.text)
        d, entero = r.json(), self.proyecto()
        self.assertTrue(d["parcial"])
        self.assertEqual([c["item"]["id"] for c in d["cambios"]], esperados)
        items = {i["id"]: i for m in entero["modulos"] for i in m["items"]}
        for c in d["cambios"]:
            # la etiqueta (numeración) y la incidencia (depende de TODOS los ítems) no van en la respuesta corta: la pantalla las conserva o rehace
            sin = {"etiqueta": None, "analisis": None}
            self.assertEqual({**c["item"], **sin}, {**items[c["item"]["id"]], **sin})
        recursos = {x["clave"]: x for x in entero["recursos"]}
        for x in d["recursos"]:
            self.assertEqual(x, recursos[x["clave"]])

    def test_precio_se_aplica_a_todos_los_items_del_recurso(self):
        r = self.c.patch(f"/proyectos/apu-lineas/{self.linea(self.items[0])}?parcial=true", json={"precio_unitario": "15"})
        self.comprobar(r, self.items[:2])

    def test_cantidad_solo_cambia_su_item(self):
        r = self.c.patch(f"/proyectos/apu-lineas/{self.linea(self.items[0])}?parcial=true", json={"cantidad": "7"})
        self.comprobar(r, self.items[:1])

    def test_restablecer(self):
        lid = self.linea(self.items[0])
        with self.S() as db:  # solo lo que vino de una biblioteca, el pliego o el método automático tiene a qué volver
            linea = db.get(ApuLinea, lid)
            linea.origen_dato, linea.origen_rendimiento = "biblioteca", "biblioteca"
            db.commit()
        self.c.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "7"})
        r = self.c.post(f"/proyectos/apu-lineas/{lid}/restablecer?parcial=true", json={"campos": ["cantidad"]})
        self.comprobar(r, self.items[:1])

    def test_sin_parcial_sigue_igual(self):
        r = self.c.patch(f"/proyectos/apu-lineas/{self.linea(self.items[0])}", json={"cantidad": "3"})
        self.assertEqual(r.json()["id"], self.p["id"])

    def test_linea_inexistente(self):
        self.assertEqual(self.c.patch("/proyectos/apu-lineas/99999?parcial=true", json={"cantidad": "1"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
