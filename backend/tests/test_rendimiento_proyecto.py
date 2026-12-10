"""Abrir un proyecto no debe hacer una consulta por ítem (antes: ~5 por ítem, 320 ítems = 1.600 consultas y varios segundos)."""
import importlib.util
import unittest
from decimal import Decimal

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic"))
if HAY_DEPS:
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db import alcance
    from app.db import models as m
    from app.db.base import Base
    from app.services import bibliotecas as bib_srv
    from app.services import proyectos as srv


@unittest.skipUnless(HAY_DEPS, "faltan dependencias")
class TestRendimientoProyecto(unittest.TestCase):
    MODULOS, ITEMS, LINEAS = 3, 20, 5

    def setUp(self):
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False, autoflush=False)
        with self.Sesion() as db:
            u1, u2 = m.Usuario(correo="a@x.bo", nombre="A", clave_hash="x"), m.Usuario(correo="b@x.bo", nombre="B", clave_hash="x")
            db.add_all([u1, u2]); db.flush()
            self.uid = u1.id
            self.pid = self._proyecto(db, u1.id, "Grande", con_precio=True)
            self._proyecto(db, u1.id, "Sin precios", con_precio=False)
            self._proyecto(db, u2.id, "De otra persona", con_precio=True)
            db.commit()

    def _proyecto(self, db, uid, nombre, con_precio):
        p = m.Proyecto(nombre=nombre, usuario_id=uid, modo_recursos="hibrido")
        bib = m.Biblioteca(nombre="Mi biblioteca", usuario_id=uid)
        db.add_all([p, bib]); db.flush(); n = 0
        for i in range(self.MODULOS):
            mo = m.Modulo(proyecto_id=p.id, codigo=str(i + 1), nombre=f"M{i}", orden=i); db.add(mo); db.flush()
            for j in range(self.ITEMS):
                n += 1
                # APU copiado de una biblioteca (cada uno de un APU de origen distinto): lo normal en un proyecto armado con bibliotecas
                origen = m.Apu(biblioteca_id=bib.id, nombre=f"Origen {n}", unidad="m2", unidad_normalizada="m2", nombre_normalizado=f"origen {n}")
                db.add(origen); db.flush()
                a = m.Apu(proyecto_id=p.id, origen_apu_id=origen.id, nombre=f"APU {n}", unidad="m2", unidad_normalizada="m2", nombre_normalizado=f"apu {n}")
                db.add(a); db.flush()
                for k in range(self.LINEAS):
                    db.add(m.ApuLinea(apu_id=a.id, tipo="material", descripcion=f"R{k}", unidad="kg", cantidad=1.5, precio_unitario=10, origen_dato="manual"))
                db.add(m.Item(modulo_id=mo.id, numero=n, orden=j, descripcion=f"I{n}", descripcion_original=f"I{n}", unidad="m2", unidad_normalizada="m2",
                              cantidad=Decimal("3.3333"), cantidad_texto="3.3333", bloqueado=False, origen="manual", modo_precio="apu", apu_id=a.id,
                              precio_unitario=Decimal("12.3456") if con_precio else None))
        return p.id

    def _contar(self, f):
        n = [0]

        def cuenta(*_a):
            n[0] += 1
        event.listen(self.eng, "before_cursor_execute", cuenta)
        try:
            f()
        finally:
            event.remove(self.eng, "before_cursor_execute", cuenta)
        return n[0]

    def test_abrir_proyecto_hace_pocas_consultas(self):
        def abrir():
            with self.Sesion() as db:
                alcance.fijar(db, self.uid)
                out = srv.a_proyecto_out(db.get(m.Proyecto, self.pid))
                self.assertEqual(out.total_items, self.MODULOS * self.ITEMS)
                self.assertEqual(out.items_con_apu, self.MODULOS * self.ITEMS)
        consultas = self._contar(abrir)
        self.assertLessEqual(consultas, 30, f"{consultas} consultas: ¿volvieron las cargas por ítem?")  # antes: ~700 para 60 ítems

    def test_lista_de_proyectos_coincide_con_el_proyecto_completo_y_es_liviana(self):
        with self.Sesion() as db:
            alcance.fijar(db, self.uid)
            completo = {p.id: srv.a_proyecto_out(p) for p in db.query(m.Proyecto).filter(m.Proyecto.usuario_id == self.uid).all()}
        with self.Sesion() as db:
            alcance.fijar(db, self.uid)
            consultas = self._contar(lambda: setattr(self, "_res", srv.listar_resumenes(db)))
        self.assertLessEqual(consultas, 5)
        self.assertEqual(len(self._res), 2)  # solo los del dueño
        for r in self._res:
            c = completo[r.id]
            self.assertEqual((r.total, r.total_items, r.total_modulos), (c.total, c.total_items, len(c.modulos)))
        self.assertNotEqual(next(r for r in self._res if r.id == self.pid).total, "0.00")

    def test_lista_de_bibliotecas_coincide_con_el_conteo_por_objetos_y_es_liviana(self):
        with self.Sesion() as db:
            for b in db.query(m.Biblioteca).all():
                db.add_all([m.Recurso(biblioteca_id=b.id, tipo=t, nombre=f"{t} {i}", nombre_normalizado=f"{t} {i}", unidad="u")
                            for t, k in (("material", 3), ("mano_obra", 2), ("equipo", 1)) for i in range(k)])
            vacia = m.Biblioteca(nombre="Vacía", usuario_id=self.uid)
            db.add(vacia); db.commit()
        with self.Sesion() as db:
            alcance.fijar(db, self.uid)
            esperado = [bib_srv.a_biblioteca_out(b) for b in db.query(m.Biblioteca).order_by(m.Biblioteca.prioridad, m.Biblioteca.id).all()]
        with self.Sesion() as db:
            alcance.fijar(db, self.uid)
            consultas = self._contar(lambda: setattr(self, "_bibs", bib_srv.listar(db)))
        self.assertLessEqual(consultas, 6)
        self.assertEqual([b.model_dump() for b in self._bibs], [b.model_dump() for b in esperado])
        self.assertEqual(len(self._bibs), 3)  # las 2 del dueño en sus proyectos + la vacía; las de otra persona no
        self.assertTrue(any(b.total_apus == 0 and b.total_lineas == 0 for b in self._bibs))
        self.assertTrue(any(b.total_apus > 0 and b.materiales == 3 and b.mano_obra == 2 and b.equipo == 1 for b in self._bibs))


if __name__ == "__main__":
    unittest.main()
