import importlib.util
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.session import get_db
    from app.auth.pruebas import usuario_de_prueba
    from app.main import app
    from app.services import unidades


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestPlantillas(unittest.TestCase):
    """Plantillas de proyecto: se guardan desde un proyecto o desde cero, se duplican, se aplican (copia independiente) y se eliminan."""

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

    # ---- ayudas
    def proyecto_con_items(self, nombre="Casa de Juan"):
        bid = self.c.post("/bibliotecas", json={"nombre": "Mi biblioteca"}).json()["id"]
        a = self.c.post(f"/bibliotecas/{bid}/apus", json={"nombre": "MURO DE LADRILLO", "unidad": "m2"}).json()
        self.c.post(f"/bibliotecas/apus/{a['id']}/lineas", json={"tipo": "mano_obra", "nombre": "Albañil", "unidad": "Hr", "cantidad": 2, "precio_unitario": 20})
        p = self.c.post("/proyectos", json={"nombre": nombre, "entidad": "Juan", "ubicacion": "La Paz", "notas": "x", "modelo": "predefinido:costo_directo"}).json()
        m = self.c.post(f"/proyectos/{p['id']}/modulos", json={"nombre": "OBRA GRUESA"}).json()["modulos"][0]
        r = self.c.post(f"/proyectos/modulos/{m['id']}/items/desde-biblioteca", json={"items": [{"apu_id": a["id"], "cantidad": "50"}]})
        self.assertEqual(r.status_code, 201)
        return r.json()

    def guardar(self, proyecto, nombre="Casa genérica", descripcion="Casa de 2 pisos"):
        r = self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": proyecto["id"], "nombre": nombre, "descripcion": descripcion})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    # ---- pruebas
    def test_guardar_proyecto_como_plantilla_no_lo_cambia_y_no_sale_en_proyectos(self):
        p = self.proyecto_con_items()
        t = self.guardar(p)
        self.assertEqual((t["nombre"], t["descripcion"], t["total_modulos"], t["total_items"], t["modulos"]), ("Casa genérica", "Casa de 2 pisos", 1, 1, ["OBRA GRUESA"]))
        self.assertEqual([x["nombre"] for x in self.c.get("/proyectos").json()], ["Casa de Juan"])   # la plantilla no es un proyecto más
        self.assertEqual([x["id"] for x in self.c.get("/plantillas").json()], [t["id"]])
        orig = self.c.get(f"/proyectos/{p['id']}").json()
        self.assertFalse(orig["es_plantilla"])
        self.assertEqual(orig["entidad"], "Juan")
        self.assertTrue(self.c.get(f"/proyectos/{t['id']}").json()["es_plantilla"])   # se abre y edita con el editor de proyectos

    def test_la_plantilla_no_guarda_datos_del_cliente(self):
        t = self.guardar(self.proyecto_con_items())
        d = self.c.get(f"/proyectos/{t['id']}").json()
        self.assertEqual((d["entidad"], d["ubicacion"], d["archivo_b1"]), (None, None, None))

    def test_aplicar_crea_proyecto_independiente_con_apu_y_editable(self):
        p = self.proyecto_con_items()
        t = self.guardar(p)
        r = self.c.post(f"/plantillas/{t['id']}/aplicar", json={"nombre": "Casa de María", "entidad": "María", "ubicacion": "El Alto", "modelo": "predefinido:bolivia_b2"})
        self.assertEqual(r.status_code, 201, r.text)
        n = r.json()
        self.assertFalse(n["es_plantilla"])
        self.assertEqual((n["nombre"], n["entidad"], n["ubicacion"]), ("Casa de María", "María", "El Alto"))
        self.assertEqual(n["modelo_costos"]["codigo"], "bolivia_b2")
        item = n["modulos"][0]["items"][0]
        self.assertEqual((item["cantidad"], item["origen"], item["bloqueado"]), ("50.0000", "plantilla", False))
        self.assertEqual(n["items_con_apu"], 1)   # el análisis de precio viaja con la plantilla
        self.assertEqual(n["total"], p["total"])   # mismo análisis de precio → mismo total directo
        self.assertEqual(sorted(x["nombre"] for x in self.c.get("/proyectos").json()), ["Casa de Juan", "Casa de María"])
        # independiente: cambiar la cantidad del proyecto nuevo no toca la plantilla
        self.c.patch(f"/proyectos/items/{item['id']}", json={"cantidad": "80"})
        tp = self.c.get(f"/proyectos/{t['id']}").json()
        self.assertEqual(tp["modulos"][0]["items"][0]["cantidad"], "50.0000")
        self.assertTrue(tp["es_plantilla"])

    def test_aplicar_sin_modelo_usa_el_de_la_plantilla_y_pide_nombre(self):
        t = self.guardar(self.proyecto_con_items())
        n = self.c.post(f"/plantillas/{t['id']}/aplicar", json={"nombre": "Otra"}).json()
        self.assertEqual(n["modelo_costos"]["codigo"], "costo_directo")
        self.assertEqual(self.c.post(f"/plantillas/{t['id']}/aplicar", json={"nombre": "  "}).status_code, 422)
        self.assertEqual(self.c.post(f"/plantillas/{t['id']}/aplicar", json={"nombre": "X", "modelo": "perfil:999"}).status_code, 404)

    def test_duplicar_y_nombres_no_repetidos(self):
        t = self.guardar(self.proyecto_con_items())
        c1 = self.c.post(f"/plantillas/{t['id']}/duplicar").json()
        c2 = self.c.post(f"/plantillas/{t['id']}/duplicar").json()
        self.assertEqual((c1["nombre"], c2["nombre"]), ("Casa genérica (copia)", "Casa genérica (copia 2)"))
        self.assertEqual((c1["total_items"], c1["descripcion"]), (1, "Casa de 2 pisos"))
        self.assertEqual(len(self.c.get("/plantillas").json()), 3)
        self.assertEqual(self.c.post(f"/plantillas/{t['id']}/duplicar", json={"nombre": "CASA GENÉRICA"}).status_code, 422)
        self.assertEqual(len(self.c.get("/proyectos").json()), 1)   # ninguna copia aparece como proyecto

    def test_crear_vacia_editar_y_eliminar(self):
        r = self.c.post("/plantillas", json={"nombre": "Vivienda mínima", "descripcion": "Para empezar"})
        self.assertEqual(r.status_code, 201)
        t = r.json()
        self.assertEqual((t["total_modulos"], t["total_items"]), (0, 0))
        self.assertEqual(self.c.post("/plantillas", json={"nombre": "vivienda MÍNIMA"}).status_code, 422)
        self.assertEqual(self.c.post("/plantillas", json={"nombre": "   "}).status_code, 422)
        # se arma en el editor de proyectos y la lista lo refleja
        m = self.c.post(f"/proyectos/{t['id']}/modulos", json={"nombre": "CIMIENTOS"}).json()["modulos"][0]
        self.c.post(f"/proyectos/modulos/{m['id']}/items", json={"descripcion": "Excavación", "unidad": "m3", "cantidad": "12"})
        self.assertEqual(self.c.get("/plantillas").json()[0]["total_items"], 1)
        e = self.c.patch(f"/plantillas/{t['id']}", json={"nombre": "Vivienda básica", "descripcion": ""}).json()
        self.assertEqual((e["nombre"], e["descripcion"]), ("Vivienda básica", None))
        self.assertEqual(self.c.delete(f"/plantillas/{t['id']}").status_code, 204)
        self.assertEqual(self.c.get("/plantillas").json(), [])
        self.assertEqual(self.c.delete(f"/plantillas/{t['id']}").status_code, 404)

    def test_eliminar_plantilla_no_toca_proyectos_creados_con_ella(self):
        t = self.guardar(self.proyecto_con_items())
        n = self.c.post(f"/plantillas/{t['id']}/aplicar", json={"nombre": "Casa nueva"}).json()
        self.c.delete(f"/plantillas/{t['id']}")
        again = self.c.get(f"/proyectos/{n['id']}").json()
        self.assertEqual((again["total_items"], again["items_con_apu"]), (1, 1))
        self.assertEqual(again["total"], n["total"])

    def test_solo_las_plantillas_se_tratan_como_plantillas(self):
        p = self.proyecto_con_items()
        self.assertEqual(self.c.post(f"/plantillas/{p['id']}/duplicar").status_code, 404)
        self.assertEqual(self.c.delete(f"/plantillas/{p['id']}").status_code, 404)
        self.assertEqual(self.c.post(f"/plantillas/{p['id']}/aplicar", json={"nombre": "x"}).status_code, 404)
        t = self.guardar(p)
        self.assertEqual(self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": t["id"], "nombre": "Otra"}).status_code, 422)
        self.assertEqual(self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": 9999, "nombre": "Z"}).status_code, 404)
        self.assertEqual(self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": p["id"], "nombre": "Casa genérica"}).status_code, 422)  # nombre repetido


    def test_plantilla_es_manual_sin_pliego_ni_automatico_ni_cronograma(self):
        p = self.proyecto_con_items()
        t = self.guardar(p)
        pid = t["id"]
        for ruta, metodo, cuerpo in [
            ("vincular-auto", "post", {"modo": "biblioteca", "minimo_confianza": "alta", "estimar": True}),
            ("completar-con-estimaciones", "post", None), ("preguntas", "get", None),
            ("preguntas/omitir", "post", {"id": "x"}), ("preguntas/restaurar", "post", None),
            ("cronograma", "post", {}),
        ]:
            r = getattr(self.c, metodo)(f"/proyectos/{pid}/{ruta}", **({"json": cuerpo} if cuerpo is not None else {}))
            self.assertEqual(r.status_code, 422, f"{ruta}: {r.status_code} {r.text}")
            self.assertIn("plantilla", r.json()["detail"])
        r = self.c.post(f"/proyectos/{pid}/especificaciones", files={"archivo": ("e.pdf", b"%PDF-1.4", "application/pdf")})
        self.assertEqual(r.status_code, 422)
        # el proyecto real sigue pudiendo usar esas funciones
        self.assertEqual(self.c.get(f"/proyectos/{p['id']}/preguntas").status_code, 200)

    def test_plantilla_guarda_lo_generico_y_conserva_precios_del_apu(self):
        p = self.proyecto_con_items()
        antes = self.c.get(f"/proyectos/{p['id']}").json()
        t = self.guardar(p)
        d = self.c.get(f"/proyectos/{t['id']}").json()
        self.assertEqual(d["total"], antes["total"])
        self.assertEqual(d["items_con_especificacion"], 0)
        for m in d["modulos"]:
            for it in m["items"]:
                self.assertEqual(it["requisitos"], [])
                self.assertFalse(it["tiene_especificacion"])

if __name__ == "__main__":
    unittest.main()
