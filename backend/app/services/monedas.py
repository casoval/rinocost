"""Monedas y cotizaciones: guardar y refrescar los cambios de los bancos centrales, las preferencias de cada persona, la moneda de cada
proyecto (con su cambio congelado) y la conversión de los precios que la persona escribe en otra moneda.

Todo se guarda en bolivianos. El cambio que se usa es siempre «bolivianos por 1 unidad de la moneda».
Cambio efectivo de una persona = el que escribió ella a mano para esa moneda; si no, la última cotización oficial guardada.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from ..db import alcance
from ..db.models import ApuLinea, Item, Modulo, PreferenciaMoneda, Proyecto, TipoCambio
from ..monedas import catalogo, conversion, fuentes

MINUTOS_ENTRE_ACTUALIZACIONES = 10  # el botón «Actualizar» no vuelve a llamar a los bancos si se hizo hace menos que esto
HORAS_DESACTUALIZADA = 48  # una cotización obtenida hace más que esto se marca como desactualizada
DIAS_AVISO_CAMBIO_PROYECTO = 7


class SinCotizacion(ValueError):
    """No hay ningún cambio (ni oficial ni escrito a mano) para esa moneda."""


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    """SQLite devuelve fechas sin zona; se entienden como UTC."""
    return None if dt is None else (dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc))


def _txt(v) -> Optional[str]:
    return None if v is None else f"{Decimal(str(v)).normalize():f}"


# ------------------------------------------------------------------------------------------------ catálogo
def catalogo_monedas() -> list[dict]:
    return [{"codigo": m.codigo, "nombre": m.nombre, "simbolo": m.simbolo, "decimales": m.decimales, "pais": m.pais,
             "letras": m.letras, "automatica": m.codigo in fuentes.AUTOMATICAS or m.codigo == catalogo.BASE} for m in catalogo.CATALOGO]


# ------------------------------------------------------------------------------------------------ cotizaciones guardadas
def ultima_cotizacion(db: Session, moneda: str) -> Optional[TipoCambio]:
    return db.scalars(select(TipoCambio).where(TipoCambio.moneda == moneda)
                      .order_by(TipoCambio.fecha.desc(), TipoCambio.obtenido_en.desc(), TipoCambio.id.desc()).limit(1)).first()


def _desactualizada(t: TipoCambio) -> bool:
    return (_ahora() - _utc(t.obtenido_en)) > timedelta(hours=HORAS_DESACTUALIZADA)


def _cotizacion_a_dict(t: TipoCambio) -> dict:
    return {"moneda": t.moneda, "bob_por_unidad": _txt(t.bob_por_unidad), "fecha": t.fecha.isoformat(), "fuente": t.fuente, "tipo": t.tipo,
            "detalle": t.detalle, "obtenido_en": _utc(t.obtenido_en).isoformat(), "desactualizada": _desactualizada(t)}


def cotizaciones_vigentes(db: Session) -> list[dict]:
    """La última cotización guardada de cada moneda, en el orden del catálogo (BOB no aparece: es la base)."""
    out = []
    for m in catalogo.CATALOGO:
        if m.codigo == catalogo.BASE:
            continue
        t = ultima_cotizacion(db, m.codigo)
        out.append(_cotizacion_a_dict(t) if t is not None else {"moneda": m.codigo, "bob_por_unidad": None, "fecha": None, "fuente": None, "tipo": None,
                                                                 "detalle": None, "obtenido_en": None, "desactualizada": False})
    return out


def _guardar(db: Session, cotizaciones: list[fuentes.Cotizacion]) -> int:
    ahora = _ahora()
    for c in cotizaciones:
        fila = db.scalars(select(TipoCambio).where(TipoCambio.moneda == c.moneda, TipoCambio.fecha == c.fecha, TipoCambio.fuente == c.fuente)).first()
        if fila is None:
            db.add(TipoCambio(moneda=c.moneda, bob_por_unidad=c.bob_por_unidad, fecha=c.fecha, fuente=c.fuente, tipo=c.tipo, detalle=c.detalle, obtenido_en=ahora))
        else:  # el mismo dato del mismo día: se refresca (el banco pudo corregirlo)
            fila.bob_por_unidad, fila.tipo, fila.detalle, fila.obtenido_en = c.bob_por_unidad, c.tipo, c.detalle, ahora
    db.commit()
    return len(cotizaciones)


def actualizar_cotizaciones(db: Session, descargar: Optional[fuentes.Descargador] = None, hoy: Optional[date] = None, forzar: bool = False) -> dict:
    """Consulta los bancos centrales y guarda lo que responda. Si ya se hizo hace pocos minutos no vuelve a consultar (salvo `forzar`).
    Devuelve qué se guardó y qué falló por fuente: nunca oculta un error ni rellena un dato que no llegó."""
    ultima = db.scalar(select(func.max(TipoCambio.obtenido_en)))
    if not forzar and ultima is not None and _ahora() - _utc(ultima) < timedelta(minutes=MINUTOS_ENTRE_ACTUALIZACIONES):
        return {"omitido": True, "guardadas": 0, "errores": {}, "cotizaciones": cotizaciones_vigentes(db),
                "mensaje": f"Las cotizaciones se actualizaron hace menos de {MINUTOS_ENTRE_ACTUALIZACIONES} minutos."}
    previo = ultima_cotizacion(db, catalogo.DOLAR)
    respaldo = None if previo is None else fuentes.Dato(Decimal(str(previo.bob_por_unidad)), previo.fecha, "")
    nuevas, errores = fuentes.obtener_todas(descargar or fuentes.descargar_texto, hoy, respaldo)
    n = _guardar(db, nuevas)
    return {"omitido": False, "guardadas": n, "errores": errores, "cotizaciones": cotizaciones_vigentes(db), "mensaje": None}


# ------------------------------------------------------------------------------------------------ preferencias de la persona
def _preferencia(db: Session, usuario_id: int, crear: bool = False) -> Optional[PreferenciaMoneda]:
    p = db.scalars(select(PreferenciaMoneda).where(PreferenciaMoneda.usuario_id == usuario_id)).first()
    if p is None and crear:
        p = PreferenciaMoneda(usuario_id=usuario_id, moneda=catalogo.BASE, secundaria=None, ver_ambas=False, cambios_manuales={})
        db.add(p)
        db.flush()
    return p


def preferencia_a_dict(p: Optional[PreferenciaMoneda]) -> dict:
    return {"moneda": p.moneda if p else catalogo.BASE, "secundaria": p.secundaria if p else None, "ver_ambas": bool(p.ver_ambas) if p else False,
            "cambios_manuales": dict(p.cambios_manuales or {}) if p else {}}


def ver_preferencia(db: Session, usuario_id: int) -> dict:
    return preferencia_a_dict(_preferencia(db, usuario_id))


def guardar_preferencia(db: Session, usuario_id: int, moneda: str, secundaria: Optional[str], ver_ambas: bool) -> dict:
    """Moneda en la que ve los montos, una secundaria opcional y si ve las dos juntas. Ocultar los bolivianos = elegir otra moneda
    como principal y no mostrar ambas."""
    principal = catalogo.obtener(moneda).codigo
    sec = catalogo.obtener(secundaria).codigo if secundaria else None
    if sec == principal:
        raise ValueError("La moneda secundaria debe ser distinta de la principal.")
    if ver_ambas and sec is None:
        raise ValueError("Para ver dos monedas juntas elige también la secundaria.")
    p = _preferencia(db, usuario_id, crear=True)
    p.moneda, p.secundaria, p.ver_ambas = principal, sec, bool(ver_ambas and sec)
    db.commit()
    return preferencia_a_dict(p)


def fijar_cambio_manual(db: Session, usuario_id: int, moneda: str, valor) -> dict:
    """La persona escribe SU cambio para una moneda (bolivianos por unidad). Con valor vacío vuelve a usar la cotización oficial."""
    m = catalogo.obtener(moneda).codigo
    if m == catalogo.BASE:
        raise ValueError("El boliviano es la base: no tiene cambio.")
    p = _preferencia(db, usuario_id, crear=True)
    cambios = dict(p.cambios_manuales or {})
    if valor is None or str(valor).strip() == "":
        cambios.pop(m, None)
    else:
        cambios[m] = _txt(conversion.validar_tc(valor))
    p.cambios_manuales = cambios  # se reasigna: así SQLAlchemy detecta el cambio en el JSON
    db.commit()
    return preferencia_a_dict(p)


# ------------------------------------------------------------------------------------------------ cambio efectivo
@dataclass
class TipoCambioEfectivo:
    moneda: str
    valor: Decimal  # bolivianos por 1 unidad
    fecha: Optional[date]
    fuente: str
    tipo: str  # base | manual | oficial | cruzado
    detalle: str = ""
    desactualizado: bool = False

    def a_dict(self) -> dict:
        return {"moneda": self.moneda, "bob_por_unidad": _txt(self.valor), "fecha": self.fecha.isoformat() if self.fecha else None, "fuente": self.fuente,
                "tipo": self.tipo, "detalle": self.detalle, "desactualizado": self.desactualizado}


def tipo_cambio_efectivo(db: Session, usuario_id: Optional[int], moneda: str) -> TipoCambioEfectivo:
    m = catalogo.obtener(moneda).codigo
    if m == catalogo.BASE:
        return TipoCambioEfectivo(m, Decimal(1), None, "base", "base", "El boliviano es la moneda base: todo se guarda en bolivianos.")
    p = _preferencia(db, usuario_id) if usuario_id is not None else None
    manual = (p.cambios_manuales or {}).get(m) if p is not None else None
    if manual:
        return TipoCambioEfectivo(m, Decimal(manual), date.today(), "manual", "manual", "Cambio escrito por ti.")
    t = ultima_cotizacion(db, m)
    if t is None:
        raise SinCotizacion(f"Todavía no hay una cotización de {catalogo.obtener(m).nombre.lower()}. Actualiza las cotizaciones o escribe el cambio a mano.")
    return TipoCambioEfectivo(m, Decimal(str(t.bob_por_unidad)), t.fecha, t.fuente, t.tipo, t.detalle or "", _desactualizada(t))


# ------------------------------------------------------------------------------------------------ moneda de los documentos
Cambio = tuple  # (código, bolivianos por unidad, fuente, fecha ISO o None)


def moneda_de_documento(db: Session, proyecto, moneda: Optional[str], usuario_id: Optional[int]) -> tuple[Optional[Cambio], Optional[Cambio]]:
    """(principal, secundaria) con que sale un documento (PDF, Excel, formularios). `None` = bolivianos / sin segunda moneda.

    Sin pedir moneda manda lo mismo que ve la persona en pantalla (ver `vistaDeProyecto` en el frontend):
      · proyecto con otra moneda -> la suya, con su cambio congelado; y, si la persona eligió ver dos monedas, los bolivianos como equivalente;
      · proyecto en bolivianos   -> la moneda principal que eligió en «Monedas», con su cambio de hoy, y su secundaria como equivalente.
    Si a esa moneda le falta cotización, se cae a bolivianos (como la pantalla) en vez de impedir la descarga.
    Pidiendo `moneda` se obtiene esa y solo esa (sin equivalente): «BOB» sirve para los formularios oficiales; su moneda propia, con el cambio
    congelado; cualquier otra, con el cambio de hoy de la persona. Si no hay cotización, `SinCotizacion` (el que llama la convierte en un 422)."""
    propia = (getattr(proyecto, "moneda", None) or catalogo.BASE).upper()
    pref = preferencia_a_dict(_preferencia(db, usuario_id)) if usuario_id is not None else preferencia_a_dict(None)

    def de_hoy(codigo: str) -> Cambio:
        t = tipo_cambio_efectivo(db, usuario_id, codigo)
        return (t.moneda, t.valor, t.fuente, t.fecha.isoformat() if t.fecha else None)

    def congelada() -> Cambio:
        if not proyecto.tc_valor:
            raise SinCotizacion(f"El proyecto está en {propia} pero no tiene un cambio guardado. Ábrelo en «Cambiar moneda o cambio» y aplícalo de nuevo.")
        return (propia, proyecto.tc_valor, proyecto.tc_fuente, proyecto.tc_fecha.isoformat() if proyecto.tc_fecha else None)

    if moneda and moneda.strip():
        pedida = catalogo.obtener(moneda).codigo
        if pedida == catalogo.BASE:
            return None, None
        return (congelada() if pedida == propia else de_hoy(pedida)), None

    sec_codigo: Optional[str] = pref["secundaria"] if pref["ver_ambas"] else None
    if propia != catalogo.BASE:
        principal = congelada()
        sec_codigo = catalogo.BASE if sec_codigo else None
    else:
        principal = None
        if pref["moneda"] and pref["moneda"] != catalogo.BASE:
            try:
                principal = de_hoy(pref["moneda"])
            except SinCotizacion:
                principal = None
    if sec_codigo is None or sec_codigo == (principal[0] if principal else catalogo.BASE):
        return principal, None
    if sec_codigo == catalogo.BASE:
        return principal, (catalogo.BASE, Decimal(1), None, None)
    try:
        return principal, de_hoy(sec_codigo)
    except SinCotizacion:
        return principal, None


# ------------------------------------------------------------------------------------------------ moneda del proyecto
def _hay_licitacion_publica(p: Proyecto) -> bool:
    return bool(p.cuce) or (p.modalidad or "fisica") == "virtual" or bool(p.archivo_b1)


def avisos_proyecto(p: Proyecto, hoy: Optional[date] = None) -> list[dict]:
    """Avisos que se muestran junto a la moneda del proyecto. Informan, no bloquean."""
    hoy = hoy or date.today()
    out: list[dict] = []
    moneda = p.moneda or catalogo.BASE
    if moneda != catalogo.BASE and _hay_licitacion_publica(p):
        nombre = catalogo.obtener(moneda).nombre.lower()
        out.append({"codigo": "licitacion_en_otra_moneda", "nivel": "advertencia",
                    "mensaje": f"Este proyecto parece una licitación pública, y los formularios oficiales (B-1, B-2, Formulario 100) se presentan en bolivianos. "
                               f"Estás trabajando en {nombre}: úsalo como referencia, o vuelve a bolivianos antes de presentar."})
    if moneda != catalogo.BASE and p.tc_fecha is not None and (hoy - p.tc_fecha).days >= DIAS_AVISO_CAMBIO_PROYECTO:
        out.append({"codigo": "cambio_antiguo", "nivel": "informacion",
                    "mensaje": f"El tipo de cambio de este proyecto es del {p.tc_fecha:%d/%m/%Y} (hace {(hoy - p.tc_fecha).days} días). Puedes actualizarlo a la cotización actual."})
    return out


def estado_proyecto(p: Proyecto) -> dict:
    moneda = p.moneda or catalogo.BASE
    return {"moneda": moneda, "tc_valor": _txt(p.tc_valor) if moneda != catalogo.BASE else None, "tc_fecha": p.tc_fecha.isoformat() if p.tc_fecha else None,
            "tc_fuente": p.tc_fuente if moneda != catalogo.BASE else None, "avisos": avisos_proyecto(p)}


def _lineas_con_origen(db: Session, proyecto: Proyecto) -> list[ApuLinea]:
    from . import apu as apu_srv  # import local: apu.py es grande y usa muchos módulos
    return [l for l in apu_srv._lineas_del_proyecto(db, proyecto.id) if l.moneda_origen and l.monto_origen is not None]


def _items_con_origen(db: Session, proyecto: Proyecto) -> list[Item]:
    return [i for i in db.scalars(select(Item).join(Modulo, Item.modulo_id == Modulo.id).where(Modulo.proyecto_id == proyecto.id)).all()
            if i.moneda_origen and i.monto_origen is not None and i.modo_precio == "directo"]


def recalcular_desde_origen(db: Session, proyecto: Proyecto) -> dict:
    """Con el cambio ya actualizado: cada precio que la persona escribió en la moneda del proyecto vuelve a calcularse (bolivianos = lo que
    escribió × cambio nuevo), así el precio en esa moneda no se mueve. Lo escrito en otra moneda o en bolivianos NO se toca. Se avisa cuánto."""
    from . import apu as apu_srv
    moneda, tc = proyecto.moneda, Decimal(str(proyecto.tc_valor))
    lineas, items, otras = 0, 0, 0
    apus: set[int] = set()
    for l in _lineas_con_origen(db, proyecto):
        if l.moneda_origen == moneda:
            l.precio_unitario = conversion.moneda_a_bob(Decimal(str(l.monto_origen)), tc, 4)
            apus.add(l.apu_id)
            lineas += 1
        else:
            otras += 1
    for it in _items_con_origen(db, proyecto):
        if it.moneda_origen == moneda:
            it.precio_unitario = conversion.moneda_a_bob(Decimal(str(it.monto_origen)), tc, 2)  # el precio directo del ítem va a 2 decimales
            items += 1
        else:
            otras += 1
    apu_srv._recalcular_apus(db, apus)
    return {"lineas_recalculadas": lineas, "items_recalculados": items, "omitidos_otra_moneda": otras}


def fijar_moneda_proyecto(db: Session, proyecto: Proyecto, moneda: str, usuario_id: Optional[int] = None, valor=None, mantener: str = "bs") -> dict:
    """Elige la moneda del proyecto y CONGELA su cambio: el que escribe la persona (`valor`) o el suyo de hoy (manual suyo u oficial).
    Volver a llamarla con la misma moneda actualiza el cambio. `mantener` dice qué se queda fijo al actualizarlo:
      «bs»     → los precios en bolivianos no cambian (lo normal para materiales locales); lo que se ve en la otra moneda se mueve.
      «origen» → lo que la persona escribió en esa moneda no cambia; sus equivalentes en bolivianos se recalculan."""
    if mantener not in ("bs", "origen"):
        raise ValueError("«mantener» debe ser «bs» u «origen».")
    m = catalogo.obtener(moneda).codigo
    if m == catalogo.BASE:
        proyecto.moneda, proyecto.tc_valor, proyecto.tc_fecha, proyecto.tc_fuente = catalogo.BASE, None, None, None
        db.commit()
        return {**estado_proyecto(proyecto), "recalculo": None}
    if valor is not None and str(valor).strip() != "":
        tc, fecha, fuente = conversion.validar_tc(valor), date.today(), "manual"
    else:
        e = tipo_cambio_efectivo(db, usuario_id, m)
        tc, fecha, fuente = e.valor, e.fecha or date.today(), e.fuente
    proyecto.moneda, proyecto.tc_valor, proyecto.tc_fecha, proyecto.tc_fuente = m, tc, fecha, fuente
    recalculo = recalcular_desde_origen(db, proyecto) if mantener == "origen" else None
    db.commit()
    return {**estado_proyecto(proyecto), "recalculo": recalculo}


# ------------------------------------------------------------------------------------------------ precios escritos en otra moneda
def convertir_entrada(db: Session, proyecto: Optional[Proyecto], valor: Optional[Decimal], moneda: Optional[str]) -> tuple[Optional[Decimal], Optional[str], Optional[Decimal]]:
    """Un precio que la persona escribió -> (bolivianos, moneda de origen, monto de origen).
    En bolivianos (o sin moneda): se guarda tal cual y no hay origen. En otra moneda: si es la del proyecto se usa su cambio congelado;
    si es otra, el cambio efectivo de la persona. Lo escrito se guarda como origen para poder mantenerlo si el cambio se actualiza."""
    if valor is None:
        return None, None, None
    m = (moneda or "").strip().upper()
    if not m or m == catalogo.BASE:
        return valor, None, None
    m = catalogo.obtener(m).codigo
    if proyecto is not None and proyecto.moneda == m and proyecto.tc_valor:
        tc = Decimal(str(proyecto.tc_valor))
    else:
        tc = tipo_cambio_efectivo(db, alcance.dueno(db), m).valor
    return conversion.moneda_a_bob(valor, tc, 4), m, conversion.redondear(valor, 4)


# ------------------------------------------------------------------------------------------------ moneda de trabajo de una pantalla
def cambio_de_trabajo(proyecto: Proyecto, moneda: Optional[str]) -> Optional[tuple[catalogo.MonedaDef, Decimal]]:
    """La moneda en la que la persona está escribiendo montos en una pantalla del proyecto y su cambio: el CONGELADO del proyecto si es la
    suya; si es otra, el cambio efectivo de la persona. None = bolivianos."""
    m = (moneda or "").strip().upper()
    if not m or m == catalogo.BASE:
        return None
    d = catalogo.obtener(m)
    if proyecto.moneda == d.codigo and proyecto.tc_valor:
        return d, Decimal(str(proyecto.tc_valor))
    db = object_session(proyecto)
    return d, tipo_cambio_efectivo(db, alcance.dueno(db), d.codigo).valor


def texto_importe(proyecto: Optional[Proyecto], valor, moneda: Optional[str] = None) -> str:
    """«Bs 120» o «US$ 10,00»: un monto en bolivianos escrito en la moneda del proyecto, para los mensajes que arma el servidor.
    En bolivianos queda como siempre (sin ceros de más). `moneda`: otra moneda de trabajo distinta a la del proyecto."""
    v = Decimal(str(valor))
    t = cambio_de_trabajo(proyecto, moneda if moneda is not None else getattr(proyecto, "moneda", None)) if proyecto is not None else None
    if t is None:
        return f"Bs {format(v.normalize(), 'f')}"
    d, tc = t
    return f"{d.simbolo} {format(conversion.bob_a_moneda(v, tc, d.decimales), 'f')}"
