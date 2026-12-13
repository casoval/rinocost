import io
import unittest
from datetime import date
from decimal import Decimal

from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.importers.biblioteca_excel import COLUMNAS_RECURSOS, aplicar_fecha, leer_biblioteca_excel
from app.services import bibliotecas, costos, excel_biblioteca, intercambio

CAB = ["APU", "Unidad del APU", "Tipo", "Recurso", "Unidad", "Cantidad", "Precio unitario", "Cantidad del APU", "Costo directo del APU"]
HOY = date(2026, 12, 13)


def libro(items, recursos):
    wb = Workbook()
    wb.active.title = "Biblioteca"
    for f in [CAB, *items]:
        wb.active.append(f)
    ws = wb.create_sheet("Recursos")
    for f in [COLUMNAS_RECURSOS, *recursos]:
        ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def importar(db, datos):
    leido = leer_biblioteca_excel(datos)
    aplicar_fecha(leido, HOY)
    b = bibliotecas.crear_desde_excel(db, "B", leido)
    excel_biblioteca.completar(db, b, leido)
    intercambio.agregar_recursos(db, b, leido)
    return b, leido


class RecursosSueltosCantidadYFecha(unittest.TestCase):
    def setUp(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        self.db = Session(motor)
        self.addCleanup(self.db.close)

    def test_recursos_sin_item_cantidad_y_fecha(self):
        datos = libro([["Muro", "m2", "Material", "Cemento", None, 100, None, 10, 130]],
                      [["MAT-1", "Material", "Cemento", "Aglomerantes", "kg", 1.3, "01/11/2026"],
                       ["EQ-1", "Equipo", "Vibradora", None, "h", 18, None]])
        b, leido = importar(self.db, datos)
        linea = b.apus[0].lineas[0]
        self.assertEqual((linea.unidad, Decimal(linea.cantidad), Decimal(linea.precio_unitario)), ("kg", 10, Decimal("1.3")))
        r = {x.nombre: x for x in b.recursos}
        self.assertEqual(len(r), 2)
        self.assertEqual((r["Cemento"].codigo, r["Cemento"].fecha_cotizacion), ("MAT-1", date(2026, 11, 1)))
        self.assertEqual((r["Vibradora"].fecha_cotizacion, b.apus[0].fecha), (HOY, HOY))
        self.assertNotIn("costo_distinto", [a.codigo for a in leido.alertas])
        # exportar conserva el recurso sin ítem y la cantidad no se vuelve a dividir
        otra = leer_biblioteca_excel(intercambio.exportar_excel(b, self.db, costos.resolver_modelo(self.db, "predefinido:bolivia_b2")))
        self.assertEqual([x.nombre for x in otra.recursos], ["Vibradora"])
        self.assertEqual(otra.apus[0].lineas[0].cantidad, 10)

    def test_solo_recursos_y_no_se_pisa_el_precio_al_sumar(self):
        b, _ = importar(self.db, libro([], [["", "Material", "Arena", None, "m3", 150, None]]))
        leido = leer_biblioteca_excel(libro([], [["", "Material", "Arena", None, "m3", 999, None]]))
        aplicar_fecha(leido, HOY)
        n, avisos = intercambio.agregar_recursos(self.db, b, leido, {r.id for r in b.recursos})
        self.assertEqual((n, len(b.recursos), float(b.recursos[0].precio_referencia), len(avisos)), (0, 1, 150.0, 1))


if __name__ == "__main__":
    unittest.main()
