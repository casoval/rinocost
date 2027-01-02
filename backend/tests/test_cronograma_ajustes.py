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

    def test_espera_editable_y_opcional(self):
        from app.schemas import CronogramaIn
        from app.services.cronograma import _ajustada
        a = Actividad(1, 1, 1, "Hormigón", Decimal(8), 1, espera_calendario=21, nota="espera de 21 días (pliego)")
        h = Decimal(8)
        self.assertEqual(_ajustada(a, CronogramaIn(), h).espera_calendario, 21)
        sin = _ajustada(a, CronogramaIn(usar_esperas_pliego=False), h)
        self.assertEqual((sin.espera_calendario, sin.nota), (0, ""))
        self.assertEqual(_ajustada(a, CronogramaIn(usar_esperas_pliego=False, esperas={1: 7}), h).espera_calendario, 7)
