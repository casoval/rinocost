"""Motor de fórmulas (services/formulas.py): lectura, evaluación con Decimal, errores como valores, agregados y traducción a Excel.
No necesita base de datos."""
import unittest
from decimal import Decimal as D

from app.services import formulas as f
from app.services.formulas import Err, ErrorFormula


class Fila(f.Entorno):
    """Entorno de prueba: valores por nombre (sin importar mayúsculas) y columnas completas para los agregados."""
    def __init__(self, valores=None, columnas=None):
        self.v = {k.casefold(): x for k, x in (valores or {}).items()}
        self.c = {k.casefold(): x for k, x in (columnas or {}).items()}

    def valor(self, nombre):
        if nombre.casefold() not in self.v:
            return Err("#NOMBRE?", f"No existe la columna «{nombre}».")
        return self.v[nombre.casefold()]

    def columna(self, nombre, ambito):
        return self.c[nombre.casefold()][ambito]


def ev(texto, valores=None, columnas=None):
    return f.evaluar(f.leer_formula(texto), Fila(valores, columnas))


class TestAritmetica(unittest.TestCase):
    def test_precedencia_como_excel(self):
        self.assertEqual(ev("2+3*4"), D(14))
        self.assertEqual(ev("(2+3)*4"), D(20))
        self.assertEqual(ev("10-4-3"), D(3))          # de izquierda a derecha
        self.assertEqual(ev("2^3^2"), D(64))          # como Excel: (2^3)^2
        self.assertEqual(ev("-2^2"), D(4))            # como Excel: el signo pega más que la potencia
        self.assertEqual(ev("10/4"), D("2.5"))
        self.assertEqual(ev("--3"), D(3))

    def test_decimales_con_coma_o_punto_y_signo_igual_inicial(self):
        self.assertEqual(ev("=1,5+2.5"), D(4))
        self.assertEqual(ev(",5*2"), D(1))
        self.assertEqual(ev(".25*4"), D(1))

    def test_porcentaje_despues_de_un_numero(self):
        self.assertEqual(ev("200*10%"), D(20))
        self.assertEqual(ev("[Avance]%", {"Avance": D(40)}), D("0.4"))
        self.assertEqual(ev("-5%"), D("-0.05"))
        self.assertEqual(ev("2^50%"), D(2) ** D("0.5"))

    def test_exactitud_decimal(self):
        self.assertEqual(ev("0,1+0,2"), D("0.3"))     # con float daría 0.30000000000000004
        self.assertEqual(ev("[A]*[B]", {"A": D("1.1"), "B": D("1.1")}), D("1.21"))

    def test_vacio_vale_cero_en_una_cuenta(self):
        self.assertEqual(ev("[A]+5", {"A": None}), D(5))
        self.assertEqual(ev("[A]*[B]", {"A": None, "B": D(7)}), D(0))
        self.assertEqual(ev("[A]=0", {"A": None}), True)

    def test_un_texto_con_numero_se_acepta_y_otro_no(self):
        self.assertEqual(ev("[A]+1", {"A": "12,5"}), D("13.5"))
        r = ev("[A]+1", {"A": "hola"})
        self.assertIsInstance(r, Err)
        self.assertEqual(r.codigo, "#VALOR!")

    def test_verdadero_falso_como_numeros(self):
        self.assertEqual(ev("[Ok]*10", {"Ok": True}), D(10))
        self.assertEqual(ev("VERDADERO+FALSO"), D(1))


class TestErrores(unittest.TestCase):
    def test_division_entre_cero(self):
        r = ev("1/[A]", {"A": D(0)})
        self.assertEqual((r.codigo), "#DIV/0!")
        self.assertEqual(ev("1/[A]", {"A": None}).codigo, "#DIV/0!")

    def test_un_error_se_propaga(self):
        r = ev("1/0+5")
        self.assertEqual(r.codigo, "#DIV/0!")
        self.assertEqual(ev("SUMA(1/0; 5)").codigo, "#DIV/0!")
        self.assertEqual(ev("[X]+1", {"X": Err("#CICLO!", "ciclo")}).codigo, "#CICLO!")

    def test_columna_que_no_existe(self):
        r = ev("[Nada]+1")
        self.assertEqual(r.codigo, "#NOMBRE?")
        self.assertIn("Nada", r.mensaje)

    def test_si_error_atrapa(self):
        self.assertEqual(ev("SI.ERROR(1/0; -1)"), D(-1))
        self.assertEqual(ev("SI.ERROR([Nada]; 7)"), D(7))
        self.assertEqual(ev("SI.ERROR(10/4; -1)"), D("2.5"))

    def test_numeros_enormes_y_potencias(self):
        self.assertEqual(ev("10^20").codigo, "#NUM!")
        self.assertEqual(ev("2^1000").codigo, "#NUM!")        # exponente demasiado grande
        self.assertEqual(ev("(-8)^0,5").codigo, "#NUM!")
        self.assertEqual(ev("0^-1").codigo, "#DIV/0!")
        self.assertEqual(ev("RAIZ(-4)").codigo, "#NUM!")
        self.assertEqual(ev("RAIZ(16)"), D(4))

    def test_el_error_se_muestra_como_json(self):
        self.assertEqual(f.a_json(ev("1/0")), {"error": "#DIV/0!", "mensaje": "División entre cero."})
        self.assertEqual(f.a_json(D("12.50")), "12.5")
        self.assertEqual(f.a_json(True), True)
        self.assertIsNone(f.a_json(None))
        self.assertEqual(f.a_json("hola"), {"texto": "hola"})
        self.assertEqual(f.a_json("12"), {"texto": "12"})          # un texto «12» NO se confunde con el número 12
        self.assertEqual(f.a_json(D(12)), "12")


class TestFunciones(unittest.TestCase):
    def test_suma_promedio_max_min_contar(self):
        self.assertEqual(ev("SUMA(1; 2; 3)"), D(6))
        self.assertEqual(ev("SUMA([A]; [B]; [C])", {"A": D(1), "B": None, "C": D(2)}), D(3))
        self.assertEqual(ev("PROMEDIO(2; 4; [A])", {"A": None}), D(3))   # el vacío no cuenta
        self.assertEqual(ev("MAX(1; 9; 3)"), D(9))
        self.assertEqual(ev("MIN(4; 2; 8)"), D(2))
        self.assertEqual(ev("CONTAR(1; \"a\"; [A])", {"A": None}), D(1))
        self.assertEqual(ev("PROMEDIO([A])", {"A": None}).codigo, "#DIV/0!")
        self.assertEqual(ev("MAX([A])", {"A": None}), D(0))             # como Excel

    def test_redondeos(self):
        self.assertEqual(ev("REDONDEAR(2,5; 0)"), D(3))
        self.assertEqual(ev("REDONDEAR(-2,5; 0)"), D(-3))              # la mitad se aleja del cero
        self.assertEqual(ev("REDONDEAR(1,2345; 2)"), D("1.23"))
        self.assertEqual(ev("REDONDEAR(1234; -2)"), D(1200))
        self.assertEqual(ev("REDONDEAR.MAS(1,01; 1)"), D("1.1"))
        self.assertEqual(ev("REDONDEAR.MAS(-1,01; 1)"), D("-1.1"))
        self.assertEqual(ev("REDONDEAR.MENOS(1,99; 1)"), D("1.9"))
        self.assertEqual(ev("REDONDEAR.MENOS(-1,99; 1)"), D("-1.9"))
        self.assertEqual(ev("REDONDEAR(1; 1,5)").codigo, "#NUM!")
        self.assertEqual(ev("ENTERO(-1,5)"), D(-2))
        self.assertEqual(ev("ENTERO(2,9)"), D(2))

    def test_otras_numericas(self):
        self.assertEqual(ev("ABS(-3,5)"), D("3.5"))
        self.assertEqual(ev("POTENCIA(2; 10)"), D(1024))
        self.assertEqual(ev("RESIDUO(10; 3)"), D(1))
        self.assertEqual(ev("RESIDUO(-1; 3)"), D(2))                   # el signo del divisor, como Excel
        self.assertEqual(ev("RESIDUO(5; 0)").codigo, "#DIV/0!")

    def test_si_y_logicas(self):
        self.assertEqual(ev("SI([A]>10; \"alto\"; \"bajo\")", {"A": D(11)}), "alto")
        self.assertEqual(ev("SI([A]>10; \"alto\"; \"bajo\")", {"A": D(5)}), "bajo")
        self.assertIsNone(ev("SI(FALSO; 1)"))                          # sin «si no» queda vacío
        self.assertEqual(ev("Y(1<2; 2<3)"), True)
        self.assertEqual(ev("Y(1<2; 3<2)"), False)
        self.assertEqual(ev("O(1>2; 2<3)"), True)
        self.assertEqual(ev("NO(1>2)"), True)
        self.assertEqual(ev("SI([Ok]; 1; 2)", {"Ok": True}), D(1))

    def test_si_no_evalua_la_rama_que_no_toca(self):
        self.assertEqual(ev("SI([A]=0; 0; 10/[A])", {"A": D(0)}), D(0))   # no hay #DIV/0!

    def test_blancos_y_numeros(self):
        self.assertEqual(ev("ESBLANCO([A])", {"A": None}), True)
        self.assertEqual(ev("ESBLANCO([A])", {"A": D(0)}), False)
        self.assertEqual(ev("ESNUMERO([A])", {"A": D(3)}), True)
        self.assertEqual(ev("ESNUMERO([A])", {"A": "x"}), False)
        self.assertEqual(ev("ESNUMERO(1/0)"), False)

    def test_textos(self):
        self.assertEqual(ev("[A]&\" - \"&[B]", {"A": "Zapata", "B": "Z1"}), "Zapata - Z1")
        self.assertEqual(ev("CONCATENAR(\"a\"; 1; VERDADERO)"), "a1VERDADERO")
        self.assertEqual(ev("\"él dijo \"\"hola\"\"\""), 'él dijo "hola"')
        self.assertEqual(ev("LARGO(\"hola\")"), D(4))
        self.assertEqual(ev("MAYUSCULA(\"ñandú\")"), "ÑANDÚ")
        self.assertEqual(ev("[A]&\"!\"", {"A": None}), "!")

    def test_comparaciones(self):
        self.assertEqual(ev("[E]=\"comprado\"", {"E": "Comprado"}), True)     # texto: sin importar mayúsculas
        self.assertEqual(ev("[E]<>\"A\"", {"E": "B"}), True)
        self.assertEqual(ev("1<>1"), False)
        self.assertEqual(ev("[E]=\"\"", {"E": None}), True)
        self.assertEqual(ev("\"a\"=1"), False)
        self.assertEqual(ev("2>=2"), True)
        self.assertEqual(ev("\"a\"<1"), False)                                # un texto es mayor que cualquier número

    def test_nombres_en_minusculas(self):
        self.assertEqual(ev("suma(1; 2)"), D(3))
        self.assertEqual(ev("si(verdadero; 1; 2)"), D(1))


class TestAgregados(unittest.TestCase):
    cols = {"Total": {"modulo": [D(10), D(30), None, "x"], "proyecto": [D(10), D(30), D(60)]}}

    def test_suma_promedio_max_min_contar_de_la_columna(self):
        e = lambda t: ev(t, columnas=self.cols)  # noqa: E731
        self.assertEqual(e("SUMA.MODULO([Total])"), D(40))                   # ignora el vacío y el texto
        self.assertEqual(e("SUMA.PROYECTO([Total])"), D(100))
        self.assertEqual(e("PROMEDIO.MODULO([Total])"), D(20))
        self.assertEqual(e("MAX.PROYECTO([Total])"), D(60))
        self.assertEqual(e("MIN.MODULO([Total])"), D(10))
        self.assertEqual(e("CONTAR.MODULO([Total])"), D(2))

    def test_incidencia(self):
        r = ev("[Total]/SUMA.PROYECTO([Total])*100", {"Total": D(60)}, self.cols)
        self.assertEqual(r, D(60))

    def test_columna_con_error_da_error(self):
        cols = {"X": {"proyecto": [D(1), Err("#DIV/0!", "x")]}}
        self.assertEqual(ev("SUMA.PROYECTO([X])", columnas=cols).codigo, "#DIV/0!")

    def test_columna_vacia(self):
        cols = {"X": {"modulo": [None, None], "proyecto": []}}
        self.assertEqual(ev("SUMA.MODULO([X])", columnas=cols), D(0))
        self.assertEqual(ev("PROMEDIO.MODULO([X])", columnas=cols).codigo, "#DIV/0!")

    def test_el_agregado_exige_una_columna(self):
        for malo in ("SUMA.MODULO(1+2)", "SUMA.PROYECTO(10)", "MAX.MODULO([A]+[B])"):
            with self.assertRaises(ErrorFormula, msg=malo):
                f.leer_formula(malo)


class TestLectura(unittest.TestCase):
    def test_errores_de_escritura_con_posicion(self):
        casos = {
            "": "Escribe la fórmula", "   ": "Escribe la fórmula", "=": "Escribe la fórmula",
            "2 +": "incompleta", "(1+2": "paréntesis", "1+2)": "No esperaba", "[Total": "corchete", "[]": "vacío",
            "\"hola": "comillas", "NOEXISTE(1)": "No existe la función", "SUMA()": "necesita", "ABS(1; 2)": "necesita",
            "SI(1)": "necesita", "ABC": "entre corchetes", "1 $ 2": "No entiendo", "1 2": "No esperaba", "SUMA(1;)": "No esperaba",
        }
        for texto, parte in casos.items():
            with self.assertRaises(ErrorFormula, msg=texto) as c:
                f.leer_formula(texto)
            self.assertIn(parte.casefold(), c.exception.mensaje.casefold(), texto)

    def test_pista_cuando_se_separan_con_coma(self):
        with self.assertRaises(ErrorFormula) as c:
            f.leer_formula("SI(1>0,2,3)")
        self.assertIn("punto y coma", c.exception.mensaje)

    def test_sugiere_funciones_parecidas(self):
        with self.assertRaises(ErrorFormula) as c:
            f.leer_formula("SUMAR(1;2)")
        self.assertIn("SUMA", c.exception.mensaje)

    def test_limites(self):
        with self.assertRaises(ErrorFormula):
            f.leer_formula("1+" * 300 + "1")                       # demasiado larga
        with self.assertRaises(ErrorFormula):
            f.leer_formula("(" * 40 + "1" + ")" * 40)              # demasiado anidada
        with self.assertRaises(ErrorFormula):
            f.leer_formula("-" * 60 + "1")
        with self.assertRaises(ErrorFormula):
            f.leer_formula("SUMA(" + ";".join(["1"] * 31) + ")")

    def test_no_se_ejecuta_codigo(self):
        for malo in ("__import__('os').system('ls')", "open('x')", "[a].__class__", "1; DROP TABLE item", "exec(\"1\")", "().__class__"):
            with self.assertRaises(ErrorFormula, msg=malo):
                f.leer_formula(malo)

    def test_normalizar(self):
        self.assertEqual(f.normalizar("  = [A] * 2 "), "[A] * 2")
        self.assertEqual(f.normalizar("[A]"), "[A]")

    def test_referencias(self):
        n = f.leer_formula("[Total]/SUMA.PROYECTO([Total])*100+[A]+SI([B]>1;[C];0)+PROMEDIO.MODULO([A])")
        self.assertEqual(f.referencias(n), [("Total", False), ("Total", True), ("A", False), ("B", False), ("C", False), ("A", True)])

    def test_renombrar_referencia(self):
        t = "[Costo real]*2+SUMA.MODULO([COSTO REAL])+\"[Costo real]\"+[Otro]"
        r = f.renombrar_referencia(t, "costo real", "Costo final")
        self.assertEqual(r, "[Costo final]*2+SUMA.MODULO([Costo final])+\"[Costo real]\"+[Otro]")   # el texto entre comillas no se toca
        self.assertEqual(f.renombrar_referencia("1+", "a", "b"), "1+")                             # fórmula rota: se deja como está


class TestExcel(unittest.TestCase):
    letras = {"Cantidad": "D7", "Total": "F7", "Costo": "G7", "Est": "H7"}
    sistema = {"Cantidad", "Total"}                                   # aquí un vacío puede ser un texto «»: se envuelve con N() en las cuentas
    rangos = {"Total": {"modulo": "F7:F9", "proyecto": "F7:F9,F12:F14"}}      # el proyecto: los ítems de cada módulo, sin sus filas de subtotal

    vacias = {"Costo"}                                                # columnas cuya celda puede estar realmente vacía

    def tr(self, texto):
        def celda(n, num, resultado):
            ref = f"N({self.letras[n]})" if num and n in self.sistema else self.letras[n]
            return f'IF(ISBLANK({self.letras[n]}),"",{ref})' if resultado and n in self.vacias else ref
        return f.a_excel(f.leer_formula(texto), celda, lambda n, a: self.rangos[n][a])

    def test_operadores_y_funciones(self):
        self.assertEqual(self.tr("[Costo]*[Costo]*10%"), "((G7*G7)*(10/100))")
        self.assertEqual(self.tr("SI([Est]=\"A\";[Total];0)"), "IF((H7=\"A\"),F7,0)")
        self.assertEqual(self.tr("SI([Est]=\"A\";[Total])"), 'IF((H7="A"),F7,"")')              # sin «si no»: vacío, no FALSE
        self.assertEqual(self.tr("SI([Est]=\"A\";1)+1"), '(N(IF((H7="A"),1,""))+1)')            # y en una cuenta cuenta como 0
        self.assertEqual(self.tr("REDONDEAR([Costo];2)"), "ROUND(G7,2)")
        self.assertEqual(self.tr("SI.ERROR([Costo]/[Costo];0)"), "IFERROR((G7/G7),0)")
        self.assertEqual(self.tr("Y(1<2;VERDADERO)"), "AND((1<2),TRUE)")
        self.assertEqual(self.tr("[Est]&\" x\""), "(H7&\" x\")")
        self.assertEqual(self.tr("1<>2"), "(1<>2)")

    def test_un_vacio_de_las_columnas_fijas_vale_cero_en_una_cuenta(self):
        self.assertEqual(self.tr("[Cantidad]*2"), "(N(D7)*2)")
        self.assertEqual(self.tr("[Total]/[Cantidad]"), "(N(F7)/N(D7))")
        self.assertEqual(self.tr("[Total]>10"), "(N(F7)>10)")           # sin N(), en Excel un texto vacío sería mayor que 10
        self.assertEqual(self.tr("[Total]>[Cantidad]"), "(F7>D7)")      # entre dos columnas: sin envolver
        self.assertEqual(self.tr("SUMA([Total];[Cantidad])"), "SUM(F7,D7)")
        self.assertEqual(self.tr("ABS([Total])"), "ABS(N(F7))")
        self.assertEqual(self.tr("[Est]&[Total]"), "(H7&F7)")           # en un texto no se convierte

    def test_referencia_que_es_el_resultado_no_se_vuelve_cero(self):
        self.assertEqual(self.tr("[Costo]"), 'IF(ISBLANK(G7),"",G7)')                            # =G7 mostraría 0 si G7 está vacía
        self.assertEqual(self.tr("SI([Est]=\"A\";[Costo];[Total])"), 'IF((H7="A"),IF(ISBLANK(G7),"",G7),F7)')
        self.assertEqual(self.tr("SI.ERROR([Costo];[Total])"), 'IFERROR(IF(ISBLANK(G7),"",G7),F7)')
        self.assertEqual(self.tr("[Costo]+1"), "(G7+1)")                                         # en una cuenta, el vacío ya vale 0
        self.assertEqual(self.tr("SUMA([Costo];1)"), "SUM(G7,1)")

    def test_decimales_con_punto_y_texto_con_comillas(self):
        self.assertEqual(self.tr("1,5+2"), "(1.5+2)")
        self.assertEqual(self.tr("\"a\"\"b\""), '"a""b"')

    def test_porcentaje_y_signo(self):
        self.assertEqual(self.tr("[Costo]*-5%"), "(G7*(-(5/100)))")
        self.assertEqual(self.tr("-[Costo]"), "(-G7)")

    def test_los_agregados_no_usan_subtotal(self):
        """Un SUBTOTAL dentro de la fórmula de cada ítem haría que los SUBTOTAL de la hoja ignoren esas celdas (Excel descarta toda celda
        que contenga un SUBTOTAL): los subtotales saldrían de menos."""
        self.assertEqual(self.tr("[Costo]/SUMA.PROYECTO([Total])*100"), "((G7/SUM(F7:F9,F12:F14))*100)")
        self.assertEqual(self.tr("MAX.MODULO([Total])"), "MAX(F7:F9)")
        self.assertEqual(self.tr("MIN.MODULO([Total])"), "MIN(F7:F9)")
        self.assertEqual(self.tr("PROMEDIO.MODULO([Total])"), "AVERAGE(F7:F9)")
        self.assertEqual(self.tr("CONTAR.PROYECTO([Total])"), "COUNT(F7:F9,F12:F14)")
        for t in ("SUMA.PROYECTO([Total])", "SI([Costo]>0; MAX.PROYECTO([Total]); 0)", "PROMEDIO.MODULO([Total])+CONTAR.PROYECTO([Total])"):
            self.assertNotIn("SUBTOTAL", self.tr(t))

    def test_toda_funcion_se_puede_traducir(self):
        for nombre, fn in f.FUNCIONES.items():
            if not fn.agregado and f.categoria(nombre) != "Fechas":  # las fechas se exportan con sus valores
                self.assertTrue(fn.excel, nombre)


class TestCatalogo(unittest.TestCase):
    def test_cada_ejemplo_se_lee_bien(self):
        """Los ejemplos que se muestran en la ayuda no pueden estar rotos."""
        for nombre, fn in f.FUNCIONES.items():
            try:
                f.leer_formula(fn.ejemplo)
            except ErrorFormula as e:
                self.fail(f"El ejemplo de {nombre} no se lee: {fn.ejemplo} → {e.mensaje}")

    def test_hay_30_o_mas_funciones(self):
        self.assertGreaterEqual(len(f.FUNCIONES), 30)


if __name__ == "__main__":
    unittest.main()
