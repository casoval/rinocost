"""Adaptador de Gemini con un cliente simulado: lectura del uso real, reintentos y razonamiento. No llama a internet."""
import importlib.util
import unittest
from types import SimpleNamespace as NS

HAY = importlib.util.find_spec("google.genai") is not None if importlib.util.find_spec("google") else False
if HAY:
    from app.ia import proveedores
    from app.ia.proveedores import ErrorProveedor, GeminiProveedor, Mensaje


class ErrorApi(Exception):
    def __init__(self, code, msg="x"):
        super().__init__(msg)
        self.code = code


def respuesta(texto="hola", ent=120, sal=30, pens=70, uso=True, llamadas=()):
    u = NS(prompt_token_count=ent, candidates_token_count=sal, thoughts_token_count=pens, tool_use_prompt_token_count=None) if uso else None
    partes = [NS(text="(pensando)", thought=True, function_call=None)] if pens else []
    partes += [NS(text=texto, thought=False, function_call=None)] if texto else []
    partes += [NS(text=None, thought=False, function_call=NS(name=n, args=a, id=f"c{i}")) for i, (n, a) in enumerate(llamadas)]
    return NS(candidates=[NS(content=NS(role="model", parts=partes))], usage_metadata=u)


class ClienteFalso:
    def __init__(self, *resultados):
        self.resultados, self.llamadas = list(resultados), []
        self.models = self

    def generate_content(self, **kw):
        self.llamadas.append(kw)
        r = self.resultados.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@unittest.skipUnless(HAY, "Falta google-genai.")
class TestGemini(unittest.TestCase):
    def setUp(self):
        self.p = GeminiProveedor(api_key="clave-falsa")
        self.addCleanup(setattr, proveedores, "_ESPERAS", proveedores._ESPERAS)
        proveedores._ESPERAS = (0, 0)  # sin esperas reales

    def gen(self, *resultados, modelo="gemini-3.5-flash", nivel="rapido"):
        self.p._cliente = ClienteFalso(*resultados)
        r = self.p.generar(modelo_id=modelo, nivel=nivel, sistema="s", mensajes=[Mensaje("user", "hola")], max_salida=500, temperatura=0.2)
        return r, self.p._cliente

    def test_el_razonamiento_se_cobra_como_salida(self):
        r, _ = self.gen(respuesta(ent=120, sal=30, pens=70))
        self.assertEqual((r.tokens_entrada, r.tokens_salida, r.estimado), (120, 100, False))

    def test_si_no_informa_uso_se_estima_y_se_marca(self):
        r, _ = self.gen(respuesta(uso=False))
        self.assertTrue(r.estimado)
        self.assertGreater(r.tokens_entrada, 0)

    def test_reintenta_ante_429_y_503(self):
        r, c = self.gen(ErrorApi(429), ErrorApi(503), respuesta())
        self.assertEqual((r.texto, len(c.llamadas)), ("hola", 3))

    def test_no_reintenta_errores_de_clave_y_los_traduce(self):
        with self.assertRaises(ErrorProveedor) as e:
            self.gen(ErrorApi(401), respuesta())
        self.assertFalse(e.exception.reintentable)

    def test_se_rinde_tras_los_reintentos(self):
        with self.assertRaises(ErrorProveedor) as e:
            self.gen(ErrorApi(503), ErrorApi(503), ErrorApi(503))
        self.assertTrue(e.exception.reintentable)

    def test_si_el_modelo_rechaza_el_razonamiento_reintenta_sin_el(self):
        r, c = self.gen(ErrorApi(400, "Thinking level not supported"), respuesta())
        self.assertEqual(len(c.llamadas), 2)
        self.assertIsNotNone(c.llamadas[0]["config"].thinking_config)
        self.assertIsNone(c.llamadas[1]["config"].thinking_config)

    def test_el_razonamiento_depende_del_nivel_y_la_familia(self):
        _, c = self.gen(respuesta(), modelo="gemini-2.5-flash", nivel="rapido")
        self.assertEqual(c.llamadas[0]["config"].thinking_config.thinking_budget, 0)
        _, c = self.gen(respuesta(), modelo="gemini-3.5-flash", nivel="experto")
        self.assertEqual(c.llamadas[0]["config"].thinking_config.thinking_level.value, "HIGH")

    def test_el_pensamiento_no_se_devuelve_como_respuesta(self):
        r, _ = self.gen(respuesta(texto="Listo.", pens=70))
        self.assertEqual(r.texto, "Listo.")

    def test_lee_las_llamadas_a_herramientas_y_conserva_el_turno_original(self):
        r, c = self.gen(respuesta(texto="", llamadas=[("listar_proyectos", {}), ("ver_apu", {"item_id": 4})]))
        self.assertEqual([(l.nombre, l.args) for l in r.llamadas], [("listar_proyectos", {}), ("ver_apu", {"item_id": 4})])
        self.assertIsNotNone(r.crudo)

    def test_declara_las_herramientas_y_apaga_la_ejecucion_automatica_del_sdk(self):
        self.p._cliente = ClienteFalso(respuesta())
        self.p.generar(modelo_id="gemini-3.5-flash", nivel="rapido", sistema="s", mensajes=[Mensaje("user", "hola")], max_salida=100, temperatura=0,
                       herramientas=[proveedores.Declaracion("ver_apu", "Muestra un APU", {"type": "object", "properties": {"item_id": {"type": "integer"}}})])
        cfg = self.p._cliente.llamadas[0]["config"]
        self.assertEqual(cfg.tools[0].function_declarations[0].name, "ver_apu")
        self.assertTrue(cfg.automatic_function_calling.disable)

    def test_envia_de_vuelta_los_resultados_como_function_response(self):
        self.p._cliente = ClienteFalso(respuesta())
        res = Mensaje("user", resultados=[proveedores.Resultado("ver_apu", {"datos": {"total": 5}})])
        self.p.generar(modelo_id="gemini-3.5-flash", nivel="rapido", sistema="s", mensajes=[Mensaje("user", "hola"), res], max_salida=100, temperatura=0)
        parte = self.p._cliente.llamadas[0]["contents"][1].parts[0]
        self.assertEqual((parte.function_response.name, parte.function_response.response), ("ver_apu", {"datos": {"total": 5}}))

    def test_sin_clave_falla_con_mensaje_claro(self):
        with self.assertRaises(ErrorProveedor) as e:
            GeminiProveedor(api_key="").generar(modelo_id="m", nivel="rapido", sistema="s", mensajes=[], max_salida=10, temperatura=0)
        self.assertIn("GEMINI_API_KEY", str(e.exception))
