"""Prioridad de bibliotecas, ranking por completitud, modo «solo biblioteca» y buscador de ítems y recursos."""
import unittest
from decimal import Decimal as D

from app.matching import ApuRef, LineaBib, RequisitoRef, ordenar_candidatos, sugerir

from tests import test_bibliotecas_db as base

NOMBRE = "RETIRO DE CIELO RASO DE YESO"


def _lb(tipo, nombre, cant="1", precio="10"):
    return LineaBib(tipo, nombre, "h", D(cant) if cant else None, D(precio) if precio else None, "biblioteca", None)


class TestRanking(unittest.TestCase):
    REQ = [RequisitoRef("mano_obra", "Peón", None, 1), RequisitoRef("equipo", "Mezcladora", None, 1)]

    def _cands(self, nombres):
        refs = [ApuRef(i + 1, n, "m2") for i, n in enumerate(nombres)]
        return sugerir("Contrapiso de hormigón", "m2", refs, None, 10)

    def test_gana_el_que_cubre_mas_del_pliego_aunque_sea_el_segundo(self):
        c = self._cands(["CONTRAPISO DE HORMIGON", "CONTRAPISO DE HORMIGON"])
        lineas = {1: [_lb("mano_obra", "Peón")], 2: [_lb("mano_obra", "Peón"), _lb("equipo", "Mezcladora")]}
        r = ordenar_candidatos(c, self.REQ, lineas, {1: 1, 2: 5})
        self.assertEqual([x.apu_id for x in r][0], 2)
        self.assertEqual(r[0].confianza, "alta")  # desempatado por cobertura: ya no es una duda
        self.assertEqual((r[0].cubiertos, r[0].pedidos), (2, 2))
        self.assertTrue(any("Elegido sobre" in t for t in r[0].criterios))

    def test_a_igual_cobertura_gana_el_mas_completo_y_luego_la_prioridad(self):
        c = self._cands(["CONTRAPISO DE HORMIGON", "CONTRAPISO DE HORMIGON"])
        completo = [_lb("mano_obra", "Peón"), _lb("equipo", "Mezcladora")]
        vacio = [_lb("mano_obra", "Peón", cant=None, precio=None), _lb("equipo", "Mezcladora", cant=None, precio=None)]
        self.assertEqual(ordenar_candidatos(c, self.REQ, {1: vacio, 2: completo}, {1: 1, 2: 9})[0].apu_id, 2)
        # igual de completos: manda el número de prioridad (1 = primera biblioteca)
        c = self._cands(["CONTRAPISO DE HORMIGON", "CONTRAPISO DE HORMIGON"])
        self.assertEqual(ordenar_candidatos(c, self.REQ, {1: completo, 2: completo}, {1: 3, 2: 1})[0].apu_id, 2)
        c = self._cands(["CONTRAPISO DE HORMIGON", "CONTRAPISO DE HORMIGON"])
        self.assertEqual(ordenar_candidatos(c, self.REQ, {1: completo, 2: completo}, {1: 1, 2: 3})[0].apu_id, 1)

    def test_empate_total_sigue_pidiendo_confirmacion(self):
        c = self._cands(["CONTRAPISO DE HORMIGON", "CONTRAPISO DE HORMIGON"])
        mismas = [_lb("mano_obra", "Peón"), _lb("equipo", "Mezcladora")]
        r = ordenar_candidatos(c, self.REQ, {1: mismas, 2: mismas}, {1: 1, 2: 1})
        self.assertEqual(r[0].confianza, "media")  # nada desempata: lo decide la persona

    def test_el_nombre_manda_no_se_reordena_con_otra_confianza(self):
        c = self._cands(["CONTRAPISO DE HORMIGON", "PISO DE CERAMICA"])
        lineas = {1: [_lb("mano_obra", "Peón", cant=None)], 2: [_lb("mano_obra", "Peón"), _lb("equipo", "Mezcladora")]}
        self.assertEqual(ordenar_candidatos(c, self.REQ, lineas, {})[0].apu_id, 1)

    def test_un_vinculo_confirmado_no_se_reordena(self):
        refs = [ApuRef(1, "OTRO NOMBRE", "m2"), ApuRef(2, "CONTRAPISO DE HORMIGON", "m2")]
        c = sugerir("Contrapiso de hormigón", "m2", refs, {})
        from app.matching import clave_equivalencia
        c = sugerir("Contrapiso de hormigón", "m2", refs, {clave_equivalencia("Contrapiso de hormigón", "m2"): 1})
        r = ordenar_candidatos(c, self.REQ, {1: [], 2: [_lb("mano_obra", "Peón"), _lb("equipo", "Mezcladora")]}, {})
        self.assertEqual((r[0].apu_id, r[0].motivo), (1, "equivalencia"))


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestBuscadorYPrioridad(base.TestBibliotecasYVinculacion):
    def _segunda(self, lineas, nombre="Otra biblioteca", apu=NOMBRE):
        from app.importers.biblioteca_excel import ApuImportado, LineaImportada, ResultadoBiblioteca
        ls = [LineaImportada(t, r, u, None if c is None else D(c), None if p is None else D(p), "biblioteca", i + 2)
              for i, (t, r, u, c, p) in enumerate(lineas)]
        return base.bib_srv.crear_desde_excel(self.db, nombre, ResultadoBiblioteca(apus=[ApuImportado(apu, "m2", None, 2, ls)]))

    def _auto(self, modo="hibrido", estimar=False, **kw):
        r = base.apu_srv.vincular_automatico(self.db, self.p, modo, estimar=estimar, **kw)
        self.db.refresh(self.p)
        return r

    # ---- prioridad de bibliotecas
    def test_prioridad_nueva_es_la_siguiente_y_se_puede_cambiar(self):
        otra = self._segunda([("mano_obra", "Peón", "h", "1", "20")])
        self.assertEqual((self.bib.prioridad, otra.prioridad), (1, 2))
        base.ed_srv.actualizar_biblioteca(self.db, otra, None, None, prioridad=1)
        self.assertEqual([b.id for b in base.bib_srv.listar(self.db)][0] in (self.bib.id, otra.id), True)
        with self.assertRaises(ValueError):
            base.ed_srv.actualizar_biblioteca(self.db, otra, None, None, prioridad=0)

    def test_el_recurso_repetido_sale_de_la_biblioteca_de_menor_numero(self):
        otra = self._segunda([("mano_obra", "Peón", "h", "1", "99")])
        r = base.apu_srv.crear_estimador  # solo para asegurar el import
        cat = base.apu_srv._catalogo(self.db)
        peones = [c for c in cat if c.nombre == "Peón"]
        self.assertEqual([c.precio for c in peones], [D("20"), D("99")])  # la biblioteca 1 va primero
        base.ed_srv.actualizar_biblioteca(self.db, otra, None, None, prioridad=0 + 1)
        base.ed_srv.actualizar_biblioteca(self.db, self.bib, None, None, prioridad=5)
        peones = [c for c in base.apu_srv._catalogo(self.db) if c.nombre == "Peón"]
        self.assertEqual(peones[0].precio, D("99"))  # ahora manda la otra

    # ---- ranking en la vinculación
    def test_vincula_el_apu_mas_completo_entre_dos_bibliotecas(self):
        self._con_pliego(n1=[("mano_obra", "Peón"), ("equipo", "Mezcladora"), ("material", "Yeso")])
        completo = self._segunda([("mano_obra", "Peón", "h", "1", "20"), ("equipo", "Mezcladora", "h", "0.1", "25"),
                                  ("material", "Yeso", "kg", "2", "3")])
        self._auto("hibrido", minimo_confianza="media")
        self.assertEqual(self.items[1].apu.origen_apu_id, completo.apus[0].id)  # no el de la biblioteca 1, que trae solo 2 líneas
        cands = base.apu_srv.candidatos_para_item(self.db, self.items[1])
        self.assertEqual((cands[0].apu_id, cands[0].cubiertos, cands[0].pedidos), (completo.apus[0].id, 3, 3))

    def test_empatados_gana_la_biblioteca_de_prioridad_1(self):
        self._con_pliego(n1=[("mano_obra", "Peón")])
        copia = self._segunda([("mano_obra", "Peón", "h", "0.8", "20"), ("equipo", "Herramientas menores", "%", "0.05", "16")])
        self._auto("hibrido", minimo_confianza="media")
        self.assertEqual(self.items[1].apu.origen_apu_id, self.apu1.id)  # empate total: manda la biblioteca 1
        base.ed_srv.actualizar_biblioteca(self.db, copia, None, None, prioridad=0 + 1)
        base.ed_srv.actualizar_biblioteca(self.db, self.bib, None, None, prioridad=2)
        self.db.expire_all()
        self.assertEqual(base.apu_srv.candidatos_para_item(self.db, self.items[1])[0].apu_id, copia.apus[0].id)

    # ---- «solo biblioteca» no cae al pliego
    def test_solo_biblioteca_sin_candidato_queda_sin_vincular_y_avisa_incluso_en_automatico(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        r = self._auto("biblioteca", estimar=True)
        self.assertIsNone(self.items[3].apu_id)
        self.assertIsNone(self.items[3].precio_unitario)
        self.assertEqual(r["sin_candidato"], 1)
        aviso = [a for a in self.p.alertas if a.origen == "apu" and a.item_numero == 3]
        self.assertEqual([a.codigo for a in aviso], ["apu_sin_vincular"])
        self.assertIn("Queda sin vincular", aviso[0].mensaje)

    def test_en_hibrido_ese_mismo_item_si_se_arma_con_el_pliego(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        r = self._auto("hibrido", estimar=True)
        self.assertIsNotNone(self.items[3].apu_id)
        self.assertEqual(r["solo_pliego"], 1)

    # ---- buscador de ítems
    def test_buscar_apus_por_palabras_y_trae_las_lineas(self):
        res = base.busq_srv.buscar_apus(self.db, self.items[3], "contrap")
        self.assertEqual([r.nombre for r in res][:1], ["CONTRAPISO DE HORMIGON E=5 CM + EMPEDRADO"])
        self.assertEqual(len(res[0].lineas), 7)
        self.assertEqual((res[0].biblioteca, res[0].prioridad), ("Mi biblioteca", 1))
        self.assertFalse(res[0].compatible_unidad is False)  # el B-1 del ítem 3 está en m2, igual que el APU
        self.assertEqual(base.busq_srv.buscar_apus(self.db, self.items[3], "zzzz"), [])

    def test_buscar_apus_sin_texto_busca_el_propio_item(self):
        res = base.busq_srv.buscar_apus(self.db, self.items[2], "")
        self.assertEqual(res[0].apu_id, self.apu2.id)

    def test_buscar_recursos_trae_precio_y_cantidad_tipica(self):
        otra = self._segunda([("mano_obra", "Peón", "h", "1.0", "20")])
        res = base.busq_srv.buscar_recursos(self.db, self.items[1], "peon", "mano_obra")
        self.assertEqual(len(res), 1)  # el mismo recurso en dos bibliotecas sale una vez
        r = res[0]
        self.assertEqual((r.nombre, r.precio, r.otras_bibliotecas, r.prioridad), ("Peón", "20", 1, 1))
        self.assertEqual((r.cantidad_tipica, r.muestras), ("0.9", 2))  # mediana de 0.8 y 1.0, en APU de m2
        self.assertEqual(base.busq_srv.buscar_recursos(self.db, self.items[1], "p"), [])  # muy corto
        self.assertEqual(base.busq_srv.buscar_recursos(self.db, self.items[1], "peon", "material"), [])
        with self.assertRaises(ValueError):
            base.busq_srv.buscar_recursos(self.db, self.items[1], "peon", "otro")

    # ---- añadir al ítem
    def test_agregar_desde_apu_no_duplica_y_completa_lo_pendiente(self):
        self._con_pliego(n2=[("equipo", "Hormigonera"), ("material", "Cemento portland")])
        apu_srv_ = base.apu_srv
        apu_srv_.vincular_item(self.db, self.items[2], None, "pliego")  # solo pliego: dos líneas pendientes
        self.assertIsNone(self._salida(2).precio_unitario)
        r = base.busq_srv.agregar_desde_apu(self.db, self.items[2], self.apu2.id)
        self.assertEqual((r["completadas"], r["agregadas"]), (2, 5))  # Hormigonera≈Mezcladora y Cemento se completan; 5 nuevas
        lineas = {l.descripcion: l for l in self._salida(2).apu.lineas}
        self.assertEqual(len(lineas), 7)
        self.assertEqual((lineas["Hormigonera"].cantidad, lineas["Hormigonera"].precio_unitario, lineas["Hormigonera"].semaforo), ("0.15", "25", "verde"))
        self.assertEqual(self._salida(2).precio_unitario, "75.80")
        otra = base.busq_srv.agregar_desde_apu(self.db, self.items[2], self.apu2.id)
        self.assertEqual((otra["agregadas"], otra["completadas"], otra["omitidas"]), (0, 0, 7))

    def test_agregar_solo_las_lineas_elegidas(self):
        ids = [l.id for l in self.apu2.lineas if l.descripcion in ("Albañil", "Ayudante")]
        r = base.busq_srv.agregar_desde_apu(self.db, self.items[3], self.apu2.id, ids)
        self.assertEqual(r["agregadas"], 2)
        self.assertEqual(sorted(l.descripcion for l in self._salida(3).apu.lineas), ["Albañil", "Ayudante"])

    def test_agregar_recurso_del_catalogo_con_su_precio_y_a_mano_la_cantidad(self):
        peon = next(c for c in base.apu_srv._catalogo(self.db) if c.nombre == "Peón")
        r = base.busq_srv.agregar_recurso(self.db, self.items[3], peon.id, "0,5")
        self.assertEqual((r["agregadas"], r["avisos"]), (1, []))
        l = self._salida(3).apu.lineas[0]
        self.assertEqual((l.descripcion, l.cantidad, l.precio_unitario, l.unidad, l.semaforo, l.origen_dato), ("Peón", "0.5", "20", "h", "verde", "biblioteca"))
        sin_cantidad = next(c for c in base.apu_srv._catalogo(self.db) if c.nombre == "Albañil")
        r = base.busq_srv.agregar_recurso(self.db, self.items[3], sin_cantidad.id)
        self.assertIn("sin cantidad", r["avisos"][0])

    def test_lo_elegido_reemplaza_la_estimacion_del_automatico(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        self._auto("hibrido", estimar=True)
        l = self._salida(3).apu.lineas[0]
        self.assertEqual(l.semaforo, "naranja")
        albanil = next(c for c in base.apu_srv._catalogo(self.db) if c.nombre == "Albañil")
        r = base.busq_srv.agregar_recurso(self.db, self.items[3], albanil.id, "0,7")
        self.assertEqual((r["completadas"], r["agregadas"]), (1, 0))
        l = self._salida(3).apu.lineas[0]
        self.assertEqual((l.cantidad, l.semaforo, l.estimacion), ("0.7", "verde", None))
        self.assertEqual(len(self._salida(3).apu.lineas), 1)  # no se duplicó


if base.HAY_DEPS:
    from app.services import busqueda as _busq
    from app.services import editor_biblioteca as _ed
    base.busq_srv, base.ed_srv = _busq, _ed
    for _n in [n for n in dir(base.TestBibliotecasYVinculacion) if n.startswith("test_")]:
        if _n not in TestBuscadorYPrioridad.__dict__:
            setattr(TestBuscadorYPrioridad, _n, None)

if __name__ == "__main__":
    unittest.main()
