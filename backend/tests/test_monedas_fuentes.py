"""Monedas: conversión con Decimal, catálogo, importe en letras y los lectores de los bancos centrales (SIN internet).

Los textos de ejemplo salen de las páginas y la documentación reales que se leyeron al diseñar esto (BCB, BCRP, BCRA, PTAX y BCE).
La conexión de verdad se prueba en el servidor: aquí se comprueba que cada lector entiende el formato y que, si cambia, avisa en lugar de inventar.
"""
import json
import unittest
from datetime import date
from decimal import Decimal

from app.exportadores.letras import numero_a_letras
from app.monedas import catalogo, conversion, fuentes

D = Decimal

# Lo que muestra hoy la página pública del TCO del BCB (texto), y la misma con etiquetas HTML como llega por la red.
BCB_TEXTO = """TIPO DE CAMBIO OFICIAL DEL DÓLAR ESTADOUNIDENSE ### Última cotización Bs 11,91/$us
FECHA DE CORTE: VIERNES 11 DE DICIEMBRE DE 2026 VIGENCIA: DEL SÁBADO 12 DE DICIEMBRE DE 2026 AL LUNES 14 DE DICIEMBRE DE 2026
Tipos de cambio mediana ponderada por monto, montos transados y número de transacciones de las entidades bancarias con sus clientes."""
BCB_HTML = ("<html><body><h3>TIPO DE CAMBIO OFICIAL</h3><div class='x'><b>Bs 11,91</b>/$us</div><p>FECHA DE CORTE: <strong>VIERNES 11 DE DICIEMBRE DE 2026</strong>"
            " VIGENCIA: DEL S&Aacute;BADO 12 DE DICIEMBRE DE 2026 AL LUNES 14 DE DICIEMBRE DE 2026</p></body></html>")

BCRP_JSON = json.dumps({"config": {"title": "Tipo de cambio", "series": [{"name": "TC Interbancario (S/ por US$) - Venta", "dec": "3"}]},
                        "periods": [{"name": "09.Dec.26", "values": ["3.4410"]}, {"name": "10.Dec.26", "values": ["3.4500"]},
                                    {"name": "11.Dec.26", "values": ["n.d."]}]})
BCRA_JSON = json.dumps({"status": 200, "results": {"fecha": "2026-12-11", "detalle": [
    {"codigoMoneda": "ARS", "descripcion": "PESO", "tipoPase": 0.0007, "tipoCotizacion": 0.0},
    {"codigoMoneda": "USD", "descripcion": "DOLAR ESTADOUNIDENSE", "tipoPase": 1.0, "tipoCotizacion": 1400.0}]}})
PTAX_JSON = json.dumps({"value": [{"cotacaoCompra": 5.5990, "cotacaoVenda": 5.6000, "dataHoraCotacao": "2026-12-10 13:05:10.123"},
                                  {"cotacaoCompra": 5.6059, "cotacaoVenda": 5.6065, "dataHoraCotacao": "2026-12-11 13:07:33.000"}]})
BCE_XML = ("<?xml version='1.0' encoding='UTF-8'?><gesmes:Envelope><Cube><Cube time='2026-12-11'><Cube currency='USD' rate='1.1750'/>"
           "<Cube currency='JPY' rate='184.09'/><Cube currency='MXN' rate='21.5000'/></Cube></Cube></gesmes:Envelope>")


def _red(**respuestas):
    """Descargador falso: devuelve el texto de cada fuente, o lanza el error indicado. Se identifica la fuente por su URL."""
    por_url = {"bcb.gob.bo": "BCB", "bcrp.gob.pe": "BCRP", "bcra.gob.ar": "BCRA", "olinda.bcb.gov.br": "PTAX", "ecb.europa.eu": "BCE"}

    def descargar(url: str) -> str:
        clave = next(v for k, v in por_url.items() if k in url)
        r = respuestas[clave]
        if isinstance(r, Exception):
            raise r
        return r
    return descargar


TODO_BIEN = dict(BCB=BCB_TEXTO, BCRP=BCRP_JSON, BCRA=BCRA_JSON, PTAX=PTAX_JSON, BCE=BCE_XML)


class Conversion(unittest.TestCase):
    def test_ida_y_vuelta(self):
        self.assertEqual(conversion.bob_a_moneda("1191", "11.91", 2), D("100.00"))
        self.assertEqual(conversion.moneda_a_bob("100", "11,91"), D("1191.0000"))

    def test_redondeo_mitad_hacia_arriba_y_decimales_de_la_moneda(self):
        self.assertEqual(conversion.bob_a_moneda("1", "8", 2), D("0.13"))  # 0,125 -> 0,13
        self.assertEqual(conversion.redondear(D("2.5"), 0), D("3"))

    def test_acepta_coma_decimal_y_miles(self):
        self.assertEqual(conversion.a_decimal("1.234,56"), D("1234.56"))
        self.assertEqual(conversion.a_decimal(" 11,91 "), D("11.91"))
        self.assertEqual(conversion.a_decimal("11.91"), D("11.91"))

    def test_cambio_invalido(self):
        for malo in ("0", "-3", "abc", "NaN", "Infinity", "99999999", "0,00000001"):
            with self.assertRaises(ValueError, msg=malo):
                conversion.validar_tc(malo)

    def test_cambios_pequenos_validos_guarani(self):
        self.assertEqual(conversion.validar_tc("0,0015"), D("0.0015"))  # 1 guaraní ≈ 0,0015 Bs: no debe rechazarse

    def test_sin_perder_precision_si_no_se_pide_redondeo(self):
        self.assertEqual(conversion.bob_a_moneda("10", "3"), D(10) / D(3))


class Catalogo(unittest.TestCase):
    def test_monedas_pedidas(self):
        codigos = {m.codigo for m in catalogo.CATALOGO}
        self.assertTrue({"BOB", "USD", "EUR", "PEN", "CLP", "ARS", "BRL", "COP", "MXN", "PYG", "VES"} <= codigos)

    def test_decimales(self):
        self.assertEqual(catalogo.obtener("CLP").decimales, 0)
        self.assertEqual(catalogo.obtener("usd").decimales, 2)

    def test_moneda_desconocida(self):
        with self.assertRaises(ValueError):
            catalogo.obtener("XXX")
        self.assertEqual(catalogo.obtener(None).codigo, "BOB")

    def test_importe_en_letras_en_otra_moneda(self):
        self.assertEqual(numero_a_letras(12.5), "Doce 50/100 Bolivianos")  # sin cambios para los formularios actuales
        self.assertEqual(numero_a_letras(12.5, "USD"), "Doce 50/100 Dólares Americanos")
        self.assertEqual(numero_a_letras(1234.05, "PEN"), "Mil doscientos treinta y cuatro 05/100 Soles")


class LectorBcb(unittest.TestCase):
    def test_texto_y_html(self):
        for crudo in (BCB_TEXTO, BCB_HTML):
            d = fuentes.parsear_bcb_tco(crudo)
            self.assertEqual(d.valor, D("11.91"))
            self.assertEqual(d.fecha, date(2026, 12, 11))
            self.assertIn("12/12/2026 al 14/12/2026", d.detalle)

    def test_formato_cambiado_avisa(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcb_tco("<html>Mantenimiento</html>")

    def test_valor_fuera_de_lo_esperado_no_se_usa(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcb_tco(BCB_TEXTO.replace("11,91", "0,50"))

    def test_sin_fecha_avisa(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcb_tco("Bs 11,91/$us")


class LectoresDeOtrosBancos(unittest.TestCase):
    def test_bcrp_toma_el_ultimo_dia_con_dato(self):
        d = fuentes.parsear_bcrp(BCRP_JSON)
        self.assertEqual((d.valor, d.fecha), (D("3.4500"), date(2026, 12, 10)))

    def test_bcrp_meses_en_espanol_y_bom(self):
        crudo = "\ufeff" + json.dumps({"periods": [{"name": "10.Dic.26", "values": ["3.45"]}]})
        self.assertEqual(fuentes.parsear_bcrp(crudo).fecha, date(2026, 12, 10))

    def test_bcrp_sin_datos(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcrp(json.dumps({"periods": [{"name": "11.Dec.26", "values": ["n.d."]}]}))

    def test_bcra(self):
        d = fuentes.parsear_bcra(BCRA_JSON)
        self.assertEqual((d.valor, d.fecha), (D("1400.0"), date(2026, 12, 11)))

    def test_bcra_sin_cotizaciones_o_sin_dolar(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcra(json.dumps({"status": 200, "results": {"fecha": None, "detalle": []}}))
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bcra(json.dumps({"results": {"fecha": "2026-12-11", "detalle": [{"codigoMoneda": "EUR", "tipoCotizacion": 1500}]}}))

    def test_ptax_toma_el_ultimo_boletin_por_fecha(self):
        d = fuentes.parsear_ptax(PTAX_JSON)
        self.assertEqual((d.valor, d.fecha), (D("5.6065"), date(2026, 12, 11)))

    def test_ptax_vacio_fin_de_semana(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_ptax(json.dumps({"value": []}))

    def test_bce(self):
        fecha, tabla = fuentes.parsear_bce(BCE_XML)
        self.assertEqual(fecha, date(2026, 12, 11))
        self.assertEqual((tabla["USD"], tabla["MXN"]), (D("1.1750"), D("21.5000")))

    def test_bce_formato_raro(self):
        with self.assertRaises(fuentes.ErrorFuente):
            fuentes.parsear_bce("<html>no es xml del BCE</html>")


class TodasLasFuentes(unittest.TestCase):
    HOY = date(2026, 12, 12)

    def _por_moneda(self, cotizaciones):
        return {c.moneda: c for c in cotizaciones}

    def test_calculo_en_cruz_por_el_dolar(self):
        cots, errores = fuentes.obtener_todas(_red(**TODO_BIEN), self.HOY)
        self.assertEqual(errores, {})
        c = self._por_moneda(cots)
        self.assertEqual(set(c), {"USD", "PEN", "ARS", "BRL", "EUR", "MXN"})
        self.assertEqual((c["USD"].bob_por_unidad, c["USD"].tipo, c["USD"].fuente), (D("11.91"), "oficial", "BCB"))
        self.assertEqual(c["PEN"].bob_por_unidad, conversion.redondear(D("11.91") / D("3.45"), 10))
        self.assertEqual(c["ARS"].bob_por_unidad, conversion.redondear(D("11.91") / D("1400"), 10))
        self.assertEqual(c["BRL"].bob_por_unidad, conversion.redondear(D("11.91") / D("5.6065"), 10))
        self.assertEqual(c["EUR"].bob_por_unidad, conversion.redondear(D("11.91") * D("1.1750"), 10))
        self.assertEqual(c["MXN"].bob_por_unidad, conversion.redondear(D("11.91") * D("1.1750") / D("21.5"), 10))
        for m in ("PEN", "ARS", "BRL", "EUR", "MXN"):
            self.assertEqual(c[m].tipo, "cruzado")
            self.assertIn("Cálculo cruzado", c[m].detalle)
        self.assertEqual(c["PEN"].fuente, "BCB+BCRP")
        self.assertEqual(c["PEN"].fecha, date(2026, 12, 10))  # la fecha del dato de ESE banco central

    def test_una_fuente_caida_no_afecta_a_las_demas(self):
        cots, errores = fuentes.obtener_todas(_red(**{**TODO_BIEN, "BCRP": fuentes.ErrorFuente("No se pudo conectar con bcrp")}), self.HOY)
        self.assertEqual(list(errores), ["BCRP"])
        self.assertEqual(set(self._por_moneda(cots)), {"USD", "ARS", "BRL", "EUR", "MXN"})

    def test_formato_roto_se_informa_y_no_se_inventa(self):
        cots, errores = fuentes.obtener_todas(_red(**{**TODO_BIEN, "BCRA": "<html>502</html>"}), self.HOY)
        self.assertIn("BCRA", errores)
        self.assertNotIn("ARS", self._por_moneda(cots))

    def test_sin_el_bcb_y_sin_respaldo_no_se_calcula_nada(self):
        cots, errores = fuentes.obtener_todas(_red(**{**TODO_BIEN, "BCB": fuentes.ErrorFuente("caído")}), self.HOY)
        self.assertEqual(cots, [])
        self.assertIn("BCB", errores)
        self.assertIn("cruzadas", errores)

    def test_sin_el_bcb_se_usa_el_ultimo_dolar_guardado_y_se_avisa(self):
        respaldo = fuentes.Dato(D("11.80"), date(2026, 12, 9), "")
        cots, errores = fuentes.obtener_todas(_red(**{**TODO_BIEN, "BCB": fuentes.ErrorFuente("caído")}), self.HOY, respaldo)
        c = self._por_moneda(cots)
        self.assertNotIn("USD", c)  # el dólar viejo no se vuelve a guardar como si fuera nuevo
        self.assertEqual(c["PEN"].bob_por_unidad, conversion.redondear(D("11.80") / D("3.45"), 10))
        self.assertIn("09/12/2026", c["PEN"].detalle)
        self.assertIn("BCB", errores)


if __name__ == "__main__":
    unittest.main()


class ContextoSslTest(unittest.TestCase):
    def _con(self, **env):
        import os
        from unittest import mock
        base = {"RINOCOST_CA_BUNDLE": "", "RINOCOST_SSL_SIN_VERIFICAR": ""}
        with mock.patch.dict(os.environ, {**base, **env}):
            return fuentes._contexto_ssl("www.bcb.gob.bo")

    def test_por_defecto_verifica(self):
        import ssl
        c = self._con()
        self.assertEqual(c.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(c.check_hostname)

    def test_solo_el_sitio_nombrado_se_deja_sin_verificar(self):
        import ssl
        self.assertEqual(self._con(RINOCOST_SSL_SIN_VERIFICAR="www.bcb.gob.bo").verify_mode, ssl.CERT_NONE)
        self.assertEqual(self._con(RINOCOST_SSL_SIN_VERIFICAR="otro.sitio.com").verify_mode, ssl.CERT_REQUIRED)

    def test_acepta_el_sitio_pegado_como_enlace_o_como_dominio_padre(self):
        import ssl
        for valor in ("[www.bcb.gob.bo](https://www.bcb.gob.bo)", "https://www.bcb.gob.bo/x", "bcb.gob.bo", "WWW.BCB.GOB.BO"):
            self.assertEqual(self._con(RINOCOST_SSL_SIN_VERIFICAR=valor).verify_mode, ssl.CERT_NONE, valor)
        self.assertEqual(self._con(RINOCOST_SSL_SIN_VERIFICAR="[otro.com](https://otro.com)").verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(self._con(RINOCOST_SSL_SIN_VERIFICAR="gob.bo.falso.com").verify_mode, ssl.CERT_REQUIRED)
