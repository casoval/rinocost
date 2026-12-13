"""Compartir solo una parte: lo que la autora no elige no se ve, no se cuenta y no se puede traer."""
import unittest

try:
    from test_comunidad import HAY, Base_
except ImportError:
    from tests.test_comunidad import HAY, Base_


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestCompartirParte(Base_):
    def test_biblioteca_solo_lo_elegido(self):
        bid, (muro, exca, pintura), (g1, g2) = self.biblioteca_de_ana()
        p = self.publicar(self.ana, "biblioteca", bid, item_ids=[exca])
        self.assertTrue(p["parcial"])
        d = self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual([i["id"] for i in d["contenido"]["items"]], [exca])
        self.assertEqual([g["nombre"] for g in d["contenido"]["grupos"]], ["OBRA GRUESA"])
        self.assertEqual((d["cifras"]["items"], d["cifras"]["recursos"], d["seleccion"]), (1, 2, None))
        for oculto in ("MURO DE LADRILLO", "PINTURA LATEX", "Muros", "Material de PINTURA"):
            self.assertNotIn(oculto, str(d))
        # Pida lo que pida quien la trae, solo llega lo compartido.
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        self.assertEqual(r["agregados"], 1)
        self.ok(self.carla.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"item_ids": [muro, pintura]}), (422,))
        r = self.ok(self.carla.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"grupo_ids": [g1]}))
        self.assertEqual(r["agregados"], 1)

    def test_cambiar_lo_compartido_y_volver_a_todo(self):
        bid, (muro, exca, pintura), _ = self.biblioteca_de_ana()
        p = self.publicar(self.ana, "biblioteca", bid)
        self.assertFalse(p["parcial"])
        ruta = f"/comunidad/publicaciones/{p['id']}"
        d = self.ok(self.ana.patch(ruta, json={"item_ids": [muro, pintura]}))
        self.assertEqual((d["seleccion"], d["cifras"]["items"]), (sorted([muro, pintura]), 2))
        self.ok(self.ana.patch(ruta, json={"titulo": "Otro"}))  # sin item_ids no cambia lo compartido
        self.assertEqual(self.ok(self.ana.get(ruta))["cifras"]["items"], 2)
        self.ok(self.ana.patch(ruta, json={"item_ids": []}), (422,))
        self.ok(self.beto.patch(ruta, json={"item_ids": None}), (404,))
        self.assertFalse(self.ok(self.ana.patch(ruta, json={"item_ids": None}))["parcial"])
        self.assertEqual(self.ok(self.ana.get(ruta))["cifras"]["items"], 3)

    def test_ids_ajenos_y_contenido_propio(self):
        bid, (muro, *_), _ = self.biblioteca_de_ana()
        self.ok(self.ana.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": bid, "titulo": "x", "item_ids": [999999]}), (422,))
        self.assertEqual(self.ok(self.ana.get(f"/comunidad/mio/biblioteca/{bid}"))["total_items"], 3)
        self.ok(self.beto.get(f"/comunidad/mio/biblioteca/{bid}"), (404,))
        self.ok(self.visita.get(f"/comunidad/mio/biblioteca/{bid}"), (401,))

    def test_plantilla_solo_lo_elegido(self):
        pl = self.ok(self.ana.post("/plantillas", json={"nombre": "Casa"}))
        ids = []
        for modulo, nombre in (("Preliminares", "REPLANTEO"), ("Acabados secretos", "PINTURA FINA")):
            antes = self.ok(self.ana.post(f"/proyectos/{pl['id']}/modulos", json={"nombre": modulo}))
            mid = antes["modulos"][-1]["id"]
            despues = self.ok(self.ana.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": nombre, "unidad": "m2", "cantidad": "1"}))
            ids.append(despues["modulos"][-1]["items"][-1]["id"])
        p = self.publicar(self.ana, "plantilla", pl["id"], item_ids=[ids[0]])
        d = self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual((d["cifras"]["items"], d["cifras"]["modulos"]), (1, 1))
        self.assertNotIn("secretos", str(d["contenido"]))
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        self.assertEqual(r["agregados"], 1)


if __name__ == "__main__":
    unittest.main()
