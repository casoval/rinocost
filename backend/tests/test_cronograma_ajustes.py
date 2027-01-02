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

    def test_plazo_exacto_alarga_la_ruta_critica_sin_pasarse(self):
        from app.schemas import CronogramaIn
        from app.services.cronograma import _estirar
        acts = [Actividad(1, 1, 1, "a", Decimal(16), 2), Actividad(2, 1, 2, "b", Decimal(80), 2), Actividad(3, 1, 3, "c", Decimal(8), 1)]
        p = Parametros(date(2027, 1, 4), Decimal(8), False, frozenset(), "todo_en_serie", 1, frozenset(range(7)))
        datos = CronogramaIn(fecha_inicio=date(2027, 1, 4), calendario="corridos", plazo_maximo=33, plazo_exacto=True)
        res, n = _estirar(calcular(acts, [1], p), datos, p, [1], None, Decimal(8), False)
        self.assertEqual((res.fecha_fin - date(2027, 1, 4)).days + 1, 33)
        self.assertGreater(n, 0)

    def test_plazo_exacto_largo_reparte_entre_todas(self):
        from app.schemas import CronogramaIn
        from app.services.cronograma import _estirar
        inicio = date(2027, 1, 4)
        acts = [Actividad(1, 1, 1, "a", Decimal(16), 2, espera_calendario=21), Actividad(2, 1, 2, "b", Decimal(80), 2),
                Actividad(3, 1, 3, "c", Decimal(8), 1)]
        for modo, semana, tipo in (("corridos", range(7), "calendario"), ("habiles", range(5), "habiles")):
            p = Parametros(inicio, Decimal(8), False, frozenset(), "todo_en_serie", 1, frozenset(semana))
            for plazo in (60, 365, 2000):
                datos = CronogramaIn(fecha_inicio=inicio, calendario=modo, tipo_plazo=tipo, plazo_maximo=plazo, plazo_exacto=True)
                res, n = _estirar(calcular(acts, [1], p), datos, p, [1], None, Decimal(8), False)
                usado = res.dias_habiles if tipo == "habiles" else (res.fecha_fin - inicio).days + 1
                self.assertEqual((usado, n), (plazo, 3), (modo, plazo, [c.duracion for c in res.actividades]))
