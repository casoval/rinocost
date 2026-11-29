import importlib.util
import unittest
from datetime import date
from decimal import Decimal as D

from app.cronograma import Actividad, Parametros, calcular
from app.cronograma.motor import Calendario

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "reportlab", "pdfplumber"))
if HAY:
    from pydantic import ValidationError

    from app.schemas import CronogramaIn
    from app.services.cronograma import calcular_cronograma
    from tests.test_cronograma_pdf import _proyecto

LUNES = date(2026, 12, 7)
TODOS = frozenset(range(7))


def act(id_, hh, personas=2, **kw):
    return Actividad(id=id_, modulo=1, numero=id_, nombre=f"A{id_}", horas_hombre=D(hh), personas=personas, **kw)


class TestCalendarioMotor(unittest.TestCase):
    def test_todos_los_dias_no_salta_ningun_dia(self):
        cal = Calendario(Parametros(LUNES, dias_laborales=TODOS))
        self.assertEqual([cal.fecha(i) for i in range(9)], [date(2026, 12, 7 + i) for i in range(9)])

    def test_todos_los_dias_las_esperas_corridas_no_se_convierten(self):
        cal = Calendario(Parametros(LUNES, dias_laborales=TODOS))
        self.assertEqual(cal.laborables(21), 21)
        self.assertEqual(Calendario(Parametros(LUNES)).laborables(21), 15)  # lunes-viernes: 21 × 5/7

    def test_dias_elegidos(self):
        cal = Calendario(Parametros(LUNES, dias_laborales=frozenset({0, 2, 4})))  # lunes, miércoles, viernes
        self.assertEqual([cal.fecha(i) for i in range(4)],
                         [date(2026, 12, 7), date(2026, 12, 9), date(2026, 12, 11), date(2026, 12, 14)])

    def test_sin_dias_laborales_sigue_el_comportamiento_anterior(self):
        self.assertEqual(Parametros(LUNES).semana, frozenset(range(5)))
        self.assertEqual(Parametros(LUNES, trabaja_sabados=True).semana, frozenset(range(6)))

    def test_calcular_con_semana_vacia_es_un_error(self):
        with self.assertRaises(ValueError):
            calcular([act(1, "16")], [1], Parametros(LUNES, dias_laborales=frozenset()))

    def test_obra_en_dias_corridos_dura_igual_en_calendario_y_en_dias_de_trabajo(self):
        res = calcular([act(1, "160")], [1], Parametros(LUNES, dias_laborales=TODOS))  # 160 / (2×8) = 10 días
        self.assertEqual(res.dias_habiles, 10)
        self.assertEqual(res.fecha_fin, date(2026, 12, 16))

    def test_mas_horas_de_jornada_acortan_la_obra(self):
        normal = calcular([act(1, "160")], [1], Parametros(LUNES, horas_jornada=D(8)))
        doble = calcular([act(1, "160")], [1], Parametros(LUNES, horas_jornada=D(16)))  # doble turno
        self.assertEqual(normal.dias_habiles, 10)
        self.assertEqual(doble.dias_habiles, 5)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestCalendarioServicio(unittest.TestCase):
    def _datos(self, **kw):
        return CronogramaIn(fecha_inicio=LUNES, personas_por_defecto=2, **kw)

    def test_corridos_trabaja_los_siete_dias_y_ignora_feriados(self):
        out = calcular_cronograma(_proyecto(), self._datos(calendario="corridos", feriados=["2026-12-09"]))
        self.assertEqual(out.calendario, "corridos")
        self.assertEqual(out.dias_laborales, list(range(7)))
        self.assertEqual(out.dias_habiles, out.dias_calendario)

    def test_corridos_termina_antes_que_habiles(self):
        h = calcular_cronograma(_proyecto(), self._datos())
        c = calcular_cronograma(_proyecto(), self._datos(calendario="corridos"))
        self.assertLess(c.dias_calendario, h.dias_calendario)
        self.assertEqual(c.dias_habiles, h.dias_habiles)  # el trabajo es el mismo; solo cambia el calendario

    def test_habiles_con_dias_elegidos(self):
        lmv = calcular_cronograma(_proyecto(), self._datos(dias_laborales=[0, 2, 4]))
        lv = calcular_cronograma(_proyecto(), self._datos())
        self.assertEqual(lmv.dias_laborales, [0, 2, 4])
        self.assertGreater(lmv.dias_calendario, lv.dias_calendario)

    def test_habiles_por_defecto_es_lunes_a_viernes(self):
        out = calcular_cronograma(_proyecto(), self._datos())
        self.assertEqual(out.calendario, "habiles")
        self.assertEqual(out.dias_laborales, [0, 1, 2, 3, 4])
        self.assertEqual(calcular_cronograma(_proyecto(), self._datos(trabaja_sabados=True)).dias_laborales, list(range(6)))

    def test_dias_laborales_invalidos(self):
        for malo in ([], [7], [-1]):
            with self.assertRaises(ValidationError):
                self._datos(dias_laborales=malo)

    def test_jornada_larga_acorta_y_se_informa(self):
        a = calcular_cronograma(_proyecto(), self._datos(horas_jornada=8))
        b = calcular_cronograma(_proyecto(), self._datos(horas_jornada=12))
        self.assertLess(b.dias_habiles, a.dias_habiles)
        self.assertEqual(b.horas_jornada, 12)

    def test_cumplir_plazo_en_dias_corridos(self):
        base = calcular_cronograma(_proyecto(), self._datos(calendario="corridos"))
        meta = base.dias_calendario - 3
        out = calcular_cronograma(_proyecto(), self._datos(calendario="corridos", plazo_maximo=meta, objetivo="cumplir_plazo"))
        self.assertTrue(out.cumple_plazo)
        self.assertLessEqual(out.dias_calendario, meta)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestCalendarioApi(unittest.TestCase):
    def setUp(self):
        from tests import test_exportar_pdf as _pdf
        self._pdf = _pdf
        _pdf.TestApiPdf.setUp(self)

    def tearDown(self):
        self._pdf.TestApiPdf.tearDown(self)

    def test_calendario_y_dias_laborales_por_http(self):
        r = self.cliente.post(f"/proyectos/{self.pid}/cronograma",
                              json={"fecha_inicio": "2026-12-07", "calendario": "habiles", "dias_laborales": [0, 1, 2, 3, 4, 5]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["dias_laborales"], [0, 1, 2, 3, 4, 5])
        self.assertEqual(self.cliente.post(f"/proyectos/{self.pid}/cronograma",
                                           json={"fecha_inicio": "2026-12-07", "dias_laborales": []}).status_code, 422)
        self.assertEqual(self.cliente.post(f"/proyectos/{self.pid}/cronograma",
                                           json={"fecha_inicio": "2026-12-07", "calendario": "otro"}).status_code, 422)

    def test_pdf_con_calendario_corrido(self):
        r = self.cliente.post(f"/proyectos/{self.pid}/cronograma/pdf",
                              json={"fecha_inicio": "2026-12-07", "calendario": "corridos", "horas_jornada": 10})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.content.startswith(b"%PDF"))
