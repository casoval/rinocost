"""Vista de columnas de la tabla (orden y visibilidad, por proyecto) y columnas de costos del APU (por unidad y parciales)."""
import importlib.util
import unittest
from types import SimpleNamespace

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth.pruebas import usuario_de_prueba
    from app.db import alcance
    from app.db.base import Base
    from app.db.session import get_db
    from app.main import app
    from app.services import unidades
    from app.services import vista_columnas as vista
    from tests.test_ajuste import _armar
    from tests.test_columnas import Base_

FIJAS = ["n", "descripcion", "unidad", "cantidad", "precio", "total"]
UNIDAD = ["materiales", "mano_obra", "equipo", "costo_directo", "b2_materiales", "b2_mano_obra", "b2_equipo", "gastos_generales", "utilidad", "impuestos"]
PARCIAL = ["parcial_" + i for i in ("materiales", "mano_obra", "equipo")] + ["parcial_directo"] + ["parcial_" + i for i in UNIDAD[4:]]
ANALISIS = ["inc_modulo", "inc_proyecto", "inc_acumulada", "abc", "horas_hombre", "parcial_horas_hombre", "estado_apu"]  # y las de obra


def propia(clave, orden, **config):
    return SimpleNamespace(id=orden, clave=clave, orden=orden, config=config)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Normalizar(unittest.TestCase):
    """La lista que se guarda puede quedar vieja: siempre sale completa y sin ids sobrantes (sin base de datos)."""

    def test_sin_vista_guardada_es_la_de_siempre_con_los_costos_ocultos(self):
        v = vista.normalizar(None, [])
        self.assertEqual([e["id"] for e in v], FIJAS + UNIDAD + PARCIAL + ANALISIS)
        self.assertEqual([e["id"] for e in v if e["visible"]], FIJAS)

    def test_las_propias_van_despues_y_en_su_orden(self):
        v = vista.normalizar(None, [propia("c2", 2), propia("c1", 1, visible=False)])
        self.assertEqual([e["id"] for e in v][-2:], ["x:c1", "x:c2"])
        self.assertEqual({e["id"]: e["visible"] for e in v}["x:c1"], False)  # la visibilidad de una propia sale de su config

    def test_ids_desconocidos_y_repetidos_se_ignoran_y_lo_que_falta_se_agrega(self):
        v = vista.normalizar([{"id": "total"}, {"id": "total"}, {"id": "no-existe"}, {"id": "x:borrada"}, 7, {"id": "n", "visible": False}], [])
        ids = [e["id"] for e in v]
        self.assertEqual(ids[:2], ["total", "n"])
        self.assertEqual(sorted(ids), sorted(FIJAS + UNIDAD + PARCIAL + ANALISIS))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse({e["id"]: e["visible"] for e in v}["n"])

    def test_la_descripcion_no_se_puede_ocultar(self):
        v = vista.normalizar([{"id": "descripcion", "visible": False}], [])
        self.assertTrue({e["id"]: e["visible"] for e in v}["descripcion"])

    def test_una_integrada_nueva_entra_tras_las_integradas_y_antes_de_las_propias(self):
        # una vista guardada antes de que existieran los costos parciales ni los indirectos
        vieja = [{"id": i, "visible": True} for i in FIJAS + UNIDAD[:4]] + [{"id": "x:c1"}]
        v = vista.normalizar(vieja, [propia("c1", 1)])
        ids = [e["id"] for e in v]
        self.assertEqual(ids[-1], "x:c1")
        self.assertEqual(ids[:len(FIJAS + UNIDAD + PARCIAL + ANALISIS)], FIJAS + UNIDAD + PARCIAL + ANALISIS)


class ConVista(Base_):
    def vista_ids(self, solo_visibles=False):
        return [e["id"] for e in self.get()["vista_columnas"] if e["visible"] or not solo_visibles]

    def poner(self, columnas):
        r = self.c.put(f"/proyectos/{self.pid}/vista-columnas", json={"columnas": columnas})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()


@unittest.skipUnless(HAY, "Faltan dependencias.")
class VistaPorProyecto(ConVista):
    def test_un_proyecto_nuevo_se_ve_como_siempre(self):
        self.assertEqual(self.vista_ids(solo_visibles=True), FIJAS)

    def test_una_columna_propia_nueva_se_suma_al_final(self):
        nota = self.columna("Nota", "texto")
        self.assertEqual(self.vista_ids()[-1], "x:" + nota["clave"])
        self.assertEqual(self.vista_ids(solo_visibles=True), FIJAS + ["x:" + nota["clave"]])

    def test_mostrar_y_ocultar_integradas_se_guarda(self):
        orden = self.vista_ids()
        self.poner([{"id": i, "visible": i != "unidad" and (i in FIJAS or i == "mano_obra")} for i in orden])
        visibles = self.vista_ids(solo_visibles=True)
        self.assertNotIn("unidad", visibles)
        self.assertIn("mano_obra", visibles)
        self.assertEqual(self.vista_ids(), orden)  # el orden no cambió

    def test_mover_cualquier_columna_incluidas_las_fijas(self):
        orden = self.vista_ids()
        nuevo = ["descripcion", "total"] + [i for i in orden if i not in ("descripcion", "total")]
        self.poner([{"id": i} for i in nuevo])
        self.assertEqual(self.vista_ids(), nuevo)

    def test_la_descripcion_siempre_se_ve(self):
        self.poner([{"id": "descripcion", "visible": False}])
        self.assertIn("descripcion", self.vista_ids(solo_visibles=True))

    def test_una_propia_se_oculta_desde_la_vista_y_su_config_lo_refleja(self):
        nota = self.columna("Nota", "texto")
        r = self.poner([{"id": "x:" + nota["clave"], "visible": False}])
        self.assertFalse({e["id"]: e["visible"] for e in r["vista_columnas"]}["x:" + nota["clave"]])
        self.assertIs(r["columnas"][0]["config"]["visible"], False)
        self.assertNotIn("x:" + nota["clave"], self.vista_ids(solo_visibles=True))

    def test_ocultar_una_propia_por_el_camino_de_siempre_tambien_se_ve_en_la_vista(self):
        nota = self.columna("Nota", "texto")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{nota['id']}", json={"config": {"visible": False}}).status_code, 200)
        self.assertNotIn("x:" + nota["clave"], self.vista_ids(solo_visibles=True))

    def test_el_orden_entre_propias_y_integradas_se_respeta_y_orden_de_las_propias_queda_al_dia(self):
        a, b = self.columna("A", "texto"), self.columna("B", "texto")
        ia, ib = "x:" + a["clave"], "x:" + b["clave"]
        nuevo = [ib, "n", "descripcion", "unidad", ia]  # B va primero, incluso antes que N°
        resto = [i for i in self.vista_ids() if i not in nuevo]
        self.poner([{"id": i} for i in nuevo + resto])
        ids = self.vista_ids()
        self.assertEqual(ids[:5], nuevo)
        self.assertEqual([c["clave"] for c in self.get()["columnas"]], [b["clave"], a["clave"]])  # `orden` de las propias acompañó

    def test_ids_desconocidos_se_ignoran_sin_error(self):
        r = self.poner([{"id": "n"}, {"id": "x:borrada"}, {"id": "fantasma", "visible": True}])
        self.assertNotIn("fantasma", [e["id"] for e in r["vista_columnas"]])
        self.assertEqual(sorted(e["id"] for e in r["vista_columnas"]), sorted(FIJAS + UNIDAD + PARCIAL + ANALISIS))

    def test_lista_vacia_restablece_las_integradas_y_deja_las_propias(self):
        nota = self.columna("Nota", "texto")
        self.poner([{"id": "total"}, {"id": "n"}] + [{"id": i, "visible": True} for i in UNIDAD] + [{"id": "x:" + nota["clave"], "visible": False}])
        self.poner([])
        self.assertEqual(self.vista_ids(solo_visibles=True), FIJAS)  # costos ocultos otra vez y N° primero
        self.assertEqual(self.vista_ids()[:6], FIJAS)
        self.assertIn("x:" + nota["clave"], self.vista_ids())
        self.assertNotIn("x:" + nota["clave"], self.vista_ids(solo_visibles=True))  # su visibilidad no se toca

    def test_borrar_una_propia_la_saca_de_la_vista(self):
        nota = self.columna("Nota", "texto")
        self.poner([{"id": "x:" + nota["clave"]}, {"id": "n"}])
        self.assertEqual(self.c.delete(f"/proyectos/columnas/{nota['id']}").status_code, 200)
        self.assertNotIn("x:" + nota["clave"], self.vista_ids())

    def test_mover_con_el_servicio_de_siempre_acompana_a_la_vista(self):
        a, b = self.columna("A", "texto"), self.columna("B", "texto")
        self.poner([{"id": i} for i in self.vista_ids()])  # ya hay una vista guardada
        self.assertEqual(self.c.post(f"/proyectos/columnas/{b['id']}/mover", json={"direccion": "izquierda"}).status_code, 200)
        ids = self.vista_ids()
        self.assertLess(ids.index("x:" + b["clave"]), ids.index("x:" + a["clave"]))

    def test_respuesta_corta(self):
        r = self.poner([])
        self.assertEqual(set(r), {"vista_columnas", "columnas"})

    def test_cada_proyecto_tiene_su_vista(self):
        otro = self.c.post("/proyectos", json={"nombre": "Otra"}).json()
        self.poner([{"id": "mano_obra", "visible": True}])
        self.assertTrue(next(e for e in self.get()["vista_columnas"] if e["id"] == "mano_obra")["visible"])
        self.assertFalse(next(e for e in self.c.get(f"/proyectos/{otro['id']}").json()["vista_columnas"] if e["id"] == "mano_obra")["visible"])

    def test_un_proyecto_inexistente_da_404(self):
        self.assertEqual(self.c.put("/proyectos/99999/vista-columnas", json={"columnas": []}).status_code, 404)

    def test_forma_invalida_da_422(self):
        self.assertEqual(self.c.put(f"/proyectos/{self.pid}/vista-columnas", json={"columnas": [{"visible": True}]}).status_code, 422)

    def test_duplicar_copia_la_vista(self):
        self.poner([{"id": "mano_obra", "visible": True}, {"id": "total"}])
        copia = self.c.post(f"/proyectos/{self.pid}/duplicar", json={"nombre": "Copia"}).json()
        self.assertEqual([e["id"] for e in copia["vista_columnas"]][:2], ["mano_obra", "total"])
        self.assertTrue(next(e for e in copia["vista_columnas"] if e["id"] == "mano_obra")["visible"])

    def test_el_archivo_rino_conserva_la_vista(self):
        self.poner([{"id": "equipo", "visible": True}, {"id": "total"}])
        crudo = self.c.get(f"/archivos/{self.pid}/rino").content
        r = self.c.post("/archivos/abrir", files={"archivo": ("obra.rino", crudo)})
        self.assertEqual(r.status_code, 201, r.text)
        datos = r.json()
        v = self.c.get(f"/proyectos/{datos.get('proyecto_id') or datos.get('id') or datos['proyecto']['id']}").json()["vista_columnas"]
        self.assertEqual([e["id"] for e in v][:2], ["equipo", "total"])
        self.assertTrue(next(e for e in v if e["id"] == "equipo")["visible"])


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Aislamiento(Base_):
    def _como(self, uid):
        def db_de():
            db = self.S()
            alcance.fijar(db, uid)
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = db_de
        usuario_de_prueba(app, id=uid)

    def test_otra_persona_no_puede_acomodar_las_columnas(self):
        self._como(1)
        pid = self.c.post("/proyectos", json={"nombre": "Mía"}).json()["id"]
        self._como(2)
        self.assertEqual(self.c.put(f"/proyectos/{pid}/vista-columnas", json={"columnas": [{"id": "n", "visible": False}]}).status_code, 404)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class ColumnasDeCostos(unittest.TestCase):
    """Con APU reales (test_ajuste): Muro ×100 → 44 + 15 + 3 = 62 por unidad; Piso ×50 → 15 + 11,25 + 0 = 26,25; Pintura ×200 → 7,5 + 4,4 = 11,9."""

    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        with self.S() as db:
            unidades.sembrar(db)
            self.pid = _armar(db).id

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        self.c = TestClient(app)
        self.p = self.c.get(f"/proyectos/{self.pid}").json()
        self.items = {i["descripcion"]: i for m in self.p["modulos"] for i in m["items"]}

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_costos_por_unidad(self):
        self.assertEqual(self.items["Muro"]["costos_unitarios"], {"materiales": "44.00", "mano_obra": "15.00", "equipo": "3.00", "directo": "62.00",
                                                                  "b2_materiales": "44.00", "b2_mano_obra": "26.72", "b2_equipo": "4.34",
                                                                  "gastos_generales": "7.51", "utilidad": "8.26", "impuestos": "2.81"})
        self.assertEqual(self.items["Piso"]["costos_unitarios"], {"materiales": "15.00", "mano_obra": "11.25", "equipo": "0.00", "directo": "26.25",
                                                                  "b2_materiales": "15.00", "b2_mano_obra": "20.04", "b2_equipo": "1.00",
                                                                  "gastos_generales": "3.60", "utilidad": "3.96", "impuestos": "1.35"})

    def test_costos_parciales_son_por_unidad_por_cantidad(self):
        self.assertEqual(self.items["Muro"]["costos_parciales"], {"materiales": "4400.00", "mano_obra": "1500.00", "equipo": "300.00", "directo": "6200.00",
                                                                  "b2_materiales": "4400.00", "b2_mano_obra": "2672.36", "b2_equipo": "433.62",
                                                                  "gastos_generales": "750.60", "utilidad": "825.66", "impuestos": "280.64"})
        self.assertEqual(self.items["Piso"]["costos_parciales"], {"materiales": "750.00", "mano_obra": "562.50", "equipo": "0.00", "directo": "1312.50",
                                                                  "b2_materiales": "750.00", "b2_mano_obra": "1002.13", "b2_equipo": "50.11",
                                                                  "gastos_generales": "180.22", "utilidad": "198.25", "impuestos": "67.38"})

    def test_el_directo_parcial_es_la_suma_de_las_tres_partes_redondeadas(self):
        for it in self.items.values():
            if it["costos_parciales"]:
                d = it["costos_parciales"]
                from decimal import Decimal
                self.assertEqual(Decimal(d["materiales"]) + Decimal(d["mano_obra"]) + Decimal(d["equipo"]), Decimal(d["directo"]))

    def test_un_item_sin_apu_no_tiene_costos_nunca_se_inventan(self):
        self.assertIsNone(self.items["Global"]["costos_unitarios"])
        self.assertIsNone(self.items["Global"]["costos_parciales"])

    def test_totales_por_modulo_y_del_proyecto(self):
        m1, m2 = self.p["modulos"]
        self.assertEqual(m1["totales_costos"], {"materiales": "5150.00", "mano_obra": "2062.50", "equipo": "300.00", "directo": "7512.50",
                                                "b2_materiales": "5150.00", "b2_mano_obra": "3674.49", "b2_equipo": "483.73",
                                                "gastos_generales": "930.82", "utilidad": "1023.91", "impuestos": "348.02"})
        self.assertEqual(m2["totales_costos"], {"materiales": "1500.00", "mano_obra": "880.00", "equipo": "0.00", "directo": "2380.00",
                                                "b2_materiales": "1500.00", "b2_mano_obra": "1567.78", "b2_equipo": "78.39",
                                                "gastos_generales": "314.62", "utilidad": "346.08", "impuestos": "117.63"})  # «Global» no suma
        self.assertEqual(self.p["totales_costos"], {"materiales": "6650.00", "mano_obra": "2942.50", "equipo": "300.00", "directo": "9892.50",
                                                    "b2_materiales": "6650.00", "b2_mano_obra": "5242.27", "b2_equipo": "562.12",
                                                    "gastos_generales": "1245.44", "utilidad": "1369.99", "impuestos": "465.65"})

    def test_el_costo_directo_no_incluye_los_indirectos(self):
        for it in self.items.values():
            if it["costos_unitarios"]:
                u = it["costos_unitarios"]
                from decimal import Decimal
                self.assertEqual(Decimal(u["materiales"]) + Decimal(u["mano_obra"]) + Decimal(u["equipo"]), Decimal(u["directo"]))

    def poner_precio(self, nombre, valor):
        r = self.c.patch(f"/proyectos/items/{self.items[nombre]['id']}/precio", json={"precio_unitario": valor})
        self.assertEqual(r.status_code, 200, r.text)
        p = self.c.get(f"/proyectos/{self.pid}").json()
        return next(i for m in p["modulos"] for i in m["items"] if i["descripcion"] == nombre)

    def test_con_precio_escrito_a_mano_no_hay_indirectos_pero_si_los_directos_del_apu(self):
        # El modelo de costos no se aplicó a ese precio: gastos generales, utilidad e impuestos no explicarían el precio, así que no se muestran.
        muro = self.poner_precio("Muro", "100")
        self.assertEqual(muro["modo_precio"], "directo")
        self.assertEqual(set(muro["costos_unitarios"]), {"materiales", "mano_obra", "equipo", "directo"})  # sin b2_* ni indirectos
        self.assertEqual(set(muro["costos_parciales"]), {"materiales", "mano_obra", "equipo", "directo"})

    def test_un_modelo_sin_esas_secciones_no_inventa_ceros(self):
        from decimal import Decimal
        from app.costos import obtener_predefinido
        from app.costos.modelo import calcular
        from app.services.proyectos import _costos_de_item
        solo_directo = calcular(obtener_predefinido("costo_directo"), Decimal(10), Decimal(5), Decimal(1))
        unit, parc = _costos_de_item(Decimal(2), solo_directo)
        # «solo costo directo» tiene las tres secciones (sin pasos encima): valen lo mismo que los directos; pero no lleva indirectos
        self.assertEqual(set(unit), {"materiales", "mano_obra", "equipo", "directo", "b2_materiales", "b2_mano_obra", "b2_equipo"})
        self.assertEqual(unit["b2_mano_obra"], unit["mano_obra"])
        self.assertEqual(parc["directo"], "32.00")
        privado = calcular(obtener_predefinido("privado_simple"), Decimal(10), Decimal(5), Decimal(1))
        unit, _ = _costos_de_item(Decimal(2), privado)
        self.assertIn("gastos_generales", unit)
        self.assertIn("utilidad", unit)
        self.assertNotIn("impuestos", unit)  # ese modelo no tiene impuestos: la clave no existe (no es «cero»)

    def test_sin_cantidad_hay_unitarios_pero_no_parciales(self):
        from decimal import Decimal
        from app.costos import obtener_predefinido
        from app.costos.modelo import calcular
        from app.services.proyectos import _costos_de_item
        unit, parc = _costos_de_item(None, calcular(obtener_predefinido("bolivia_b2"), Decimal(10), Decimal(5), Decimal(1)))
        self.assertIn("utilidad", unit)
        self.assertIsNone(parc)

    def test_en_otra_moneda_los_costos_se_convierten_con_el_mismo_calculo_y_los_totales_cuadran(self):
        from decimal import Decimal
        from copy import deepcopy
        from app.exportadores import moneda_doc
        bs = deepcopy(self.p)
        usd = moneda_doc.convertir_proyecto(deepcopy(self.p), "USD", "6.96")
        self.assertEqual(self.p, bs)  # no toca el original
        for mod_bs, mod_usd in zip(bs["modulos"], usd["modulos"]):
            for it_bs, it_usd in zip(mod_bs["items"], mod_usd["items"]):
                if it_bs["costos_unitarios"] is None:
                    self.assertIsNone(it_usd["costos_unitarios"])
                    continue
                for k, v in it_bs["costos_unitarios"].items():
                    # a la moneda nueva, no en bolivianos con otro símbolo: v Bs ≈ v USD × 6,96 (los precios de línea se redondean a 4 decimales)
                    self.assertLess(abs(Decimal(it_usd["costos_unitarios"][k]) * Decimal("6.96") - Decimal(v)), Decimal("0.05"), (it_bs["descripcion"], k))
                self.assertEqual(set(it_usd["costos_parciales"]), set(it_bs["costos_parciales"]))
            # el total del módulo en esa moneda es la suma de sus ítems ya convertidos
            for k in mod_usd["totales_costos"]:
                self.assertEqual(Decimal(mod_usd["totales_costos"][k]), sum((Decimal(i["costos_parciales"][k]) for i in mod_usd["items"] if i["costos_parciales"] and k in i["costos_parciales"]), Decimal(0)))
        for k in usd["totales_costos"]:
            self.assertEqual(Decimal(usd["totales_costos"][k]), sum(Decimal(m["totales_costos"].get(k, "0")) for m in usd["modulos"]))
        self.assertLess(Decimal(usd["totales_costos"]["directo"]), Decimal(bs["totales_costos"]["directo"]))

    def test_un_proyecto_sin_apu_no_tiene_totales_de_costos(self):
        vacio = self.c.post("/proyectos", json={"nombre": "Vacío"}).json()
        self.assertEqual(vacio["totales_costos"], {})


@unittest.skipUnless(HAY, "Faltan dependencias.")
class VariablesIndirectas(ColumnasDeCostos):
    """[Gastos generales], [Utilidad] e [Impuestos] en fórmulas, y que las columnas propias que ya se llamaban así no cambien de significado."""

    def formula(self, titulo, texto):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": "formula", "config": {"formula": texto}})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["columnas"][-1]["clave"]

    def calc(self, clave):
        p = self.c.get(f"/proyectos/{self.pid}").json()
        return {i["descripcion"]: i["calculados"][clave] for m in p["modulos"] for i in m["items"]}

    def dos(self, v):
        from decimal import Decimal, ROUND_HALF_UP
        return str(Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    def test_las_tres_variables_dan_lo_mismo_que_las_columnas(self):
        for titulo, clave in (("Gastos generales", "gastos_generales"), ("Utilidad", "utilidad"), ("Impuestos", "impuestos")):
            col = self.formula(f"F {titulo}", f"[{titulo}]")
            r = self.calc(col)
            for nombre in ("Muro", "Piso", "Pintura"):
                self.assertEqual(self.dos(r[nombre]), self.items[nombre]["costos_unitarios"][clave], (titulo, nombre))

    def test_un_item_sin_apu_las_deja_vacias(self):
        col = self.formula("F util", "[Utilidad]")
        self.assertIsNone(self.calc(col)["Global"])

    def test_con_precio_a_mano_quedan_vacias(self):
        self.c.patch(f"/proyectos/items/{self.items['Muro']['id']}/precio", json={"precio_unitario": "100"})
        col = self.formula("F gg", "[Gastos generales]")
        r = self.calc(col)
        self.assertIsNone(r["Muro"])
        self.assertIsNotNone(r["Piso"])

    def test_las_seis_secciones_de_la_hoja_b2_suman_el_precio_unitario(self):
        # Lo que imprime el B-2: materiales + mano de obra (con cargas e IVA) + equipo (con herramientas) + gastos generales + utilidad + impuestos.
        from decimal import Decimal
        claves = ("b2_materiales", "b2_mano_obra", "b2_equipo", "gastos_generales", "utilidad", "impuestos")
        for n in ("Muro", "Piso", "Pintura"):
            u = self.items[n]["costos_unitarios"]
            suma = sum(Decimal(u[k]) for k in claves)
            self.assertLessEqual(abs(suma - Decimal(self.items[n]["precio_unitario"])), Decimal("0.03"), n)  # seis redondeos a 2 decimales
            self.assertGreater(Decimal(u["b2_mano_obra"]), Decimal(u["mano_obra"]))   # con cargas sociales e IVA: más que los jornales
            self.assertGreaterEqual(Decimal(u["b2_equipo"]), Decimal(u["equipo"]))

    def test_las_variables_nuevas_son_nombres_reservados_para_columnas_nuevas(self):
        for nombre in ("Utilidad", "gastos generales", "IMPUESTOS"):
            r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": nombre, "tipo": "texto"})
            self.assertEqual(r.status_code, 422, nombre)

    def test_aparecen_en_la_ayuda_de_formulas(self):
        nombres = [v["nombre"] for v in self.c.get("/proyectos/formulas/ayuda").json()["variables"]]
        for n in ("Gastos generales", "Utilidad", "Impuestos"):
            self.assertIn(n, nombres)

    def renombrar_en_base(self, clave, titulo):
        from app.db.models import ColumnaProyecto
        with self.S() as db:
            c = db.query(ColumnaProyecto).filter_by(clave=clave).one()
            c.titulo = titulo
            db.commit()

    def test_una_columna_propia_que_ya_se_llamaba_utilidad_conserva_su_significado(self):
        # Simula un proyecto de antes: la columna ya existía con ese nombre (hoy la API no deja crearla).
        base = self.formula("Margen", "7")
        self.renombrar_en_base(base, "Utilidad")
        doble = self.formula("Doble", "[Utilidad]*2")
        self.assertEqual(set(self.calc(doble).values()), {"14"})  # la columna del usuario, no la variable del sistema (8,26 en el Muro)
        # y se puede seguir editando sin cambiarle el nombre
        col = next(c for c in self.c.get(f"/proyectos/{self.pid}").json()["columnas"] if c["clave"] == base)
        r = self.c.patch(f"/proyectos/columnas/{col['id']}", json={"titulo": "Utilidad", "config": {"formula": "8", "decimales": 1}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(set(self.calc(doble).values()), {"16"})
        # pero renombrarla a otro reservado sigue prohibido
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{col['id']}", json={"titulo": "Impuestos"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
