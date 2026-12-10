"""Un .DDP hecho en PRESCOM con la fórmula del Formulario B-2 de Bolivia (la de los municipios: IVA sobre mano de obra + cargas,
herramientas sobre el total de mano de obra, utilidad sobre subtotal + gastos generales, IT sobre el parcial).

Su CFG cita líneas que vienen después (TOTAL MANO DE OBRA = E+F+O, con el IVA en la línea O): PRESCOM lo permite y solo prohíbe
lo recursivo. Se importa con el modelo «Bolivia – Formulario B-2» y los porcentajes del archivo, y cada precio coincide con el de PRESCOM.
"""
import os
import struct
import unittest
import zipfile
import io
from decimal import Decimal as D

from tests.test_proyecto_en_blanco import HAY, Base_

if HAY:
    from app.costos import calcular, obtener_predefinido
    from app.prescom import ddp
    from app.prescom.ddp import leer_ddp, leer_formula
    from app.prescom.formula import a_modelo, como_b2, es_estandar
    from app.services import archivos as arch

AQUI = os.path.join(os.path.dirname(__file__), "fixtures")
B2 = "cordones_aceras_b2.DDP"


def _leer(nombre):
    with open(os.path.join(AQUI, nombre), "rb") as f:
        return f.read()


def _cfg(nombre=B2):
    return ddp._abrir(_leer(nombre))[1]["CFG"][1]


def _con_base(cfg: bytes, letra: str, base: str) -> bytes:
    i = (ord(letra) - 65) * 73
    r = bytearray(cfg[i:i + 73])
    r[54:69] = base.encode("latin-1").ljust(15, b"\0")
    return cfg[:i] + bytes(r) + cfg[i + 73:]


@unittest.skipUnless(HAY, "faltan las dependencias del backend")
class FormulaTipoB2(Base_):
    def test_el_lector_acepta_citar_lineas_que_vienen_despues(self):
        f = {l["letra"]: l for l in leer_formula(_cfg())}
        self.assertEqual(f["G"]["base"], ["E", "F", "O"])        # TOTAL MANO DE OBRA suma el IVA, que es la línea O
        self.assertEqual((f["O"]["pct"], f["O"]["base"]), (14.94, ["E", "F"]))
        self.assertEqual((f["H"]["pct"], f["H"]["base"]), (5.0, ["G"]))
        self.assertEqual((f["M"]["pct"], f["M"]["base"]), (10.0, ["J", "L"]))

    def test_lo_recursivo_se_rechaza(self):
        with self.assertRaises(ValueError):
            leer_formula(_con_base(_cfg(), "F", "G"))          # F = G, y G = E+F+O

    def test_una_linea_que_no_existe_se_rechaza(self):
        with self.assertRaises(ValueError):
            leer_formula(_con_base(_cfg(), "F", "Z"))

    def test_se_reconoce_como_b2_y_no_como_la_estandar(self):
        f = leer_formula(_cfg())
        self.assertFalse(es_estandar(f))
        m = como_b2(a_modelo(f))
        self.assertEqual(m.codigo, "bolivia_b2")
        p = {x.codigo: str(x.porcentaje) for s in m.secciones for x in s.pasos}
        self.assertEqual(p, {"cargas_sociales": "55", "iva_mo": "14.94", "herramientas": "5", "gg": "10", "util": "10", "it": "3.09"})

    def test_el_traducido_y_el_b2_dan_lo_mismo_con_cualquier_porcentaje(self):
        f = leer_formula(_cfg())
        for k, nuevo in (("F", 61.5), ("O", 13), ("H", 6), ("L", 8), ("M", 7.5), ("P", 3)):
            g = [dict(l, pct=nuevo) if l["letra"] == k else dict(l) for l in f]
            traducido = a_modelo(g)
            b2 = como_b2(traducido)
            self.assertIsNotNone(b2, k)
            for a, b, c in ((D("0"), D("38"), D("0")), (D("1234.5678"), D("77.7"), D("301.333")), (D("10"), D("0"), D("5"))):
                self.assertEqual(calcular(traducido, a, b, c).precio, calcular(b2, a, b, c).precio, (k, a, b, c))

    def test_la_hoja_del_municipio_da_88_67(self):       # DEMOLICION DE MUROS: 2 h de peón a 19 Bs
        m = como_b2(a_modelo(leer_formula(_cfg())))
        self.assertEqual(calcular(m, D("0"), D("38"), D("0")).precio, D("88.67"))

    def test_otras_bases_ya_no_son_b2(self):
        f = leer_formula(_con_base(_cfg(), "H", "B"))        # herramientas sobre la mano de obra directa, no sobre el total
        self.assertIsNone(como_b2(a_modelo(f)))
        f = leer_formula(_cfg(B2))
        f = [dict(l, base=["E"] if l["letra"] == "O" else l["base"]) for l in f]     # IVA solo sobre la mano de obra directa
        self.assertIsNone(como_b2(a_modelo(f)))

    def test_la_estandar_de_fabrica_no_se_confunde_con_b2(self):
        self.assertIsNone(como_b2(a_modelo(leer_formula(_cfg("alcantarillado.DDP")))))

    def test_se_importa_con_el_modelo_b2_y_los_33_precios_coinciden(self):
        with self.S() as db:
            p, inf = arch.importar_ddp_con_informe(db, _leer(B2))
            self.assertEqual((inf["tipo"], inf["items"], inf["verificados"], inf["coincide"]), ("b2", 33, 33, True))
            self.assertEqual(p.modelo_costos["codigo"], "bolivia_b2")
            self.assertEqual(inf["decimales_lineas"], 2)
            self.assertEqual(p.modelo_costos["origen"]["clave"], "archivo:prescom")
            self.assertEqual(p.modelo_costos["origen"]["valores"]["iva_mo"]["porcentaje"], "14.94")
            self.assertEqual([a for a in p.alertas if a.codigo == "prescom_diferencia"], [])

    def test_las_otras_importaciones_siguen_igual(self):
        with self.S() as db:
            _, inf = arch.importar_ddp_con_informe(db, _leer("alcantarillado.DDP"))
            self.assertEqual((inf["tipo"], inf["verificados"], inf["items"]), ("estandar", 49, 49))
            _, inf = arch.importar_ddp_con_informe(db, _leer("embovedado_formula_propia.DDP"))
            self.assertEqual((inf["tipo"], inf["verificados"], inf["items"]), ("archivo", 8, 8))


if __name__ == "__main__":
    unittest.main()
