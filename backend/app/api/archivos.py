from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..services import archivos as srv

from ..planes.limites import ErrorLimite

router = APIRouter(prefix="/archivos", tags=["archivos"])


def _proyecto(db: Session, pid: int) -> Proyecto:
    p = db.get(Proyecto, pid)
    if p is None:
        raise HTTPException(404, "El proyecto no existe.")
    return p


@router.post("/abrir", status_code=201)
def abrir(archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    nombre = (archivo.filename or "").lower()
    lector = {".rino": srv.abrir_rino, ".ddp": srv.importar_ddp}.get(nombre[nombre.rfind("."):])
    contenido = archivo.file.read(25 * 1024 * 1024 + 1)
    if lector is None or len(contenido) > 25 * 1024 * 1024:
        raise HTTPException(400, "Elige un archivo .rino o .DDP de hasta 25 MB.")
    try:
        if lector is srv.importar_ddp:  # PRESCOM: además del proyecto, el resultado de la comprobación contra los precios del archivo
            p, informe = srv.importar_ddp_con_informe(db, contenido)
            return {"id": p.id, "informe": informe}
        if lector is srv.abrir_rino:  # .rino: dice si el modelo de cálculo del proyecto ya existe entre los modelos de esta instalación
            p, modelo = srv.abrir_rino_con_informe(db, contenido)
            return {"id": p.id, "informe": {"modelo": modelo, "mensaje": modelo.get("mensaje"), "coincide": True}}
        return {"id": lector(db, contenido).id}
    except ErrorLimite:
        db.rollback()
        raise  # el tope del plan se responde como tal (403), no como «archivo inválido»
    except Exception as e:
        db.rollback()
        raise HTTPException(422, f"No se pudo abrir el archivo: {e}") from e


@router.get("/{pid}/rino")
def rino(pid: int, db: Session = Depends(get_db)):
    return Response(srv.guardar_rino(_proyecto(db, pid)), media_type="application/octet-stream")


@router.get("/{pid}/ddp")
def ddp(pid: int, db: Session = Depends(get_db)):
    try:
        datos, avisos = srv.exportar_ddp(_proyecto(db, pid))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return Response(datos, media_type="application/octet-stream", headers={"X-Avisos": quote("; ".join(avisos))})
