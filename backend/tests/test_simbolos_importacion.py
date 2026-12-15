import io
import unittest

from openpyxl import Workbook

from app.importers.b1_parser import normalizar_unidad
from app.importers.biblioteca_excel import leer_biblioteca_excel
from app.importers.simbolos import clave_nombre, limpiar
from app.matching.texto import preparar, puntaje

CAB = ["APU", "Unidad del APU", "Tipo", "Recurso", "Unidad", "Cantidad", "Precio unitario"]


def libro(filas):
    wb = Workbook()
    ws = wb.active
    ws.title = "Biblioteca"
    for f in filas:
        ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestClaveNombre(unittest.TestCase):
    def test_los_signos_que_cambian_el_sentido_distinguen(self):
        pares = [("H < 2 m", "H > 2 m"), ("H=> 2.0 m", "H=> 20 m"), ("CU 3x1/0 AWG", "CU 3x10 AWG"),
                 ("E<15 cm", "E>15 cm"), ("MALLA 11/2\"", "MALLA 1 1/2\""), ("0-2 m", "02 m"), ("TUBO D=Ø20", "TUBO D=20")]
        for a, b in pares:
            self.assertNotEqual(clave_nombre(a), clave_nombre(b), (a, b))

    def test_lo_que_no_cambia_el_sentido_no_distingue(self):
        pares = [("Excavación", "EXCAVACION"), ("F. G.", "F.G."), ("TUBO  3/4\"", "tubo 3/4″"), ("Cable 3×10", "Cable 3x10"),
                 ("2,5 m", "2.5 m"), ("Cemento\u00a0portland", "Cemento portland"), ("Cemento – portland", "Cemento - portland")]
        for a, b in pares:
            self.assertEqual(clave_nombre(a), clave_nombre(b), (a, b))


class TestLimpiar(unittest.TestCase):
    def test_limpia_caracteres_raros_sin_tocar_los_simbolos_del_nombre(self):
        self.assertEqual(limpiar("Tubo 3/4″\u00a0galv. \u200bPVC"), 'Tubo 3/4" galv. PVC')
        self.assertEqual(limpiar("Cable 3×10 ½"), "Cable 3x10 1/2")
        self.assertEqual(limpiar("EXCAVACIÓN H < 2 m (Ø 20) m²"), "EXCAVACIÓN H < 2 m (Ø 20) m²")

    def test_unidades(self):
        for crudo, esperado in [("m²", "m2"), ("M³", "m3"), ("M 2", "m2"), ("Hr.", "h"), ("PIE²", "pie2"), ("Kgs", "kg"),
                                ("m3-km", "m3km"), ("m³\u00a0", "m3"), ("Unidades", "u"), ("%", "%")]:
            self.assertEqual(normalizar_unidad(crudo), esperado, crudo)


class TestMatching(unittest.TestCase):
    def test_mayor_y_menor_son_un_conflicto(self):
        a, b = preparar("EXCAVACIÓN CON MAQUINARIA H < 2 m"), preparar("EXCAVACIÓN CON MAQUINARIA H > 2 m")
        self.assertTrue(puntaje(a, b).conflictos)
        self.assertFalse(puntaje(a, preparar("EXCAVACIÓN CON MAQUINARIA H < 2 m")).conflictos)

    def test_la_x_unicode_se_lee_como_medida(self):
        self.assertEqual(preparar("Cable CU 3×10 AWG").dict_specs.get("medida"), "3x10")


class TestImportacion(unittest.TestCase):
    def test_dos_apu_seguidos_que_solo_difieren_en_el_signo_no_se_juntan(self):
        r = leer_biblioteca_excel(libro([
            CAB,
            ["EXCAVACIÓN H < 2 m", "m3", "Mano de obra", "Peón", "h", 1, 20],
            ["EXCAVACIÓN H > 2 m", "m3", "Mano de obra", "Peón", "h", 2, 20],
        ]))
        self.assertEqual([a.nombre for a in r.apus], ["EXCAVACIÓN H < 2 m", "EXCAVACIÓN H > 2 m"])
        self.assertFalse([a for a in r.alertas if a.codigo == "apu_repetido"])

    def test_mismo_nombre_en_otra_unidad_es_otro_apu(self):
        r = leer_biblioteca_excel(libro([
            CAB,
            ["PINTURA LATEX", "m2", "Material", "Pintura", "l", 0.2, 30],
            ["PINTURA LATEX", "ml", "Material", "Pintura", "l", 0.1, 30],
            ["PINTURA LATEX", "m²", "Material", "Pintura", "l", 0.3, 30],   # m² = m2: ya existe
        ]))
        self.assertEqual([(a.nombre, a.unidad_normalizada) for a in r.apus], [("PINTURA LATEX", "m2"), ("PINTURA LATEX", "m"), ("PINTURA LATEX", "m2")])
        self.assertEqual([a.codigo for a in r.apus if a.codigo], [])
        self.assertEqual(len([a for a in r.alertas if a.codigo == "apu_repetido"]), 1)  # solo el de m2 repetido

    def test_recurso_con_mismo_nombre_y_otra_unidad_no_se_descarta(self):
        wb = Workbook()
        ws = wb.active
        ws.title = "Recursos"
        ws.append(["Tipo", "Nombre", "Unidad", "Precio unitario"])
        ws.append(["Material", "PINTURA LATEX", "l", 30])
        ws.append(["Material", "PINTURA LATEX", "gal", 110])
        buf = io.BytesIO()
        wb.save(buf)
        self.assertEqual(len(leer_biblioteca_excel(buf.getvalue()).recursos), 2)

    def test_texto_raro_y_precio_con_moneda(self):
        r = leer_biblioteca_excel(libro([
            CAB,
            ["PLACA\u00a0½ m²", "m²", "Material", "Tubo 3/4″ galv.", "M³", "1,05", "Bs 12,50"],
        ]))
        self.assertFalse(r.hay_errores)
        self.assertEqual(r.apus[0].unidad, "m²")  # se muestra como vino; se compara como m2
        self.assertEqual(r.apus[0].unidad_normalizada, "m2")
        self.assertEqual(r.apus[0].nombre, "PLACA 1/2 m²")
        l = r.apus[0].lineas[0]
        self.assertEqual(l.recurso, 'Tubo 3/4" galv.')
        self.assertEqual(str(l.precio_unitario), "12.50")
        self.assertEqual(normalizar_unidad(l.unidad), "m3")

    def test_recursos_que_solo_difieren_en_un_signo_no_se_descartan(self):
        wb = Workbook()
        ws = wb.active
        ws.title = "Recursos"
        ws.append(["Tipo", "Nombre", "Unidad", "Precio unitario"])
        ws.append(["Material", "CABLE CU 3x1/0 AWG", "m", 90])
        ws.append(["Material", "CABLE CU 3x10 AWG", "m", 20])
        buf = io.BytesIO()
        wb.save(buf)
        r = leer_biblioteca_excel(buf.getvalue())
        self.assertEqual(len(r.recursos), 2)


if __name__ == "__main__":
    unittest.main()
