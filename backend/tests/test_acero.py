"""Calculadora de acero: planilla de fierros, límites de la NB 1225001, tabla de referencia y su aplicación a una línea de APU."""
import unittest
from decimal import Decimal as D

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.costos import obtener_predefinido
from app.db.base import Base
from app.db.models import Apu, ApuLinea, Item, Modulo, Proyecto
from app.db.session import get_db
from app.auth.pruebas import usuario_de_prueba
from app.main import app
from app.rendimientos import (
    FilaPlanilla, avisos_por_cuantia_total, cantidad_por_unidad_item, kg_m3_de_cuantia, limites_de_la_norma, peso_por_metro,
    planilla_de_fierros, referencia_por_elemento, verificar,
)


def codigos(avisos):
    return [a.codigo for a in avisos]


class TestPlanilla(unittest.TestCase):
    def test_peso_por_metro_coincide_con_las_tablas(self):
        # Tablas comerciales: 6 → 0,22; 8 → 0,39; 10 → 0,62; 12 → 0,89; 16 → 1,58; 20 → 2,47; 25 → 3,85; 32 → 6,31 kg/m
        esperado = {6: "0.22", 8: "0.39", 10: "0.62", 12: "0.89", 16: "1.58", 20: "2.47", 25: "3.85", 32: "6.31"}
        for d, kg in esperado.items():
            self.assertEqual(peso_por_metro(D(d)).quantize(D("0.01")), D(kg), d)

    def test_diametro_invalido(self):
        with self.assertRaises(ValueError):
            peso_por_metro(D(0))

    def test_planilla_suma_y_cuantia(self):
        filas = [FilaPlanilla("C1", D(12), 8, D("3.2"), 4), FilaPlanilla("C1", D(8), 22, D("1.2"), 4)]
        r = planilla_de_fierros(filas, D("1.2"))
        kg12 = D(8) * D("3.2") * 4 * peso_por_metro(D(12))
        kg8 = D(22) * D("1.2") * 4 * peso_por_metro(D(8))
        self.assertEqual(r["kg_total"], (kg12 + kg8).quantize(D("0.01")))
        self.assertEqual(r["cuantia_kg_m3"], ((kg12 + kg8) / D("1.2")).quantize(D("0.01")))
        self.assertEqual([f["diametro_mm"] for f in r["por_diametro"]], [D(8), D(12)])
        self.assertEqual(r["por_elemento"][0]["elemento"], "C1")

    def test_planilla_vacia_o_con_negativos(self):
        with self.assertRaises(ValueError):
            planilla_de_fierros([])
        with self.assertRaises(ValueError):
            planilla_de_fierros([FilaPlanilla("x", D(10), -1, D(1))])
        with self.assertRaises(ValueError):
            planilla_de_fierros([FilaPlanilla("x", D(10), 1, D(1))], D(0))

    def test_cuantia_geometrica_a_kg_m3(self):
        self.assertEqual(kg_m3_de_cuantia(D("0.02")), D("157"))


class TestCantidadPorUnidad(unittest.TestCase):
    def test_m3_directo(self):
        c, f = cantidad_por_unidad_item(unidad_item="m3", kg_m3=D("116"))
        self.assertEqual(c, D("116"))
        self.assertIn("116,0 kg/m³", f)

    def test_m2_usa_el_espesor_y_el_desperdicio(self):
        c, f = cantidad_por_unidad_item(unidad_item="m²", kg_m3=D("70"), espesor_m=D("0.12"), desperdicio_pct=D(5))
        self.assertEqual(c, D("8.82"))
        self.assertIn("× (1 + 5,0 %)", f)

    def test_m_usa_la_seccion(self):
        c, _ = cantidad_por_unidad_item(unidad_item="m", kg_m3=D("120"), seccion_m2=D("0.08"))
        self.assertEqual(c, D("9.6"))

    def test_item_en_kg(self):
        c, _ = cantidad_por_unidad_item(unidad_item="kg", desperdicio_pct=D(3))
        self.assertEqual(c, D("1.03"))

    def test_desde_los_kg_de_la_planilla(self):
        c, f = cantidad_por_unidad_item(unidad_item="m3", kg_total=D(1764), cantidad_item=D("15.17"))
        self.assertEqual(c.quantize(D("0.1")), D("116.3"))
        self.assertIn("÷", f)

    def test_faltan_datos(self):
        for kw in ({"unidad_item": "m2", "kg_m3": D(70)}, {"unidad_item": "m", "kg_m3": D(70)}, {"unidad_item": "pza", "kg_m3": D(70)},
                   {"unidad_item": "m3", "kg_total": D(100)}, {"unidad_item": "m3"}):
            with self.assertRaises(ValueError, msg=kw):
                cantidad_por_unidad_item(**kw)


class TestNorma(unittest.TestCase):
    def test_columna_sin_demostrar_el_minimo_es_1_por_ciento(self):
        # 0,75 %: bajo 1 %. Con demostración de fluencia/retracción y sin sismo basta 0,6 %.
        self.assertIn("bajo_minimo", codigos(verificar("columna", ag_cm2=D(1600), as_cm2=D(12))))
        av = verificar("columna", ag_cm2=D(1600), as_cm2=D(12), demuestra_fluencia_retraccion=True)
        self.assertEqual(codigos(av), [])

    def test_columna_con_sismo_exige_1_por_ciento_aunque_se_demuestre(self):
        av = verificar("columna", ag_cm2=D(1600), as_cm2=D(12), demuestra_fluencia_retraccion=True, sismica=True)
        self.assertIn("bajo_minimo", codigos(av))

    def test_columna_entre_06_y_1_avisa_la_condicion(self):
        av = verificar("columna", ag_cm2=D(1600), as_cm2=D(12))
        self.assertIn("minimo_0_006", codigos(av))

    def test_columna_maximo_y_traslape(self):
        self.assertIn("sobre_maximo", codigos(verificar("columna", ag_cm2=D(1000), as_cm2=D(81))))
        av = verificar("columna", ag_cm2=D(1000), as_cm2=D(50), empalme_traslape=True)
        self.assertEqual(codigos(av), ["traslape"])
        self.assertEqual(verificar("columna", ag_cm2=D(1000), as_cm2=D(50)), [])

    def test_losa_minimos_segun_fy(self):
        # fy 420: 0,0018·Ag; fy 300: 0,0020·Ag. Franja de 100×12 = 1200 cm²: 2,16 cm² y 2,40 cm².
        self.assertIn("bajo_minimo", codigos(verificar("losa", ag_cm2=D(1200), as_cm2=D("2.1"), fy_mpa=D(420))))
        self.assertEqual(verificar("losa", ag_cm2=D(1200), as_cm2=D("2.2"), fy_mpa=D(420)), [])
        self.assertIn("bajo_minimo", codigos(verificar("losa", ag_cm2=D(1200), as_cm2=D("2.3"), fy_mpa=D(300))))

    def test_losa_con_fy_500_baja_el_minimo(self):
        # 0,0018·420/500 = 0,001512 → 1,81 cm² en 1200 cm²
        self.assertEqual(verificar("losa", ag_cm2=D(1200), as_cm2=D("1.9"), fy_mpa=D(500)), [])

    def test_zapata_usa_los_minimos_de_losa(self):
        self.assertIn("bajo_minimo", codigos(verificar("zapata", ag_cm2=D(3000), as_cm2=D("4"), fy_mpa=D(420))))

    def test_viga_ejemplo_20x40(self):
        # bw 20 cm, d 35 cm, f'c 21 MPa, fy 420 MPa → √21/(4·420)·200·350 = 190,9 mm² = 1,91 cm²
        self.assertIn("bajo_minimo", codigos(verificar("viga", bw_cm=D(20), d_cm=D(35), fc_mpa=D(21), as_cm2=D("1.8"))))
        self.assertEqual(verificar("viga", bw_cm=D(20), d_cm=D(35), fc_mpa=D(21), as_cm2=D("2.0")), [])

    def test_viga_exenta_si_hay_4_tercios_de_lo_requerido(self):
        av = verificar("viga", bw_cm=D(20), d_cm=D(35), fc_mpa=D(21), as_cm2=D("1.2"), as_requerida_cm2=D("0.9"))
        self.assertEqual(codigos(av), ["exento_9_6_1_3"])
        av = verificar("viga", bw_cm=D(20), d_cm=D(35), fc_mpa=D(21), as_cm2=D("1.2"), as_requerida_cm2=D("1.2"))
        self.assertEqual(codigos(av), ["bajo_minimo"])

    def test_muro_tabla_11_6_1(self):
        # Franja de 100×15 = 1500 cm²; barras ≤ 16 y fy 420: ρl 0,0012 → 1,8 cm²; ρt 0,0020 → 3,0 cm²
        self.assertEqual(codigos(verificar("muro", ag_cm2=D(1500), as_cm2=D("1.9"), as_horizontal_cm2=D("3.1"), db_mm=D(10), fy_mpa=D(420))), ["alcance"])
        av = verificar("muro", ag_cm2=D(1500), as_cm2=D("1.7"), as_horizontal_cm2=D("2.9"), db_mm=D(10), fy_mpa=D(420))
        self.assertEqual(codigos(av), ["bajo_minimo_vertical", "bajo_minimo_horizontal", "alcance"])
        # Con barras de 20 mm suben a 0,0015 y 0,0025 → 2,25 y 3,75 cm²
        av = verificar("muro", ag_cm2=D(1500), as_cm2=D("1.9"), as_horizontal_cm2=D("3.1"), db_mm=D(20), fy_mpa=D(420))
        self.assertIn("bajo_minimo_vertical", codigos(av))

    def test_entradas_incompletas_o_elemento_desconocido(self):
        for el in ("columna", "losa", "viga", "muro"):
            with self.assertRaises(ValueError, msg=el):
                verificar(el)
        with self.assertRaises(ValueError):
            verificar("puente", ag_cm2=D(1), as_cm2=D(1))
        with self.assertRaises(ValueError):
            verificar("columna", ag_cm2=D(0), as_cm2=D(1))

    def test_tabla_de_limites_en_kg_m3(self):
        t = {f["elemento"]: f for f in limites_de_la_norma(D(420))}
        self.assertEqual(t["columna"]["kg_m3_minimo"], "47.1")
        self.assertEqual(t["columna"]["kg_m3_maximo"], "628.0")
        self.assertEqual(t["losa"]["kg_m3_minimo"], "28.3")
        self.assertEqual(t["muro"]["kg_m3_minimo"], "25.1")
        self.assertEqual(t["zapata"]["articulo"], "13.3.2.1 / 13.3.3.1")
        self.assertIsNone(t["viga"]["kg_m3_minimo"])

    def test_total_bajo_el_piso_avisa_y_sobre_el_piso_calla(self):
        self.assertEqual(codigos(avisos_por_cuantia_total("losa", D(20))), ["bajo_minimo"])
        self.assertEqual(avisos_por_cuantia_total("losa", D(60)), [])
        self.assertEqual(codigos(avisos_por_cuantia_total("columna", D(40))), ["bajo_minimo"])
        self.assertEqual(avisos_por_cuantia_total("columna", D(500)), [])  # incluye estribos: no se compara con el máximo
        self.assertEqual(avisos_por_cuantia_total("viga", D(1)), [])


class TestReferencia(unittest.TestCase):
    def test_cada_elemento_tiene_fuentes_y_rango(self):
        ref = {r["elemento"]: r for r in referencia_por_elemento()}
        self.assertEqual(set(ref), {"zapata", "columna", "viga", "losa", "muro"})
        for r in ref.values():
            self.assertTrue(r["fuentes"])
            self.assertTrue(all(f["url"].startswith("https://") for f in r["fuentes"]))
            self.assertLessEqual(D(r["minimo"]), D(r["maximo"]))
        self.assertEqual((ref["columna"]["minimo"], ref["columna"]["maximo"]), ("100", "250"))
        self.assertEqual((ref["losa"]["minimo"], ref["losa"]["maximo"]), ("50", "150"))
        self.assertIn("medido", {f["tipo"] for f in ref["columna"]["fuentes"]})


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, expire_on_commit=False, autoflush=False)

        def sesion():
            s = cls.S()
            try:
                yield s
            finally:
                s.close()
        app.dependency_overrides[get_db] = sesion
        usuario_de_prueba(app)
        cls.c = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)

    def _proyecto_con_linea_de_acero(self):
        db = self.S()
        p = Proyecto(nombre="P", modelo_costos=obtener_predefinido("bolivia_b2").a_dict())
        db.add(p); db.flush()
        mod = Modulo(proyecto_id=p.id, codigo="M1", nombre="Estructura", orden=0)
        db.add(mod); db.flush()
        apu = Apu(proyecto_id=p.id, nombre="H°A° columnas", unidad="m3", unidad_normalizada="m3")
        db.add(apu); db.flush()
        linea = ApuLinea(apu_id=apu.id, tipo="material", descripcion="Fierro corrugado", unidad="kg", cantidad=D("90"),
                         precio_unitario=D("8"), origen_dato="manual", origen_rendimiento="biblioteca")
        db.add(linea)
        db.add(Item(modulo_id=mod.id, numero=1, orden=0, descripcion="Columnas", descripcion_original="Columnas", unidad="m3",
                    unidad_normalizada="m3", cantidad=D("15.17"), cantidad_texto="15.17", apu_id=apu.id, precio_unitario=D("100"), modo_precio="apu"))
        db.commit()
        ids = (p.id, linea.id)
        db.close()
        return ids

    def _linea(self, proyecto, linea_id):
        for m in proyecto["modulos"]:
            for it in m["items"]:
                for l in (it["apu"] or {}).get("lineas", []):
                    if l["id"] == linea_id:
                        return l
        self.fail("línea no encontrada")

    def test_referencia(self):
        r = self.c.get("/rendimientos/acero/referencia").json()
        self.assertEqual({f["elemento"] for f in r["norma"]}, {"columna", "losa", "zapata", "viga", "muro"})
        self.assertEqual(len(r["referencia"]), 5)
        self.assertIn("no kg/m³ típicos", r["aviso"])

    def test_planilla_con_propuesta(self):
        cuerpo = {"filas": [{"elemento": "C1", "diametro_mm": 12, "barras": 8, "longitud_m": 3.2, "piezas": 4}], "volumen_m3": 1.2,
                  "elemento": "columna", "unidad_item": "m3", "cantidad_item": 1.2}
        r = self.c.post("/rendimientos/acero/planilla", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        j = r.json()
        self.assertEqual(j["kg_total"], "90.91")  # 8 × 3,2 m × 4 piezas = 102,4 m × 0,8878 kg/m
        self.assertEqual(j["cuantia_kg_m3"], "75.76")
        self.assertEqual(j["propuesta"]["origen_rendimiento"], "calculado")
        self.assertTrue(j["propuesta"]["formula"].startswith("Planilla de fierros: 90,91 kg ÷ 1,20 m3"))
        self.assertEqual(j["avisos"], [])  # 75,8 kg/m³ está sobre el piso de la norma para columnas

    def test_planilla_errores_422(self):
        self.assertEqual(self.c.post("/rendimientos/acero/planilla", json={"filas": []}).status_code, 422)
        malo = {"filas": [{"diametro_mm": 12, "barras": 1, "longitud_m": 1}], "unidad_item": "m3"}  # falta la cantidad del ítem
        self.assertEqual(self.c.post("/rendimientos/acero/planilla", json=malo).status_code, 422)

    def test_desde_cuantia(self):
        r = self.c.post("/rendimientos/acero/desde-cuantia", json={"kg_m3": 70, "unidad_item": "m2", "espesor_m": 0.12, "elemento": "losa"}).json()
        self.assertEqual(D(r["cantidad"]), D("8.4"))
        self.assertEqual(r["avisos"], [])
        bajo = self.c.post("/rendimientos/acero/desde-cuantia", json={"kg_m3": 20, "unidad_item": "m3", "elemento": "losa"}).json()
        self.assertEqual([a["codigo"] for a in bajo["avisos"]], ["bajo_minimo"])
        self.assertEqual(self.c.post("/rendimientos/acero/desde-cuantia", json={"kg_m3": 70, "unidad_item": "m2"}).status_code, 422)

    def test_verificar(self):
        r = self.c.post("/rendimientos/acero/verificar", json={"elemento": "columna", "ag_cm2": 1600, "as_cm2": 12}).json()
        self.assertFalse(r["cumple"])
        self.assertEqual(r["avisos"][0]["articulo"], "10.6.1.1")
        ok = self.c.post("/rendimientos/acero/verificar", json={"elemento": "columna", "ag_cm2": 1600, "as_cm2": 20}).json()
        self.assertTrue(ok["cumple"])
        self.assertEqual(self.c.post("/rendimientos/acero/verificar", json={"elemento": "columna"}).status_code, 422)

    def test_aplicar_calculado_queda_verde_y_guarda_la_formula(self):
        pid, lid = self._proyecto_con_linea_de_acero()
        cambios = {"cantidad": "116.282136", "origen_rendimiento": "calculado", "formula": "Planilla de fierros: 1764,00 kg ÷ 15,17 m3 = 116,282 kg/m3"}
        r = self.c.patch(f"/proyectos/apu-lineas/{lid}", json=cambios)
        self.assertEqual(r.status_code, 200, r.text)
        l = self._linea(r.json(), lid)
        self.assertEqual(l["origen_rendimiento"], "calculado")
        self.assertEqual(l["formula"], cambios["formula"])
        self.assertEqual(l["semaforo"], "verde")
        self.assertTrue(l["origen_cantidad"].startswith("Calculada con una calculadora"))

    def test_valor_de_referencia_queda_naranja_y_se_puede_restablecer(self):
        pid, lid = self._proyecto_con_linea_de_acero()
        cambios = {"cantidad": "150", "origen_rendimiento": "referencial", "formula": "Referencia: columnas 100–250 kg/m³",
                   "estimacion": {"minimo": "100", "maximo": "250", "nota": "columnas, 100–250 kg/m³ según 3 fuentes"}}
        l = self._linea(self.c.patch(f"/proyectos/apu-lineas/{lid}", json=cambios).json(), lid)
        self.assertEqual(l["semaforo"], "naranja")
        self.assertEqual(l["estimacion"]["cantidad"]["fuente"], "referencia")
        self.assertTrue(l["origen_cantidad"].startswith("Valor de referencia que elegiste"))
        self.assertEqual(l["cantidad_base"], "90.000000")  # el valor que tenía la biblioteca
        # Restablecer vuelve a la biblioteca y borra la fórmula
        l = self._linea(self.c.post(f"/proyectos/apu-lineas/{lid}/restablecer", json={"campos": ["cantidad"]}).json(), lid)
        self.assertEqual(l["origen_rendimiento"], "biblioteca")
        self.assertIsNone(l["formula"])

    def test_escribir_a_mano_borra_la_formula(self):
        pid, lid = self._proyecto_con_linea_de_acero()
        self.c.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "100", "origen_rendimiento": "calculado", "formula": "x"})
        l = self._linea(self.c.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "105"}).json(), lid)
        self.assertEqual(l["origen_rendimiento"], "manual")
        self.assertIsNone(l["formula"])

    def test_estimacion_sin_rango_da_error(self):
        pid, lid = self._proyecto_con_linea_de_acero()
        r = self.c.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "150", "origen_rendimiento": "referencial", "estimacion": {"nota": "x"}})
        self.assertGreaterEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
