import importlib.util
import unittest

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))
if HAY_DEPS:
    from fastapi.testclient import TestClient

    from app.auth.pruebas import usuario_de_prueba
    from app.costos import obtener_predefinido
    from app.main import app


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestProbarModelo(unittest.TestCase):
    """POST /modelos-costos/probar: calcula un modelo sin guardarlo; lo mal armado vuelve como `problemas`."""

    def setUp(self):
        usuario_de_prueba(app)
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def _probar(self, modelo, **costos):
        r = self.c.post("/modelos-costos/probar", json={"modelo": modelo, **costos})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_calcula_el_b2_con_costos_de_ejemplo(self):
        j = self._probar(obtener_predefinido("bolivia_b2").a_dict(), materiales="100", mano_obra="50", equipo="10")
        self.assertEqual(j["problemas"], [])
        self.assertEqual(j["directos"]["mano_obra"], "50")
        # el precio coincide con el cálculo del servicio (una sola fuente de verdad)
        from app.costos.modelo import calcular
        esperado = calcular(obtener_predefinido("bolivia_b2"), 100, 50, 10)
        self.assertEqual(j["precio"], str(esperado.precio))

    def test_cambiar_un_porcentaje_cambia_el_precio(self):
        m = obtener_predefinido("bolivia_b2")
        a = self._probar(m.a_dict(), materiales="100")["precio"]
        m.paso("gg").porcentaje = m.paso("gg").porcentaje + 5
        b = self._probar(m.a_dict(), materiales="100")["precio"]
        self.assertGreater(float(b), float(a))

    def test_base_que_no_existe_devuelve_problemas(self):
        d = obtener_predefinido("bolivia_b2").a_dict()
        d["secciones"][3]["pasos"][0]["base"] = ["utilidad"]  # viene después: no se puede citar
        j = self._probar(d, materiales="100")
        self.assertTrue(j["problemas"])
        self.assertNotIn("precio", j)

    def test_porcentaje_vacio_o_texto_devuelve_problemas_sin_error_500(self):
        d = obtener_predefinido("bolivia_b2").a_dict()
        d["secciones"][1]["pasos"][0]["porcentaje"] = ""
        self.assertTrue(self._probar(d)["problemas"])
        d["secciones"][1]["pasos"][0]["porcentaje"] = "abc"
        self.assertTrue(self._probar(d)["problemas"])

    def test_modelo_roto_no_rompe(self):
        self.assertTrue(self._probar({"nombre": "x"})["problemas"])

    def test_costos_de_ejemplo_no_numericos(self):
        j = self._probar(obtener_predefinido("costo_directo").a_dict(), materiales="mucho")
        self.assertTrue(j["problemas"])


if __name__ == "__main__":
    unittest.main()
