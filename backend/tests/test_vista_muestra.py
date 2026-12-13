import unittest

from app.api.configuracion import _recortar


class Muestra(unittest.TestCase):
    def test_primeros_items(self):
        p = {"modulos": [{"items": [1, 2, 3]}, {"items": [4, 5]}, {"items": [6]}]}
        _recortar(p, 4)
        self.assertEqual([m["items"] for m in p["modulos"]], [[1, 2, 3], [4]])
