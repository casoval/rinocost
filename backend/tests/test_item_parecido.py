"""Caso real: «MESON H° A° C/REVESTIMIENTO CERAMICA ESMALTADA» no encontraba el ítem parecido de porcelanato y quedaba sin tocar.

Causas: (1) «Hº. Aº.» y «HO. AO.» no se leían como hormigón armado; (2) un precio suelto (0) en una línea sin cantidad hacía que
el ítem pareciera «ya trabajado» y el automático lo saltara; (3) al traer los recursos del ítem parecido, los que el ítem ya tenía
(con otro nombre, «Cemento portland» ~ «CEMENTO PORLAND») ni se completaban ni respetaban el precio del proyecto.
"""
import unittest
from decimal import Decimal as D

from app.matching import ApuRef, preparar, sugerir

from app.services import busqueda as busqueda_srv
from tests import test_bibliotecas_db as base
from tests.test_busqueda import TestBuscadorYPrioridad as Base

MESON = "MESON H° A° C/REVESTIMIENTO CERAMICA ESMALTADA"
PORCELANATO = "MESON DE Hº. Aº. CON REVESTIMIENTO DE PORCELANATO"
MARMOL = "MESON DE HO. AO. CON REVESTIMIENTO DE MARMOL"


class TestNormalizacion(unittest.TestCase):
    def test_hormigon_armado_con_puntos_y_con_letra_o(self):
        for n in (MESON, PORCELANATO, MARMOL, "Losa H.A. de 15 cm"):
            self.assertIn("hormigon", preparar(n).tokens, n)
            self.assertIn("armado", preparar(n).tokens, n)
        self.assertIn("ciclopeo", preparar("Cimiento Hº. Cº.").tokens)

    def test_no_confunde_palabras_que_empiezan_con_h(self):
        self.assertNotIn("armado", preparar("Hormigon alisado").tokens)
        self.assertNotIn("armado", preparar("H° aislante").tokens)

    def test_el_meson_de_ceramica_se_parece_al_de_porcelanato(self):
        refs = [ApuRef(1, PORCELANATO, "m2"), ApuRef(2, MARMOL, "m2")]
        c = sugerir(MESON, "m2", refs, None)
        self.assertEqual(len(c), 2)
        self.assertEqual(c[0].confianza, "media")  # antes quedaba en 0,49 («baja»)


class TestAfinidadCeramicaPorcelanato(unittest.TestCase):
    def test_el_nombre_de_porcelanato_gana_al_de_marmol_sin_depender_del_desempate(self):
        refs = [ApuRef(1, MARMOL, "m2"), ApuRef(2, PORCELANATO, "m2")]
        c = sugerir(MESON, "m2", refs, None)
        self.assertEqual([x.apu_id for x in c], [2, 1])
        self.assertGreater(c[0].puntaje, c[1].puntaje + 0.05)
        self.assertEqual(c[0].confianza, "media")  # afín, no idéntico: nunca «alta»

    def test_como_recurso_la_ceramica_esmaltada_se_toma_como_porcelanato_marcada_supuesta(self):
        from app.matching.motor import RecursoRef, buscar_recurso
        m = buscar_recurso("Cerámica esmaltada nacional para pared pei II", "material",
                           [RecursoRef(0, "material", "CEMENTO COLA"), RecursoRef(1, "material", "PORCELANATO")])
        self.assertEqual((m.ref.nombre, m.clase), ("PORCELANATO", "supuesta"))
        self.assertIsNone(buscar_recurso("Cerámica esmaltada", "material", [RecursoRef(0, "material", "MARMOL")]))


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestItemParecido(Base):
    PLIEGO = [("material", "Cemento portland"), ("material", "Madera de construcción"), ("mano_obra", "Albañil")]

    def _porcelanato(self):
        L = lambda t, n, u, c, p: (t, n, u, c, p)  # noqa: E731
        return self._segunda([L("material", "CEMENTO PORLAND", "kg", "30", "1.92"), L("material", "MADERA DE CONSTRUCCION", "p2", "4", "10.3"),
                              L("mano_obra", "ALBAÑIL", "hr", "6", "23")], nombre="revista", apu=PORCELANATO)

    def test_un_precio_suelto_en_0_no_impide_vincular(self):
        self._con_pliego(n3=self.PLIEGO)
        self._auto("pliego", estimar=False)  # arma el ítem solo con el pliego, todo pendiente
        item = self.items[3]
        madera = next(l for l in item.apu.lineas if l.descripcion.startswith("Madera"))
        madera.precio_unitario, madera.confianza = D("0"), None  # el 0 suelto (p. ej. de una versión anterior)
        self.db.commit()
        self.assertTrue(base.apu_srv._apu_automatico_reemplazable(item, incluir_biblioteca=True))
        bib = self._porcelanato()
        r = self._auto("hibrido", estimar=True)
        self.assertEqual(r["omitidos"], 0)
        self.assertEqual(self.items[3].apu.origen_apu_id, bib.apus[0].id)

    def test_un_precio_real_en_una_linea_si_cuenta_como_trabajo(self):
        self._con_pliego(n3=self.PLIEGO)
        self._auto("pliego", estimar=False)
        item = self.items[3]
        item.apu.lineas[0].precio_unitario, item.apu.lineas[0].confianza = D("2.1"), None
        self.db.commit()
        self.assertFalse(base.apu_srv._apu_automatico_reemplazable(item, incluir_biblioteca=True))

    def _con_precio_del_proyecto(self):
        self._con_pliego(n1=[("material", "Cemento portland")], n3=self.PLIEGO)
        self._auto("pliego", estimar=False)
        base.apu_srv.fijar_precio_recurso(self.db, self.p, base.apu_srv.clave_recurso("material", "Cemento portland"), "2.10")
        self.db.refresh(self.p)
        return self._porcelanato()

    def test_la_vista_previa_dice_que_se_completa_y_respeta_el_precio_del_proyecto(self):
        bib = self._con_precio_del_proyecto()
        res = busqueda_srv.buscar_apus(self.db, self.items[3], "meson")
        cemento = next(l for r in res if r.apu_id == bib.apus[0].id for l in r.lineas if l.descripcion == "CEMENTO PORLAND")
        self.assertEqual(cemento.accion, "completar")
        self.assertTrue(cemento.ya_en_item)
        self.assertIn("2.1", cemento.nota)  # mantiene el precio del proyecto

    def test_al_traer_el_ítem_parecido_se_toma_la_cantidad_y_se_mantiene_el_precio(self):
        bib = self._con_precio_del_proyecto()
        r = busqueda_srv.agregar_desde_apu(self.db, self.items[3], bib.apus[0].id)
        self.db.refresh(self.p)
        lineas = {l.descripcion: l for l in self.items[3].apu.lineas}
        cemento = lineas["Cemento portland"]
        self.assertEqual((cemento.cantidad, cemento.precio_unitario), (D("30"), D("2.1")))  # cantidad de la biblioteca, precio del proyecto
        self.assertEqual(len([l for l in self.items[3].apu.lineas if "ement" in l.descripcion]), 1)  # no se duplicó
        self.assertEqual(lineas["Madera de construcción"].precio_unitario, D("10.3"))  # lo que no tenía precio lo toma de la biblioteca
        self.assertTrue(any("mantiene su precio del proyecto" in a for a in r["avisos"]))
        self.assertEqual(r["agregadas"], 0)

    def test_la_cantidad_escrita_por_la_persona_no_se_pisa(self):
        bib = self._con_precio_del_proyecto()
        cemento = next(l for l in self.items[3].apu.lineas if l.descripcion == "Cemento portland")
        base.apu_srv.editar_linea(self.db, cemento.id, {"cantidad": "12"})
        busqueda_srv.agregar_desde_apu(self.db, self.items[3], bib.apus[0].id)
        self.db.refresh(self.p)
        cemento = next(l for l in self.items[3].apu.lineas if l.descripcion == "Cemento portland")
        self.assertEqual(cemento.cantidad, D("12"))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestPreciosPorItem(Base):
    def test_cada_recurso_dice_en_que_items_se_usa_con_su_cantidad_y_importe(self):
        self._con_pliego(n1=[("material", "Cemento portland"), ("mano_obra", "Albañil")], n3=[("material", "Cemento portland")])
        self._auto("pliego", estimar=False)
        clave = base.apu_srv.clave_recurso("material", "Cemento portland")
        base.apu_srv.fijar_precio_recurso(self.db, self.p, clave, "2")
        self.db.refresh(self.p)
        c1 = next(l for l in self.items[1].apu.lineas if l.descripcion == "Cemento portland")
        base.apu_srv.editar_linea(self.db, c1.id, {"cantidad": "3"})
        self.db.refresh(self.p)
        rec = {r.clave: r for r in base.apu_srv.recursos_del_proyecto(self.p)}[clave]
        self.assertEqual([u.item_numero for u in rec.usado_en], [1, 3])
        self.assertEqual((rec.usado_en[0].cantidad, rec.usado_en[0].importe), ("3", "6"))
        self.assertIsNone(rec.usado_en[1].importe)  # el ítem 3 aún no tiene cantidad
        self.assertEqual(rec.importe_total, "6")
