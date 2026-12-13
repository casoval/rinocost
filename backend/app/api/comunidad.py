"""Comunidad. Mirar (catálogo, publicación, perfil) es público: no pide sesión. Publicar, llevar a la cuenta, calificar y comentar sí.

Con o sin sesión, la regla de quién ve qué vive en services/comunidad.py (`puede_ver`); aquí solo se arma la petición.
"""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import servicio
from ..auth.dependencias import admin_actual, token_de, usuario_actual
from ..db.models import Usuario
from ..db.session import get_db
from ..services import comunidad as srv

router = APIRouter(prefix="/comunidad", tags=["comunidad"])


def usuario_opcional(request: Request, db: Session = Depends(get_db)) -> Optional[Usuario]:
    """La persona con sesión, o None si es una visita. NO marca la sesión con dueño: lo público se lee sin filtro de dueño."""
    u = servicio.usuario_de_token(db, token_de(request))
    return u if u is not None and u.activo else None


def _ok(fn):
    try:
        return fn()
    except srv.ErrorComunidad as e:
        raise HTTPException(status_code=e.codigo, detail=e.mensaje) from e


def _uid(u: Optional[Usuario]) -> Optional[int]:
    return u.id if u else None


class PublicarIn(BaseModel):
    tipo: Literal["biblioteca", "plantilla", "proyecto"]
    objeto_id: int
    titulo: str = Field(max_length=200)
    descripcion: Optional[str] = Field(default=None, max_length=2000)
    visibilidad: Literal["publica", "usuarios", "privada"] = "publica"
    comentarios_habilitados: bool = True
    correos: list[str] = Field(default_factory=list, max_length=100)
    precios_ciudad: Optional[str] = Field(default=None, max_length=120)   # de qué ciudad son los precios (si no, la de la región o la del perfil)
    precios_moneda: Optional[str] = Field(default=None, max_length=3)
    precios_fecha: Optional[date] = None                                   # a qué fecha están al día (si no, hoy)
    item_ids: Optional[list[int]] = Field(default=None, max_length=20000)  # compartir solo estos ítems (None = todo)


class EditarPublicacionIn(BaseModel):
    titulo: Optional[str] = Field(default=None, max_length=200)
    descripcion: Optional[str] = Field(default=None, max_length=2000)
    visibilidad: Optional[Literal["publica", "usuarios", "privada"]] = None
    comentarios_habilitados: Optional[bool] = None
    precios_ciudad: Optional[str] = Field(default=None, max_length=120)
    precios_moneda: Optional[str] = Field(default=None, max_length=3)
    precios_fecha: Optional[date] = None
    item_ids: Optional[list[int]] = Field(default=None, max_length=20000)


class PerfilIn(BaseModel):
    alias: Optional[str] = Field(default=None, max_length=40)
    bio: Optional[str] = Field(default=None, max_length=300)
    ciudad: Optional[str] = Field(default=None, max_length=120)


class ReporteIn(BaseModel):
    usuario_id: int
    motivo: Literal["spam", "ofensivo", "suplantacion", "datos_falsos", "derechos", "otro"]
    detalle: Optional[str] = Field(default=None, max_length=1000)
    publicacion_id: Optional[int] = None
    comentario_id: Optional[int] = None


class ResolverReporteIn(BaseModel):
    decision: Literal["atendido", "descartado"]
    nota: str = Field(default="", max_length=500)
    retirar_publicacion: bool = False
    suspender_cuenta: bool = False


class AccesoIn(BaseModel):
    correos: list[str] = Field(max_length=100)


class LlevarIn(BaseModel):
    destino: Literal["nueva", "existente"] = "nueva"
    biblioteca_id: Optional[int] = None
    nombre: Optional[str] = Field(default=None, max_length=200)
    item_ids: Optional[list[int]] = Field(default=None, max_length=20000)     # None = todo
    grupo_ids: Optional[list[int]] = Field(default=None, max_length=2000)
    modulo_ids: Optional[list[int]] = Field(default=None, max_length=2000)


class CalificarIn(BaseModel):
    estrellas: int = Field(ge=1, le=5)


class ComentarioIn(BaseModel):
    texto: str = Field(max_length=5000)


class RetirarIn(BaseModel):
    motivo: str = Field(default="", max_length=300)


# ---- lo público -------------------------------------------------------------------------------------------------
@router.get("/resumen")
def resumen(db: Session = Depends(get_db)):
    return srv.resumen(db)


@router.get("/publicaciones")
def catalogo(q: str = "", tipo: str = "", orden: str = "recientes", pagina: int = 1, por_pagina: int = 24, ciudad: str = "",
             db: Session = Depends(get_db), u: Optional[Usuario] = Depends(usuario_opcional)):
    return _ok(lambda: srv.catalogo(db, _uid(u), q, tipo, orden, None, pagina, por_pagina, ciudad))


@router.get("/publicaciones/{pub_id}")
def ver(pub_id: int, db: Session = Depends(get_db), u: Optional[Usuario] = Depends(usuario_opcional)):
    return _ok(lambda: srv.detalle(db, pub_id, _uid(u), bool(u and u.rol == "admin")))


@router.get("/usuarios/{usuario_id}")
def ver_perfil(usuario_id: int, db: Session = Depends(get_db), u: Optional[Usuario] = Depends(usuario_opcional)):
    return _ok(lambda: srv.perfil(db, usuario_id, _uid(u)))


@router.get("/usuarios/{usuario_id}/foto")
def foto(usuario_id: int, db: Session = Depends(get_db)):
    """Foto de perfil (pública, como el perfil). La dirección lleva `?v=` con la versión, así el navegador la guarda sin riesgo de verla vieja."""
    datos = srv.foto_de(db, usuario_id)
    if datos is None:
        raise HTTPException(404, "Esa persona no tiene foto.")
    return Response(content=datos, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"})


# ---- con sesión -------------------------------------------------------------------------------------------------
@router.get("/perfil")
def mi_perfil(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return srv.mi_perfil(db, u.id)


@router.put("/perfil")
def guardar_perfil(d: PerfilIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.guardar_perfil(db, u.id, u.rol == "admin", d.model_dump(exclude_unset=True)))


@router.put("/perfil/foto")
def subir_foto(archivo: UploadFile = File(...), db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    datos = archivo.file.read(srv.MAX_FOTO_BYTES + 1)   # nunca se lee más del máximo
    return _ok(lambda: srv.guardar_foto(db, u.id, datos))


@router.delete("/perfil/foto")
def quitar_foto(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return srv.quitar_foto(db, u.id)


@router.post("/reportes", status_code=201)
def reportar(d: ReporteIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.reportar(db, u.id, d.usuario_id, d.motivo, d.detalle, d.publicacion_id, d.comentario_id))


@router.get("/mias")
def mias(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return srv.mias(db, u.id)


@router.get("/mio/{tipo}/{objeto_id}")
def contenido_propio(tipo: str, objeto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.contenido_propio(db, tipo, objeto_id))


@router.post("/publicaciones", status_code=201)
def publicar(d: PublicarIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    pub = _ok(lambda: srv.publicar(db, u.id, d.tipo, d.objeto_id, d.titulo, d.descripcion, d.visibilidad, d.comentarios_habilitados, d.correos,
                                   d.precios_ciudad, d.precios_moneda, d.precios_fecha, d.item_ids))
    return srv.detalle(db, pub.id, u.id)


@router.patch("/publicaciones/{pub_id}")
def editar(pub_id: int, d: EditarPublicacionIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.editar(db, u.id, pub_id, d.model_dump(exclude_unset=True)))
    return srv.detalle(db, pub_id, u.id)


@router.delete("/publicaciones/{pub_id}", status_code=204)
def despublicar(pub_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.despublicar(db, u.id, pub_id))


@router.put("/publicaciones/{pub_id}/acceso")
def acceso(pub_id: int, d: AccesoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.actualizar_acceso(db, u.id, pub_id, d.correos))


@router.post("/publicaciones/{pub_id}/llevar", status_code=201)
def llevar(pub_id: int, d: LlevarIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    return _ok(lambda: srv.llevar(db, u.id, u.rol == "admin", pub_id, d.destino, d.biblioteca_id, d.nombre, d.item_ids, d.grupo_ids, d.modulo_ids))


@router.put("/publicaciones/{pub_id}/calificacion", status_code=204)
def calificar(pub_id: int, d: CalificarIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.calificar(db, u.id, pub_id, d.estrellas))


@router.delete("/publicaciones/{pub_id}/calificacion", status_code=204)
def quitar_calificacion(pub_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.quitar_calificacion(db, u.id, pub_id))


@router.post("/publicaciones/{pub_id}/comentarios", status_code=201)
def comentar(pub_id: int, d: ComentarioIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.comentar(db, u.id, pub_id, d.texto))
    return srv.detalle(db, pub_id, u.id, u.rol == "admin")


@router.delete("/comentarios/{comentario_id}", status_code=204)
def borrar_comentario(comentario_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    _ok(lambda: srv.borrar_comentario(db, u.id, u.rol == "admin", comentario_id))


# ---- moderación (solo administradores) ----------------------------------------------------------------------------
@router.post("/publicaciones/{pub_id}/retirar", status_code=204)
def retirar(pub_id: int, d: RetirarIn, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.retirar(db, pub_id, d.motivo))


@router.post("/publicaciones/{pub_id}/restaurar", status_code=204)
def restaurar(pub_id: int, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    _ok(lambda: srv.retirar(db, pub_id, "", restaurar=True))


@router.get("/reportes")
def ver_reportes(estado: str = "pendiente", pagina: int = 1, por_pagina: int = 30, db: Session = Depends(get_db), _a: Usuario = Depends(admin_actual)):
    return _ok(lambda: srv.listar_reportes(db, estado, pagina, por_pagina))


@router.post("/reportes/{reporte_id}/resolver")
def resolver_reporte(reporte_id: int, d: ResolverReporteIn, request: Request, db: Session = Depends(get_db), a: Usuario = Depends(admin_actual)):
    ip = request.client.host if request.client else None
    return _ok(lambda: srv.resolver_reporte(db, a.id, reporte_id, d.decision, d.nota, d.retirar_publicacion, d.suspender_cuenta, ip))
