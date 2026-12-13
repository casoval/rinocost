import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.proyectos import guardar_opciones_cronograma, leer_opciones_cronograma
from app.db.base import Base
from app.services import proyectos as srv


class OpcionesCronograma(unittest.TestCase):
    def test_se_guardan_por_proyecto(self):
        motor = create_engine("sqlite://")
        Base.metadata.create_all(motor)
        with Session(motor) as db:
            a, b = srv.crear_vacio(db, "A"), srv.crear_vacio(db, "B")
            guardar_opciones_cronograma(a.id, {"plazo": "90", "calculado": True}, db)
            db.expire_all()
            self.assertEqual(leer_opciones_cronograma(a.id, db)["plazo"], "90")
            self.assertEqual(leer_opciones_cronograma(b.id, db), {})
