import logging
import time
from pathlib import Path
from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from contextlib import contextmanager

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select

from ..db.models import Apu, ApuLinea, Biblioteca, GrupoApu, Recurso
from ..db.session import get_db
from ..importers.biblioteca_excel import AlertaFila
from ..importers.biblioteca_excel import aplicar_fecha, crear_plantilla_bytes
from ..schemas import (AlertaFilaOut, ApuBibDetalleOut, ApuBibIn, ApuOtraOut, ApuResumenOut, BibliotecaCambios, BibliotecaIn, BibliotecaOut,
                       CalculoItemOut, CopiarApusIn, GrupoIn, GrupoOut, ImportacionBibliotecaOut, LineaBibIn, LineaBibOut,
                       ItemRefOut, ItemUsoOut, OrdenBibliotecasIn, RecursoBibIn, RecursoBibOut, ResultadoBusquedaOut, ResultadoCopiaOut)
from ..services import bibliotecas as srv
from ..services import costos as costos_srv
from ..services import editor_biblioteca as ed
from ..services import excel_biblioteca, intercambio
from .subida import leer_biblioteca_subida

_log = logging.getLogger("uvicorn.error")  # uvicorn muestra INFO por defecto
router = APIRouter(prefix="/bibliotecas", tags=["bibliotecas"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("", response_model=list[BibliotecaOut])
def listar(db: Session = Depends(get_db)):
    return srv.listar(db)


@router.get("/plantilla.xlsx")
def plantilla():
    """Plantilla de Excel para cargar una biblioteca (una fila por recurso de cada APU)."""
    return Response(content=crear_plantilla_bytes(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="plantilla-biblioteca.xlsx"'})


@router.post("/importar-excel", response_model=ImportacionBibliotecaOut, status_code=201)
def importar_excel(archivo: UploadFile = File(...), nombre: Optional[str] = Form(None), fecha: Optional[date] = Form(None),
                   db: Session = Depends(get_db)):
    """`fecha`: la que se pone a lo que el Excel trae sin fecha (si no se envía, la de hoy)."""
    t0 = time.perf_counter()
    resultado = leer_biblioteca_subida(archivo)
    t1 = time.perf_counter()
    aplicar_fecha(resultado, fecha or date.today())
    titulo = (nombre or "").strip() or Path(archivo.filename or "Biblioteca").stem
    biblioteca = srv.crear_desde_excel(db, titulo, resultado)
    t2 = time.perf_counter()
    excel_biblioteca.completar(db, biblioteca, resultado)
    t3 = time.perf_counter()
    _, avisos = intercambio.agregar_recursos(db, biblioteca, resultado)
    t4 = time.perf_counter()
    resultado.alertas.extend(AlertaFila("advertencia", "recurso_con_otro_precio", m) for m in avisos)
    _log.info("importar-excel %s: %d ítems, %d recursos | leer %.1fs, crear %.1fs, completar %.1fs, recursos %.1fs, total %.1fs",
              archivo.filename, len(resultado.apus), len(resultado.recursos), t1 - t0, t2 - t1, t3 - t2, t4 - t3, t4 - t0)
    return ImportacionBibliotecaOut(
        biblioteca=srv.a_biblioteca_out(biblioteca),
        alertas=[AlertaFilaOut(nivel=a.nivel, codigo=a.codigo, mensaje=a.mensaje, fila=a.fila) for a in resultado.alertas],
    )


def _o_404(db: Session, biblioteca_id: int) -> Biblioteca:
    b = db.get(Biblioteca, biblioteca_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Biblioteca no encontrada.")
    return b


class CambioBibIn(BaseModel):
    moneda: str


@router.post("/{biblioteca_id}/actualizar-cambio")
def actualizar_cambio(biblioteca_id: int, datos: CambioBibIn, db: Session = Depends(get_db)) -> dict:
    """Vuelve a calcular, con tu cambio de hoy, los precios de esta biblioteca que escribiste en esa moneda (lo escrito en bolivianos no se toca)."""
    b = _o_404(db, biblioteca_id)
    with _errores():
        return ed.actualizar_precios_desde_origen(db, b, datos.moneda)


@router.get("/{biblioteca_id}/apus", response_model=list[ApuResumenOut])
def apus(biblioteca_id: int, modelo: Optional[str] = None, db: Session = Depends(get_db),
         despues: Optional[int] = None, limite: Annotated[Optional[int], Query(ge=1, le=1000)] = None,
         ids: Annotated[Optional[list[int]], Query(max_length=200)] = None, recurso_id: Optional[int] = None):
    """Ítems de la biblioteca. Con `modelo` (p. ej. `predefinido:bolivia_b2` o `perfil:3`) cada uno trae también su precio con ese cálculo."""
    b = _o_404(db, biblioteca_id)
    with _errores():
        m = costos_srv.resolver_modelo(db, modelo) if modelo else None
    return srv.listar_apus(db, b, m, despues, limite, ids, recurso_id)


@router.delete("/{biblioteca_id}", status_code=204)
def borrar(biblioteca_id: int, db: Session = Depends(get_db)):
    db.delete(_o_404(db, biblioteca_id))
    db.commit()
    return Response(status_code=204)


# ======================================================================================================================
# Editor: bibliotecas desde cero, grupos, recursos (materiales, mano de obra, equipo), ítems y sus líneas
# ======================================================================================================================
@contextmanager
def _errores():
    try:
        yield
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


def _txt(v) -> Optional[str]:
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def _grupo_404(db: Session, gid: int) -> GrupoApu:
    g = db.get(GrupoApu, gid)
    if g is None:
        raise HTTPException(status_code=404, detail="Grupo no encontrado.")
    return g


def _recurso_404(db: Session, rid: int) -> Recurso:
    r = db.get(Recurso, rid)
    if r is None:
        raise HTTPException(status_code=404, detail="Recurso no encontrado.")
    return r


def _apu_404(db: Session, aid: int) -> Apu:
    a = db.get(Apu, aid)
    if a is None or a.biblioteca_id is None:
        raise HTTPException(status_code=404, detail="Ítem de biblioteca no encontrado.")
    return a


def _detalle(a: Apu, avisos: Optional[list[str]] = None) -> ApuBibDetalleOut:
    costo = ed.costo_directo(a)
    lineas = []
    for l in a.lineas:
        imp = None if l.cantidad is None or l.precio_unitario is None else f"{l.cantidad * l.precio_unitario:.2f}"
        lineas.append(LineaBibOut(id=l.id, recurso_id=l.recurso_id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad,
                                  cantidad=_txt(l.cantidad), precio_unitario=_txt(l.precio_unitario), importe=imp,
                                  origen_rendimiento=l.origen_rendimiento))
    return ApuBibDetalleOut(fecha=a.fecha, id=a.id, biblioteca_id=a.biblioteca_id, codigo=a.codigo, nombre=a.nombre, unidad=a.unidad, grupo_id=a.grupo_id,
                            costo_directo=None if costo is None else f"{costo:.2f}", lineas=lineas, avisos=avisos or [])


MAX_ITEMS_POR_RECURSO = 5  # vista rápida en la fila; la lista completa se pide aparte (/recursos/{id}/items)


def _recurso_out(r: Recurso, usos: int = 0, biblioteca: Optional[str] = None, items: Optional[list] = None) -> RecursoBibOut:
    items = items or []
    return RecursoBibOut(id=r.id, tipo=r.tipo, nombre=r.nombre, unidad=r.unidad, precio_referencia=_txt(r.precio_referencia), codigo=r.codigo, grupo=r.grupo, fecha_cotizacion=r.fecha_cotizacion,
                         usos=usos, biblioteca_nombre=biblioteca, en_items_total=len(items),
                         en_items=[ItemRefOut(id=i, nombre=n) for i, n in items[:MAX_ITEMS_POR_RECURSO]])


class GrupoCambios(BaseModel):
    nombre: Optional[str] = None
    padre_id: Optional[int] = None
    orden: Optional[int] = None


class RecursoCambios(BaseModel):
    codigo: Optional[str] = None
    grupo: Optional[str] = None
    fecha_cotizacion: Optional[date] = None
    nombre: Optional[str] = None
    unidad: Optional[str] = None
    precio_referencia: Optional[Decimal] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class ApuCambios(BaseModel):
    nombre: Optional[str] = None
    unidad: Optional[str] = None
    grupo_id: Optional[int] = None
    codigo: Optional[str] = None


class LineaCambios(BaseModel):
    cantidad: Optional[Decimal] = None
    precio_unitario: Optional[Decimal] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)
    origen_rendimiento: Optional[str] = None


class CopiarRecursoIn(BaseModel):
    recurso_id: int


@router.post("", response_model=BibliotecaOut, status_code=201)
def crear_vacia(datos: BibliotecaIn, db: Session = Depends(get_db)):
    """Biblioteca nueva y vacía: la persona crea sus propios ítems y recursos."""
    with _errores():
        return srv.a_biblioteca_out(ed.crear_biblioteca(db, datos.nombre, datos.descripcion))


@router.patch("/{biblioteca_id}", response_model=BibliotecaOut)
def renombrar(biblioteca_id: int, datos: BibliotecaCambios, db: Session = Depends(get_db)):
    with _errores():
        return srv.a_biblioteca_out(ed.actualizar_biblioteca(db, _o_404(db, biblioteca_id), datos.nombre, datos.descripcion, datos.prioridad))


# ---- grupos
@router.get("/{biblioteca_id}/grupos", response_model=list[GrupoOut])
def grupos(biblioteca_id: int, db: Session = Depends(get_db)):
    b = _o_404(db, biblioteca_id)
    cuentas = dict(db.execute(select(Apu.grupo_id, func.count()).where(Apu.biblioteca_id == b.id, Apu.grupo_id.is_not(None)).group_by(Apu.grupo_id)).all())
    return [GrupoOut(id=g.id, nombre=g.nombre, padre_id=g.padre_id, orden=g.orden, items=int(cuentas.get(g.id, 0))) for g in b.grupos]


@router.post("/{biblioteca_id}/grupos", response_model=GrupoOut, status_code=201)
def crear_grupo(biblioteca_id: int, datos: GrupoIn, db: Session = Depends(get_db)):
    with _errores():
        g = ed.crear_grupo(db, _o_404(db, biblioteca_id), datos.nombre, datos.padre_id)
    return GrupoOut(id=g.id, nombre=g.nombre, padre_id=g.padre_id, orden=g.orden, items=0)


@router.patch("/grupos/{grupo_id}", response_model=GrupoOut)
def cambiar_grupo(grupo_id: int, datos: GrupoCambios, db: Session = Depends(get_db)):
    g = _grupo_404(db, grupo_id)
    with _errores():
        ed.actualizar_grupo(db, g, datos.nombre, datos.padre_id, "padre_id" in datos.model_fields_set, datos.orden)
    n = db.scalar(select(func.count()).select_from(Apu).where(Apu.grupo_id == g.id)) or 0
    return GrupoOut(id=g.id, nombre=g.nombre, padre_id=g.padre_id, orden=g.orden, items=int(n))


@router.delete("/grupos/{grupo_id}", status_code=204)
def borrar_grupo(grupo_id: int, db: Session = Depends(get_db)):
    ed.borrar_grupo(db, _grupo_404(db, grupo_id))
    return Response(status_code=204)


# ---- recursos
@router.get("/{biblioteca_id}/recursos", response_model=list[RecursoBibOut])
def recursos(biblioteca_id: int, tipo: Optional[str] = None, q: Optional[str] = None, db: Session = Depends(get_db)):
    b = _o_404(db, biblioteca_id)
    donde = intercambio.items_por_recurso(db, b)  # en qué ítems se usa cada recurso
    return [_recurso_out(r, usos, items=donde.get(r.id)) for r, usos in ed.listar_recursos(db, b, tipo, q)]


@router.post("/{biblioteca_id}/recursos", response_model=RecursoBibOut, status_code=201)
def crear_recurso(biblioteca_id: int, datos: RecursoBibIn, db: Session = Depends(get_db)):
    with _errores():
        return _recurso_out(ed.crear_recurso(db, _o_404(db, biblioteca_id), datos.tipo, datos.nombre, datos.unidad, datos.precio_referencia, datos.codigo, datos.grupo, datos.fecha_cotizacion, datos.moneda))


@router.get("/{biblioteca_id}/recursos-de-otras", response_model=list[RecursoBibOut])
def recursos_de_otras(biblioteca_id: int, q: str, tipo: Optional[str] = None, db: Session = Depends(get_db)):
    """Busca en tus OTRAS bibliotecas, para traer un recurso a esta."""
    _o_404(db, biblioteca_id)
    return [_recurso_out(r, 0, nombre) for r, nombre in ed.buscar_recursos_otras_bibliotecas(db, q, tipo, biblioteca_id)]


@router.post("/{biblioteca_id}/recursos/copiar", response_model=RecursoBibOut, status_code=201)
def copiar_recurso(biblioteca_id: int, datos: CopiarRecursoIn, db: Session = Depends(get_db)):
    with _errores():
        return _recurso_out(ed.copiar_recurso(db, _o_404(db, biblioteca_id), datos.recurso_id))


@router.patch("/recursos/{recurso_id}", response_model=RecursoBibOut)
def cambiar_recurso(recurso_id: int, datos: RecursoCambios, db: Session = Depends(get_db)):
    r = _recurso_404(db, recurso_id)
    with _errores():
        ed.actualizar_recurso(db, r, datos.nombre, datos.unidad, datos.precio_referencia, "precio_referencia" in datos.model_fields_set,
                              datos.model_dump(exclude_unset=True, include={"codigo", "grupo", "fecha_cotizacion"}), datos.moneda)
    return _recurso_out(r)


@router.delete("/recursos/{recurso_id}", status_code=204)
def borrar_recurso(recurso_id: int, forzar: bool = False, db: Session = Depends(get_db)):
    with _errores():
        ed.borrar_recurso(db, _recurso_404(db, recurso_id), forzar)
    return Response(status_code=204)


# ---- ítems y líneas
@router.post("/{biblioteca_id}/apus", response_model=ApuBibDetalleOut, status_code=201)
def crear_apu(biblioteca_id: int, datos: ApuBibIn, db: Session = Depends(get_db)):
    with _errores():
        return _detalle(ed.crear_apu(db, _o_404(db, biblioteca_id), datos.nombre, datos.unidad, datos.grupo_id, datos.codigo, datos.fecha))


@router.get("/apus/{apu_id}", response_model=ApuBibDetalleOut)
def detalle_apu(apu_id: int, db: Session = Depends(get_db)):
    return _detalle(_apu_404(db, apu_id))


@router.patch("/apus/{apu_id}", response_model=ApuBibDetalleOut)
def cambiar_apu(apu_id: int, datos: ApuCambios, db: Session = Depends(get_db)):
    a = _apu_404(db, apu_id)
    with _errores():
        ed.actualizar_apu(db, a, datos.nombre, datos.unidad, datos.grupo_id, "grupo_id" in datos.model_fields_set, datos.codigo)
        if "fecha" in datos.model_fields_set:
            a.fecha = datos.fecha
            db.commit()
    return _detalle(a)


@router.delete("/apus/{apu_id}", status_code=204)
def borrar_apu(apu_id: int, db: Session = Depends(get_db)):
    ed.borrar_apu(db, _apu_404(db, apu_id))
    return Response(status_code=204)


@router.post("/apus/{apu_id}/duplicar", response_model=ApuBibDetalleOut, status_code=201)
def duplicar_apu(apu_id: int, db: Session = Depends(get_db)):
    return _detalle(ed.duplicar_apu(db, _apu_404(db, apu_id)))


@router.post("/apus/{apu_id}/lineas", response_model=ApuBibDetalleOut, status_code=201)
def agregar_linea(apu_id: int, datos: LineaBibIn, db: Session = Depends(get_db)):
    a = _apu_404(db, apu_id)
    with _errores():
        _l, avisos = ed.agregar_linea(db, a, recurso_id=datos.recurso_id, tipo=datos.tipo, nombre=datos.nombre, unidad=datos.unidad,
                                      cantidad=datos.cantidad, precio=datos.precio_unitario, origen_rendimiento=datos.origen_rendimiento, moneda=datos.moneda)
    return _detalle(a, avisos)


@router.patch("/lineas/{linea_id}", response_model=ApuBibDetalleOut)
def cambiar_linea(linea_id: int, datos: LineaCambios, db: Session = Depends(get_db)):
    l = db.get(ApuLinea, linea_id)
    if l is None:
        raise HTTPException(status_code=404, detail="Línea no encontrada.")
    with _errores():
        ed.actualizar_linea(db, l, datos.cantidad, datos.precio_unitario, datos.origen_rendimiento,
                            "cantidad" in datos.model_fields_set, "precio_unitario" in datos.model_fields_set, datos.moneda)
    return _detalle(l.apu)


@router.delete("/lineas/{linea_id}", response_model=ApuBibDetalleOut)
def borrar_linea(linea_id: int, db: Session = Depends(get_db)):
    l = db.get(ApuLinea, linea_id)
    if l is None:
        raise HTTPException(status_code=404, detail="Línea no encontrada.")
    a = l.apu
    ed.borrar_linea(db, l)
    db.refresh(a)
    return _detalle(a)


# ======================================================================================================================
# Llevar y traer: Excel, ítems entre bibliotecas, orden de prioridad y precio con el modelo de cálculo
# ======================================================================================================================
@router.post("/orden", response_model=list[BibliotecaOut])
def ordenar(datos: OrdenBibliotecasIn, db: Session = Depends(get_db)):
    """Fija el orden de consulta: la primera de `ids` queda con prioridad 1, la siguiente con 2…"""
    with _errores():
        intercambio.ordenar_bibliotecas(db, datos.ids)
    return srv.listar(db)


@router.get("/{biblioteca_id}/exportar.xlsx")
def exportar(biblioteca_id: int, modelo: Optional[str] = None, db: Session = Depends(get_db)):
    """Excel de la biblioteca en el mismo formato que importa la app (para llevarla a otra base)."""
    b = _o_404(db, biblioteca_id)
    seguro = "".join(c if c.isalnum() or c in " -_" else "_" for c in b.nombre).strip() or "biblioteca"
    with _errores():
        m = costos_srv.resolver_modelo(db, modelo or "predefinido:bolivia_b2")
    return Response(content=intercambio.exportar_excel(b, db, m), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{seguro}.xlsx"'})


@router.post("/{biblioteca_id}/fusionar-excel", response_model=ResultadoCopiaOut, status_code=201)
def fusionar_excel(biblioteca_id: int, archivo: UploadFile = File(...), fecha: Optional[date] = Form(None), db: Session = Depends(get_db)):
    """Trae a ESTA biblioteca los ítems de un Excel. Los que ya existen (mismo nombre y unidad) se omiten y se avisan."""
    b = _o_404(db, biblioteca_id)
    resultado = leer_biblioteca_subida(archivo)
    aplicar_fecha(resultado, fecha or date.today())
    previos = {a.id for a in b.apus}
    recursos_previos = {r.id for r in b.recursos}
    agregados, omitidos = intercambio.fusionar_excel(db, b, resultado)
    excel_biblioteca.completar(db, b, resultado, previos, recursos_previos)
    sueltos, avisos_recursos = intercambio.agregar_recursos(db, b, resultado, recursos_previos)
    omitidos += avisos_recursos
    avisos = [(f"Fila {a.fila}: " if a.fila else "") + a.mensaje for a in resultado.alertas if a.nivel != "info"]  # todos, sin recortar: la pantalla los muestra completos
    return ResultadoCopiaOut(agregados=agregados, recursos_agregados=sueltos, omitidos=omitidos + avisos, biblioteca=srv.a_biblioteca_out(b))


@router.get("/{biblioteca_id}/apus-de-otras", response_model=list[ApuOtraOut])
def apus_de_otras(biblioteca_id: int, q: str = "", db: Session = Depends(get_db)):
    _o_404(db, biblioteca_id)
    out = []
    for a, nombre in intercambio.buscar_apus_otras(db, q, biblioteca_id):
        costo = srv.costo_apu(a)
        out.append(ApuOtraOut(id=a.id, nombre=a.nombre, unidad=a.unidad, lineas=len(a.lineas), costo=None if costo is None else f"{costo:.2f}",
                              biblioteca_id=a.biblioteca_id, biblioteca_nombre=nombre))
    return out


@router.post("/{biblioteca_id}/apus/copiar", response_model=ResultadoCopiaOut, status_code=201)
def copiar_apus(biblioteca_id: int, datos: CopiarApusIn, db: Session = Depends(get_db)):
    """Copia ítems de otras bibliotecas a esta (con sus materiales, mano de obra y equipo). La copia es independiente."""
    b = _o_404(db, biblioteca_id)
    if not datos.apu_ids:
        raise HTTPException(status_code=422, detail="Elige al menos un ítem para traer.")
    copiados, omitidos = intercambio.copiar_apus(db, b, datos.apu_ids)
    return ResultadoCopiaOut(agregados=len(copiados), omitidos=omitidos, biblioteca=srv.a_biblioteca_out(b))


@router.get("/apus/{apu_id}/calculo", response_model=CalculoItemOut)
def calculo_item(apu_id: int, modelo: Optional[str] = None, db: Session = Depends(get_db)):
    """Precio del ítem aplicando un modelo de cálculo (cargas, IVA, gastos generales, utilidad, IT…), con cada paso."""
    a = _apu_404(db, apu_id)
    with _errores():
        m = costos_srv.resolver_modelo(db, modelo)
    r = intercambio.calculo_item(m, a)
    if r is None:
        return CalculoItemOut(modelo_clave=modelo, modelo_nombre=m.nombre, completo=False)
    return CalculoItemOut(modelo_clave=modelo, modelo_nombre=m.nombre, completo=True, directos=r["directos"], desglose=r["desglose"],
                          precio=r["precio"])


@router.get("/{biblioteca_id}/buscar", response_model=list[ResultadoBusquedaOut])
def buscar(biblioteca_id: int, q: str = "", tipo: str = "item", alcance: str = "todas", db: Session = Depends(get_db)):
    """Busca ítems o recursos (según `tipo`) en todas las bibliotecas o solo en una (`alcance` = «todas» o el id de la biblioteca).
    Cada resultado dice si esta biblioteca ya lo tiene, para poder traerlo."""
    b = _o_404(db, biblioteca_id)
    donde: Optional[int] = None
    if alcance not in ("", "todas"):
        try:
            donde = int(alcance)
        except ValueError:
            raise HTTPException(status_code=422, detail="El alcance es «todas» o el número de una biblioteca.")
        _o_404(db, donde)
    with _errores():
        return [ResultadoBusquedaOut(**r) for r in intercambio.buscar(db, b, q, tipo, donde)]


@router.get("/recursos/{recurso_id}/items", response_model=list[ItemUsoOut])
def items_de_recurso(recurso_id: int, db: Session = Depends(get_db)):
    """Todos los ítems de su biblioteca que usan este recurso, con la cantidad que lleva cada uno (la lista completa de «Se usa en»)."""
    with _errores():
        return [ItemUsoOut(**d) for d in intercambio.items_de_recurso(db, recurso_id)]
