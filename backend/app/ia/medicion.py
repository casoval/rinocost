"""Ejecuta una tarea de IA midiéndola de principio a fin: estimar → reservar → llamar → cobrar lo real → liberar el resto.

Ciclo (ver «Créditos prepagados» en el documento de arquitectura)
  1. Estima el costo MÁXIMO (entrada estimada + tope de salida) y lo compara con los topes por tarea y por día.
  2. Reserva ese máximo del saldo. Si no alcanza, la tarea no arranca.
  3. Llama al modelo con un tope de tokens y de tiempo.
  4. Lee el uso REAL, cobra eso (nunca más que lo reservado) y libera la diferencia.
  5. Si el modelo falla, libera la reserva completa y no cobra nada.
Cada paso queda en el libro de créditos y en uso_ia. Se confirma (commit) en cada paso importante: la reserva debe verse aunque la llamada tarde.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TiempoAgotado
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import ConfiguracionIa, ModeloIa, UsoIa
from . import creditos as libro
from .costos import costo_usd, creditos as a_creditos, dec, estimar_tokens
from .creditos import SaldoInsuficiente
from .proveedores import Declaracion, ErrorProveedor, Llamada, Mensaje, obtener
from .semillas import NIVELES

TIEMPO_MAX_SEG = 90.0  # una llamada que tarda más se corta y se libera la reserva
HUERFANA_MIN = 15  # una tarea «en curso» más vieja que esto se dio por perdida (el servidor se cayó): se libera su reserva
_BOLIVIA = timezone(timedelta(hours=-4))
_HILOS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ia")


class ErrorIa(Exception):
    """Error que se le puede mostrar a la persona. `codigo` es el HTTP que le corresponde."""

    def __init__(self, mensaje: str, codigo: int = 422, **extra):
        super().__init__(mensaje)
        self.mensaje, self.codigo, self.extra = mensaje, codigo, extra


@dataclass
class Medido:
    """Una llamada ya cobrada."""
    texto: str
    uso_id: int
    tokens_entrada: int
    tokens_salida: int
    costo_usd: Decimal
    creditos: Decimal
    saldo: Decimal
    llamadas: Optional[list[Llamada]] = None  # herramientas que el modelo pidió ejecutar
    crudo: object = None  # turno original del modelo, para devolvérselo en el paso siguiente


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _inicio_del_dia() -> datetime:
    """Los cortes de día son en hora de Bolivia."""
    h = _ahora().astimezone(_BOLIVIA)
    return h.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def configuracion(db: Session) -> ConfiguracionIa:
    cfg = db.get(ConfiguracionIa, 1)
    if cfg is None:
        raise ErrorIa("La IA todavía no está configurada en el servidor.", 503)
    return cfg


def modelo_de(db: Session, nivel: str) -> ModeloIa:
    if nivel not in NIVELES:
        raise ErrorIa(f"Nivel de modelo desconocido: {nivel}.", 422)
    m = db.scalar(select(ModeloIa).where(ModeloIa.nivel == nivel))
    if m is None or not m.activo:
        raise ErrorIa(f"El nivel «{nivel}» no está disponible por ahora.", 409)
    return m


def estimar(db: Session, nivel: str, caracteres_entrada: int, max_salida: int) -> dict:
    """Costo MÁXIMO de una tarea (lo que se reserva). Sirve también para mostrar «esta tarea cuesta hasta X» antes de empezar."""
    cfg, m = configuracion(db), modelo_de(db, nivel)
    ent = int((caracteres_entrada // 3 + 8) * 1.2)  # estimación prudente de la entrada
    costo = costo_usd(ent, max_salida, m.precio_entrada_usd, m.precio_salida_usd)
    return dict(tokens_entrada=ent, tokens_salida=max_salida, costo_usd=costo,
                creditos=a_creditos(costo, cfg.tipo_cambio_bob_usd, cfg.margen, cfg.bs_por_credito))


def gastado_hoy(db: Session, usuario_id: int) -> Decimal:
    """Lo cobrado hoy más lo retenido por tareas en curso."""
    desde = _inicio_del_dia()
    cobrado = db.scalar(select(func.coalesce(func.sum(UsoIa.creditos), 0)).where(UsoIa.usuario_id == usuario_id, UsoIa.fecha >= desde, UsoIa.estado == "ok"))
    retenido = db.scalar(select(func.coalesce(func.sum(UsoIa.creditos_reservados), 0)).where(UsoIa.usuario_id == usuario_id, UsoIa.estado == "en_curso"))
    return dec(cobrado) + dec(retenido)


def liberar_huerfanas(db: Session, usuario_id: int) -> int:
    """Una tarea que quedó «en curso» (el servidor se cayó) no puede retener saldo para siempre."""
    corte = _ahora() - timedelta(minutes=HUERFANA_MIN)
    perdidas = db.scalars(select(UsoIa).where(UsoIa.usuario_id == usuario_id, UsoIa.estado == "en_curso", UsoIa.fecha < corte)).all()
    for u in perdidas:
        libro.mover(db, usuario_id, u.creditos_reservados, "liberacion", uso_id=u.id, referencia="Tarea interrumpida", clave=f"liberacion:{u.id}")
        u.estado, u.error = "error", "Interrumpida: no terminó."
    if perdidas:
        db.commit()
    return len(perdidas)


def _llamar(proveedor, **kw):
    fut = _HILOS.submit(proveedor.generar, **kw)
    try:
        return fut.result(timeout=TIEMPO_MAX_SEG)
    except TiempoAgotado as e:
        raise ErrorProveedor("El modelo tardó demasiado en responder.", reintentable=True) from e


def ejecutar(db: Session, usuario_id: int, *, agente: str, tarea: str, nivel: str, sistema: str, mensajes: list[Mensaje],
             max_salida: int = 1000, canal: str = "texto", temperatura: float = 0.3,
             herramientas: Optional[list[Declaracion]] = None) -> Medido:
    """Una llamada medida y cobrada al modelo. Lanza ErrorIa con un mensaje claro si no se puede (sin saldo, topes, IA apagada…)."""
    cfg = configuracion(db)
    if not cfg.ia_activa:
        raise ErrorIa("La IA está desactivada temporalmente.", 503)
    m = modelo_de(db, nivel)
    liberar_huerfanas(db, usuario_id)
    libro.asegurar_cuenta(db, usuario_id)

    adicional = sum(len(h.nombre) + len(h.descripcion) + len(json.dumps(h.parametros)) for h in herramientas or ())  # las herramientas también son entrada
    est = estimar(db, nivel, len(sistema) + sum(x.tamano() for x in mensajes) + adicional, max_salida)
    maximo: Decimal = est["creditos"]
    if maximo > dec(cfg.tope_solicitud_creditos):
        raise ErrorIa(f"Esta tarea podría costar hasta {maximo} créditos y el tope por tarea es {dec(cfg.tope_solicitud_creditos)}.", 422, estimado=str(maximo))
    if gastado_hoy(db, usuario_id) + maximo > dec(cfg.tope_dia_creditos):
        raise ErrorIa("Llegaste al tope diario de uso de IA. Se reinicia a medianoche (hora de Bolivia).", 429)
    disponible = libro.saldo(db, usuario_id)
    if disponible < maximo:
        raise ErrorIa(f"Saldo insuficiente: la tarea reserva hasta {maximo} créditos y tienes {disponible}. Recarga o elige un nivel más económico.", 402,
                      necesario=str(maximo), disponible=str(disponible))

    uso = UsoIa(usuario_id=usuario_id, agente=agente, tarea=tarea, canal=canal, nivel=nivel, proveedor=m.proveedor, modelo_id=m.modelo_id,
                creditos_reservados=maximo, estado="en_curso")
    db.add(uso)
    db.flush()
    try:
        libro.mover(db, usuario_id, -maximo, "reserva", uso_id=uso.id, referencia=f"{agente}/{tarea}", clave=f"reserva:{uso.id}")
    except SaldoInsuficiente as e:  # otra tarea gastó el saldo en el mismo instante
        uso.estado, uso.error = "error", "Saldo insuficiente."
        db.commit()
        raise ErrorIa(f"Saldo insuficiente: se necesitan {e.necesario} créditos y hay {e.disponible}.", 402) from e
    db.commit()

    t0 = time.monotonic()
    try:
        r = _llamar(obtener(m.proveedor), modelo_id=m.modelo_id, nivel=nivel, sistema=sistema, mensajes=mensajes, max_salida=max_salida, temperatura=temperatura,
                     herramientas=herramientas)
    except Exception as e:  # noqa: BLE001 — sea cual sea el fallo, la reserva se libera completa y no se cobra nada
        libro.mover(db, usuario_id, maximo, "liberacion", uso_id=uso.id, referencia="La tarea falló", clave=f"liberacion:{uso.id}")
        uso.estado, uso.error, uso.duracion_ms = "error", str(e)[:300], int((time.monotonic() - t0) * 1000)
        db.commit()
        raise ErrorIa("El asistente no pudo responder. No se cobró nada; intenta de nuevo en un momento.", 502) from e

    costo = costo_usd(r.tokens_entrada, r.tokens_salida, m.precio_entrada_usd, m.precio_salida_usd)
    cobro = min(a_creditos(costo, cfg.tipo_cambio_bob_usd, cfg.margen, cfg.bs_por_credito), maximo)  # nunca más de lo reservado: el saldo no baja de 0
    libro.mover(db, usuario_id, maximo, "liberacion", uso_id=uso.id, referencia="Fin de la reserva", clave=f"liberacion:{uso.id}")
    libro.mover(db, usuario_id, -cobro, "consumo", uso_id=uso.id, referencia=f"{agente}/{tarea}", clave=f"consumo:{uso.id}")
    uso.tokens_entrada, uso.tokens_salida, uso.costo_usd, uso.creditos = r.tokens_entrada, r.tokens_salida, costo, cobro
    uso.estado, uso.duracion_ms = "ok", int((time.monotonic() - t0) * 1000)
    db.commit()
    return Medido(r.texto, uso.id, r.tokens_entrada, r.tokens_salida, costo, cobro, libro.saldo(db, usuario_id), r.llamadas, r.crudo)
