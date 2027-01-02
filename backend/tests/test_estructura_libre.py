"""Edición libre de un proyecto importado y vuelta a la configuración inicial."""
import unittest

try:
    from test_ia_apu import ApuBase
    from test_ia_propuestas import HAY_DEPS
except ImportError:
    from tests.test_ia_apu import ApuBase
    from tests.test_ia_propuestas import HAY_DEPS


def _foto(p):
    return [(m["nombre"], [(i["numero"], i["descripcion"], i["unidad"], i["cantidad"], i["total"], i["bloqueado"],
                            len((i["apu"] or {}).get("lineas", []))) for i in m["items"]]) for m in p["modulos"]]


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestEstructuraLibre(ApuBase):
    def importado(self):
        from app.db import alcance
        from app.db.models import Item
        self.con_apu()
        p = self.ok(self.ana.get(f"/proyectos/{self.p1}"))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            for m in p["modulos"]:
                for i in m["items"]:
                    db.get(Item, i["id"]).bloqueado = True  # como si viniera del B-1
            db.commit()
        return self.ok(self.ana.get(f"/proyectos/{self.p1}"))

    def test_bloqueado_hasta_que_se_desbloquea_y_vuelve_igual(self):
        p = self.importado()
        inicial = _foto(p)
        items = [i for m in p["modulos"] for i in m["items"]]
        con_apu = next(i for i in items if i["apu"])
        self.assertTrue(p["estructura_fija"])
        self.assertEqual(self.ana.delete(f"/proyectos/items/{con_apu['id']}").status_code, 422)

        p = self.ok(self.ana.post(f"/proyectos/{self.p1}/estructura/liberar", json={}))
        self.assertTrue(p["estructura_libre"])
        mid = p["modulos"][-1]["id"]
        self.assertIn(self.ana.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "Nuevo", "unidad": "glb", "cantidad": "1"}).status_code, (200, 201))
        p = self.ok(self.ana.delete(f"/proyectos/items/{con_apu['id']}"))
        numeros = [i["numero"] for m in p["modulos"] for i in m["items"]]
        self.assertEqual(numeros, list(range(1, len(numeros) + 1)))

        p = self.ok(self.ana.post(f"/proyectos/{self.p1}/estructura/restaurar", json={}))
        self.assertEqual(_foto(p), inicial)
        self.assertTrue(p["estructura_fija"])

    def test_se_puede_borrar_un_modulo_entero_y_recuperarlo_tambien_en_una_copia(self):
        p = self.importado()
        inicial = _foto(p)
        self.ok(self.ana.post(f"/proyectos/{self.p1}/estructura/liberar", json={}))
        for m in p["modulos"]:
            self.ok(self.ana.delete(f"/proyectos/modulos/{m['id']}"))
        r = self.ana.post(f"/proyectos/{self.p1}/duplicar", json={})
        self.assertEqual(r.status_code, 201, r.text)
        for pid in (r.json()["id"], self.p1):
            self.assertEqual(_foto(self.ok(self.ana.post(f"/proyectos/{pid}/estructura/restaurar", json={}))), inicial)


if __name__ == "__main__":
    unittest.main()
