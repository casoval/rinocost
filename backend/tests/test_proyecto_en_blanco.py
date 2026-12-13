"""Proyecto en blanco: crear, renombrar, módulos e ítems propios y traer ítems de las bibliotecas (API con base en memoria)."""
import importlib.util
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from decimal import Decimal

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.session import get_db
    from app.auth.pruebas import usuario_de_prueba
    from app.importers.b1_parser import ItemB1, ModuloB1, ResultadoB1
    from app.main import app
    from app.services import proyectos as srv
    from app.services import unidades


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Base_(unittest.TestCase):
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

    def nuevo(self, nombre="Casa Pérez", **kw):
        r = self.c.post("/proyectos", json={"nombre": nombre, **kw})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def modulo(self, pid, nombre="PRELIMINARES", **kw):
        r = self.c.post(f"/proyectos/{pid}/modulos", json={"nombre": nombre, **kw})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["modulos"][-1]

    def item(self, mid, desc="EXCAVACIÓN", unidad="m3", cant="10,5"):
        return self.c.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": desc, "unidad": unidad, "cantidad": cant})

    def b1(self):
        """Proyecto con un ítem del B-1 (bloqueado)."""
        it = ItemB1(numero=1, descripcion="RETIRO", descripcion_original="RETIRO", unidad="m²", unidad_normalizada="m2",
                    cantidad=Decimal("2"), cantidad_texto="2", orden=1, pagina=1, modulo_codigo="M01")
        with self.S() as db:
            return srv.crear_desde_b1(db, ResultadoB1(modulos=[ModuloB1("M01", "PRELIMINARES", 1, [it])], alertas=[], estrategia="t"), "B1", None).id


class TestCrear(Base_):
    def test_crea_vacio_con_modelo_por_defecto(self):
        p = self.nuevo("  Casa   Pérez ", entidad="Familia Pérez", ubicacion="La Paz")
        self.assertEqual((p["nombre"], p["entidad"], p["ubicacion"]), ("Casa Pérez", "Familia Pérez", "La Paz"))
        self.assertEqual((p["modulos"], p["total"], p["total_items"]), ([], "0.00", 0))
        self.assertIsNotNone(p["modelo_costos"])
        self.assertIsNone(p["archivo_b1"])

    def test_nombre_obligatorio(self):
        self.assertEqual(self.c.post("/proyectos", json={"nombre": "   "}).status_code, 422)

    def test_modelo_inexistente(self):
        self.assertEqual(self.c.post("/proyectos", json={"nombre": "X", "modelo": "perfil:999"}).status_code, 404)

    def test_aparece_en_la_lista(self):
        self.nuevo("Uno", entidad="GAM")
        lista = self.c.get("/proyectos").json()
        self.assertEqual((lista[0]["nombre"], lista[0]["entidad"], lista[0]["total_items"]), ("Uno", "GAM", 0))


class TestEditarDatos(Base_):
    def test_renombra_y_cambia_datos(self):
        pid = self.nuevo()["id"]
        r = self.c.patch(f"/proyectos/{pid}", json={"nombre": "Edificio Sol", "entidad": "ACME", "notas": "Fase 1"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual((d["nombre"], d["entidad"], d["notas"]), ("Edificio Sol", "ACME", "Fase 1"))

    def test_solo_toca_lo_enviado(self):
        pid = self.nuevo(entidad="GAM")["id"]
        d = self.c.patch(f"/proyectos/{pid}", json={"nombre": "Otro"}).json()
        self.assertEqual(d["entidad"], "GAM")

    def test_nombre_no_puede_quedar_vacio(self):
        pid = self.nuevo()["id"]
        self.assertEqual(self.c.patch(f"/proyectos/{pid}", json={"nombre": " "}).status_code, 422)
        self.assertEqual(self.c.get(f"/proyectos/{pid}").json()["nombre"], "Casa Pérez")

    def test_tambien_renombra_un_proyecto_del_b1(self):
        pid = self.b1()
        self.assertEqual(self.c.patch(f"/proyectos/{pid}", json={"nombre": "Nuevo nombre"}).json()["nombre"], "Nuevo nombre")

    def test_proyecto_inexistente(self):
        self.assertEqual(self.c.patch("/proyectos/999", json={"nombre": "x"}).status_code, 404)


class TestModulosEItems(Base_):
    def test_modulos_con_codigo_automatico(self):
        pid = self.nuevo()["id"]
        a, b = self.modulo(pid, "UNO"), self.modulo(pid, "DOS", codigo="X9")
        self.assertEqual((a["codigo"], a["orden"], b["codigo"], b["orden"]), ("M01", 1, "X9", 2))
        self.assertTrue(a["editable"])

    def test_item_manual(self):
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        r = self.item(mid, "Excavación manual", "m3", "10,5")
        self.assertEqual(r.status_code, 201, r.text)
        it = r.json()["modulos"][0]["items"][0]
        self.assertEqual((it["numero"], it["unidad"], it["unidad_normalizada"], it["cantidad"], it["cantidad_texto"]),
                         (1, "m3", "m3", "10.5", "10,5"))
        self.assertEqual((it["origen"], it["bloqueado"], it["precio_unitario"]), ("manual", False, None))

    def test_numeracion_sigue_el_orden_en_pantalla(self):
        pid = self.nuevo()["id"]
        m1, m2 = self.modulo(pid, "A")["id"], self.modulo(pid, "B")["id"]
        self.item(m1)
        self.item(m2)
        r = self.item(m1).json()  # se agrega al módulo A, que va primero
        numeros = [(m["codigo"], [i["numero"] for i in m["items"]]) for m in r["modulos"]]
        self.assertEqual(numeros, [("M01", [1, 2]), ("M02", [3])])

    def test_item_valida_datos(self):
        mid = self.modulo(self.nuevo()["id"])["id"]
        self.assertEqual(self.item(mid, "  ", "m2").status_code, 422)
        self.assertEqual(self.item(mid, "Algo", " ").status_code, 422)
        self.assertEqual(self.item(mid, "Algo", "m2", "abc").status_code, 422)
        self.assertEqual(self.item(mid, "Algo", "m2", "").status_code, 201)  # sin cantidad todavía

    def test_precio_y_total_del_item_manual(self):
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        iid = self.item(mid, "Muro", "m2", "4").json()["modulos"][0]["items"][0]["id"]
        d = self.c.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "25"}).json()
        self.assertEqual((d["total"], d["modulos"][0]["items"][0]["total"]), ("100.00", "100.00"))

    def test_edita_item_manual(self):
        mid = self.modulo(self.nuevo()["id"])["id"]
        iid = self.item(mid).json()["modulos"][0]["items"][0]["id"]
        r = self.c.patch(f"/proyectos/items/{iid}", json={"descripcion": "Relleno", "unidad": "M²", "cantidad": "3"})
        it = r.json()["modulos"][0]["items"][0]
        self.assertEqual((it["descripcion"], it["unidad"], it["unidad_normalizada"], it["cantidad"]), ("Relleno", "M²", "m2", "3"))

    def test_borra_item_manual(self):
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        iid = self.item(mid).json()["modulos"][0]["items"][0]["id"]
        r = self.c.delete(f"/proyectos/items/{iid}")
        self.assertEqual((r.status_code, r.json()["total_items"]), (200, 0))

    def test_renombra_y_borra_modulo_manual(self):
        pid = self.nuevo()["id"]
        m = self.modulo(pid)
        self.item(m["id"])
        d = self.c.patch(f"/proyectos/modulos/{m['id']}", json={"nombre": "OBRA GRUESA"}).json()
        self.assertEqual(d["modulos"][0]["nombre"], "OBRA GRUESA")
        d = self.c.delete(f"/proyectos/modulos/{m['id']}").json()
        self.assertEqual((d["modulos"], d["total_items"]), ([], 0))


class TestB1QuedaBloqueado(Base_):
    def test_no_se_edita_ni_borra_lo_del_b1(self):
        pid = self.b1()
        p = self.c.get(f"/proyectos/{pid}").json()
        mid, iid = p["modulos"][0]["id"], p["modulos"][0]["items"][0]["id"]
        self.assertFalse(p["modulos"][0]["editable"])
        self.assertEqual(self.c.patch(f"/proyectos/items/{iid}", json={"descripcion": "x"}).status_code, 422)
        self.assertEqual(self.c.delete(f"/proyectos/items/{iid}").status_code, 422)
        r = self.c.patch(f"/proyectos/modulos/{mid}", json={"nombre": "x"})  # corregible: se guarda lo leído
        self.assertEqual((r.status_code, r.json()["modulos"][0]["nombre_original"]), (200, p["modulos"][0]["nombre"]))
        self.assertEqual(self.c.patch(f"/proyectos/modulos/{mid}", json={"codigo": "Z9"}).status_code, 422)
        self.assertEqual(self.c.delete(f"/proyectos/modulos/{mid}").status_code, 422)
        self.assertEqual(self.c.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]["descripcion"], "RETIRO")

    def test_se_pueden_agregar_adicionales_sin_tocar_lo_del_b1(self):
        pid = self.b1()
        p = self.c.get(f"/proyectos/{pid}").json()
        d = self.item(p["modulos"][0]["id"], "ADICIONAL", "pza", "1").json()
        self.assertEqual([i["origen"] for i in d["modulos"][0]["items"]], ["b1", "manual"])
        self.assertEqual(d["modulos"][0]["items"][1]["numero"], 2)


class TestDesdeBiblioteca(Base_):
    def biblioteca(self):
        bid = self.c.post("/bibliotecas", json={"nombre": "Mi biblioteca"}).json()["id"]
        apu = self.c.post(f"/bibliotecas/{bid}/apus", json={"nombre": "MURO DE LADRILLO", "unidad": "m2"}).json()
        r = self.c.post(f"/bibliotecas/apus/{apu['id']}/lineas",
                        json={"tipo": "material", "nombre": "Ladrillo", "unidad": "pza", "cantidad": "40", "precio_unitario": "1.5"})
        self.assertEqual(r.status_code, 201, r.text)
        return bid, apu["id"]

    def test_busca_sin_item_de_referencia(self):
        _bid, _aid = self.biblioteca()
        r = self.c.get("/proyectos/buscar-apus-biblioteca", params={"q": "muro"}).json()
        self.assertEqual([(x["nombre"], x["unidad"], x["biblioteca"], x["lineas"]) for x in r], [("MURO DE LADRILLO", "m2", "Mi biblioteca", 1)])
        self.assertEqual(self.c.get("/proyectos/buscar-apus-biblioteca", params={"q": "zzzzqq"}).json(), [])
        self.assertEqual(len(self.c.get("/proyectos/buscar-apus-biblioteca").json()), 1)  # vacío = los primeros

    def test_trae_item_con_su_apu_copiado(self):
        _bid, aid = self.biblioteca()
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        r = self.c.post(f"/proyectos/modulos/{mid}/items/desde-biblioteca", json={"items": [{"apu_id": aid, "cantidad": "20"}]})
        self.assertEqual(r.status_code, 201, r.text)
        it = r.json()["modulos"][0]["items"][0]
        self.assertEqual((it["descripcion"], it["unidad"], it["cantidad"], it["origen"], it["modo_precio"]),
                         ("MURO DE LADRILLO", "m2", "20", "biblioteca", "apu"))
        self.assertEqual(it["precio_unitario"] is not None, True)  # APU completo: el ítem ya tiene precio
        self.assertEqual(len(it["apu"]["lineas"]), 1)
        self.assertIsNotNone(it["total"])

    def test_borrar_item_borra_su_apu_pero_no_la_biblioteca(self):
        bid, aid = self.biblioteca()
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        iid = self.c.post(f"/proyectos/modulos/{mid}/items/desde-biblioteca",
                          json={"items": [{"apu_id": aid}]}).json()["modulos"][0]["items"][0]["id"]
        self.assertEqual(self.c.delete(f"/proyectos/items/{iid}").status_code, 200)
        self.assertEqual(len(self.c.get(f"/bibliotecas/{bid}/apus").json()), 1)

    def test_errores(self):
        mid = self.modulo(self.nuevo()["id"])["id"]
        self.assertEqual(self.c.post(f"/proyectos/modulos/{mid}/items/desde-biblioteca", json={"items": []}).status_code, 422)
        self.assertEqual(self.c.post(f"/proyectos/modulos/{mid}/items/desde-biblioteca", json={"items": [{"apu_id": 999}]}).status_code, 404)
        self.assertEqual(self.c.post("/proyectos/modulos/999/items/desde-biblioteca", json={"items": [{"apu_id": 1}]}).status_code, 404)

    def test_cantidad_invalida_no_crea_nada(self):
        _bid, aid = self.biblioteca()
        pid = self.nuevo()["id"]
        mid = self.modulo(pid)["id"]
        r = self.c.post(f"/proyectos/modulos/{mid}/items/desde-biblioteca", json={"items": [{"apu_id": aid, "cantidad": "x"}]})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.c.get(f"/proyectos/{pid}").json()["total_items"], 0)


def _nums(p):
    return [(m["nombre"], [(i["numero"], i["descripcion"]) for i in m["items"]]) for m in p["modulos"]]


class TestReordenar(Base_):
    def armado(self):
        pid = self.nuevo()["id"]
        a, b = self.modulo(pid, "A")["id"], self.modulo(pid, "B")["id"]
        for d in ("a1", "a2", "a3"):
            self.item(a, d, "m2", "1")
        p = self.item(b, "b1", "m2", "1").json()
        ids = {i["descripcion"]: i["id"] for m in p["modulos"] for i in m["items"]}
        return pid, a, b, ids

    def mover_item(self, iid, **cuerpo):
        return self.c.post(f"/proyectos/items/{iid}/mover", json=cuerpo)

    def test_sube_y_baja_item_y_renumera(self):
        _pid, _a, _b, ids = self.armado()
        p = self.mover_item(ids["a3"], direccion="arriba").json()
        self.assertEqual(_nums(p)[0], ("A", [(1, "a1"), (2, "a3"), (3, "a2")]))
        self.assertEqual(_nums(p)[1], ("B", [(4, "b1")]))
        p = self.mover_item(ids["a1"], direccion="abajo").json()
        self.assertEqual(_nums(p)[0][1], [(1, "a3"), (2, "a1"), (3, "a2")])

    def test_en_el_borde_no_hace_nada(self):
        _pid, _a, _b, ids = self.armado()
        antes = _nums(self.c.get(f"/proyectos/{_pid}").json())
        r = self.mover_item(ids["a1"], direccion="arriba")
        self.assertEqual((r.status_code, _nums(r.json())), (200, antes))

    def test_pasa_item_a_otro_modulo(self):
        pid, a, b, ids = self.armado()
        p = self.mover_item(ids["a2"], modulo_id=b).json()
        self.assertEqual(_nums(p), [("A", [(1, "a1"), (2, "a3")]), ("B", [(3, "b1"), (4, "a2")])])

    def test_pasar_a_modulo_de_otro_proyecto_o_inexistente(self):
        _pid, _a, _b, ids = self.armado()
        otro = self.modulo(self.nuevo("Otro")["id"], "X")["id"]
        self.assertEqual(self.mover_item(ids["a1"], modulo_id=otro).status_code, 422)
        self.assertEqual(self.mover_item(ids["a1"], modulo_id=999).status_code, 404)

    def test_pide_una_sola_accion(self):
        _pid, _a, b, ids = self.armado()
        self.assertEqual(self.mover_item(ids["a1"]).status_code, 422)
        self.assertEqual(self.mover_item(ids["a1"], direccion="arriba", modulo_id=b).status_code, 422)

    def test_sube_y_baja_modulos(self):
        pid, a, b, _ids = self.armado()
        p = self.c.post(f"/proyectos/modulos/{b}/mover", json={"direccion": "arriba"}).json()
        self.assertEqual([m["nombre"] for m in p["modulos"]], ["B", "A"])
        self.assertEqual([i["numero"] for m in p["modulos"] for i in m["items"]], [1, 2, 3, 4])  # b1 pasa a ser el 1
        self.assertEqual(p["modulos"][0]["items"][0]["descripcion"], "b1")
        p = self.c.post(f"/proyectos/modulos/{b}/mover", json={"direccion": "abajo"}).json()
        self.assertEqual([m["nombre"] for m in p["modulos"]], ["A", "B"])

    def test_direccion_invalida(self):
        _pid, a, _b, _ids = self.armado()
        self.assertEqual(self.c.post(f"/proyectos/modulos/{a}/mover", json={"direccion": "izquierda"}).status_code, 422)

    def test_borrar_renumera(self):
        _pid, _a, _b, ids = self.armado()
        p = self.c.delete(f"/proyectos/items/{ids['a1']}").json()
        self.assertEqual([i["numero"] for m in p["modulos"] for i in m["items"]], [1, 2, 3])

    def test_b1_no_se_reordena_y_su_numeracion_no_cambia(self):
        pid = self.b1()
        p = self.c.get(f"/proyectos/{pid}").json()
        mid, b1_id = p["modulos"][0]["id"], p["modulos"][0]["items"][0]["id"]
        self.assertEqual(self.mover_item(b1_id, direccion="abajo").status_code, 422)
        self.assertEqual(self.c.post(f"/proyectos/modulos/{mid}/mover", json={"direccion": "abajo"}).status_code, 422)
        extra = self.modulo(pid, "Extra")["id"]
        nuevo = self.item(extra, "adicional", "pza", "1").json()
        self.assertEqual(nuevo["modulos"][0]["items"][0]["numero"], 1)  # el B-1 conserva su N°
        self.assertEqual(nuevo["modulos"][1]["items"][0]["numero"], 2)
        aid = nuevo["modulos"][1]["items"][0]["id"]
        p = self.mover_item(aid, modulo_id=mid).json()  # un adicional puede pasar a un módulo del B-1
        self.assertEqual([(i["numero"], i["origen"]) for i in p["modulos"][0]["items"]], [(1, "b1"), (2, "manual")])


class TestDuplicar(Base_):
    def con_apu(self):
        bid = self.c.post("/bibliotecas", json={"nombre": "Bib"}).json()["id"]
        apu = self.c.post(f"/bibliotecas/{bid}/apus", json={"nombre": "RETIRO", "unidad": "m2"}).json()
        self.c.post(f"/bibliotecas/apus/{apu['id']}/lineas",
                    json={"tipo": "material", "nombre": "Peón", "unidad": "Hr", "cantidad": "2", "precio_unitario": "10"})
        pid = self.b1()
        item_id = self.c.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]["id"]
        r = self.c.post(f"/proyectos/items/{item_id}/vincular", json={"apu_id": apu["id"], "modo": "biblioteca"})
        self.assertEqual(r.status_code, 200, r.text)
        return pid, item_id

    def test_copia_completa_e_independiente(self):
        pid, item_id = self.con_apu()
        self.c.patch(f"/proyectos/{pid}", json={"entidad": "GAM", "notas": "n"})
        orig = self.c.get(f"/proyectos/{pid}").json()
        r = self.c.post(f"/proyectos/{pid}/duplicar", json={})
        self.assertEqual(r.status_code, 201, r.text)
        copia = r.json()
        self.assertNotEqual(copia["id"], pid)
        self.assertEqual((copia["nombre"], copia["entidad"], copia["notas"]), ("B1 (copia)", "GAM", "n"))
        self.assertEqual((copia["total"], copia["total_items"], copia["items_con_apu"]), (orig["total"], orig["total_items"], orig["items_con_apu"]))
        ci, oi = copia["modulos"][0]["items"][0], orig["modulos"][0]["items"][0]
        self.assertNotEqual(ci["id"], oi["id"])
        self.assertNotEqual(ci["apu"]["id"], oi["apu"]["id"])
        self.assertEqual([(l["descripcion"], l["cantidad"], l["precio_unitario"]) for l in ci["apu"]["lineas"]],
                         [(l["descripcion"], l["cantidad"], l["precio_unitario"]) for l in oi["apu"]["lineas"]])
        self.assertEqual((ci["numero"], ci["bloqueado"], ci["origen"]), (oi["numero"], True, "b1"))
        self.assertEqual(copia["modelo_costos"], orig["modelo_costos"])
        # independencia: cambiar la copia no toca el original
        lid = ci["apu"]["lineas"][0]["id"]
        self.c.patch(f"/proyectos/apu-lineas/{lid}", json={"precio_unitario": "99"})
        self.assertEqual(self.c.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]["apu"]["lineas"][0]["precio_unitario"], "10")
        # y borrar el original deja la copia entera
        self.c.delete(f"/proyectos/{pid}")
        sobrevive = self.c.get(f"/proyectos/{copia['id']}").json()
        self.assertEqual(sobrevive["modulos"][0]["items"][0]["apu"]["lineas"][0]["precio_unitario"], "99")

    def test_nombre_propio_y_aparece_en_la_lista(self):
        pid = self.nuevo("Casa")["id"]
        self.modulo(pid, "M")
        r = self.c.post(f"/proyectos/{pid}/duplicar", json={"nombre": "  Casa   segunda  "})
        self.assertEqual(r.json()["nombre"], "Casa segunda")
        self.assertEqual({p["nombre"] for p in self.c.get("/proyectos").json()}, {"Casa", "Casa segunda"})

    def test_sin_cuerpo_usa_nombre_con_copia(self):
        pid = self.nuevo("Casa")["id"]
        self.assertEqual(self.c.post(f"/proyectos/{pid}/duplicar").json()["nombre"], "Casa (copia)")

    def test_copia_proyecto_en_blanco_con_items_manuales(self):
        pid = self.nuevo("Casa")["id"]
        mid = self.modulo(pid, "A")["id"]
        self.item(mid, "Muro", "m2", "5")
        copia = self.c.post(f"/proyectos/{pid}/duplicar").json()
        it = copia["modulos"][0]["items"][0]
        self.assertEqual((it["descripcion"], it["origen"], it["bloqueado"], copia["modulos"][0]["editable"]), ("Muro", "manual", False, True))

    def test_proyecto_inexistente(self):
        self.assertEqual(self.c.post("/proyectos/999/duplicar").status_code, 404)


if __name__ == "__main__":
    unittest.main()
