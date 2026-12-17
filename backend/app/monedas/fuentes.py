"""Lectura de las cotizaciones que publican los bancos centrales.

Solo el BCB (Bolivia) publica bolivianos, y solo contra el DÓLAR. Para las demás monedas se toma lo que publica el banco central de
ese país (o el BCE) contra el dólar y se calcula en cruz:   Bs por unidad = (Bs por USD) ÷ (unidades por USD).
Eso se marca como «cruzado» (no es una cotización oficial de ese par) y se guarda cómo se calculó.

Cada fuente tiene dos partes: un `parsear_*` PURO (texto -> dato; se prueba sin internet) y la descarga (`descargar_texto`, que las pruebas
reemplazan). Si una fuente falla o cambia de formato se informa y las demás siguen: nunca se inventa ni se rellena en silencio.

Fuentes (verificadas leyendo sus páginas y documentación; la conexión real se prueba en el servidor):
  BCB (Bolivia)    página pública del TCO         https://www.bcb.gob.bo/bcb_tco_publico_ultima_cotizacion.php   (HTML: sin API oficial)
  BCRP (Perú)      API abierta, serie PD04638PD   tipo de cambio interbancario (venta), S/ por US$
  BCRA (Argentina) API abierta, sin token          cotización oficial, $ por US$
  BCB Brasil       API abierta (Olinda, PTAX)      R$ por US$ (venta, último boletín)
  BCE (Eurozona)   XML diario                      USD, MXN y otras por 1 euro
"""
import html
import json
import logging
import os
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Optional

from .conversion import a_decimal, redondear, validar_tc

URL_BCB = "https://www.bcb.gob.bo/bcb_tco_publico_ultima_cotizacion.php"
URL_BCRP = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PD04638PD/json/{ini}/{fin}/ing"
URL_BCRA = "https://api.bcra.gob.ar/estadisticascambiarias/v1.0/Cotizaciones"
URL_PTAX = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
            "?@dataInicial='{ini}'&@dataFinalCotacao='{fin}'&$top=100&$orderby=dataHoraCotacao%20desc&$format=json")
URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

# Monedas del catálogo que la app sabe obtener sola. El resto (CLP, PYG, COP, VES) por ahora solo se escribe a mano.
AUTOMATICAS = ("USD", "PEN", "ARS", "BRL", "EUR", "MXN")


class ErrorFuente(Exception):
    """Una fuente no respondió o cambió de formato. El mensaje se muestra a la persona."""


@dataclass(frozen=True)
class Dato:
    """Un valor tal como lo publicó la fuente."""
    valor: Decimal
    fecha: date
    detalle: str = ""


@dataclass(frozen=True)
class Cotizacion:
    """Bolivianos por 1 unidad de `moneda`, listo para guardar."""
    moneda: str
    bob_por_unidad: Decimal
    fecha: date
    fuente: str
    tipo: str  # oficial | cruzado
    detalle: str


# ------------------------------------------------------------------------------------------------ descarga
log = logging.getLogger(__name__)


def _nombre_de_sitio(texto: str) -> str:
    """Deja solo el nombre del sitio, aunque lo hayan pegado como enlace: «[www.x.bo](https://www.x.bo)», «https://www.x.bo/a» o «www.x.bo»."""
    t = texto.strip().lower()
    m = re.match(r"^\[([^\]]*)\]\(", t)
    if m:
        t = m.group(1)
    t = re.sub(r"^[a-z]+://", "", t)
    return re.split(r"[/:?#\s\])]", t, maxsplit=1)[0].strip("[]() ")


def _contexto_ssl(host: str) -> ssl.SSLContext:
    """Contexto SSL para descargar. Por defecto verifica el certificado con las autoridades del sistema.
    - RINOCOST_CA_BUNDLE=ruta\\archivo.pem  añade autoridades de confianza (la raíz que falta o la de un proxy/antivirus de la empresa). RECOMENDADO.
    - RINOCOST_SSL_SIN_VERIFICAR=www.bcb.gob.bo  (lista separada por comas) NO verifica el certificado de ESOS sitios. Último recurso: solo para
      páginas públicas de cotizaciones, y quien esté en la red puede falsear el dato. Queda un aviso en el registro."""
    ctx = ssl.create_default_context()
    ruta = os.environ.get("RINOCOST_CA_BUNDLE", "").strip()
    if ruta:
        ctx.load_verify_locations(cafile=ruta)
    sin_verificar = {_nombre_de_sitio(h) for h in os.environ.get("RINOCOST_SSL_SIN_VERIFICAR", "").split(",") if h.strip()}
    sin_verificar.discard("")
    if any(host.lower() == h or host.lower().endswith("." + h) for h in sin_verificar):
        log.warning("Cotizaciones: se descarga de %s SIN verificar el certificado (RINOCOST_SSL_SIN_VERIFICAR).", host)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _motivo_de_red(e: BaseException) -> str:
    """Por qué falló la conexión, en palabras (para que se pueda corregir: certificado, DNS, tiempo agotado, bloqueo...)."""
    causa = getattr(e, "reason", e)
    if isinstance(causa, ssl.SSLCertVerificationError):
        return ("el certificado de seguridad del sitio no se pudo verificar en este equipo (si dice «self-signed certificate in chain», falta una autoridad "
                "de confianza: ver RINOCOST_CA_BUNDLE)")
    if isinstance(causa, ssl.SSLError):
        return "falló la conexión segura (SSL)"
    if isinstance(causa, socket.gaierror):
        return "no se encontró el servidor (revisa internet o el DNS)"
    if isinstance(causa, (TimeoutError, socket.timeout)):
        return "tardó demasiado en responder"
    if isinstance(causa, ConnectionRefusedError):
        return "el servidor rechazó la conexión"
    if isinstance(causa, ConnectionResetError):
        return "el servidor cortó la conexión (puede estar bloqueando este equipo)"
    return type(causa).__name__ + (f": {causa}" if str(causa) else "")


def descargar_texto(url: str, *, timeout: int = 15, max_bytes: int = 2_000_000) -> str:
    """GET con tiempo límite y tamaño máximo. Cualquier fallo de red sale como ErrorFuente."""
    host = urllib.parse.urlparse(url).netloc
    req = urllib.request.Request(url, headers={"User-Agent": "RinoCost/1.0 (cotizaciones de bancos centrales)", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_contexto_ssl(host)) as r:  # noqa: S310  (URLs fijas de este módulo)
            datos = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        raise ErrorFuente(f"{host} respondió con error {e.code}.") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErrorFuente(f"No se pudo conectar con {host}: {_motivo_de_red(e)}.") from e
    if len(datos) > max_bytes:
        raise ErrorFuente(f"{host} devolvió una respuesta demasiado grande.")
    return datos.decode("utf-8", errors="replace")


Descargador = Callable[[str], str]

_MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9,
          "octubre": 10, "noviembre": 11, "diciembre": 12}
_MESES_ABREV = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
                "ene": 1, "abr": 4, "ago": 8, "set": 9, "dic": 12}


# ------------------------------------------------------------------------------------------------ BCB (Bolivia)
def _texto_plano(crudo: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", crudo)).split())


def _fecha_larga(dia: str, mes: str, anio: str) -> date:
    m = _MESES.get(mes.strip().lower())
    if m is None:
        raise ErrorFuente(f"El BCB escribió un mes que no se reconoce: «{mes}».")
    return date(int(anio), m, int(dia))


def parsear_bcb_tco(crudo: str) -> Dato:
    """Tipo de cambio oficial (TCO) del BCB: «Bs 11,91/$us», con fecha de corte y vigencia. Es el precio de COMPRA (mediana ponderada
    de las operaciones de los bancos con sus clientes), no un precio de venta."""
    t = _texto_plano(crudo)
    m = re.search(r"Bs\.?\s*([0-9]{1,3}(?:[.,][0-9]+)?)\s*/\s*\$\s*us", t, re.I)
    if m is None:
        raise ErrorFuente("La página del BCB cambió de formato y no se encontró el tipo de cambio oficial.")
    valor = a_decimal(m.group(1))
    if not (Decimal(1) <= valor <= Decimal(100)):
        raise ErrorFuente(f"El BCB muestra un valor fuera de lo esperado ({m.group(1)}); no se usó.")
    corte = re.search(r"FECHA DE CORTE:\s*[^\d]*?(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚÑ]+)\s+DE\s+(\d{4})", t, re.I)
    if corte is None:
        raise ErrorFuente("No se encontró la fecha del tipo de cambio del BCB.")
    fecha = _fecha_larga(*corte.groups())
    vig = re.search(r"VIGENCIA:\s*DEL\s+[^\d]*?(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚÑ]+)\s+DE\s+(\d{4})\s+AL\s+[^\d]*?(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚÑ]+)\s+DE\s+(\d{4})", t, re.I)
    vigencia = ""
    if vig is not None:
        desde, hasta = _fecha_larga(*vig.groups()[:3]), _fecha_larga(*vig.groups()[3:])
        vigencia = f", vigente del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
    return Dato(valor, fecha, f"TCO del BCB (compra, mediana ponderada){vigencia}")


# ------------------------------------------------------------------------------------------------ BCRP (Perú)
def url_bcrp(hoy: date) -> str:
    return URL_BCRP.format(ini=(hoy - timedelta(days=20)).isoformat(), fin=hoy.isoformat())


def _fecha_bcrp(nombre: str) -> date:
    m = re.fullmatch(r"(\d{1,2})\.([A-Za-z]{3})\.(\d{2,4})", nombre.strip())
    if m is None or m.group(2).lower() not in _MESES_ABREV:
        raise ErrorFuente(f"El BCRP escribió una fecha que no se reconoce: «{nombre}».")
    anio = int(m.group(3))
    return date(anio + 2000 if anio < 100 else anio, _MESES_ABREV[m.group(2).lower()], int(m.group(1)))


def parsear_bcrp(crudo: str) -> Dato:
    """Último día con dato de la serie (los días sin dato vienen como «n.d.»). Soles por dólar, interbancario venta."""
    try:
        periodos = json.loads(crudo.lstrip("\ufeff"))["periods"]
    except (ValueError, KeyError, TypeError) as e:
        raise ErrorFuente("El BCRP respondió con un formato que no se entiende.") from e
    for p in reversed(periodos):
        try:
            valor = a_decimal(p["values"][0])
        except (ValueError, KeyError, IndexError, TypeError):
            continue  # «n.d.»: ese día no hay dato
        return Dato(valor, _fecha_bcrp(p["name"]), "BCRP, tipo de cambio interbancario (venta)")
    raise ErrorFuente("El BCRP no tiene datos en los últimos días.")


# ------------------------------------------------------------------------------------------------ BCRA (Argentina)
def parsear_bcra(crudo: str) -> Dato:
    """Cotización oficial del dólar: `tipoCotizacion` = pesos por unidad de la moneda (para USD, pesos por dólar)."""
    try:
        r = json.loads(crudo)["results"]
        fecha, detalle = r["fecha"], r["detalle"]
    except (ValueError, KeyError, TypeError) as e:
        raise ErrorFuente("El BCRA respondió con un formato que no se entiende.") from e
    if not fecha or not detalle:
        raise ErrorFuente("El BCRA no tiene cotizaciones publicadas todavía.")
    for d in detalle:
        if d.get("codigoMoneda") == "USD" and d.get("tipoCotizacion"):
            return Dato(a_decimal(str(d["tipoCotizacion"])), date.fromisoformat(fecha), "BCRA, cotización oficial")
    raise ErrorFuente("El BCRA no publicó el dólar en su última cotización.")


# ------------------------------------------------------------------------------------------------ Banco Central do Brasil (PTAX)
def url_ptax(hoy: date) -> str:
    return URL_PTAX.format(ini=(hoy - timedelta(days=10)).strftime("%m-%d-%Y"), fin=hoy.strftime("%m-%d-%Y"))


def parsear_ptax(crudo: str) -> Dato:
    """Reales por dólar (venta) del último boletín PTAX. Sábados, domingos y feriados no hay boletín: se toma el último día con dato."""
    try:
        filas = json.loads(crudo)["value"]
    except (ValueError, KeyError, TypeError) as e:
        raise ErrorFuente("El Banco Central do Brasil respondió con un formato que no se entiende.") from e
    if not filas:
        raise ErrorFuente("El Banco Central do Brasil no tiene boletines PTAX en los últimos días.")
    ultima = max(filas, key=lambda f: f.get("dataHoraCotacao", ""))
    try:
        return Dato(a_decimal(str(ultima["cotacaoVenda"])), date.fromisoformat(ultima["dataHoraCotacao"][:10]), "PTAX del Banco Central do Brasil (venta)")
    except (KeyError, ValueError) as e:
        raise ErrorFuente("El Banco Central do Brasil publicó un boletín con datos incompletos.") from e


# ------------------------------------------------------------------------------------------------ BCE (Eurozona)
def parsear_bce(crudo: str) -> tuple[date, dict[str, Decimal]]:
    """Unidades de cada moneda por 1 euro. Se lee con expresiones regulares (no se interpreta XML de afuera)."""
    f = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", crudo)
    pares = re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]", crudo)
    if f is None or not pares:
        raise ErrorFuente("El BCE respondió con un formato que no se entiende.")
    return date.fromisoformat(f.group(1)), {c: Decimal(v) for c, v in pares}


# ------------------------------------------------------------------------------------------------ todo junto
def _bs(v: Decimal) -> str:
    return f"{v.normalize():f}"


def obtener_todas(descargar: Descargador = descargar_texto, hoy: Optional[date] = None, dolar_respaldo: Optional[Dato] = None
                  ) -> tuple[list[Cotizacion], dict[str, str]]:
    """Consulta cada fuente por separado. Devuelve (cotizaciones, errores por fuente). Una fuente caída no afecta a las demás.
    `dolar_respaldo`: el último dólar del BCB que ya se tenía guardado; solo se usa si el BCB no responde, y se avisa en el detalle."""
    hoy = hoy or date.today()
    salida: list[Cotizacion] = []
    errores: dict[str, str] = {}

    def probar(nombre: str, f):
        try:
            return f()
        except ErrorFuente as e:
            errores[nombre] = str(e)
        except (ValueError, ArithmeticError, KeyError) as e:
            errores[nombre] = f"No se pudo leer la respuesta ({e})."
        return None

    usd = probar("BCB", lambda: parsear_bcb_tco(descargar(URL_BCB)))
    if usd is not None:
        salida.append(Cotizacion("USD", redondear(validar_tc(usd.valor), 10), usd.fecha, "BCB", "oficial", f"{usd.detalle}: Bs {_bs(usd.valor)} por dólar."))
    base, nota_base = usd, ""
    if base is None and dolar_respaldo is not None:
        base, nota_base = dolar_respaldo, f" (con el dólar del BCB del {dolar_respaldo.fecha:%d/%m/%Y}, porque el BCB no respondió ahora)"
    if base is None:
        errores["cruzadas"] = "Sin el dólar oficial del BCB no se pueden calcular las demás monedas."
        return salida, errores
    b = base.valor

    def cruzar(moneda: str, fuente: str, fecha: date, valor: Decimal, detalle: str) -> None:
        salida.append(Cotizacion(moneda, redondear(validar_tc(valor), 10), fecha, fuente, "cruzado", detalle + nota_base))

    for moneda, nombre, url, parser, moneda_local in (
        ("PEN", "BCRP", url_bcrp(hoy), parsear_bcrp, "S/"),
        ("ARS", "BCRA", URL_BCRA, parsear_bcra, "AR$"),
        ("BRL", "BCB Brasil", url_ptax(hoy), parsear_ptax, "R$"),
    ):
        d = probar(nombre, lambda u=url, p=parser: p(descargar(u)))
        if d is not None:
            cruzar(moneda, f"BCB+{nombre}", d.fecha, b / d.valor,
                   f"Cálculo cruzado: Bs {_bs(b)} por US$ ÷ {_bs(d.valor)} {moneda_local} por US$ ({d.detalle}, {d.fecha:%d/%m/%Y}).")

    bce = probar("BCE", lambda: parsear_bce(descargar(URL_BCE)))
    if bce is not None:
        fecha, por_euro = bce
        usd_por_euro = por_euro.get("USD")
        if usd_por_euro:
            cruzar("EUR", "BCB+BCE", fecha, b * usd_por_euro,
                   f"Cálculo cruzado: Bs {_bs(b)} por US$ × {_bs(usd_por_euro)} US$ por euro (BCE, {fecha:%d/%m/%Y}).")
            if por_euro.get("MXN"):
                cruzar("MXN", "BCB+BCE", fecha, b * usd_por_euro / por_euro["MXN"],
                       f"Cálculo cruzado: Bs {_bs(b)} por US$ × {_bs(usd_por_euro)} US$ por euro ÷ {_bs(por_euro['MXN'])} MX$ por euro (BCE, {fecha:%d/%m/%Y}).")
        else:
            errores["BCE"] = "El BCE no publicó el dólar en su última referencia."
    return salida, errores
