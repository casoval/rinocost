"""Flecha circular: volver al valor por defecto (biblioteca, pliego o método automático) después de cambiarlo a mano.

Antes, al escribir otra cantidad o precio el valor original se perdía. Ahora se guarda la primera vez y `restablecer_linea` lo devuelve
con su origen y su marca de confianza.
"""
import unittest
from decimal import Decimal as D

from tests import test_bibliotecas_db as base
from tests.test_busqueda import TestBuscadorYPrioridad as Base

BIB = [
    ("mano_obra", "ESPECIALISTA PLOMERO", "hr", "1", "24.50"),
    ("material", "CEMENTO COLA", "kg", "1", "1.90"),
]


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestRestablecer(Base):
    def _armar(self, n=3):
        """`n` ítems que piden «Plomero», cada uno con un precio distinto puesto por la aplicación (confianza supuesta)."""
        self._segunda(BIB, nombre="Rubro")
        pedidos = {f"n{i}": [("mano_obra", "Plomero")] for i in range(1, n + 1)}
        self._con_pliego(**pedidos)
        for i in range(1, n + 1):
            base.apu_srv.vincular_item(self.db, self.items[i], None, "pliego", recordar=False, confianza=None, confirmado=False)
        self.db.refresh(self.p)
        lineas = [self.items[i].apu.lineas[0] for i in range(1, n + 1)]
        for l, precio in zip(lineas, ("24.50", "23.50", "42.00")):
            l.cantidad, l.precio_unitario, l.confianza, l.estimacion, l.estado = D("2"), D(precio), "supuesta", None, "completo"
            l.origen_rendimiento = "biblioteca"
        self.db.commit()
        return lineas

    def _editar(self, linea, **cambios):
        aplicar = cambios.pop("aplicar", False)
        base.apu_srv.editar_linea(self.db, linea.id, cambios, aplicar)
        self.db.refresh(linea)

    def _restablecer(self, linea, *campos, aplicar=False):
        base.apu_srv.restablecer_linea(self.db, linea.id, list(campos), aplicar)
        self.db.refresh(linea)

    def test_el_precio_vuelve_al_de_la_aplicacion_con_su_confianza(self):
        from app.services import origen as origen_srv
        l = self._armar(1)[0]
        self.assertIsNone(origen_srv.valor_base(l, "precio"))  # nada que restablecer todavía
        self._editar(l, precio_unitario="30")
        self.assertEqual(D(str(l.precio_unitario)), D("30"))
        self.assertIsNone(l.confianza)  # ahora es de la persona
        self.assertEqual(D(origen_srv.valor_base(l, "precio")), D("24.50"))
        self._restablecer(l, "precio_unitario")
        self.assertEqual(D(str(l.precio_unitario)), D("24.50"))
        self.assertEqual(l.confianza, "supuesta")
        self.assertIsNone(l.valores_base)
        self.assertIsNone(origen_srv.valor_base(l, "precio"))

    def test_la_cantidad_vuelve_con_su_origen(self):
        l = self._armar(1)[0]
        self._editar(l, cantidad="5")
        self.assertEqual((D(str(l.cantidad)), l.origen_rendimiento), (D("5"), "manual"))
        self._restablecer(l, "cantidad")
        self.assertEqual((D(str(l.cantidad)), l.origen_rendimiento, l.confianza), (D("2"), "biblioteca", "supuesta"))

    def test_solo_se_guarda_el_primer_valor_original(self):
        from app.services import origen as origen_srv
        l = self._armar(1)[0]
        self._editar(l, precio_unitario="30")
        self._editar(l, precio_unitario="31")  # el segundo cambio no pisa el original
        self.assertEqual(D(origen_srv.valor_base(l, "precio")), D("24.50"))
        self._restablecer(l, "precio_unitario")
        self.assertEqual(D(str(l.precio_unitario)), D("24.50"))

    def test_lo_que_escribio_la_persona_no_tiene_valor_por_defecto(self):
        l = self._armar(1)[0]
        l.confianza = None  # el precio lo escribió la persona desde el principio
        self.db.commit()
        self._editar(l, precio_unitario="30")
        from app.services import origen as origen_srv
        self.assertNotIn("precio", origen_srv.cargar_base(l))  # ese precio nunca fue de la aplicación
        self.assertIsNone(origen_srv.valor_base(l, "precio"))
        with self.assertRaises(ValueError):
            self._restablecer(l, "precio_unitario")

    def test_restablecer_una_parte_deja_la_otra_como_la_puso_la_persona(self):
        from app.services import origen as origen_srv
        l = self._armar(1)[0]
        self._editar(l, cantidad="5")
        self._editar(l, precio_unitario="30")
        self._restablecer(l, "cantidad")
        self.assertEqual(D(str(l.cantidad)), D("2"))
        self.assertEqual(D(str(l.precio_unitario)), D("30"))
        self.assertIn("escribiste", origen_srv.origen_precio(l))  # sigue siendo un precio de la persona
        self.assertIsNotNone(origen_srv.valor_base(l, "precio"))
        self._restablecer(l, "precio_unitario")
        self.assertEqual((D(str(l.precio_unitario)), l.confianza, l.estimacion, l.valores_base), (D("24.50"), "supuesta", None, None))

    def test_con_aplicar_cada_linea_del_recurso_vuelve_a_su_propio_precio(self):
        a, b, c = self._armar(3)
        self._editar(a, precio_unitario="30", aplicar=True)  # el precio nuevo llega a las tres líneas
        for l in (b, c):
            self.db.refresh(l)
            self.assertEqual(D(str(l.precio_unitario)), D("30"))
        self._restablecer(a, "precio_unitario", aplicar=True)
        for l in (a, b, c):
            self.db.refresh(l)
        self.assertEqual([D(str(l.precio_unitario)) for l in (a, b, c)], [D("24.50"), D("23.50"), D("42.00")])

    def test_sin_aplicar_solo_vuelve_esa_linea(self):
        a, b, _ = self._armar(3)
        self._editar(a, precio_unitario="30", aplicar=True)
        self._restablecer(a, "precio_unitario", aplicar=False)
        self.db.refresh(b)
        self.assertEqual(D(str(a.precio_unitario)), D("24.50"))
        self.assertEqual(D(str(b.precio_unitario)), D("30"))

    def test_el_precio_del_item_se_recalcula(self):
        l = self._armar(1)[0]
        self._editar(l, precio_unitario="30")
        item = self.items[1]
        self.db.refresh(item)
        caro = D(str(item.precio_unitario))
        self._restablecer(l, "precio_unitario")
        self.db.refresh(item)
        self.assertLess(D(str(item.precio_unitario)), caro)

    def test_la_api_entrega_el_valor_por_defecto_solo_si_fue_cambiado(self):
        from app.services.proyectos import _apu_out
        l = self._armar(1)[0]
        antes = _apu_out(self.items[1].apu).lineas[0]
        self.assertEqual((antes.cantidad_base, antes.precio_base), (None, None))  # sin flecha mientras no se cambie nada
        self._editar(l, precio_unitario="30")
        self.db.refresh(self.items[1])
        cambiada = _apu_out(self.items[1].apu).lineas[0]
        self.assertEqual(D(cambiada.precio_base), D("24.50"))
        self.assertIsNone(cambiada.cantidad_base)  # la cantidad no se tocó
        self._restablecer(l, "precio_unitario")
        self.db.refresh(self.items[1])
        self.assertEqual(_apu_out(self.items[1].apu).lineas[0].precio_base, None)

    def test_campos_invalidos(self):
        l = self._armar(1)[0]
        with self.assertRaises(ValueError):
            self._restablecer(l)
        with self.assertRaises(ValueError):
            self._restablecer(l, "unidad")

    def test_restablecer_el_precio_del_recurso_desde_la_lista_de_precios(self):
        from app.services.proyectos import a_proyecto_out
        a, b, c = self._armar(3)
        antes = a_proyecto_out(self.p).recursos[0]
        self.assertEqual((antes.precio_restablecible, antes.precio_base), (False, None))  # sin flecha mientras no se cambie nada
        base.apu_srv.fijar_precio_recurso(self.db, self.p, base.apu_srv.clave_recurso("mano_obra", "Plomero"), "30")
        self.db.refresh(self.p)
        r = a_proyecto_out(self.p).recursos[0]
        self.assertEqual((r.precio, r.precio_restablecible), ("30", True))
        self.assertIsNone(r.precio_base)  # las tres líneas tenían precios distintos: no hay UN valor por defecto
        base.apu_srv.restablecer_precio_recurso(self.db, self.p, r.clave)
        for l in (a, b, c):
            self.db.refresh(l)
        self.assertEqual([D(str(l.precio_unitario)) for l in (a, b, c)], [D("24.50"), D("23.50"), D("42.00")])
        self.assertEqual((a.confianza, a.valores_base), ("supuesta", None))
        self.db.refresh(self.p)
        self.assertFalse(a_proyecto_out(self.p).recursos[0].precio_restablecible)  # ya no hay a qué volver

    def test_precio_base_unico_cuando_todas_las_lineas_coinciden(self):
        from app.services.proyectos import a_proyecto_out
        self._armar(1)
        clave = base.apu_srv.clave_recurso("mano_obra", "Plomero")
        base.apu_srv.fijar_precio_recurso(self.db, self.p, clave, "30")
        self.db.refresh(self.p)
        r = a_proyecto_out(self.p).recursos[0]
        self.assertEqual((r.precio_restablecible, D(r.precio_base)), (True, D("24.50")))

    def test_restablecer_precio_recurso_sin_valor_por_defecto_o_inexistente(self):
        self._armar(1)
        clave = base.apu_srv.clave_recurso("mano_obra", "Plomero")
        with self.assertRaises(ValueError):
            base.apu_srv.restablecer_precio_recurso(self.db, self.p, clave)  # nunca se cambió
        with self.assertRaises(LookupError):
            base.apu_srv.restablecer_precio_recurso(self.db, self.p, "material|no existe")

if __name__ == "__main__":
    unittest.main()
