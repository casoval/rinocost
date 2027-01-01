"""Reconocer DBC y especificaciones (juntos o aparte) y armar el proyecto. Los Word se generan en la prueba."""
import tempfile
import unittest
from pathlib import Path

try:
    import docx

    from app.importers import licitacion as L
    HAY = True
except ImportError:
    HAY = False


def _docx(ruta: Path, parrafos=(), tablas=()):
    d = docx.Document()
    for p in parrafos:
        d.add_paragraph(p)
    for titulo, filas in tablas:
        d.add_paragraph(titulo)
        t = d.add_table(rows=len(filas), cols=len(filas[0]))
        for i, fila in enumerate(filas):
            for j, v in enumerate(fila):
                t.cell(i, j).text = v
    d.save(str(ruta))
    return ruta


def _espec(titulo, unidad):
    return [titulo, f"Unidad: {unidad}", "Descripción del ítem", "Comprende el trabajo.", "Materiales, herramientas y equipo",
            "Se usará cemento y arena de primera calidad.", "Medición", "Por unidad ejecutada.", "Forma de pago", "Según precio unitario."]


LISTA = [["Nº", "Descripción", "Und.", "Cantidad"], [">", "M01 - OBRAS PRELIMINARES", "", ""], ["1", "INSTALACION DE FAENAS", "glb", "1,00"],
         ["2", "EXCAVACION MANUAL", "m3", "10,50"], ["3", "MURO DE LADRILLO", "m2", "20,00"]]
EQUIPO = [["N°", "Descripción", "Unidad", "Cantidad"], ["1", "Camioneta", "pza", "1"], ["2", "Mezcladora", "pza", "2"],
          ["3", "Vibradora", "pza", "2"], ["4", "Compactador", "pza", "1"]]
DBC = ["DOCUMENTO BASE DE CONTRATACIÓN", "PROPONENTES ELEGIBLES", "Precio Referencial de la obra: Bs. 1.234.567,89",
       "El plazo de ejecución de la obra es de 90 días calendario."]


@unittest.skipUnless(HAY, "Falta python-docx.")
class TestLicitacion(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.dir = Path(carpeta.name)

    def leer(self, nombre, parrafos=(), tablas=()):
        return L.leer_documento(_docx(self.dir / nombre, parrafos, tablas))

    def test_dbc_y_especificaciones_aparte(self):
        dbc = self.leer("a.docx", DBC, [("EQUIPO MÍNIMO", EQUIPO), ("VOLÚMENES DE OBRA", LISTA)])
        esp = self.leer("b.docx", _espec("INSTALACION DE FAENAS", "glb") + _espec("EXCAVACION MANUAL", "m3") + _espec("MURO DE LADRILLO", "m2"))
        self.assertEqual((dbc.tipo, esp.tipo), ("dbc", "especificaciones"))
        r = L.analizar([dbc, esp])
        self.assertEqual([i.descripcion for i in r.lista.items()], ["INSTALACION DE FAENAS", "EXCAVACION MANUAL", "MURO DE LADRILLO"])
        self.assertEqual(sorted(r.especificaciones.por_numero()), [1, 2, 3])
        self.assertIn("cemento", " ".join(r.especificaciones.por_numero()[1].caracteristicas))
        self.assertEqual((r.datos["precio_referencial"]["valor"], r.datos["plazo_dias"]["valor"]), ("1234567.89", "90"))

    def test_especificaciones_repartidas_en_varios_archivos(self):
        dbc = self.leer("a.docx", DBC, [("VOLÚMENES DE OBRA", LISTA)])
        partes = [self.leer("p1.docx", _espec("INSTALACION DE FAENAS", "glb")), self.leer("p2.docx", _espec("EXCAVACION MANUAL", "m3")),
                  self.leer("p3.docx", _espec("MURO DE LADRILLO", "m2"))]
        self.assertEqual({p.tipo for p in partes}, {"especificaciones"})
        self.assertEqual(sorted(L.analizar([dbc, *partes]).especificaciones.por_numero()), [1, 2, 3])

    def test_dbc_con_todo_incluido(self):
        d = self.leer("c.docx", DBC + _espec("ITEM NRO 1.- INSTALACION DE FAENAS", "glb")[:1] + _espec("x", "glb")[1:]
                      + _espec("ITEM NRO 2.- EXCAVACION MANUAL", "m3") + _espec("ITEM NRO 3.- MURO DE LADRILLO", "m2"),
                      [("VOLÚMENES DE OBRA", LISTA)])
        self.assertEqual(d.tipo, "dbc_completo")
        self.assertEqual(sorted(L.analizar([d]).especificaciones.por_numero()), [1, 2, 3])

    def test_ficha_del_proyecto_desde_el_dbc(self):
        filas = [["Nombre de la Entidad", "GOBIERNO MUNICIPAL DE PRUEBA", "", ""], ["Objeto de la contratación", "CONSTRUCCION DE AULA", "", ""],
                 ["Forma de Adjudicación", "X", "Por el Total", "Por Tramos"]]
        datos = L.analizar([self.leer("f.docx", DBC, [("DATOS", filas)])]).datos
        self.assertEqual((datos["entidad"]["valor"], datos["objeto"]["valor"], datos["adjudicacion"]["valor"]),
                         ("GOBIERNO MUNICIPAL DE PRUEBA", "CONSTRUCCION DE AULA", "Por el Total"))

    def test_si_falta_algo_se_avisa_y_no_se_inventa(self):
        solo_dbc = L.analizar([self.leer("d.docx", DBC[:2], [("VOLÚMENES DE OBRA", LISTA)])])
        self.assertIn("faltan_especificaciones", [a.codigo for a in solo_dbc.recomendaciones])
        self.assertNotIn("precio_referencial", solo_dbc.datos)
        solo_esp = L.analizar([self.leer("e.docx", _espec("A UNO", "m") + _espec("B DOS", "m") + _espec("C TRES", "m"))])
        self.assertIn("falta_dbc", [a.codigo for a in solo_esp.recomendaciones])
        self.assertTrue(all(i.cantidad is None for i in solo_esp.lista.items()))


if __name__ == "__main__":
    unittest.main()
