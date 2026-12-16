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


# ---- con base de datos: el catálogo de recursos y el grupo de cada ítem ------------------------------
import importlib.util  # noqa: E402

if importlib.util.find_spec("sqlalchemy"):
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db import models
    from app.db.base import Base
    from app.services import bibliotecas as bib_srv
    from app.services import excel_biblioteca, intercambio

    class TestCatalogoEnBase(unittest.TestCase):
        def setUp(self):
            eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
            Base.metadata.create_all(eng)
            self.db = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)()

        def tearDown(self):
            self.db.close()

        def _importar(self, filas, recursos=()):
            wb = Workbook()
            ws = wb.active
            ws.title = "Biblioteca"
            for f in filas:
                ws.append(f)
            if recursos:
                wr = wb.create_sheet("Recursos")
                for f in recursos:
                    wr.append(f)
            buf = io.BytesIO()
            wb.save(buf)
            res = leer_biblioteca_excel(buf.getvalue())
            b = bib_srv.crear_desde_excel(self.db, "T", res)
            excel_biblioteca.completar(self.db, b, res)
            _, avisos = intercambio.agregar_recursos(self.db, b, res)
            return b, avisos

        def test_recursos_que_solo_difieren_en_la_medida_siguen_siendo_distintos(self):
            b, avisos = self._importar(
                [CAB,
                 ["TENDIDO TUBO 32", "m", "Material", "SUPERTUBO HDPE 32 mm", "m", 1, 10],
                 ["TENDIDO TUBO 400", "m", "Material", "SUPERTUBO HDPE 400 mm", "m", 1, 900],
                 ["CODO", "pza", "Material", "CODO 90° D=1/2\"", "pza", 1, 3],
                 ["CODO 2", "pza", "Material", "CODO 90° D=3/4\"", "pza", 1, 5]],
                recursos=[["Tipo", "Nombre", "Unidad", "Precio unitario"],
                          ["Material", "SUPERTUBO HDPE 63 mm", "m", 40], ["Material", "SUPERTUBO HDPE 140 mm", "m", 200]])
            self.assertEqual(self.db.scalar(select(func.count(models.Recurso.id)).where(models.Recurso.biblioteca_id == b.id)), 6)
            self.assertEqual(avisos, [])  # antes: «otro precio» y se pisaba el precio de otra medida
            precios = {r.nombre: float(r.precio_referencia) for r in b.recursos}
            self.assertEqual(precios["SUPERTUBO HDPE 400 mm"], 900.0)
            self.assertEqual(precios["SUPERTUBO HDPE 63 mm"], 40.0)

        def test_mismo_nombre_en_otra_unidad_es_otro_recurso(self):
            b, _ = self._importar([CAB,
                                   ["A", "m2", "Material", "PINTURA LATEX", "l", 1, 30],
                                   ["B", "m2", "Material", "PINTURA LATEX", "gal", 1, 110]])
            self.assertEqual(sorted(r.unidad for r in b.recursos), ["gal", "l"])

        def test_dos_items_duplicados_reciben_grupo_los_dos(self):
            cab = CAB + ["Grupo", "Código"]  # cada ítem lleva su código, como en el Excel de Rino
            b, _ = self._importar([cab,
                                   ["BREACKER TRIFÁSICO DE 80 A", "pza", "Material", "BREAKER", "pza", 1, 100, "Eléctrica", "BIB-1"],
                                   [None, None, "Mano de obra", "ELECTRICISTA", "h", 1, 20, None, None],
                                   ["BREACKERTRIFASICO DE 80A", "pza", "Material", "BREAKER", "pza", 1, 110, "Eléctrica", "BIB-2"],
                                   [None, None, "Mano de obra", "ELECTRICISTA", "h", 1, 20, None, None]])
            self.assertEqual(len(b.apus), 2)
            self.assertEqual([a.grupo_id is not None for a in b.apus], [True, True])  # antes el 1.º se quedaba «sin grupo»
            self.assertEqual(sorted(a.codigo for a in b.apus), ["BIB-1", "BIB-2"])


class TestLlevarAUnaBiblioteca(unittest.TestCase):
    """«Llevar a biblioteca» desde un proyecto: una medida distinta no es el mismo ítem ni el mismo recurso."""

    def _bib(self, *nombres):
        from types import SimpleNamespace as NS

        from app.services.editor_biblioteca import _nn
        return NS(apus=[NS(nombre=n, nombre_normalizado=_nn(n), unidad_normalizada="m") for n in nombres])

    def test_item_con_otra_medida_es_nuevo_y_con_la_misma_ya_existe(self):
        from types import SimpleNamespace as NS

        from app.services.llevar import _item_existente
        b = self._bib('SUPERTUBO HDPE 32 mm (EQ=1") SDR13.6')
        otro = NS(descripcion='SUPERTUBO HDPE 400 mm (EQ=16") SDR11', unidad="m")
        mismo = NS(descripcion='Supertubo HDPE 32 mm (EQ=1") SDR13.6', unidad="m")
        self.assertNotEqual(_item_existente(b, otro)[0], "existe")
        self.assertEqual(_item_existente(b, mismo)[0], "existe")

    def test_recursos_de_otra_medida_no_comparten_fila_de_decision(self):
        from types import SimpleNamespace as NS

        from app.services.llevar import clave
        a = NS(tipo="Material", descripcion="CODO PVC D=1/2\"", unidad="pza", precio_unitario=3)
        b = NS(tipo="Material", descripcion="CODO PVC D=3/4\"", unidad="pza", precio_unitario=3)
        self.assertNotEqual(clave(a), clave(b))
