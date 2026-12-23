"""Configuración de la persona: datos de la empresa (con logo) y diseños de los formularios."""
from types import SimpleNamespace
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..exportadores.diseno import VARIABLES, DisenoDef
from ..exportadores.ejemplo import cronograma_ejemplo, proyecto_ejemplo
from ..exportadores.papel import OrientacionPagina, PapelFormulario
from ..exportadores.pdf import exportar_b1_pdf, exportar_b2_pdf
from ..exportadores.pdf_cronograma import exportar_cronograma_pdf
from ..services import configuracion as srv
from ..services import proyectos as proy_srv

router = APIRouter(tags=["configuración"])


class EmpresaIn(BaseModel):
    nombre: Optional[str] = Field(None, max_length=200)
    nit: Optional[str] = Field(None, max_length=40)
    direccion: Optional[str] = Field(None, max_length=300)
    ciudad: Optional[str] = Field(None, max_length=120)
    telefonos: Optional[list[str]] = Field(None, max_length=20)
    correo: Optional[str] = Field(None, max_length=200)
    sitio_web: Optional[str] = Field(None, max_length=200)
    eslogan: Optional[str] = Field(None, max_length=200)
    representante: Optional[str] = Field(None, max_length=200)
    cargo: Optional[str] = Field(None, max_length=120)
    registro_profesional: Optional[str] = Field(None, max_length=80)


@router.get("/configuracion/empresa")
def ver_empresa(db: Session = Depends(get_db)) -> dict:
    return srv.empresa_a_dict(srv.obtener_empresa(db))


@router.put("/configuracion/empresa")
def guardar_empresa(datos: EmpresaIn, db: Session = Depends(get_db)) -> dict:
    return srv.empresa_a_dict(srv.actualizar_empresa(db, datos.model_dump(exclude_unset=True)))


@router.put("/configuracion/empresa/logo")
async def subir_logo(archivo: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    contenido = await archivo.read(srv.MAX_LOGO_BYTES + 1)
    try:
        return srv.empresa_a_dict(srv.guardar_logo(db, contenido))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/configuracion/empresa/logo")
def ver_logo(db: Session = Depends(get_db)) -> Response:
    p = srv.obtener_empresa(db)
    if p.logo is None:
        raise HTTPException(status_code=404, detail="Todavía no hay un logo guardado.")
    return Response(content=p.logo, media_type=p.logo_tipo or "image/png", headers={"Cache-Control": "no-cache"})


@router.delete("/configuracion/empresa/logo")
def borrar_logo(db: Session = Depends(get_db)) -> dict:
    return srv.empresa_a_dict(srv.quitar_logo(db))


class DisenoIn(BaseModel):
    nombre: str
    definicion: dict


@router.get("/disenos")
def listar_disenos(db: Session = Depends(get_db)) -> dict:
    """Diseños (predefinidos y propios) y las variables que se pueden escribir en los textos del encabezado y el pie."""
    return {"disenos": srv.listar_disenos(db), "variables": [{"nombre": n, "descripcion": d} for n, d in VARIABLES]}


@router.post("/disenos", status_code=201)
def crear_diseno(datos: DisenoIn, db: Session = Depends(get_db)) -> dict:
    try:
        g = srv.guardar_diseno(db, datos.nombre, datos.definicion)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return next(d for d in srv.listar_disenos(db) if d["id"] == g.id)


@router.put("/disenos/{diseno_id}")
def actualizar_diseno(diseno_id: int, datos: DisenoIn, db: Session = Depends(get_db)) -> dict:
    try:
        g = srv.guardar_diseno(db, datos.nombre, datos.definicion, diseno_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return next(d for d in srv.listar_disenos(db) if d["id"] == g.id)


@router.delete("/disenos/{diseno_id}", status_code=204)
def borrar_diseno(diseno_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        srv.borrar_diseno(db, diseno_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return Response(status_code=204)


class VistaPreviaIn(BaseModel):
    definicion: dict  # el diseño tal como se está editando, sin guardar
    formulario: Literal["b1", "b2", "cronograma"] = "b1"
    papel: PapelFormulario = "carta"
    orientacion: OrientacionPagina = "vertical"
    proyecto_id: Optional[int] = None  # None = proyecto de ejemplo
    moneda: Optional[str] = None  # como en las descargas: sin indicar sale como lo eligió la persona en «Monedas»; «BOB» fuerza bolivianos
    muestra: bool = True  # solo los primeros ítems del proyecto (más rápido)


def _recortar(proyecto: dict, maximo: int) -> None:
    """Deja los primeros `maximo` ítems (para ver el diseño sin generar el proyecto entero)."""
    modulos, quedan = [], maximo
    for m in proyecto["modulos"]:
        if quedan <= 0:
            break
        m["items"] = m["items"][:quedan]
        quedan -= len(m["items"])
        modulos.append(m)
    proyecto["modulos"] = modulos


@router.post("/disenos/vista-previa")
def vista_previa(datos: VistaPreviaIn, db: Session = Depends(get_db)) -> Response:
    """PDF del formulario con el diseño que se está editando (sin guardarlo), con los datos reales de la empresa."""
    try:
        diseno = DisenoDef.model_validate(datos.definicion)
    except ValueError as e:
        raise HTTPException(status_code=422, detail="El diseño no es válido: revisa los colores y los tamaños.") from e
    if datos.formulario == "cronograma":
        return _vista_previa_cronograma(datos, diseno, db)
    from .proyectos import _datos_en_moneda  # aquí para no crear una dependencia circular entre los routers
    if datos.proyecto_id is None:
        # El ejemplo está en bolivianos; sale en la(s) moneda(s) que eligió la persona en «Monedas», como saldría cualquier proyecto en bolivianos.
        proyecto = _datos_en_moneda(db, SimpleNamespace(moneda="BOB", tc_valor=None, tc_fuente=None, tc_fecha=None), proyecto_ejemplo(), datos.moneda)
    else:
        fila = db.get(Proyecto, datos.proyecto_id)
        if fila is None:
            raise HTTPException(status_code=404, detail="Ese proyecto ya no existe.")
        # Igual que el PDF que se descarga (si no, el diseño se aprobaría viendo bolivianos y saldría en otra moneda).
        # Se convierte ANTES de recortar: los totales del módulo y del proyecto salen de todos los ítems, no solo de los que se dibujan.
        proyecto = _datos_en_moneda(db, fila, proy_srv.a_proyecto_out(fila).model_dump(mode="json"), datos.moneda)
    if datos.muestra and datos.proyecto_id is not None:
        _recortar(proyecto, 2 if datos.formulario == "b2" else 10)
    exportar = exportar_b1_pdf if datos.formulario == "b1" else exportar_b2_pdf
    contenido = exportar(proyecto, datos.papel, datos.orientacion, diseno, srv.empresa_para_exportar(db))
    return Response(content=contenido, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="vista-previa.pdf"'})


def _vista_previa_cronograma(datos: VistaPreviaIn, diseno: DisenoDef, db: Session) -> Response:
    """Cronograma (tabla + Gantt) con el diseño que se está editando: el del proyecto elegido con sus valores por defecto, o uno de ejemplo."""
    from ..schemas import CronogramaIn
    from ..services import cronograma as crono_srv
    if datos.proyecto_id is None:
        proyecto, crono = cronograma_ejemplo()
    else:
        fila = db.get(Proyecto, datos.proyecto_id)
        if fila is None:
            raise HTTPException(status_code=404, detail="Ese proyecto ya no existe.")
        try:
            crono = crono_srv.calcular_cronograma(fila, CronogramaIn()).model_dump(mode="json")
            if datos.muestra:  # se calcula con todo y se dibujan las primeras tareas
                crono["actividades"] = crono["actividades"][:12]
                usados = {a["modulo_id"] for a in crono["actividades"]}
                crono["modulos"] = [m for m in crono["modulos"] if m["id"] in usados]
        except (ValueError, LookupError) as e:
            raise HTTPException(status_code=422, detail=f"No se pudo calcular el cronograma de ese proyecto: {e}") from e
        proyecto = {"nombre": fila.nombre, "entidad": getattr(fila, "entidad", "") or ""}
    empresa = srv.empresa_para_exportar(db)
    contenido = exportar_cronograma_pdf(proyecto, crono, empresa.get("nombre") if empresa else None, diseno=diseno, datos_empresa=empresa)
    return Response(content=contenido, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="vista-previa.pdf"'})
