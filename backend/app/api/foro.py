"""Foro de la comunidad. Mirar (categorías, lista y temas) es público: no pide sesión. Abrir temas, responder, «me sirvió» y reportar sí.

Las reglas (quién puede qué, límites, moderación) viven en services/foro.py; aquí solo se arma la petición.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth.dependencias import admin_actual, usuario_actual
from ..db.models import Usuario
from ..db.session import get_db
from ..services import foro as srv
from .comunidad import usuario_opcional

router = APIRouter(prefix="/foro", tags=["foro"])


def _ok(fn):
    try:
        return fn()
    except srv.ErrorForo as e:
        raise HTTPException(status_code=e.codigo, detail=e.mensaje) from e


def _uid(u: Optional[Usuario]) -> Optional[int]:
    return u.id if u else None


def _admin(u: Optional[Usuario]) -> bool:
    return bool(u and u.rol == "admin")


class TemaIn(BaseModel):
    categoria: str = Field(max_length=20)
    titulo: str = Field(max_length=400)     # el servicio da el mensaje claro si pasa de 160; esto solo frena abusos
    texto: str = Field(max_length=20000)


class EditarTemaIn(BaseModel):
    categoria: Optional[str] = Field(default=None, max_length=20)
    titulo: Optional[str] = Field(default=None, max_length=400)
    texto: Optional[str] = Field(default=None, max_length=20000)


class RespuestaIn(BaseModel):
    texto: str = Field(max_length=20000)


class SolucionIn(BaseModel):
    respuesta_id: Optional[int] = None


class CerradoIn(BaseModel):
    cerrado: bool


class FijadoIn(BaseModel):
    fijado: bool


class OcultarIn(BaseModel):
    motivo: str = Field(default="", max_length=300)


class ReporteForoIn(BaseModel):
    motivo: Literal["spam", "ofensivo", "suplantacion", "datos_falsos", "derechos", "otro"]
    detalle: Optional[str] = Field(default=None, max_length=1000)
    tema_id: Optional[int] = None
    respuesta_id: Optional[int] = None


# ---- lo público -------------------------------------------------------------------------------------------------
@router.get("/resumen")
def resumen(db: Session = Depends(get_db)):
    return srv.resumen(db)


@router.get("/temas")
def temas(categoria: str = "", q: str = "", orden: str = "actividad", pagina: int = 1, por_pagina: int = 20, mios: bool = False,
          db: Session = Depends(get_db), u: Optional[Usuario] = Depends(usuario_opcional)):
    return _ok(lambda: srv.listar(db, _uid(u), _admin(u), categoria, q, orden, pagina, por_pagina, mios))


@router.get("/temas/{tema_id}")
def ver_tema(tema_id: int, db: Session = Depends(get_db), u: Optional[Usuario] = Depends(usuario_opcional)):
    return _ok(lambda: srv.detalle(db, tema_id, _uid(u), _admin(u)))


# ---- con sesión -------------------------------------------------------------------------------------------------
@router.post("/temas", status_code=201)
def abrir_tema(d: TemaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    t = _ok(lambda: srv.crear_tema(db, u.id, d.categoria, d.titulo, d.texto))
    return srv.detalle(db, t.id, u.id, _admin(u), contar_vista=False)


@router.patch("/temas/{tema_id}")
def editar_tema(tema_id: int, d: EditarTemaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.editar_tema(db, u.id, tema_id, d.model_dump(exclude_unset=True, exclude_none=True)))
    return srv.detalle(db, tema_id, u.id, _admin(u), contar_vista=False)


@router.delete("/temas/{tema_id}", status_code=204)
def borrar_tema(tema_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.borrar_tema(db, u.id, _admin(u), tema_id))


@router.post("/temas/{tema_id}/respuestas", status_code=201)
def responder(tema_id: int, d: RespuestaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.responder(db, u.id, tema_id, d.texto))
    return srv.detalle(db, tema_id, u.id, _admin(u), contar_vista=False)


@router.patch("/respuestas/{resp_id}")
def editar_respuesta(resp_id: int, d: RespuestaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    r = _ok(lambda: srv.editar_respuesta(db, u.id, resp_id, d.texto))
    return srv.detalle(db, r.tema_id, u.id, _admin(u), contar_vista=False)


@router.delete("/respuestas/{resp_id}", status_code=204)
def borrar_respuesta(resp_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.borrar_respuesta(db, u.id, _admin(u), resp_id))


@router.put("/temas/{tema_id}/me-sirve")
def me_sirve_tema(tema_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.me_sirve(db, u.id, "tema", tema_id, _admin(u)))


@router.put("/respuestas/{resp_id}/me-sirve")
def me_sirve_respuesta(resp_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.me_sirve(db, u.id, "respuesta", resp_id, _admin(u)))


@router.put("/temas/{tema_id}/solucion")
def marcar_solucion(tema_id: int, d: SolucionIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.marcar_util(db, u.id, _admin(u), tema_id, d.respuesta_id))


@router.put("/temas/{tema_id}/cerrado")
def cerrar_tema(tema_id: int, d: CerradoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.cerrar(db, u.id, _admin(u), tema_id, d.cerrado))


@router.post("/reportes", status_code=201)
def reportar(d: ReporteForoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.reportar(db, u.id, d.motivo, d.detalle, d.tema_id, d.respuesta_id))


# ---- moderación (solo administradores) --------------------------------------------------------------------------
@router.put("/temas/{tema_id}/fijado")
def fijar_tema(tema_id: int, d: FijadoIn, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    return _ok(lambda: srv.fijar(db, tema_id, d.fijado))


@router.post("/temas/{tema_id}/ocultar", status_code=204)
def ocultar_tema(tema_id: int, d: OcultarIn, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.ocultar_tema(db, tema_id, d.motivo))


@router.post("/temas/{tema_id}/restaurar", status_code=204)
def restaurar_tema(tema_id: int, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.ocultar_tema(db, tema_id, "", restaurar=True))


@router.post("/respuestas/{resp_id}/ocultar", status_code=204)
def ocultar_respuesta(resp_id: int, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.ocultar_respuesta(db, resp_id))


@router.post("/respuestas/{resp_id}/restaurar", status_code=204)
def restaurar_respuesta(resp_id: int, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.ocultar_respuesta(db, resp_id, restaurar=True))
