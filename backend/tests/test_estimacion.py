"""Estimación del modo automático y semáforo único de confianza."""
import unittest
from decimal import Decimal as D
from unittest import mock

from app.matching import Estimador, MuestraLinea, RecursoCat, RequisitoRef, armar_lineas, semaforo
from app.matching.estimacion import cargar, guardar, normalizar_unidad

from tests import test_bibliotecas_db as base

CAT = [
    RecursoCat(1, "mano_obra", "Albañil", "h", D("30")),
    RecursoCat(2, "mano_obra", "Peón", "h", D("20")),
    RecursoCat(3, "material", "Cemento portland", "kg", D("1.3")),
    RecursoCat(4, "equipo", "Mezcladora", "h", D("25")),
    RecursoCat(5, "material", "Arena común", "m3", None),  # sin precio de referencia
]
MUESTRAS = [
    MuestraLinea("mano_obra", 1, "h", D("0.6"), D("30"), "m2"),
    MuestraLinea("mano_obra", 1, "h", D("0.8"), D("30"), "m2"),
    MuestraLinea("mano_obra", 1, "h", D("1.0"), D("30"), "m2"),
    MuestraLinea("mano_obra", 1, "h", D("4.0"), D("30"), "m3"),
    MuestraLinea("mano_obra", 2, "h", D("1.0"), D("20"), "m2"),
    MuestraLinea("material", 3, "kg", D("17.5"), D("1.3"), "m2"),
    MuestraLinea("material", 5, "m3", D("0.03"), D("150"), "m2"),
    MuestraLinea("material", 5, "m3", D("0.05"), D("170"), "m2"),
    MuestraLinea("equipo", 4, "h", D("0.15"), D("25"), "m2"),
]


class TestSemaforo(unittest.TestCase):
    def test_traduce_las_dos_escalas(self):
        self.assertEqual([semaforo.de_clase(c) for c in ("exacta", "equivalente", "supuesta", "estimada", "por_defecto")],
                         ["verde", "verde", "amarillo", "naranja", "rojo"])
        self.assertEqual([semaforo.de_vinculo(c) for c in ("alta", "media", "baja")], ["verde", "amarillo", "naranja"])
        self.assertIsNone(semaforo.de_clase(None))

    def test_peor_ignora_los_vacios(self):
        self.assertEqual(semaforo.peor("verde", None, "naranja", "amarillo"), "naranja")
        self.assertEqual(semaforo.peor("verde", "rojo"), "rojo")
        self.assertIsNone(semaforo.peor(None, None))


class TestEstimador(unittest.TestCase):
    def setUp(self):
        self.e = Estimador(CAT, MUESTRAS)

    def test_cantidad_misma_unidad_es_estimada_con_rango(self):
        d = self.e.cantidad("mano_obra", "Albañil", 1, "h", "m2")
        self.assertEqual((d.valor, d.clase, d.minimo, d.maximo, d.n), (D("0.8"), "estimada", D("0.6"), D("1.0"), 3))
        self.assertIn("misma unidad", d.nota)

    def test_el_recurso_se_busca_por_nombre_si_no_hay_id(self):
        d = self.e.cantidad("mano_obra", "ALBAÑIL", None, "", "m2")  # sin id ni unidad: sale del catálogo y de la mano de obra en h
        self.assertEqual((d.valor, d.clase), (D("0.8"), "estimada"))

    def test_cantidad_con_otra_unidad_es_roja(self):
        d = self.e.cantidad("mano_obra", "Albañil", 1, "h", "m3")
        self.assertEqual(d.clase, "estimada")  # hay una muestra en m3
        d = self.e.cantidad("mano_obra", "Albañil", 1, "h", "ml")
        self.assertEqual((d.clase, d.n), ("por_defecto", 4))
        self.assertIn("otra unidad", d.nota)

    def test_recurso_desconocido_usa_el_tipo_y_es_rojo(self):
        d = self.e.cantidad("mano_obra", "Pintor", None, "h", "m2")
        self.assertEqual(d.clase, "por_defecto")
        self.assertIn("referencia general", d.nota)

    def test_sin_unidad_y_sin_catalogo_no_se_inventa(self):
        self.assertIsNone(self.e.cantidad("material", "Cerámica esmaltada", None, "", "m2"))

    def test_precio_propio_es_amarillo_y_del_tipo_es_rojo(self):
        d = self.e.precio("material", "Arena común", 5, "m3")
        self.assertEqual((d.valor, d.clase, d.n), (D("160"), "supuesta", 2))
        d = self.e.precio("mano_obra", "Pintor", None, "h")
        self.assertEqual((d.valor, d.clase), (D("25"), "por_defecto"))  # mediana de 30 y 20

    def test_biblioteca_vacia_no_estima(self):
        vacio = Estimador([], [])
        self.assertTrue(vacio.vacio)
        self.assertIsNone(vacio.cantidad("mano_obra", "Peón", None, "h", "m2"))
        self.assertIsNone(vacio.precio("mano_obra", "Peón", None, "h"))

    def test_unidades(self):
        self.assertEqual([normalizar_unidad(u) for u in ("Hr", "HORAS", "m²", " M3 ", "kg")], ["h", "h", "m2", "m3", "kg"])

    def test_serializacion(self):
        self.assertEqual(cargar(guardar({"cantidad": {"n": 2}})), {"cantidad": {"n": 2}})
        self.assertIsNone(guardar({}))
        self.assertEqual(cargar("no es json"), {})


class TestArmarLineasConEstimador(unittest.TestCase):
    def test_sin_estimador_queda_pendiente_como_siempre(self):
        r = armar_lineas("pliego", [RequisitoRef("mano_obra", "Pintor", None, 3)], None)
        self.assertEqual((r.lineas[0].cantidad, r.lineas[0].precio_unitario, r.lineas[0].estado), (None, None, "pendiente"))

    def test_con_estimador_completa_marca_y_avisa(self):
        r = armar_lineas("pliego", [RequisitoRef("mano_obra", "Pintor", None, 3)], None,
                         estimador=Estimador(CAT, MUESTRAS), unidad_item="m2")
        l = r.lineas[0]
        self.assertEqual((l.estado, l.confianza, l.unidad, l.origen_rendimiento), ("completo", "por_defecto", "Hr", "referencial"))
        self.assertEqual(set(l.estimacion), {"cantidad", "precio"})
        self.assertTrue(any("Pintor" in a and "estim" in a for a in r.avisos))

    def test_no_pisa_lo_que_ya_tiene_dato(self):
        r = armar_lineas("pliego", [RequisitoRef("mano_obra", "Albañil", None, 3)], None, catalogo=CAT,
                         estimador=Estimador(CAT, MUESTRAS), unidad_item="m2")
        l = r.lineas[0]
        self.assertEqual(l.precio_unitario, D("30"))  # del catálogo, no estimado
        self.assertEqual(set(l.estimacion), {"cantidad"})  # solo la cantidad se estimó
        self.assertEqual(l.confianza, "estimada")


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestModoAutomatico(base.TestBibliotecasYVinculacion):
    """Usa la misma biblioteca de la plantilla. Se sobrescriben las pruebas heredadas para que no se repitan."""

    def _pliego_item3(self):
        self._con_pliego(n3=[("mano_obra", "Albañil"), ("equipo", "Grúa torre")])

    def _salida_lineas(self, n):
        return {l.descripcion: l for l in self._salida(n).apu.lineas}

    def test_automatico_deja_precio_y_marca_cada_dato(self):
        self._pliego_item3()
        r = apu_automatico(self, estimar=True)
        self.assertEqual((r["fallidos"], r["errores"]), (0, []))
        it = self._salida(3)
        self.assertIsNotNone(it.precio_unitario)
        lineas = self._salida_lineas(3)
        self.assertEqual((lineas["Albañil"].semaforo, lineas["Albañil"].confianza), ("naranja", "estimada"))
        self.assertEqual(set(lineas["Albañil"].estimacion), {"cantidad"})  # el precio de Albañil sí estaba en el catálogo
        self.assertEqual((lineas["Grúa torre"].semaforo, lineas["Grúa torre"].unidad), ("rojo", "Hr"))
        self.assertEqual(set(lineas["Grúa torre"].estimacion), {"cantidad", "precio"})
        self.assertIn("rango", lineas["Grúa torre"].estimacion["cantidad"]["nota"])
        self.assertEqual((it.semaforo, it.apu.semaforo), ("rojo", "rojo"))  # la línea menos confiable manda
        self.assertTrue(any("Grúa torre" in a.mensaje for a in self.p.alertas if a.origen == "apu"))

    def test_sin_estimar_no_cambia_nada(self):
        self._pliego_item3()
        apu_automatico(self, estimar=False)
        self.assertIsNone(self._salida(3).precio_unitario)
        self.assertTrue(all(l.estimacion is None for l in self._salida(3).apu.lineas))

    def test_resumen_de_confianza_separa_el_monto_por_color(self):
        self._pliego_item3()
        apu_automatico(self, estimar=True)
        out = srv.a_proyecto_out(self.p)
        res = out.resumen_confianza
        self.assertEqual(res.items["rojo"], 1)
        self.assertEqual(res.items["sin_precio"] + sum(res.items[c] for c in semaforo.SEMAFOROS), out.total_items)
        total_rojo = D(self._salida(3).total)
        self.assertEqual(D(res.montos["rojo"]), total_rojo)
        self.assertEqual(sum(D(v) for v in res.montos.values()), D(out.total))

    def test_una_linea_pendiente_no_es_verde(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        apu_automatico(self, estimar=False)
        l = self._salida(3).apu.lineas[0]
        self.assertEqual((l.precio_unitario, l.cantidad, l.confianza, l.semaforo), ("30", None, "exacta", None))

    def test_lo_editado_no_se_pisa_y_conserva_la_otra_marca(self):
        self._pliego_item3()
        apu_automatico(self, estimar=True)
        grua = self._salida_lineas(3)["Grúa torre"]
        apu_srv.editar_linea(self.db, grua.id, {"cantidad": "0,2"})
        g = self._salida_lineas(3)["Grúa torre"]
        self.assertEqual((g.cantidad, g.origen_rendimiento, set(g.estimacion)), ("0.2", "manual", {"precio", "editado"}))
        self.assertEqual(g.semaforo, "rojo")  # el precio sigue siendo una estimación
        r = apu_automatico(self, estimar=True)  # volver a correr no rehace el ítem editado
        self.assertEqual(self._salida_lineas(3)["Grúa torre"].cantidad, "0.2")
        self.assertGreaterEqual(r["omitidos"], 1)
        apu_srv.editar_linea(self.db, g.id, {"precio_unitario": "40"}, aplicar_precio_a_recurso=False)
        g = self._salida_lineas(3)["Grúa torre"]
        self.assertEqual((g.semaforo, g.confianza, g.estimacion), ("verde", None, None))  # ya es todo de la persona

    def test_un_item_que_falla_no_rompe_el_lote(self):
        self._pliego_item3()
        original = apu_srv.vincular_item

        def falla_en_el_1(db, item, *a, **k):
            if item.numero == 1:
                raise RuntimeError("dato raro")
            return original(db, item, *a, **k)

        with mock.patch.object(apu_srv, "vincular_item", side_effect=falla_en_el_1):
            r = apu_automatico(self, estimar=True)
        self.assertEqual(r["fallidos"], 1)
        self.assertIn("Ítem 1", r["errores"][0])
        self.assertIsNotNone(self._salida(2).precio_unitario)  # los demás siguieron
        self.assertIsNotNone(self._salida(3).precio_unitario)

    def test_el_excel_trae_el_semaforo_y_la_hoja_de_supuestos(self):
        import io
        from openpyxl import load_workbook
        from app.exportadores.excel import exportar_xlsx
        self._pliego_item3()
        apu_automatico(self, estimar=True)
        libro = load_workbook(io.BytesIO(exportar_xlsx(srv.a_proyecto_out(self.p).model_dump(mode="json"))))
        self.assertIn("Supuestos", libro.sheetnames)
        filas = [[c.value for c in f] for f in libro["Supuestos"].iter_rows()]
        grua = [f for f in filas if f[2] == "Grúa torre"]
        self.assertEqual({f[3] for f in grua}, {"Cantidad", "Precio"})
        self.assertTrue(all(f[6] == "Sin respaldo: revisar" and "rango" in f[9] for f in grua))
        self.assertTrue(any(f[0] == "Sin respaldo: revisar" and f[1] == 1 for f in filas))  # resumen: 1 ítem rojo
        apu = [[c.value for c in f] for f in libro["Análisis de precios"].iter_rows()]
        self.assertIn("Estimado", {f[8] for f in apu if len(f) > 8})

    def test_el_cronograma_avisa_si_usa_horas_estimadas(self):
        from datetime import date
        from app.schemas import CronogramaIn
        from app.services.cronograma import calcular_cronograma
        self._pliego_item3()
        apu_automatico(self, estimar=True)
        out = calcular_cronograma(self.p, CronogramaIn(fecha_inicio=date(2026, 12, 1)))
        self.assertTrue(any("ESTIMADAS" in a for a in out.avisos))

    def test_sin_ninguna_base_no_se_inventa(self):
        otro = self.db.query(models.Biblioteca).all()
        for b in otro:
            self.db.delete(b)
        self.db.commit()
        self._pliego_item3()
        r = apu_automatico(self, estimar=True)
        self.assertIsNone(self._salida(3).precio_unitario)
        self.assertGreaterEqual(r["sin_precio"], 1)
        self.assertTrue(any("ninguna base" in a.mensaje for a in self.p.alertas if a.origen == "apu"))

    def test_automatico_completa_un_apu_ya_vinculado_sin_trabajo(self):
        """Corrió antes el método seguro (APU de la biblioteca con huecos); al pasar a automático se completa."""
        self._con_pliego(n2=[("material", "Cemento portland"), ("equipo", "Grúa torre")])
        apu_srv.vincular_automatico(self.db, self.p, "hibrido", estimar=False)
        self.assertIsNone(self._salida(2).precio_unitario)  # la grúa falta
        apu_automatico(self, estimar=True)
        it = self._salida(2)
        self.assertIsNotNone(it.precio_unitario)
        self.assertEqual(self._salida_lineas(2)["Grúa torre"].semaforo, "rojo")


def apu_automatico(caso, estimar):
    r = base.apu_srv.vincular_automatico(caso.db, caso.p, "hibrido", estimar=estimar)
    caso.db.refresh(caso.p)
    return r


if base.HAY_DEPS:
    from app.db import models  # noqa: E402
    from app.services import apu as apu_srv  # noqa: E402
    from app.services import proyectos as srv  # noqa: E402

    # no repetir las pruebas de la clase base en la subclase
    for _n in [n for n in dir(base.TestBibliotecasYVinculacion) if n.startswith("test_")]:
        if _n not in TestModoAutomatico.__dict__:
            setattr(TestModoAutomatico, _n, None)


if __name__ == "__main__":
    unittest.main()
