"""Funciones condicionales, de puesto y acumulado, redondeo, texto y fechas."""
import unittest
from datetime import datetime
from decimal import Decimal

from app.services import formulas as f
from app.services.formulas import ErrorFormula

D = Decimal
COLUMNAS = {"Total": [D(100), D(300), None, D(300), D(50)], "Unidad": ["m3", "M3", "kg", "m*", ""]}


class E(f.Entorno):
    def __init__(self, i=0, **fila):
        self.i, self.fila = i, fila

    def valor(self, nombre):
        return self.fila[nombre] if nombre in self.fila else COLUMNAS[nombre][self.i]

    def columna(self, nombre, ambito):
        return COLUMNAS[nombre]

    def posicion(self, ambito):
        return self.i


def ev(texto, i=0, **fila):
    return f.evaluar(f.leer_formula(texto), E(i, **fila))


class TestCondicionales(unittest.TestCase):
    def test_sumar_contar_y_promediar_si(self):
        self.assertEqual(ev('SUMAR.SI.PROYECTO([Unidad]; "m3"; [Total])'), D(400))  # sin importar mayúsculas
        self.assertEqual(ev('CONTAR.SI.PROYECTO([Total]; ">=300")'), D(2))
        self.assertEqual(ev('CONTAR.SI.PROYECTO([Total]; "<>300")'), D(2))          # las vacías no cuentan
        self.assertEqual(ev('SUMAR.SI.PROYECTO([Unidad]; "m*"; [Total])'), D(300))  # el asterisco no es comodín
        self.assertEqual(ev('PROMEDIO.SI.PROYECTO([Unidad]; [Unidad]; [Total])', 1), D(200))
        self.assertEqual(ev('CONTAR.SI.PROYECTO([Unidad]; [Unidad])', 4), D(0))     # criterio vacío: ninguna
        self.assertEqual(ev('PROMEDIO.SI.PROYECTO([Unidad]; "zz"; [Total])').codigo, "#DIV/0!")

    def test_si_conjunto_cambiar_contiene(self):
        formula = 'SI.CONJUNTO([Total]>200; "alto"; [Total]>60; "medio")'
        self.assertEqual([ev(formula, i) for i in (1, 0, 4)], ["alto", "medio", None])
        self.assertEqual(ev('CAMBIAR([Unidad]; "kg"; 1; "m3"; 2; 9)'), D(2))
        self.assertEqual(ev('CAMBIAR([Unidad]; "zz"; 1)'), None)
        self.assertTrue(ev('CONTIENE("Hormigón H21"; "h21")'))

    def test_errores_de_escritura(self):
        for mala in ('SUMAR.SI.PROYECTO([Unidad]; "m3"; 5)', 'CONTAR.SI.MODULO("a"; 1)', 'SI.CONJUNTO(1; 2; 3)', 'CONTAR.SI.PROYECTO([Total]; ">abc")'):
            with self.assertRaises(ErrorFormula, msg=mala):
                f.leer_formula(mala)

    def test_el_criterio_no_es_una_columna_entera(self):
        arbol = f.leer_formula('SUMAR.SI.PROYECTO([Unidad]; [Criterio]; [Total])')
        self.assertEqual(f.referencias(arbol), [("Unidad", True), ("Criterio", False), ("Total", True)])


class TestPuestos(unittest.TestCase):
    def test_rango_acumulado_mediana(self):
        self.assertEqual([ev("RANGO.PROYECTO([Total])", i) for i in range(5)], [D(3), D(1), None, D(1), D(4)])
        self.assertEqual([ev("ACUMULADO.PROYECTO([Total])", i) for i in range(5)], [D(100), D(400), D(400), D(700), D(750)])
        self.assertEqual(ev("MEDIANA.PROYECTO([Total])"), D(200))
        self.assertEqual(ev("MEDIANA(3; 1; 2)"), D(2))
        self.assertEqual(ev("DESVEST(2; 4; 6)"), D(2))
        self.assertEqual(ev("DESVEST(2)").codigo, "#DIV/0!")


class TestRedondeoTextoFechas(unittest.TestCase):
    def test_multiplos(self):
        casos = {"TECHO(12,1; 5)": 15, "PISO(12,9; 5)": 10, "REDONDEAR.MULTIPLO(12,5; 5)": 15, "TECHO(-1,5)": -1, "PISO(-1,5)": -2, "PISO(0,3; 0,1)*10": 3}
        for formula, esperado in casos.items():
            self.assertEqual(ev(formula), D(esperado), formula)
        self.assertEqual(ev("TECHO(1; 0)").codigo, "#DIV/0!")

    def test_texto(self):
        self.assertEqual(ev('IZQUIERDA("Muro"; 2)&DERECHA("Muro"; 2)&EXTRAE("Muro"; 2; 2)&DERECHA("Muro"; 0)'), "Murour")
        self.assertEqual(ev('NOMPROPIO("muro DE ladrillo")'), "Muro De Ladrillo")
        self.assertEqual(ev('RECORTAR("  a   b ")&"|"&MINUSCULA("AB")'), "a b|ab")
        self.assertEqual(ev('SUSTITUIR("a-b-c"; "-"; "")'), "abc")
        self.assertEqual(ev('ENCONTRAR("r"; "Muro")'), D(3))
        self.assertEqual(ev('ENCONTRAR("R"; "Muro")').codigo, "#VALOR!")
        self.assertEqual(ev('IZQUIERDA("a"; -1)').codigo, "#VALOR!")

    def test_un_texto_no_puede_crecer_sin_limite(self):
        formula = '"aaaaaaaaaa"'
        for _ in range(4):
            formula = f'SUSTITUIR({formula}; "a"; "aaaaaaaaaa")'
        self.assertEqual(ev(formula).codigo, "#VALOR!")

    def test_fechas(self):
        self.assertEqual(ev('DIAS("2026-12-31"; "2026-12-24")'), D(7))
        self.assertEqual(ev('SUMAR.DIAS("2026-12-24"; 10)'), "2027-01-03")
        self.assertEqual(ev('DIAS.LAB("2026-12-24"; "2026-12-31")'), D(6))  # jueves a jueves
        self.assertEqual(ev('DIAS.LAB("2026-12-31"; "2026-12-24")'), D(-6))
        self.assertEqual(ev('AÑO(FECHA(2026; 3; 5))*100+MES(FECHA(2026; 3; 5))'), D(202603))
        self.assertEqual(ev("HOY()"), datetime.now(f._BOLIVIA).date().isoformat())
        self.assertEqual(ev("FECHA(2026; 2; 30)").codigo, "#NUM!")
        self.assertEqual(ev('DIAS("ayer"; HOY())').codigo, "#VALOR!")
        self.assertEqual(ev('SUMAR.DIAS("2026-01-01"; 99999999)').codigo, "#NUM!")

    def test_los_ejemplos_del_catalogo_se_leen_y_tienen_grupo(self):
        for nombre, fn in f.FUNCIONES.items():
            f.leer_formula(fn.ejemplo)
            self.assertTrue(f.categoria(nombre))


if __name__ == "__main__":
    unittest.main()
