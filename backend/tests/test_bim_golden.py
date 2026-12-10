"""Los modelos de referencia (frontend/src/bim/__fixtures__) deben seguir dando lo que dice su .esperado.json.

Los dos lados leen los MISMOS archivos: este test fija el resultado del lector de Python y el del navegador
(frontend/src/bim/extraerIfc.test.ts) lo compara con el suyo. Si cambias el lector de Python a propósito, regenera con
`python -m tests.bim_fixtures` (los GlobalId cambian) y vuelve a correr las pruebas del frontend.
"""
import json
import os
import unittest

from tests.test_bim_ifc import HAY

DIR = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "bim", "__fixtures__")


@unittest.skipUnless(HAY and os.path.isdir(DIR), "Faltan dependencias o los modelos de referencia del frontend.")
class ModelosDeReferencia(unittest.TestCase):
    def test_cada_modelo_da_su_resultado_esperado(self):
        from tests.bim_fixtures import _esperado

        ifcs = sorted(f for f in os.listdir(DIR) if f.endswith(".ifc"))
        self.assertGreaterEqual(len(ifcs), 7)
        for nombre in ifcs:
            with self.subTest(nombre):
                with open(os.path.join(DIR, nombre[:-4] + ".esperado.json"), encoding="utf-8") as fh:
                    esperado = json.load(fh)
                actual = json.loads(json.dumps(_esperado(os.path.join(DIR, nombre)), sort_keys=True))
                self.assertEqual(actual, esperado)


if __name__ == "__main__":
    unittest.main()
