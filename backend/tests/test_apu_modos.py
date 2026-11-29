import unittest
from decimal import Decimal

from app.matching import ApuSimilar, LineaBib, RecursoCat, RequisitoRef, armar_lineas, clave_nombre, costo_unitario, indice_equivalencias

D = Decimal
REQ = [
    RequisitoRef("material", "Cemento portland", "kg", 6),
    RequisitoRef("material", "Arena común", "m3", 6),
    RequisitoRef("equipo", "Hormigonera", None, 7),
    RequisitoRef("mano_obra", "Albañil", None, 7),
    RequisitoRef("mano_obra", "Ayudante", None, 7),
]
BIB = [
    LineaBib("material", "Cemento portland IP-30", "kg", D("12"), D("1.30"), recurso_id=11),
    LineaBib("material", "Arena común", "m3", D("0.04"), D("150")),
    LineaBib("mano_obra", "Albañil", "h", D("1.5"), D("40")),
    LineaBib("mano_obra", "Ayudante", "h", D("1.5"), D("25")),
    LineaBib("equipo", "Herramientas menores", "%", D("0.05"), D("100")),
]


def por_nombre(res):
    return {l.descripcion: l for l in res.lineas}


class TestModos(unittest.TestCase):
    def test_pliego_usa_solo_lo_que_pide_el_pliego(self):
        res = armar_lineas("pliego", REQ, BIB)
        self.assertEqual([l.descripcion for l in res.lineas],
                         ["Cemento portland", "Arena común", "Hormigonera", "Albañil", "Ayudante"])
        cem = por_nombre(res)["Cemento portland"]
        # el mismo recurso en la biblioteca aporta cantidad y precio, pero el origen del recurso es el pliego
        self.assertEqual((cem.cantidad, cem.precio_unitario, cem.origen_dato, cem.origen_rendimiento, cem.estado),
                         (D("12"), D("1.30"), "pliego", "biblioteca", "completo"))
        self.assertEqual(cem.recurso_id, 11)
        self.assertTrue(cem.fuente.startswith("Especificaciones, p. 6"))
        # «Cemento portland» ≈ «Cemento portland IP-30»: se acepta, pero se marca como suposición y se avisa
        self.assertEqual(cem.confianza, "supuesta")
        self.assertIn("«Cemento portland IP-30»", cem.fuente)
        hormigonera = por_nombre(res)["Hormigonera"]
        self.assertEqual((hormigonera.cantidad, hormigonera.origen_rendimiento, hormigonera.estado), (None, "pendiente", "pendiente"))
        self.assertTrue(all(l.requerido_por_pliego for l in res.lineas))
        self.assertEqual(costo_unitario(res.lineas), (None, 1))  # falta la hormigonera: no hay precio

    def test_pliego_sin_tomar_cantidades_de_la_biblioteca(self):
        res = armar_lineas("pliego", REQ, BIB, tomar_de_biblioteca=False)
        self.assertTrue(all(l.cantidad is None and l.estado == "pendiente" for l in res.lineas))

    def test_biblioteca_conserva_su_apu_y_avisa_lo_que_falta(self):
        res = armar_lineas("biblioteca", REQ, BIB)
        self.assertEqual(len(res.lineas), 5)
        n = por_nombre(res)
        self.assertEqual((n["Cemento portland IP-30"].origen_dato, n["Cemento portland IP-30"].requerido_por_pliego), ("ambos", True))
        self.assertEqual((n["Herramientas menores"].origen_dato, n["Herramientas menores"].requerido_por_pliego), ("biblioteca", False))
        falta = [a for a in res.avisos if "no lo incluye" in a]
        self.assertEqual(len(falta), 1)
        self.assertIn("Hormigonera", falta[0])
        self.assertIn("p. 7", falta[0])
        # 12×1,30 + 0,04×150 + 1,5×40 + 1,5×25 + 0,05×100
        self.assertEqual(costo_unitario(res.lineas), (D("124.10"), 0))

    def test_hibrido_suma_lo_que_falta_sin_duplicar(self):
        res = armar_lineas("hibrido", REQ, BIB)
        self.assertEqual(len(res.lineas), 6)
        n = por_nombre(res)
        self.assertEqual((n["Hormigonera"].origen_dato, n["Hormigonera"].estado, n["Hormigonera"].requerido_por_pliego),
                         ("pliego", "pendiente", True))
        self.assertEqual(n["Herramientas menores"].origen_dato, "biblioteca")  # lo propio del usuario se conserva
        self.assertEqual(sum(1 for l in res.lineas if l.descripcion in ("Ayudante", "Albañil")), 2)
        self.assertEqual(len(res.avisos), 1)  # solo el parecido de nombres de «Cemento portland»; nada falta
        self.assertIn("«Cemento portland IP-30»", res.avisos[0])
        self.assertEqual(costo_unitario(res.lineas), (None, 1))

    def test_hibrido_sin_faltantes_queda_completo(self):
        req = [r for r in REQ if r.nombre != "Hormigonera"]
        self.assertEqual(costo_unitario(armar_lineas("hibrido", req, BIB).lineas), (D("124.10"), 0))

    def test_sin_apu_en_la_biblioteca_se_usa_el_pliego(self):
        for modo in ("biblioteca", "hibrido"):
            with self.subTest(modo=modo):
                res = armar_lineas(modo, REQ, None)
                self.assertEqual(len(res.lineas), 5)
                self.assertTrue(all(l.origen_dato == "pliego" and l.cantidad is None for l in res.lineas))
                self.assertTrue(any("No hay APU" in a for a in res.avisos))

    def test_sin_requisitos(self):
        res = armar_lineas("pliego", [], None)
        self.assertEqual(res.lineas, [])
        self.assertTrue(any("queda vacío" in a for a in res.avisos))
        self.assertEqual(len(armar_lineas("biblioteca", [], BIB).lineas), 5)

    def test_una_linea_de_biblioteca_no_se_usa_dos_veces(self):
        req = [RequisitoRef("mano_obra", "Albañil", None, 1), RequisitoRef("mano_obra", "Albañil", None, 2)]
        res = armar_lineas("hibrido", req, [BIB[2]])
        self.assertEqual(len(res.lineas), 2)
        self.assertEqual(sorted(l.origen_dato for l in res.lineas), ["ambos", "pliego"])

    def test_mano_de_obra_y_equipo_sin_unidad_quedan_en_horas(self):
        # el pliego casi nunca dice la unidad de la mano de obra ni del equipo: se asume Hr; los materiales no se tocan
        res = armar_lineas("pliego", REQ, None)
        unidades = {l.descripcion: l.unidad for l in res.lineas}
        self.assertEqual((unidades["Albañil"], unidades["Ayudante"], unidades["Hormigonera"]), ("Hr", "Hr", "Hr"))
        self.assertEqual(unidades["Cemento portland"], "kg")
        # una unidad que sí viene (en el pliego o en la biblioteca) se respeta
        con_unidad = armar_lineas("pliego", [RequisitoRef("mano_obra", "Albañil", "h", 1)], None)
        self.assertEqual(con_unidad.lineas[0].unidad, "h")
        res = armar_lineas("hibrido", REQ, [LineaBib("mano_obra", "Albañil", "", D("1"), D("40"))])
        self.assertEqual(por_nombre(res)["Albañil"].unidad, "Hr")

    def test_lo_que_pide_el_pliego_y_el_apu_no_trae_se_busca_en_el_catalogo_de_la_biblioteca(self):
        cat = [RecursoCat(61, "mano_obra", "PEÓN", "Hr", D("18")), RecursoCat(7, "material", "Yeso", "kg", D("2.5"))]
        req = [RequisitoRef("mano_obra", "Peon", None, 3), RequisitoRef("material", "Yeso", None, 3),
               RequisitoRef("mano_obra", "Plomero", None, 3)]
        for modo, lineas_bib in (("pliego", None), ("hibrido", [BIB[0]])):
            res = armar_lineas(modo, req, lineas_bib, catalogo=cat)
            l = por_nombre(res)
            # unidad, precio y recurso salen del catálogo (aunque el pliego no diga la unidad y el nombre difiera en tilde/mayúsculas)
            self.assertEqual((l["Peon"].unidad, l["Peon"].precio_unitario, l["Peon"].recurso_id), ("Hr", D("18"), 61))
            self.assertEqual((l["Yeso"].unidad, l["Yeso"].precio_unitario), ("kg", D("2.5")))
            # pero la cantidad (el rendimiento) NUNCA se inventa: queda pendiente
            self.assertEqual((l["Peon"].cantidad, l["Peon"].estado, l["Peon"].origen_rendimiento), (None, "pendiente", "pendiente"))
            # lo que no está en el catálogo sigue sin precio, y la mano de obra queda en horas
            self.assertEqual((l["Plomero"].precio_unitario, l["Plomero"].unidad, l["Plomero"].recurso_id), (None, "Hr", None))
        # en «Solo mi biblioteca» el catálogo no agrega nada: solo se avisa
        res = armar_lineas("biblioteca", req, [BIB[0]], catalogo=cat)
        self.assertEqual([x.descripcion for x in res.lineas], ["Cemento portland IP-30"])
        # un recurso con precio vacío en el catálogo no inventa precio
        sin_precio = armar_lineas("pliego", [RequisitoRef("mano_obra", "Peón", None, 1)], None,
                                  catalogo=[RecursoCat(1, "mano_obra", "PEÓN", "Hr", None)])
        self.assertEqual((sin_precio.lineas[0].unidad, sin_precio.lineas[0].precio_unitario), ("Hr", None))

    def test_con_equivalencia_confirmada_el_plomero_toma_los_datos_de_plomero_certificado_y_se_avisa(self):
        eq = indice_equivalencias([("mano_obra", clave_nombre("Plomero"), clave_nombre("Plomero certificado"))])
        cat = [RecursoCat(9, "mano_obra", "PLOMERO CERTIFICADO", "HR", D("30")),
               RecursoCat(10, "mano_obra", "ESPECIALISTA PLOMERO", "HR", D("45"))]
        res = armar_lineas("pliego", [RequisitoRef("mano_obra", "Plomero", None, 8)], None, catalogo=cat, equivalencias=eq)
        (l,) = res.lineas
        self.assertEqual((l.unidad, l.precio_unitario, l.confianza, l.cantidad), ("HR", D("30"), "equivalente", None))
        self.assertIn("Equivalencia confirmada", l.fuente)
        self.assertTrue(any("Plomero" in a and "Equivalencia confirmada" in a for a in res.avisos))
        # sin la equivalencia, con dos candidatos igual de cercanos NO se adivina: sin precio
        sin = armar_lineas("pliego", [RequisitoRef("mano_obra", "Plomero", None, 8)], None, catalogo=cat)
        self.assertEqual((sin.lineas[0].precio_unitario, sin.lineas[0].confianza), (None, None))

    def test_la_cantidad_que_el_apu_no_trae_se_toma_de_un_apu_similar_y_se_marca_como_suposicion(self):
        similares = [
            ApuSimilar("PISO DE BALDOSA", 0.66, [LineaBib("mano_obra", "PEÓN", "Hr", D("0.8"), D("18"), recurso_id=61)]),
            ApuSimilar("OTRO", 0.50, [LineaBib("mano_obra", "PEÓN", "Hr", D("9"), D("99"))]),  # el primero que lo trae gana
        ]
        res = armar_lineas("hibrido", [RequisitoRef("mano_obra", "Peón", None, 3)], [BIB[2]], similares=similares)
        peon = por_nombre(res)["Peón"]
        self.assertEqual((peon.cantidad, peon.precio_unitario, peon.origen_rendimiento, peon.confianza, peon.estado),
                         (D("0.8"), D("18"), "similar", "supuesta", "completo"))
        self.assertIn("PISO DE BALDOSA", peon.fuente)
        self.assertTrue(any("suposición" in a for a in res.avisos))
        # la cantidad de un recurso que NINGÚN APU trae sigue pendiente
        res = armar_lineas("hibrido", [RequisitoRef("mano_obra", "Pintor", None, 3)], [BIB[2]], similares=similares)
        pintor = por_nombre(res)["Pintor"]
        self.assertEqual((pintor.cantidad, pintor.confianza, pintor.estado), (None, None, "pendiente"))

    def test_la_confianza_del_vinculo_con_el_apu_se_traslada_a_sus_lineas(self):
        res = armar_lineas("biblioteca", [], BIB, confianza_apu="supuesta")
        self.assertTrue(all(l.confianza == "supuesta" for l in res.lineas))
        res = armar_lineas("biblioteca", [], BIB)
        self.assertTrue(all(l.confianza == "exacta" for l in res.lineas))
        # una línea exacta del pliego dentro de un APU solo probable queda como suposición (la menos confiable manda)
        res = armar_lineas("hibrido", [RequisitoRef("mano_obra", "Albañil", None, 1)], BIB, confianza_apu="supuesta")
        self.assertEqual(por_nombre(res)["Albañil"].confianza, "supuesta")

    def test_por_contexto_lo_que_sobra_en_el_apu_es_lo_que_pide_el_pliego(self):
        # APU de pintura: trae «Especialista» y «Pintura sintética»; el pliego pide «Pintor» y «Pintura al óleo» (y no «Lija»)
        apu = [LineaBib("mano_obra", "ESPECIALISTA", "Hr", D("0.5"), D("20")), LineaBib("mano_obra", "AYUDANTE", "Hr", D("0.5"), D("12")),
               LineaBib("material", "PINTURA SINTETICA", "L", D("0.15"), D("60")), LineaBib("material", "LIJA", "Pza", D("0.3"), D("2"))]
        req = [RequisitoRef("mano_obra", "Pintor", None, 4), RequisitoRef("mano_obra", "Ayudante", None, 4),
               RequisitoRef("material", "Pintura al óleo", None, 4)]
        res = armar_lineas("hibrido", req, apu, nombre_apu="PINTURA EXTERIOR")
        self.assertEqual(len(res.lineas), 4)  # nada de líneas duplicadas «pendientes»: el pintor ES el especialista
        l = por_nombre(res)
        self.assertEqual((l["ESPECIALISTA"].cantidad, l["ESPECIALISTA"].origen_dato, l["ESPECIALISTA"].requerido_por_pliego), (D("0.5"), "ambos", True))
        self.assertEqual(l["AYUDANTE"].confianza, "exacta")
        self.assertEqual(l["PINTURA SINTETICA"].confianza, "equivalente")  # sinónimo del rubro (óleo = sintética)
        self.assertEqual(l["ESPECIALISTA"].confianza, "supuesta")
        self.assertTrue(any("Pintor" in a and "ESPECIALISTA" in a for a in res.avisos))
        # lo que el APU trae y el pliego no pidió se queda como está
        self.assertEqual((l["LIJA"].origen_dato, l["LIJA"].requerido_por_pliego), ("biblioteca", False))

    def test_por_contexto_empareja_lo_que_sobra_si_hay_una_sola_opcion_parecida(self):
        apu = [LineaBib("material", "PINTURA ANTIOXIDO", "L", D("0.1"), D("70")), LineaBib("material", "LIJA", "Pza", D("0.3"), D("2"))]
        res = armar_lineas("hibrido", [RequisitoRef("material", "Pintura anticorrosiva", None, 2)], apu, nombre_apu="PINTURA DE BARANDA")
        self.assertEqual(len(res.lineas), 2)  # no se agrega una línea aparte: el antióxido ES la pintura anticorrosiva
        l = por_nombre(res)["PINTURA ANTIOXIDO"]
        self.assertEqual((l.confianza, l.requerido_por_pliego), ("supuesta", True))
        self.assertTrue(any("Por contexto" in a and "PINTURA DE BARANDA" in a for a in res.avisos))

    def test_por_contexto_no_empareja_cosas_que_no_se_parecen(self):
        apu = [LineaBib("material", "ARENA COMUN", "m3", D("0.1"), D("100"))]
        res = armar_lineas("hibrido", [RequisitoRef("material", "Yeso", None, 1)], apu)
        self.assertEqual(len(res.lineas), 2)  # «Yeso» no es «Arena»: se agrega aparte, pendiente
        self.assertEqual(por_nombre(res)["Yeso"].estado, "pendiente")

    def test_modo_invalido(self):
        with self.assertRaises(ValueError):
            armar_lineas("otro", REQ, BIB)

    def test_costo_exige_todo_completo(self):
        self.assertEqual(costo_unitario([]), (None, 0))


if __name__ == "__main__":
    unittest.main()
