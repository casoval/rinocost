"""El agente usa el emparejador, los precios, las calculadoras y el ajuste de la app."""
import unittest

try:
    from test_ia_apu import ApuBase, llamar, texto
    from test_ia_propuestas import HAY_DEPS
except ImportError:
    from tests.test_ia_apu import ApuBase, llamar, texto
    from tests.test_ia_propuestas import HAY_DEPS

if HAY_DEPS:
    from app.db import alcance
    from app.db.models import ApuLinea, Item
    from app.ia import herramientas as herr, motores


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestMotores(ApuBase):
    def herramienta(self, nombre, args):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            r, ok, resumen = herr.ejecutar(herr.Contexto(db, self.ana_id, 2, self.p1, puede_proponer=True), nombre, args)
        self.assertTrue(ok, resumen)
        return r["datos"]

    def test_emparejador_propone_candidatos_a_los_items_sin_apu(self):
        _, iid = self.sin_apu()
        fila = next(x for x in self.herramienta("emparejar_items_sin_apu", {})["items"] if x["item_id"] == iid)
        self.assertIn(self.apu, [c["apu_id"] for c in fila["candidatos"]])

    def test_busqueda_de_recursos_precios_y_ajuste_responden(self):
        _, iid, _ = self.con_apu()
        self.assertTrue(self.herramienta("buscar_recursos_biblioteca", {"texto": "ladrillo", "item_id": iid})["recursos"])
        self.assertIn("recursos", self.herramienta("sugerir_precios_recursos", {}))
        r = self.herramienta("simular_ajuste", {"meta": {"tipo": "ninguna"}})
        self.assertEqual(r["total_antes"], r["total_despues"])

    def test_la_cantidad_la_calcula_la_app_y_se_puede_deshacer(self):
        _, _, lid = self.con_apu()  # línea en piezas
        calculo = {"calculadora": "muro", "resultado": "ladrillos",
                   "datos": {"largo_mm": 240, "ancho_mm": 120, "alto_mm": 60, "junta_mm": 10, "aparejo": "soga"}}
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            unidad = db.get(ApuLinea, lid).unidad
        esperado = motores.cantidad_para_linea(calculo, unidad)
        antes = self.linea(lid)
        pid = self.proponer_apu([dict(op="editar_rendimiento", linea_id=lid, cantidad="999", calculo=calculo)])
        self.assertEqual(self.linea(lid), antes)
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        despues = self.linea(lid)
        self.assertAlmostEqual(float(despues["cantidad"]), float(esperado["cantidad"]), places=5)
        self.assertEqual(despues["origen"], esperado["origen"])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(self.linea(lid), antes)

    def test_unidad_distinta_o_datos_inventados_se_rechazan(self):
        with self.assertRaises(ValueError):
            motores.cantidad_para_linea({"calculadora": "lineal", "resultado": "lineal", "datos": {"separacion_m": 1}}, "kg")
        with self.assertRaises(ValueError):
            motores.calcular("muro", {"precio": 1})

    def test_ajuste_como_propuesta_se_aplica_y_se_deshace(self):
        _, iid, lid = self.con_apu()
        antes = (self.item(iid), self.linea(lid))
        meta = {"tipo": "porcentaje", "direccion": "bajar", "valor": "5"}
        self.assertNotEqual(*(self.herramienta("simular_ajuste", {"meta": meta, "palancas": {"precio:material": {"activa": True}}})[k] for k in ("total_antes", "total_despues")))
        palancas = {"precio:material": {"activa": True}}
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="Bajar 5 %", cambios=[dict(op="aplicar_ajuste", meta=meta, palancas=palancas)]), texto("Propuesto.")]
        pid = self.chat(proyecto_id=self.p1, agente="calculo")["propuestas"][0]
        self.assertEqual((self.item(iid), self.linea(lid)), antes)
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertLess(float(self.item(iid)["total"]), float(antes[0]["total"]))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(r["resultado"]["conservados"], [])
        self.assertEqual((self.item(iid), self.linea(lid)), antes)

    def test_planilla_de_fierros_y_resultado_como_estimacion(self):
        calculo = {"calculadora": "acero_planilla", "datos": {"filas": [{"diametro_mm": 12, "barras": 4, "longitud_m": 3}]}}
        _, iid, _ = self.con_apu()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            r = motores.cantidad_para_linea(calculo, "kg", db.get(Item, iid))
        self.assertEqual(r["origen"], "referencial")
        self.assertGreater(float(r["cantidad"]), 0)


if __name__ == "__main__":
    unittest.main()
