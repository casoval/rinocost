"""Importar de PRESCOM «tal como está»: la fórmula de cálculo sale del propio archivo (CFG) y cada precio se comprueba.

Con dos presupuestos reales (tests/fixtures) y con versiones de ellos a las que se les cambió la fórmula de verdad dentro del
.DDP (bases y porcentajes del CFG, y los precios guardados recalculados con una implementación independiente en este archivo).
"""
import copy
import io
import os
import struct
import unittest
import zipfile
from decimal import Decimal

from tests.test_proyecto_en_blanco import HAY, Base_

if HAY:
    from app.prescom.ddp import leer_ddp, leer_formula
    from app.prescom.formula import a_modelo, es_estandar
    from app.services import archivos as srv
    from app.db.models import Proyecto

AQUI = os.path.join(os.path.dirname(__file__), "fixtures")
EMBOVEDADO, ALCANTARILLADO = "embovedado.DDP", "alcantarillado.DDP"
PROPIA = "embovedado_formula_propia.DDP"   # hecho en PRESCOM: sin beneficios sociales, IVA 13 % y IT 3 % sobre SUBTOTAL, líneas vacías, a centavos
# Suma de las líneas con el precio de PRESCOM: sin redondear cada línea y como la app (cada línea a centavos).
# OJO: el .DDP no guarda el total, así que no se sabe cuál de las dos convenciones muestra PRESCOM; lo comprobado es cada precio.
TOTALES = {EMBOVEDADO: (Decimal("57848.08"), Decimal("57848.08")), ALCANTARILLADO: (Decimal("469234.80"), Decimal("469234.79"))}


def _leer(nombre):
    with open(os.path.join(AQUI, nombre), "rb") as f:
        return f.read()


# ---- Referencia independiente: evalúa la fórmula del CFG y fabrica .DDP con otra fórmula ----------------------------------
def _precio(formula, directos):
    v = {}
    for l in formula:
        if l["base"] is None:
            v[l["letra"]] = Decimal(str(directos[l["tipo"]]))
        else:
            b = sum((v[x] for x in l["base"]), Decimal(0))
            v[l["letra"]] = b if l["pct"] is None else b * Decimal(str(l["pct"])) / 100
    return v[formula[-1]["letra"]].quantize(Decimal("0.01"))


def _directos(item, insumos):
    s = {"material": Decimal(0), "mano_obra": Decimal(0), "equipo": Decimal(0)}
    for a in item["apu"]:
        x = insumos[a["insumo_id"]]
        s[x["tipo"]] += Decimal(str(a["rendimiento"])) * Decimal(str(x["precio"]))
    return s


def _ddp_con_formula(src: bytes, cambios: dict) -> bytes:
    """Devuelve un .DDP igual al original pero con otra fórmula en el CFG y los precios de los ítems recalculados con ella
    (como los habría guardado PRESCOM). cambios: {letra: {"base": [...], "pct": n}}."""
    d = leer_ddp(src)
    formula = copy.deepcopy(d["formula"])
    for l in formula:
        l.update(cambios.get(l["letra"], {}))
    insumos = {x["id"]: x for x in d["insumos"]}
    precios = [float(_precio(formula, _directos(it, insumos))) for it in d["items"]]
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src)) as z, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as out:
        for info in z.infolist():
            datos, ext = z.read(info), info.filename.rsplit(".", 1)[-1].upper()
            if ext == "CFG":
                reg = [bytearray(datos[i:i + 73]) for i in range(0, len(datos), 73)]
                for l, r in zip(formula, reg):
                    if l["base"] is not None:
                        r[54:69] = "+".join(l["base"]).encode().ljust(15, b" ")
                    if l["pct"] is not None:
                        struct.pack_into("<f", r, 50, l["pct"])
                datos = b"".join(bytes(r) for r in reg)
            elif ext == "PRE":
                reg = [bytearray(datos[i:i + 460]) for i in range(0, len(datos), 460)]
                for r, p in zip(reg, precios):
                    struct.pack_into("<d", r, 108, p)
                datos = b"".join(bytes(r) for r in reg)
            out.writestr(info, datos)
    return salida.getvalue()


def _ddp_con_precio(src: bytes, numero: int, precio: float) -> bytes:
    """El mismo .DDP con el precio guardado de un ítem cambiado (el ítem `numero`, desde 1)."""
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src)) as z, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as out:
        for info in z.infolist():
            datos = z.read(info)
            if info.filename.upper().endswith(".PRE"):
                reg = bytearray(datos)
                struct.pack_into("<d", reg, 460 * (numero - 1) + 108, precio)
                datos = bytes(reg)
            out.writestr(info, datos)
    return salida.getvalue()


def _ddp_con_cfg_ilegible(src: bytes) -> bytes:
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src)) as z, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as out:
        for info in z.infolist():
            datos = z.read(info)
            if info.filename.upper().endswith(".CFG"):
                reg = bytearray(datos)
                reg[73 * 5 + 54:73 * 5 + 69] = b"B*X".ljust(15, b" ")   # línea F: una base que no es una suma de letras
                datos = bytes(reg)
            out.writestr(info, datos)
    return salida.getvalue()


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestFormulaPrescom(Base_):
    def _importar(self, contenido):
        with self.S() as db:
            p, informe = srv.importar_ddp_con_informe(db, contenido)
            db.refresh(p)
            items = [i for m in p.modulos for i in m.items]
            return p.modelo_costos, informe, [(i.numero, i.modo_precio, i.apu_id, i.precio_unitario, i.cantidad) for i in items], \
                [(a.codigo, a.nivel, a.item_numero) for a in p.alertas]

    # ---- los dos presupuestos reales: fórmula estándar ----
    def test_la_formula_se_lee_del_archivo(self):
        for nombre in (EMBOVEDADO, ALCANTARILLADO):
            d = leer_ddp(_leer(nombre))
            self.assertEqual(len(d["formula"]), 17)
            self.assertTrue(es_estandar(d["formula"]))
            self.assertEqual([l["base"] for l in d["formula"] if l["letra"] in "GIJNQ"],
                             [["B", "E", "F"], ["C", "H"], ["D", "G", "I"], ["J", "K", "L", "M"], ["N", "O", "P"]])

    def test_importa_igual_que_prescom(self):
        for nombre, total in TOTALES.items():   # total = (sin redondear, como la app)
            d = leer_ddp(_leer(nombre))
            modelo, informe, items, alertas = self._importar(_leer(nombre))
            self.assertEqual(modelo["codigo"], "prescom")
            self.assertEqual((informe["tipo"], informe["coincide"], informe["diferencias"]), ("estandar", True, []))
            self.assertEqual(informe["verificados"], informe["items"], len(d["items"]))
            self.assertEqual((Decimal(informe["total_sin_redondear"]), Decimal(informe["total"])), total)
            for (num, modo, apu_id, precio, _), original in zip(items, d["items"]):   # cada precio igual al de PRESCOM
                self.assertEqual((modo, Decimal(str(precio)).quantize(Decimal("0.01"))),
                                 ("apu", Decimal(str(round(original["precio_unitario"], 2))).quantize(Decimal("0.01"))))
                self.assertIsNotNone(apu_id)
            self.assertIn(("prescom_comprobacion", "info", None), alertas)

    def test_lo_importado_se_puede_exportar_de_vuelta(self):
        with self.S() as db:
            p = srv.importar_ddp(db, _leer(EMBOVEDADO))
            datos, avisos = srv.exportar_ddp(p)
        self.assertEqual(leer_ddp(datos)["porcentajes"], leer_ddp(_leer(EMBOVEDADO))["porcentajes"])
        self.assertEqual(avisos, [])

    # ---- otra fórmula, hecha dentro del propio .DDP ----
    CAMBIOS = {"O": {"base": ["G"]},                 # el IVA sobre la mano de obra, no sobre el parcial
               "P": {"base": ["N", "O"]},            # el IT sobre el parcial más el IVA
               "M": {"base": ["J", "L"]},            # la utilidad sobre el subtotal más gastos generales
               "E": {"pct": 3.0}}                    # mano de obra indirecta del 3 %

    def test_otra_formula_da_lo_mismo_que_prescom(self):
        original = _leer(ALCANTARILLADO)
        otro = _ddp_con_formula(original, self.CAMBIOS)
        d = leer_ddp(otro)
        self.assertFalse(es_estandar(d["formula"]))
        modelo, informe, items, alertas = self._importar(otro)
        self.assertEqual((modelo["codigo"], informe["tipo"]), ("prescom_archivo", "archivo"))
        self.assertTrue(informe["coincide"], informe)
        self.assertEqual((informe["verificados"], informe["diferencias"]), (49, []))
        esperado = sum(Decimal(str(i["cantidad"])) * Decimal(str(round(i["precio_unitario"], 2))) for i in d["items"])
        self.assertEqual(Decimal(informe["total_sin_redondear"]), esperado.quantize(Decimal("0.01")))   # con los precios de ESE archivo
        self.assertNotEqual(Decimal(informe["total_sin_redondear"]), TOTALES[ALCANTARILLADO][0])      # y no con la fórmula estándar
        for (_, modo, apu_id, precio, _), it in zip(items, d["items"]):
            self.assertEqual((modo, Decimal(str(precio)).quantize(Decimal("0.01"))),
                             ("apu", Decimal(str(round(it["precio_unitario"], 2))).quantize(Decimal("0.01"))))
            self.assertIsNotNone(apu_id)                                     # conserva el análisis de precios
        self.assertIn(("prescom_comprobacion", "info", None), alertas)

    def test_el_modelo_de_otra_formula_se_puede_editar_y_cada_concepto_dice_su_base(self):
        modelo = a_modelo(leer_ddp(_ddp_con_formula(_leer(EMBOVEDADO), self.CAMBIOS))["formula"])
        iva = modelo.paso("p_O")
        self.assertEqual(Decimal(iva.porcentaje), Decimal("14.94"))
        self.assertIn("TOTAL MANO DE OBRA", iva.ayuda)
        self.assertEqual(len([s for s in modelo.secciones if s.tipo_recurso]), 3)

    # ---- fórmulas que no se pueden reproducir: nunca un precio distinto ----
    def test_formula_que_no_se_puede_expresar_se_calcula_igual_en_rino_y_se_avisa(self):
        raro = _ddp_con_formula(_leer(EMBOVEDADO), {"Q": {"base": ["N", "O"]}})   # TOTAL ITEM sin el IT
        d = leer_ddp(raro)
        with self.assertRaises(ValueError):
            a_modelo(d["formula"])
        modelo, informe, items, alertas = self._importar(raro)
        self.assertEqual(informe["tipo"], "respaldo")
        self.assertFalse(informe["coincide"])
        self.assertEqual(informe["diferencias"], [n for n, *_ in items])           # todos difieren de PRESCOM…
        for (num, modo, apu_id, precio, _), it in zip(items, d["items"]):
            self.assertEqual(modo, "apu")                                           # …pero RinoCost los calcula y conserva el APU
            self.assertIsNotNone(apu_id)
            self.assertNotEqual(Decimal(str(precio)), Decimal(str(round(it["precio_unitario"], 2))))   # vale el cálculo de RinoCost
        esperado = sum((Decimal(str(i["cantidad"])) * Decimal(str(round(i["precio_unitario"], 2)))).quantize(Decimal("0.01")) for i in d["items"])
        self.assertEqual(Decimal(informe["total_prescom"]), esperado)              # el de PRESCOM queda como referencia
        self.assertNotEqual(Decimal(informe["total"]), Decimal(informe["total_prescom"]))
        self.assertEqual(len([a for a in alertas if a[0] == "prescom_diferencia"]), len(items))
        self.assertIn(("prescom_comprobacion", "advertencia", None), alertas)
        self.assertIn("vale el cálculo de RinoCost", informe["mensaje"])

    def test_cfg_ilegible_no_inventa_una_formula(self):
        ilegible = _ddp_con_cfg_ilegible(_leer(EMBOVEDADO))
        d = leer_ddp(ilegible)
        self.assertIsNone(d["formula"])
        self.assertIn("no se entiende", d["formula_error"])
        with self.assertRaises(ValueError):
            leer_formula(b"abc")
        modelo, informe, items, alertas = self._importar(ilegible)
        self.assertEqual(informe["tipo"], "respaldo")
        self.assertEqual(informe["diferencias"], [])                                           # los precios se comprobaron igual
        self.assertIn(("prescom_comprobacion", "advertencia", None), alertas)

    # ---- un archivo hecho en PRESCOM con otra fórmula y a centavos (no fabricado: tests/fixtures) ----
    def test_la_linea_vacia_que_otra_cita_repite_la_anterior(self):
        from app.prescom.formula import resolver_vacias
        formula = leer_ddp(_leer(PROPIA))["formula"]
        por = {l["letra"]: l for l in resolver_vacias(formula)}
        self.assertEqual((por["E"]["pct"], por["E"]["base"], por["E"]["repite"]), (5.0, ["B"], "D"))   # E repite Herramientas
        self.assertTrue(por["F"].get("vacia") and por["P"].get("vacia"))                              # F y P nadie las cita: siguen vacías

    def test_los_decimales_del_proyecto_se_leen_del_archivo(self):
        self.assertEqual(leer_ddp(_leer(PROPIA))["decimales"], {"rendimiento": 2, "precio": 2, "importe": 2})
        self.assertEqual(leer_ddp(_leer(EMBOVEDADO))["decimales"], {"rendimiento": 4, "precio": 3, "importe": 4})

    def test_formula_propia_de_prescom_da_cada_precio_al_centavo(self):
        d = leer_ddp(_leer(PROPIA))
        modelo, informe, items, alertas = self._importar(_leer(PROPIA))
        self.assertEqual((modelo["codigo"], informe["tipo"], modelo["decimales_lineas"]), ("prescom_archivo", "archivo", 2))
        self.assertEqual((informe["verificados"], informe["items"], informe["diferencias"], informe["coincide"]), (8, 8, [], True))
        for (_, modo, apu_id, precio, _), it in zip(items, d["items"]):
            self.assertEqual((modo, Decimal(str(precio))), ("apu", Decimal(str(round(it["precio_unitario"], 2)))))
            self.assertIsNotNone(apu_id)                                      # y conserva el análisis de precios
        precios = {n: p for n, _, _, p, _ in items}
        self.assertEqual(Decimal(str(precios[2])), Decimal("7.29"))           # el ítem que sin redondear a centavos daba 7,30
        pasos = {p["codigo"]: p for s in modelo["secciones"] for p in s["pasos"]}
        self.assertEqual(sorted(pasos), ["p_D", "p_E", "p_K", "p_L", "p_N", "p_O"])
        self.assertIn("repite aquí el valor de «Herramientas Menores»", pasos["p_E"]["ayuda"])

    def test_sin_redondear_a_centavos_el_item_2_no_coincide(self):
        """Documenta por qué existe `decimales_lineas`: 0,03 × 15,4 = 0,462 y PRESCOM trabaja con 0,46."""
        from app.costos import calcular
        from types import SimpleNamespace
        from app.matching import costos_directos
        d = leer_ddp(_leer(PROPIA))
        ins = {x["id"]: x for x in d["insumos"]}
        lineas = [SimpleNamespace(tipo=ins[a["insumo_id"]]["tipo"], cantidad=Decimal(str(a["rendimiento"])),
                                  precio_unitario=Decimal(str(ins[a["insumo_id"]]["precio"]))) for a in d["items"][1]["apu"]]
        modelo = a_modelo(d["formula"])
        precio = lambda dec: calcular(modelo, *[costos_directos(lineas, dec)[t] for t in ("material", "mano_obra", "equipo")]).precio
        self.assertEqual((precio(None), precio(2)), (Decimal("7.30"), Decimal("7.29")))

    def test_un_centavo_de_diferencia_se_avisa_pero_vale_el_calculo_de_rino(self):
        cambiado = _ddp_con_precio(_leer(PROPIA), 3, 37.83)                   # PRESCOM diría 37,83; RinoCost calcula 37,82
        modelo, informe, items, alertas = self._importar(cambiado)
        self.assertEqual((informe["diferencias"], informe["verificados"], informe["coincide"]), ([3], 7, False))
        self.assertEqual((items[2][1], Decimal(str(items[2][3]))), ("apu", Decimal("37.82")))   # RinoCost manda, y conserva el APU
        self.assertIsNotNone(items[2][2])
        self.assertIn(("prescom_diferencia", "advertencia", 3), alertas)

    def test_un_apu_incompleto_no_se_rellena_con_el_precio_de_prescom(self):
        # un ítem sin líneas de APU pero con precio en PRESCOM: RinoCost no inventa el precio, lo avisa
        from unittest import mock
        sin_apu = copy.deepcopy(leer_ddp(_leer(PROPIA)))
        sin_apu["items"][0]["apu"] = []
        with self.S() as db, mock.patch.object(srv, "leer_ddp", return_value=sin_apu):
            p, informe = srv.importar_ddp_con_informe(db, b"")
            db.refresh(p)
            item = [i for m in p.modulos for i in m.items][0]
            self.assertEqual((informe["diferencias"], item.precio_unitario), ([1], None))   # sin precio, no el de PRESCOM
            self.assertTrue(any(a.codigo == "prescom_diferencia" and a.item_numero == 1 and "incompleto" in a.mensaje for a in p.alertas))

    # ---- por la API ----
    def test_abrir_ddp_por_la_api_devuelve_la_comprobacion(self):
        r = self.c.post("/archivos/abrir", files={"archivo": ("a.DDP", _leer(EMBOVEDADO))})
        self.assertEqual(r.status_code, 201, r.text)
        cuerpo = r.json()
        self.assertTrue(cuerpo["informe"]["coincide"])
        self.assertIn("8 de 8 coinciden", cuerpo["informe"]["mensaje"])
        self.assertNotIn("igual al de PRESCOM", cuerpo["informe"]["mensaje"])
        pr = self.c.get(f"/proyectos/{cuerpo['id']}").json()
        self.assertEqual(pr["modelo_costos"]["codigo"], "prescom")
        self.assertTrue(any(a["codigo"] == "prescom_comprobacion" for a in pr["alertas"]))


if __name__ == "__main__":
    unittest.main()
