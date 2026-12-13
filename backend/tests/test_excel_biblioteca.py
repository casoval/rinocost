import io
import unittest
from datetime import date

from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.importers.biblioteca_excel import crear_plantilla_bytes, leer_biblioteca_excel
from app.services import bibliotecas, costos, excel_biblioteca, intercambio


class ExcelBiblioteca(unittest.TestCase):
    def test_plantilla_exportar_y_volver_a_leer(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            leido = leer_biblioteca_excel(crear_plantilla_bytes())
            b = bibliotecas.crear_desde_excel(db, "B", leido)
            excel_biblioteca.completar(db, b, leido)
            datos = intercambio.exportar_excel(b, db, costos.resolver_modelo(db, "predefinido:bolivia_b2"))
            self.assertEqual(load_workbook(io.BytesIO(datos)).sheetnames[:3], ["B-1", "B-2", "Biblioteca"])
            a = leer_biblioteca_excel(datos).apus[0]
            self.assertEqual((a.grupo, a.fecha, a.lineas[0].codigo), ("Obras preliminares", date(2026, 12, 1), "MO-001"))
