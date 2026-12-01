"""Un mismo recurso, un solo precio en todo el proyecto.

Caso real: «Plomero» salía a 24,50 en un ítem («ESPECIALISTA PLOMERO»), 23,50 en otro («ESPECIALISTA») y 42,00 en un tercero
(«PLOMERO CERTIFICADO»), porque cada ítem emparejaba el recurso solo contra las líneas de su propio APU.
"""
import unittest
from decimal import Decimal as D

from tests import test_bibliotecas_db as base
from tests.test_busqueda import TestBuscadorYPrioridad as Base

BIB = [
    ("mano_obra", "ESPECIALISTA PLOMERO", "hr", "1", "24.50"),
    ("mano_obra", "ESPECIALISTA", "hr", "1", "23.50"),
    ("mano_obra", "PLOMERO CERTIFICADO", "hr", "1", "42.00"),
    ("material", "CEMENTO COLA", "kg", "1", "1.90"),
]


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestUnificarPrecios(Base):
    def _armar(self, precios=(("24.50", "supuesta"), ("23.50", "supuesta"), ("42.00", "equivalente"))):
        """Tres ítems que piden «Plomero»; cada uno quedó con un precio distinto, como en el proyecto real."""
        self._segunda(BIB, nombre="Rubro")
        self._con_pliego(n1=[("mano_obra", "Plomero")], n2=[("mano_obra", "Plomero")], n3=[("mano_obra", "Plomero")])
        for n in (1, 2, 3):
            base.apu_srv.vincular_item(self.db, self.items[n], None, "pliego", recordar=False, confianza=None, confirmado=False)
        self.db.refresh(self.p)
        lineas = [self.items[n].apu.lineas[0] for n in (1, 2, 3)]
        for l, (precio, conf) in zip(lineas, precios):
            l.cantidad, l.precio_unitario, l.confianza, l.estimacion, l.estado = D("2"), D(precio), conf, None, "completo"
        self.db.commit()
        return lineas

    def _unificar(self):
        r = base.apu_srv.unificar_precios_recursos(self.db, self.p)
        self.db.refresh(self.p)
        return r

    def test_plomero_queda_con_un_solo_precio_el_de_especialista_plomero(self):
        lineas = self._armar()
        r = self._unificar()
        self.assertEqual({D(str(l.precio_unitario)) for l in lineas}, {D("24.50")})
        self.assertEqual((r["recursos"], r["lineas"]), (1, 2))  # la que ya valía 24,50 no cambia
        recurso = next(x for x in base.apu_srv.recursos_del_proyecto(self.p) if x.nombre == "Plomero")
        self.assertEqual((recurso.estado, recurso.precio), ("completo", "24.5"))

    def test_una_equivalencia_confirmada_manda_sobre_el_nombre_mas_completo(self):
        from app.services import equivalencias as eq_srv
        lineas = self._armar()
        eq_srv.agregar(self.db, "mano_obra", "Plomero", "Plomero certificado")
        self._unificar()
        self.assertEqual({D(str(l.precio_unitario)) for l in lineas}, {D("42.00")})
        aviso = next(a for a in self.p.alertas if a.codigo == "recurso_unificado")
        self.assertIn("PLOMERO CERTIFICADO", aviso.mensaje)

    def test_la_linea_explica_de_donde_sale_el_precio(self):
        from app.services import origen as origen_srv
        lineas = self._armar()
        self._unificar()
        texto = origen_srv.origen_precio(lineas[2])
        self.assertIn("Precio unificado", texto)
        self.assertIn("ESPECIALISTA PLOMERO", texto)

    def test_dice_de_que_biblioteca_viene_cada_dato(self):
        from app.services import origen as origen_srv
        self._segunda(BIB, nombre="Rubro sanitario")
        self._con_pliego(n1=[("mano_obra", "Peón")])
        base.apu_srv.vincular_item(self.db, self.items[1], self.apu1.id, "hibrido")
        self.db.refresh(self.p)
        apu = self.items[1].apu
        l = next(x for x in apu.lineas if x.descripcion.lower().startswith("peón") or x.descripcion.upper().startswith("PE"))
        nombre_apu = origen_srv.nombre_apu_origen(apu)
        self.assertIn("«Mi biblioteca»", origen_srv.origen_cantidad(l, nombre_apu, origen_srv.biblioteca_del_apu(apu)))
        self.assertIn("«Mi biblioteca»", origen_srv.origen_precio(l, nombre_apu, origen_srv.biblioteca_del_apu(apu)))

    def test_el_precio_unificado_nombra_la_biblioteca(self):
        self._segunda(BIB, nombre="Rubro sanitario")
        self._con_pliego(n1=[("mano_obra", "Plomero")], n2=[("mano_obra", "Plomero")])
        self._auto("pliego", estimar=True)
        aviso = next(a for a in self.p.alertas if a.codigo == "recurso_unificado")
        self.assertIn("«Rubro sanitario»", aviso.mensaje)

    def test_el_precio_de_los_items_se_recalcula(self):
        self._armar()
        self._unificar()
        self.assertEqual(self.items[3].precio_unitario, D("49.00"))  # 2 hr x 24,50, ya no 84,00

    def test_queda_un_aviso_que_dice_de_donde_salio(self):
        self._armar()
        self._unificar()
        avisos = [a for a in self.p.alertas if a.codigo == "recurso_unificado"]
        self.assertEqual(len(avisos), 1)
        self.assertEqual(avisos[0].nivel, "info")
        self.assertIn("ESPECIALISTA PLOMERO", avisos[0].mensaje)

    def test_es_idempotente_y_no_duplica_avisos(self):
        self._armar()
        self._unificar()
        r = self._unificar()
        self.assertEqual((r["recursos"], r["lineas"]), (0, 0))
        self.assertEqual(len([a for a in self.p.alertas if a.codigo == "recurso_unificado"]), 0)

    def test_un_precio_escrito_por_la_persona_manda_sobre_la_biblioteca(self):
        lineas = self._armar()
        base.apu_srv.editar_linea(self.db, lineas[1].id, {"precio_unitario": "30"}, aplicar_precio_a_recurso=False)
        self.db.refresh(self.p)
        self._unificar()
        self.assertEqual({D(str(l.precio_unitario)) for l in lineas}, {D("30")})

    def test_dos_precios_distintos_escritos_por_la_persona_no_se_tocan(self):
        lineas = self._armar()
        base.apu_srv.editar_linea(self.db, lineas[0].id, {"precio_unitario": "30"}, aplicar_precio_a_recurso=False)
        base.apu_srv.editar_linea(self.db, lineas[1].id, {"precio_unitario": "31"}, aplicar_precio_a_recurso=False)
        self.db.refresh(self.p)
        self._unificar()
        self.assertEqual([D(str(l.precio_unitario)) for l in lineas[:2]], [D("30"), D("31")])
        self.assertTrue(any(a.nivel == "advertencia" for a in self.p.alertas if a.codigo == "recurso_unificado"))

    def test_sin_catalogo_gana_la_linea_mas_confiable(self):
        lineas = self._armar(precios=(("23.50", "supuesta"), ("24.00", "exacta"), ("42.00", "estimada")))
        for r in list(self.bib.recursos):  # sin nada parecido en el catálogo
            self.db.delete(r)
        self.db.commit()
        self._unificar()
        self.assertTrue({D(str(l.precio_unitario)) for l in lineas} <= {D("24.50"), D("24.00")})

    def test_el_automatico_unifica_al_final(self):
        self._segunda(BIB, nombre="Rubro")
        self._con_pliego(n1=[("mano_obra", "Plomero")], n2=[("mano_obra", "Plomero")])
        r = self._auto("pliego", estimar=True)
        self.assertIn("unificados", r)
        precios = {D(str(l.precio_unitario)) for n in (1, 2) for l in self.items[n].apu.lineas if l.descripcion == "Plomero"}
        self.assertEqual(precios, {D("24.50")})

    def test_cemento_cola_en_dos_items_se_iguala_al_de_la_biblioteca(self):
        self._segunda(BIB, nombre="Rubro")
        self._con_pliego(n1=[("material", "Cemento cola")], n2=[("material", "Cemento cola")])
        for n in (1, 2):
            base.apu_srv.vincular_item(self.db, self.items[n], None, "pliego", recordar=False, confianza=None, confirmado=False)
        self.db.refresh(self.p)
        l1, l2 = self.items[1].apu.lineas[0], self.items[2].apu.lineas[0]
        for l, precio in ((l1, "1.90"), (l2, "1.92")):  # el ítem 2 lo había tomado «por contexto» de otro cemento
            l.cantidad, l.precio_unitario, l.confianza, l.estimacion, l.estado = D("9"), D(precio), "supuesta", None, "completo"
        self.db.commit()
        self._unificar()
        self.assertEqual({D(str(l.precio_unitario)) for l in (l1, l2)}, {D("1.90")})

    def test_no_cambia_el_precio_si_la_unidad_no_coincide(self):
        lineas = self._armar()
        lineas[2].unidad = "dia"  # otra unidad: el precio por hora de la biblioteca no vale
        self.db.commit()
        self._unificar()
        self.assertEqual(D(str(lineas[2].precio_unitario)), D("42.00"))


if __name__ == "__main__":
    unittest.main()
