import unittest
from datetime import date
from decimal import Decimal

from app.cronograma import Actividad, Parametros, calcular


class TestAjustesDeTabla(unittest.TestCase):
    def test_dias_fijos_e_inicio_minimo(self):
        acts = [Actividad(1, 1, 1, "a", Decimal(80), 1, duracion_fija=3),
                Actividad(2, 1, 2, "b", Decimal(8), 1, desde=date(2027, 1, 18))]
        r = calcular(acts, [1], Parametros(date(2027, 1, 4), Decimal(8), False, frozenset(), "todo_en_serie", 1, frozenset(range(5))))
        a, b = r.actividades
        self.assertEqual((a.duracion, a.fin), (3, date(2027, 1, 6)))
        self.assertEqual(b.inicio, date(2027, 1, 18))
