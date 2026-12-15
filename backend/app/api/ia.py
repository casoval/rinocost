"""IA para la persona: consentimiento y acceso a datos, chat, sesiones, saldo, movimientos y consumo."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.dependencias import usuario_actual
from ..db.models import AgenteMensaje, AgenteSesion, ConsentimientoIa, CreditoMovimiento, ModeloIa, Proyecto, PropuestaIa, UsoIa, Usuario
from ..db.session import get_db
from ..ia import creditos as libro
from ..ia import agentes, auto, llamada, plan_ia, propuestas, voz
from ..ia.esquemas import (ChatIn, ChatOut, ConsentimientoIn, ConsentimientoOut, EstimacionOut, MensajeOut, MovimientoOut, NivelPedido, PropuestaOut, SaldoOut, SesionOut,
                           LlamadaEstadoOut, TranscripcionOut, UsoOut)
from ..ia.medicion import configuracion, estimar

router = APIRouter(prefix="/ia", tags=["ia"])


@router.get("/saldo", response_model=SaldoOut)
def saldo(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    libro.asegurar_cuenta(db, u.id)  # la primera vez acredita el bono de bienvenida, si el administrador lo fijó
    plan_ia.renovar(db, u.id)  # y entrega los créditos del complemento de IA que correspondan
    db.commit()
    cfg = configuracion(db)
    niveles = [m.nivel for m in db.scalars(select(ModeloIa).where(ModeloIa.activo.is_(True)).order_by(ModeloIa.id))] if cfg.ia_activa else []
    return SaldoOut(saldo=float(libro.saldo(db, u.id)), ia_disponible=bool(niveles), niveles=niveles)


@router.get("/movimientos", response_model=list[MovimientoOut])
def movimientos(limite: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return db.scalars(select(CreditoMovimiento).order_by(CreditoMovimiento.id.desc()).limit(limite)).all()  # el filtro por dueño es automático


@router.get("/uso", response_model=list[UsoOut])
def uso(limite: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return db.scalars(select(UsoIa).order_by(UsoIa.id.desc()).limit(limite)).all()


# ---- Consentimiento y nivel de acceso ----------------------------------------------------------------------

def _vista_consentimiento(c):
    return ConsentimientoOut(aceptado=bool(c and c.aceptado_en), nivel_acceso=c.nivel_acceso if c and c.aceptado_en else 0,
                             proyectos_excluidos=list(c.proyectos_excluidos or []) if c else [],
                             permite_propuestas=bool(c and c.aceptado_en and c.permite_propuestas and c.nivel_acceso >= 1))


@router.get("/consentimiento", response_model=ConsentimientoOut)
def ver_consentimiento(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _vista_consentimiento(agentes.consentimiento(db, u.id))


@router.put("/consentimiento", response_model=ConsentimientoOut)
def fijar_consentimiento(datos: ConsentimientoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Aceptar la privacidad y elegir cuánto puede ver el agente. Revocar (aceptar=false) lo deja todo en cero."""
    excluidos = sorted(set(datos.proyectos_excluidos))
    for pid in excluidos:
        if db.get(Proyecto, pid) is None:
            raise HTTPException(422, f"No existe el proyecto {pid}.")
    c = agentes.consentimiento(db, u.id)
    if c is None:
        c = ConsentimientoIa(usuario_id=u.id)
        db.add(c)
    if datos.aceptar:
        c.aceptado_en = c.aceptado_en or datetime.now(timezone.utc)
        c.nivel_acceso, c.proyectos_excluidos = datos.nivel_acceso, excluidos
        c.permite_propuestas = bool(datos.permite_propuestas and datos.nivel_acceso >= 1)  # sin ver el proyecto no hay nada que proponer
    else:
        c.aceptado_en, c.nivel_acceso, c.proyectos_excluidos, c.permite_propuestas = None, 0, [], False
    db.commit()
    return _vista_consentimiento(c)


# ---- Chat -------------------------------------------------------------------------------------------------

@router.get("/estimar", response_model=EstimacionOut)
def estimar_costo(nivel: NivelPedido = "rapido", caracteres: int = Query(500, ge=0, le=50_000), agente: str = "asistente", sesion_id: Optional[int] = None,
                  db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """«Esta tarea cuesta hasta X créditos»: el máximo que se reservaría, antes de empezar. Un agente con varios pasos puede llegar a ese máximo en cada paso.
    Con «auto» responde con el nivel que el sistema elegiría ahora (con `sesion_id`, respetando el de esa conversación)."""
    cfg = agentes.AGENTES.get(agente)
    if cfg is None:
        raise HTTPException(422, "Ese agente no existe.")
    plan_ia.renovar(db, u.id)
    automatico = nivel == "auto"
    if automatico:
        nivel = auto.resolver(db, u.id, agente, caracteres, cfg["max_salida"], sesion_id)
    e = estimar(db, nivel, caracteres + 2500, cfg["max_salida"])  # + el prompt y las herramientas
    return EstimacionOut(nivel=nivel, automatico=automatico, tokens_entrada=e["tokens_entrada"], tokens_salida=e["tokens_salida"],
                         creditos_maximo=float(e["creditos"]) * cfg["max_pasos"], saldo=float(libro.saldo(db, u.id)))


@router.post("/chat", response_model=ChatOut)
def chat(datos: ChatIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    r = agentes.conversar(db, u.id, datos.mensaje, sesion_id=datos.sesion_id, proyecto_id=datos.proyecto_id, nivel_modelo=datos.nivel, agente=datos.agente)
    return ChatOut(**{**r, "creditos": float(r["creditos"]), "saldo": float(r["saldo"])})


@router.post("/voz", response_model=TranscripcionOut)
def nota_de_voz(audio: UploadFile = File(...), db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Transcribe una nota de voz (máx. 1 minuto). Devuelve el texto para que la persona lo revise; no guarda el audio."""
    r = voz.transcribir(db, u.id, audio.file.read(voz.MAX_BYTES + 1), audio.content_type or "")
    return TranscripcionOut(texto=r["texto"], creditos=float(r["creditos"]), saldo=float(r["saldo"]))


@router.get("/llamada", response_model=LlamadaEstadoOut)
def estado_de_llamada(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Si hay llamadas de voz y cuánto cuestan. La llamada en sí va por el WebSocket /ia/llamada/ws."""
    return llamada.estado(db, u.id)


@router.get("/sesiones", response_model=list[SesionOut])
def sesiones(db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return db.scalars(select(AgenteSesion).order_by(AgenteSesion.actualizado_en.desc()).limit(100)).all()


@router.get("/sesiones/{sesion_id}/mensajes", response_model=list[MensajeOut])
def mensajes_de(sesion_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    if db.get(AgenteSesion, sesion_id) is None:
        raise HTTPException(404, "No existe esa conversación.")
    return db.scalars(select(AgenteMensaje).where(AgenteMensaje.sesion_id == sesion_id).order_by(AgenteMensaje.id)).all()


@router.delete("/sesiones/{sesion_id}", status_code=204)
def borrar_sesion(sesion_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    s = db.get(AgenteSesion, sesion_id)
    if s is None:
        raise HTTPException(404, "No existe esa conversación.")
    db.delete(s)
    db.commit()


# ---- Propuestas: la IA propone, la persona decide -----------------------------------------------------------------

@router.get("/propuestas", response_model=list[PropuestaOut])
def listar_propuestas(proyecto_id: int | None = None, estado: str | None = None, limite: int = Query(50, ge=1, le=200),
                      db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    q = select(PropuestaIa).order_by(PropuestaIa.id.desc()).limit(limite)  # el filtro por dueño es automático
    if proyecto_id is not None:
        q = q.where(PropuestaIa.proyecto_id == proyecto_id)
    if estado:
        q = q.where(PropuestaIa.estado == estado)
    return db.scalars(q).all()


@router.get("/propuestas/{propuesta_id}", response_model=PropuestaOut)
def ver_propuesta(propuesta_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return propuestas._propuesta(db, propuesta_id)


@router.post("/propuestas/{propuesta_id}/aplicar", response_model=PropuestaOut)
def aplicar_propuesta(propuesta_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    """Solo la persona aplica. Usa los mismos servicios que los botones de la app; si algo falla a medias, no queda nada cambiado."""
    return propuestas.aplicar(db, propuesta_id)


@router.post("/propuestas/{propuesta_id}/rechazar", response_model=PropuestaOut)
def rechazar_propuesta(propuesta_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    return propuestas.rechazar(db, propuesta_id)


@router.post("/propuestas/{propuesta_id}/deshacer", response_model=PropuestaOut)
def deshacer_propuesta(propuesta_id: int, db: Session = Depends(get_db), _: Usuario = Depends(usuario_actual)):
    """Revierte lo aplicado. Lo que modificaste después se conserva y se avisa."""
    return propuestas.deshacer(db, propuesta_id)
