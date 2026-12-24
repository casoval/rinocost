"""Las funciones condicionales, de puesto, redondeo y texto calculan en el Excel (recalculado por LibreOffice) lo mismo que la aplicación."""
import unittest

from tests import test_excel_formulas as base

NUEVAS = [
    ("SumSi", 'SUMAR.SI.PROYECTO([Estado]; "comprado"; [Total])', {}),
    ("SumSiFila", "SUMAR.SI.PROYECTO([Estado]; [Estado]; [Total])", {}),
    ("CuentaSi", 'CONTAR.SI.PROYECTO([Total]; ">1000")', {}),
    ("CuentaDist", 'CONTAR.SI.PROYECTO([Estado]; "<>Comprado")', {}),
    ("CuentaCosto", "CONTAR.SI.MODULO([Costo real]; [Costo real])", {}),
    ("PromSi", 'PROMEDIO.SI.MODULO([Total]; ">0"; [Cantidad])', {}),
    ("Puesto", "RANGO.PROYECTO([Total])", {}),
    ("PuestoCosto", "RANGO.MODULO([Costo real])", {}),
    ("Acum", "ACUMULADO.PROYECTO([Total])", {"total": "suma"}),
    ("AcumMod", "ACUMULADO.MODULO([Total])", {}),
    ("Med", "MEDIANA.PROYECTO([Total])+DESVEST.PROYECTO([Total])", {}),
    ("Conj", 'SI.CONJUNTO([Total]>5000; "alto"; [Total]>100; "medio")', {}),
    ("Camb", 'CAMBIAR([Estado]; "Comprado"; 1; "Pendiente"; 2; 3)', {}),
    ("Camb2", 'CAMBIAR([Estado]; "Comprado"; "si")', {}),
    ("Cont", 'CONTIENE([Notas]; "LADRILLO")', {}),
    ("Techos", "TECHO([Cantidad]; 5)+PISO([Cantidad]; 5)+REDONDEAR.MULTIPLO([Total]; 10)+TECHO([Precio unitario])+PI()", {}),
    ("Textos", 'IZQUIERDA([Notas]; 3)&DERECHA([Notas]; 3)&EXTRAE([Notas]; 2; 3)&NOMPROPIO([Notas])&MINUSCULA("A")&RECORTAR("  x   y ")', {}),
    ("Busca", 'SI.ERROR(ENCONTRAR("malla"; [Notas]); 0)&SUSTITUIR([Notas]; "con"; "sin")', {}),
    ("Nums", "MEDIANA([Total]; [Cantidad]; 7)+DESVEST([Total]; [Cantidad])", {}),
]


@unittest.skipUnless(base.HAY, "Hace falta LibreOffice (soffice) para recalcular el Excel.")
class TestExcelNuevas(base.TestExcelContraLibreOffice):
    @classmethod
    def setUpClass(cls):
        antes, base.FORMULAS = base.FORMULAS, NUEVAS
        try:
            super().setUpClass()
        finally:
            base.FORMULAS = antes

    def test_todas_salen_como_formula(self):
        for titulo in self.claves:
            celda = self.formulas.cell(self.filas["Muro"], self.enc[titulo])
            self.assertTrue(str(celda.value).startswith("="), f"{titulo}: {celda.value}")

    def test_los_subtotales_y_el_total_general_coinciden(self):
        fila = self.filas["TOTAL GENERAL"]
        self.assertTrue(base._igual(self.proy["totales_extras"][self.claves["Acum"]], self.calculado.cell(fila, self.enc["Acum"]).value, 2))

    # las demás pruebas heredadas miran columnas de la lista original
    test_un_error_no_se_tapa_en_el_total = None
    test_la_columna_que_cita_una_fecha_sale_con_sus_valores_y_un_aviso = None
    test_columnas_auxiliares_del_apu_ocultas_y_la_oculta_por_la_persona_tambien = None




if __name__ == "__main__":
    unittest.main()
