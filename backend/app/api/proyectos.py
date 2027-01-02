import re
from pathlib import Path
from typing import Literal, Optional, Union

from fastapi import Body, APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from ..services import estructura as estructura_srv
from ..services import llevar
from ..services import monedas as monedas_srv
from ..db import alcance
from ..db.models import Biblioteca, Item, Modulo, Proyecto
from ..db.session import get_db
from ..schemas import (
    CambioItemOut, CambioLineasOut,
    ApuLibreOut, ItemMoverIn, MoverIn, ProyectoDuplicarIn, ItemEditIn, ItemNuevoIn, ItemsDeBibliotecaIn, ModuloEditIn, ModuloIn, ProyectoDatosIn, ProyectoNuevoIn,
    ColumnaEditIn, ColumnaMoverIn, ColumnaNuevaIn, ExtrasIn, FormulaAyudaOut, FormulaProbarIn, FormulaProbarOut, PegarExtrasIn, PegarItemsIn,
    AjusteAplicadoOut, AjusteIn, AjusteOut, PlanPdfOut, AgregarDesdeApuIn, AgregarOut, CompletarOut, OmitirIn, PreguntasOut, RespuestaIn, RespuestaOut, AgregarRecursoIn, ApuBusquedaOut, CandidatoOut, RecursoBusquedaOut, CronogramaIn, CronogramaOut, CronogramaPdfIn, ExportarIn, LineaEditIn, LineaNuevaIn, LineaRestablecerIn, PrecioIn, AprobarPreciosIn, EditarRecursosIn, PrecioRecursoIn, ProyectoOut, CodigoSicoesIn, NumeracionIn, LlevarABibliotecaIn, ProyectoResumen, VincularAutoIn,
    VincularAutoOut, VincularIn, VistaColumnaOut, VistaColumnasIn, VistaColumnasOut,
)
from ..exportadores.excel import exportar_xlsx
from ..exportadores.moneda_doc import agregar_secundaria, convertir_item_solo, convertir_proyecto
from ..exportadores.papel import OrientacionPagina, PapelFormulario
from ..exportadores.pdf import exportar_b1_pdf, exportar_b2_item_pdf, exportar_b2_pdf
from ..exportadores.pdf import _cargar_logo
from ..exportadores.pdf_tabla import exportar_tabla_pdf
from ..exportadores.pdf_cronograma import exportar_cronograma_pdf, extra_superior, plan_cronograma_pdf
from ..services import ajuste as ajuste_srv
from ..services import configuracion as config_srv
from ..services import columnas as columnas_srv
from ..services import vista_columnas as vista_srv
from ..services import costos as costos_srv
from ..services import apu as apu_srv
from ..services import recursos_proyecto as recursos_srv
from ..services import recursos_proyecto as recursos_srv
from ..services import busqueda as busqueda_srv
from ..services import preguntas as preguntas_srv
from ..services import cronograma as crono_srv
from ..services import proyectos as srv
from ..services.hoja_b2 import construir_hoja_b2
from ..exportadores import rupe as rupe_exp
from .subida import leer_b1_subido, leer_especificaciones_subidas, leer_form100_subido, leer_licitacion_subida

router = APIRouter(prefix="/proyectos", tags=["proyectos"])


def _nombre_seguro(texto: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", texto).strip("_") or "proyecto"


def _o_404(db: Session, proyecto_id: int) -> Proyecto:
    p = db.get(Proyecto, proyecto_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return p


def _solo_proyecto(db: Session, proyecto_id: int, que: str) -> Proyecto:
    """Lo que depende del pliego, del modo automático/semi o del plazo es de un proyecto real, no de una plantilla (que se arma a mano)."""
    p = _o_404(db, proyecto_id)
    if p.es_plantilla:
        raise HTTPException(status_code=422, detail=f"{que} no está disponible en una plantilla: una plantilla se arma a mano, solo con lo genérico.")
    return p


@router.get("", response_model=list[ProyectoResumen])
def listar(db: Session = Depends(get_db)):
    return srv.listar_resumenes(db)


@router.post("", response_model=ProyectoOut, status_code=201)
def crear_en_blanco(datos: ProyectoNuevoIn, db: Session = Depends(get_db)):
    """Proyecto vacío para armarlo desde cero (módulos e ítems propios o traídos de las bibliotecas)."""
    try:
        definicion = costos_srv.resolver_modelo(db, datos.modelo).a_dict()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    proyecto = _convertir_errores(lambda: srv.crear_vacio(db, datos.nombre, datos.entidad, datos.ubicacion, datos.notas, definicion))
    srv.editar_datos(db, proyecto, {"modalidad": datos.modalidad, "cuce": datos.cuce})
    return srv.a_proyecto_out(proyecto)


@router.patch("/{proyecto_id}", response_model=ProyectoOut)
def editar_datos(proyecto_id: int, datos: ProyectoDatosIn, db: Session = Depends(get_db)):
    """Cambia el nombre, la entidad, la ubicación o las notas del proyecto."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: srv.editar_datos(db, proyecto, datos.model_dump(exclude_unset=True)))
    return srv.a_proyecto_out(proyecto)


@router.post("/{proyecto_id}/modulos", response_model=ProyectoOut, status_code=201)
def crear_modulo(proyecto_id: int, datos: ModuloIn, db: Session = Depends(get_db)):
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: srv.crear_modulo(db, proyecto, datos.nombre, datos.codigo))
    return srv.a_proyecto_out(proyecto)


@router.patch("/modulos/{modulo_id}", response_model=ProyectoOut)
def editar_modulo(modulo_id: int, datos: ModuloEditIn, db: Session = Depends(get_db)):
    modulo = _convertir_errores(lambda: srv.editar_modulo(db, modulo_id, datos.model_dump(exclude_unset=True)))
    return srv.a_proyecto_out(db.get(Proyecto, modulo.proyecto_id))


@router.delete("/modulos/{modulo_id}", response_model=ProyectoOut)
def borrar_modulo(modulo_id: int, db: Session = Depends(get_db)):
    proyecto_id = _convertir_errores(lambda: srv.borrar_modulo(db, modulo_id))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.post("/modulos/{modulo_id}/items", response_model=ProyectoOut, status_code=201)
def crear_item(modulo_id: int, datos: ItemNuevoIn, db: Session = Depends(get_db)):
    item = _convertir_errores(lambda: srv.crear_item(db, modulo_id, datos.descripcion, datos.unidad, datos.cantidad, codigo=datos.codigo))
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.post("/modulos/{modulo_id}/items/desde-biblioteca", response_model=ProyectoOut, status_code=201)
def crear_items_desde_biblioteca(modulo_id: int, datos: ItemsDeBibliotecaIn, db: Session = Depends(get_db)):
    """Trae ítems de las bibliotecas al módulo, cada uno con su análisis de precio copiado."""
    modulo = db.get(Modulo, modulo_id)
    if modulo is None:
        raise HTTPException(status_code=404, detail="Módulo no encontrado.")
    _convertir_errores(lambda: srv.agregar_desde_biblioteca(db, modulo_id, [(i.apu_id, i.cantidad) for i in datos.items]))
    return srv.a_proyecto_out(db.get(Proyecto, modulo.proyecto_id))


@router.post("/modulos/{modulo_id}/mover", response_model=ProyectoOut)
def mover_modulo(modulo_id: int, datos: MoverIn, db: Session = Depends(get_db)):
    """Sube o baja un módulo propio un lugar (los del B-1 conservan el orden de la convocatoria)."""
    proyecto_id = _convertir_errores(lambda: srv.mover_modulo(db, modulo_id, datos.direccion))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.post("/items/{item_id}/mover", response_model=ProyectoOut)
def mover_item(item_id: int, datos: ItemMoverIn, db: Session = Depends(get_db)):
    """Sube o baja un ítem propio un lugar, o lo pasa al final de otro módulo del mismo proyecto."""
    proyecto_id = _convertir_errores(lambda: srv.mover_item(db, item_id, datos.direccion, datos.modulo_id))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.post("/{proyecto_id}/duplicar", response_model=ProyectoOut, status_code=201)
def duplicar(proyecto_id: int, datos: Optional[ProyectoDuplicarIn] = None, db: Session = Depends(get_db)):
    """Copia completa del proyecto (módulos, ítems, APU, modelo de cálculo, avisos) con otro nombre."""
    origen = _o_404(db, proyecto_id)
    return srv.a_proyecto_out(srv.duplicar(db, origen, datos.nombre if datos else None))


def _editar_un_item(db: Session, item_id: int, parcial: bool, cambiar):
    """Aplica un cambio que solo toca a un ítem (cantidad, precio, texto). Con `parcial` se devuelve solo ese ítem; sin él,
    el proyecto entero como siempre."""
    antes = srv.aporte_de_item(db, item_id) if parcial else None
    item = cambiar()
    # Con columnas fórmula, cambiar un ítem puede mover resultados de OTRAS filas (SUMA.PROYECTO…): la respuesta corta no alcanza.
    if antes is not None and not columnas_srv.tiene_formulas(item.modulo.proyecto):
        return srv.cambio_de_item(item, antes)
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.patch("/items/{item_id}", response_model=Union[CambioItemOut, ProyectoOut])
def editar_item(item_id: int, datos: ItemEditIn, parcial: bool = False, db: Session = Depends(get_db)):
    """Cambia descripción, unidad o cantidad de un ítem creado aquí (los del B-1 están bloqueados)."""
    return _editar_un_item(db, item_id, parcial, lambda: _convertir_errores(
        lambda: srv.editar_item(db, item_id, datos.model_dump(exclude_unset=True))))


@router.put("/items/{item_id}/codigo", response_model=ProyectoOut)
def codigo_item(item_id: int, datos: CodigoSicoesIn, db: Session = Depends(get_db)):
    item = _convertir_errores(lambda: srv.fijar_codigo(db, item_id, datos.codigo))
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.post("/items/{item_id}/corregir", response_model=Union[CambioItemOut, ProyectoOut])
def corregir_item(item_id: int, datos: ItemEditIn, parcial: bool = False, db: Session = Depends(get_db)):
    return _editar_un_item(db, item_id, parcial, lambda: _convertir_errores(
        lambda: srv.corregir_item(db, item_id, datos.model_dump(exclude_unset=True))))


@router.post("/items/{item_id}/restaurar", response_model=ProyectoOut)
def restaurar_item(item_id: int, campo: Optional[Literal["descripcion", "unidad", "cantidad"]] = None, db: Session = Depends(get_db)):
    item = _convertir_errores(lambda: srv.restaurar_item(db, item_id, campo))
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.delete("/items/{item_id}", response_model=ProyectoOut)
def borrar_item(item_id: int, db: Session = Depends(get_db)):
    proyecto_id = _convertir_errores(lambda: srv.borrar_item(db, item_id))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.get("/buscar-apus-biblioteca", response_model=list[ApuLibreOut])
def buscar_apus_biblioteca(q: str = "", biblioteca_ids: Optional[list[int]] = Query(None), db: Session = Depends(get_db)):
    """Ítems de las bibliotecas que coinciden con lo escrito, para traerlos a un proyecto."""
    return busqueda_srv.buscar_apus_libre(db, q, biblioteca_ids)


@router.post("/importar-b1", response_model=ProyectoOut, status_code=201)
def importar_b1(
    archivo: UploadFile = File(...), nombre: Optional[str] = Form(None), modelo: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """`modelo`: 'predefinido:bolivia_b2' | 'perfil:<id>' (si no se envía, B-2 de Bolivia)."""
    try:
        definicion = costos_srv.resolver_modelo(db, modelo).a_dict()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    resultado = leer_b1_subido(archivo)
    titulo = (nombre or "").strip() or Path(archivo.filename or "proyecto").stem
    return srv.a_proyecto_out(srv.crear_desde_b1(db, resultado, titulo, archivo.filename, definicion))


@router.post("/importar-form100", response_model=ProyectoOut, status_code=201)
def importar_form100(
    archivo: UploadFile = File(...), nombre: Optional[str] = Form(None), modelo: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Propuesta virtual (RUPE del SICOES): crea el proyecto desde el Excel del Formulario 100 (volúmenes de obra con el código de cada ítem)."""
    try:
        definicion = costos_srv.resolver_modelo(db, modelo).a_dict()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    resultado = leer_form100_subido(archivo)
    titulo = (nombre or "").strip() or (resultado.proceso or "").strip()[:200] or Path(archivo.filename or "proyecto").stem
    return srv.a_proyecto_out(srv.crear_desde_b1(db, resultado, titulo, archivo.filename, definicion,
                                                 modalidad="virtual", cuce=resultado.cuce))


@router.post("/importar-licitacion", response_model=ProyectoOut, status_code=201)
def importar_licitacion(
    archivos: list[UploadFile] = File(...), nombre: Optional[str] = Form(None), modelo: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """DBC y/o especificaciones técnicas: arma el proyecto y deja las recomendaciones como alertas."""
    try:
        definicion = costos_srv.resolver_modelo(db, modelo).a_dict()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    leido = leer_licitacion_subida(archivos)
    titulo = (nombre or "").strip() or Path(archivos[0].filename or "licitacion").stem
    return srv.a_proyecto_out(srv.crear_desde_licitacion(db, leido, titulo, definicion))


@router.get("/{proyecto_id}/rupe/verificacion")
def rupe_verificacion(proyecto_id: int, db: Session = Depends(get_db)):
    """Qué faltaría o estaría mal al subir este presupuesto al RUPE (códigos, APU completos, precios repetidos…)."""
    proyecto = _o_404(db, proyecto_id)
    return rupe_exp.preparar(srv.a_proyecto_out(proyecto).model_dump(mode="json")).a_dict()


@router.get("/{proyecto_id}/rupe/{archivo}")
def rupe_descargar(proyecto_id: int, archivo: str, forzar: bool = False, db: Session = Depends(get_db)):
    """Descarga uno de los archivos del RUPE (b3_materiales | b3_mano_obra | b3_equipo | cantidades | control) o `todo` (ZIP).
    Con errores pendientes responde 422 con la lista; `forzar=true` los descarga igual (para probar la importación)."""
    proyecto = _o_404(db, proyecto_id)
    if archivo != "todo" and archivo not in rupe_exp.NOMBRES_ARCHIVOS:
        raise HTTPException(status_code=404, detail="Ese archivo no existe.")
    paquete = rupe_exp.preparar(srv.a_proyecto_out(proyecto).model_dump(mode="json"))
    if paquete.errores and not forzar and archivo != "control":
        primeros = "; ".join(p.mensaje for p in paquete.errores[:3])
        raise HTTPException(status_code=422, detail=f"Hay {len(paquete.errores)} error(es) que el RUPE rechazaría: {primeros}"
                                                    f"{' …' if len(paquete.errores) > 3 else ''} Revísalos en «Verificar para el RUPE».")
    if archivo == "todo":
        contenido, nombre, tipo = rupe_exp.generar_zip(paquete), f"RUPE-{rupe_exp._nombre_seguro(proyecto.nombre)}.zip", "application/zip"
    else:
        nombre, contenido = rupe_exp.generar(paquete, archivo)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content=contenido, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@router.get("/{proyecto_id}", response_model=ProyectoOut)
def obtener(proyecto_id: int, db: Session = Depends(get_db)):
    return srv.a_proyecto_out(_o_404(db, proyecto_id))


@router.post("/{proyecto_id}/especificaciones", response_model=ProyectoOut)
def importar_especificaciones(proyecto_id: int, archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    """Lee el PDF de especificaciones y lo asigna a los ítems del proyecto por número de ítem."""
    proyecto = _solo_proyecto(db, proyecto_id, "Importar especificaciones")
    esp = leer_especificaciones_subidas(archivo)
    srv.guardar_especificaciones(db, proyecto, esp, archivo.filename)
    return srv.a_proyecto_out(proyecto)


@router.post("/{proyecto_id}/licitacion", response_model=ProyectoOut)
def cargar_licitacion(proyecto_id: int, archivos: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    """DBC y/o especificaciones (Word o PDF, una o varias partes) sobre un proyecto que ya existe."""
    proyecto = _solo_proyecto(db, proyecto_id, "Importar especificaciones")
    leido = leer_licitacion_subida(archivos, srv.lista_del_proyecto(proyecto))
    return srv.a_proyecto_out(srv.aplicar_licitacion(db, proyecto, leido))


@router.post("/{proyecto_id}/estructura/{accion}", response_model=ProyectoOut)
def estructura(proyecto_id: int, accion: Literal["liberar", "restaurar"], db: Session = Depends(get_db)):
    """«liberar»: permite mover, renumerar y borrar lo importado. «restaurar»: vuelve a la configuración inicial."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: (estructura_srv.liberar if accion == "liberar" else estructura_srv.restaurar)(db, proyecto))
    return srv.a_proyecto_out(_o_404(db, proyecto_id))


@router.delete("/{proyecto_id}", status_code=204)
def borrar(proyecto_id: int, db: Session = Depends(get_db)):
    db.delete(_o_404(db, proyecto_id))
    db.commit()
    return Response(status_code=204)


@router.put("/{proyecto_id}/modelo-costos", response_model=ProyectoOut)
def fijar_modelo_costos(proyecto_id: int, modelo: dict = Body(...), db: Session = Depends(get_db)):
    """Guarda el modelo de cálculo del proyecto (copia editada de un predefinido) y recalcula los precios."""
    proyecto = _o_404(db, proyecto_id)
    problemas = costos_srv.asignar_modelo(db, proyecto, modelo)
    if problemas:
        raise HTTPException(status_code=422, detail=" | ".join(problemas))
    return srv.a_proyecto_out(proyecto)


@router.post("/{proyecto_id}/ajuste/simular", response_model=AjusteOut)
def simular_ajuste(proyecto_id: int, datos: AjusteIn, db: Session = Depends(get_db)):
    """Prueba una variante del presupuesto (precios, rendimientos, porcentajes del modelo…) SIN guardar nada: devuelve cómo
    quedaría el total, cada módulo e ítem, y qué aporta cada palanca. Con una meta calcula el % que hace falta."""
    proyecto = _solo_proyecto(db, proyecto_id, "El ajuste del presupuesto")
    try:
        return ajuste_srv.simular(proyecto, datos)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/{proyecto_id}/ajuste/aplicar", response_model=AjusteAplicadoOut)
def aplicar_ajuste(proyecto_id: int, datos: AjusteIn, db: Session = Depends(get_db)):
    """Guarda la variante en el proyecto (y, si se pide, una copia del proyecto tal como estaba)."""
    proyecto = _solo_proyecto(db, proyecto_id, "El ajuste del presupuesto")
    try:
        return ajuste_srv.aplicar(db, proyecto, datos)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.patch("/items/{item_id}/precio", response_model=Union[CambioItemOut, ProyectoOut])
def fijar_precio(item_id: int, datos: PrecioIn, parcial: bool = False, db: Session = Depends(get_db)):
    def cambiar():
        try:
            return srv.actualizar_precio(db, item_id, datos.precio_unitario, datos.moneda)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
    return _editar_un_item(db, item_id, parcial, cambiar)


def _item_o_404(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Ítem no encontrado.")
    return item


@router.get("/items/{item_id}/candidatos", response_model=list[CandidatoOut])
def candidatos(item_id: int, biblioteca_ids: Optional[list[int]] = Query(None), db: Session = Depends(get_db)):
    """APU de la biblioteca que podrían corresponder al ítem, del más al menos probable."""
    item = _item_o_404(db, item_id)
    return [
        CandidatoOut(apu_id=c.apu_id, nombre=c.nombre, unidad=c.unidad_normalizada, puntaje=c.puntaje,
                     confianza=c.confianza, motivo=c.motivo, compatible_unidad=c.compatible_unidad, avisos=c.avisos,
                     biblioteca_id=c.biblioteca_id, prioridad=c.prioridad, cubiertos=c.cubiertos, pedidos=c.pedidos,
                     completitud=c.completitud, lineas=c.lineas, criterios=c.criterios)
        for c in apu_srv.candidatos_para_item(db, item, biblioteca_ids)
    ]


# ---- modo semiautomático: cola de preguntas
@router.get("/{proyecto_id}/preguntas", response_model=PreguntasOut)
def preguntas(proyecto_id: int, biblioteca_ids: Optional[list[int]] = Query(None), db: Session = Depends(get_db)):
    """Todo lo que no es dato confiable, como preguntas ordenadas por impacto en el presupuesto."""
    return preguntas_srv.calcular(db, _solo_proyecto(db, proyecto_id, "Las preguntas del modo semi"), biblioteca_ids)


@router.post("/{proyecto_id}/preguntas/responder", response_model=RespuestaOut)
def responder_pregunta(proyecto_id: int, datos: RespuestaIn, db: Session = Depends(get_db)):
    """Aplica la respuesta (queda como dato de la persona y se recuerda para todos los proyectos)."""
    proyecto = _solo_proyecto(db, proyecto_id, "Las preguntas del modo semi")
    _convertir_errores(lambda: preguntas_srv.responder(
        db, proyecto, datos.id, datos.opcion, datos.valor, datos.valores, datos.modo, datos.biblioteca_ids, datos.moneda))
    proyecto = db.get(Proyecto, proyecto_id)
    return RespuestaOut(proyecto=srv.a_proyecto_out(proyecto),
                        restantes=preguntas_srv.calcular(db, proyecto, datos.biblioteca_ids).total)


@router.post("/{proyecto_id}/preguntas/omitir", response_model=RespuestaOut)
def omitir_pregunta(proyecto_id: int, datos: OmitirIn, db: Session = Depends(get_db)):
    proyecto = _solo_proyecto(db, proyecto_id, "Las preguntas del modo semi")
    preguntas_srv.omitir(db, proyecto, datos.id)
    return RespuestaOut(proyecto=srv.a_proyecto_out(proyecto), restantes=preguntas_srv.calcular(db, proyecto).total)


@router.post("/{proyecto_id}/preguntas/restaurar", response_model=RespuestaOut)
def restaurar_preguntas(proyecto_id: int, db: Session = Depends(get_db)):
    """Vuelve a mostrar las preguntas que se omitieron."""
    proyecto = _solo_proyecto(db, proyecto_id, "Las preguntas del modo semi")
    preguntas_srv.restaurar_omitidas(db, proyecto)
    return RespuestaOut(proyecto=srv.a_proyecto_out(proyecto), restantes=preguntas_srv.calcular(db, proyecto).total)


@router.post("/{proyecto_id}/completar-con-estimaciones", response_model=CompletarOut)
def completar_con_estimaciones(proyecto_id: int, biblioteca_ids: Optional[list[int]] = Query(None), db: Session = Depends(get_db)):
    """«Resolver el resto en automático»: estima (y marca) lo que sigue sin cantidad o precio, sin tocar lo respondido."""
    proyecto = _solo_proyecto(db, proyecto_id, "Completar con estimaciones")
    r = apu_srv.estimar_pendientes(db, proyecto, biblioteca_ids)
    return CompletarOut(**r, proyecto=srv.a_proyecto_out(db.get(Proyecto, proyecto_id)))


@router.get("/items/{item_id}/buscar-apus", response_model=list[ApuBusquedaOut])
def buscar_apus(item_id: int, q: str = "", biblioteca_ids: Optional[list[int]] = Query(None), db: Session = Depends(get_db)):
    """Ítems de las bibliotecas parecidos a lo escrito (o al propio ítem si `q` va vacío), con sus líneas para elegir."""
    return busqueda_srv.buscar_apus(db, _item_o_404(db, item_id), q, biblioteca_ids)


@router.get("/items/{item_id}/buscar-recursos", response_model=list[RecursoBusquedaOut])
def buscar_recursos(item_id: int, q: str = "", tipo: Optional[str] = None, biblioteca_ids: Optional[list[int]] = Query(None),
                    db: Session = Depends(get_db)):
    """Materiales, mano de obra o equipo de las bibliotecas que coinciden con lo escrito."""
    return _convertir_errores(lambda: busqueda_srv.buscar_recursos(db, _item_o_404(db, item_id), q, tipo, biblioteca_ids))


def _agregado(db: Session, item_id: int, resultado: dict) -> AgregarOut:
    item = db.get(Item, item_id)
    return AgregarOut(**resultado, proyecto=srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id)))


@router.post("/items/{item_id}/agregar-desde-apu", response_model=AgregarOut)
def agregar_desde_apu(item_id: int, datos: AgregarDesdeApuIn, db: Session = Depends(get_db)):
    """Añade al ítem los recursos elegidos de un ítem de la biblioteca (sin duplicar lo que ya tiene)."""
    item = _item_o_404(db, item_id)
    return _agregado(db, item_id, _convertir_errores(lambda: busqueda_srv.agregar_desde_apu(db, item, datos.apu_id, datos.linea_ids)))


@router.post("/items/{item_id}/agregar-recurso", response_model=AgregarOut)
def agregar_recurso(item_id: int, datos: AgregarRecursoIn, db: Session = Depends(get_db)):
    """Añade al ítem un recurso del catálogo de las bibliotecas, con su unidad y su precio."""
    item = _item_o_404(db, item_id)
    return _agregado(db, item_id, _convertir_errores(
        lambda: busqueda_srv.agregar_recurso(db, item, datos.recurso_id, datos.cantidad, datos.precio)))


@router.post("/items/{item_id}/vincular", response_model=ProyectoOut)
def vincular(item_id: int, datos: VincularIn, db: Session = Depends(get_db)):
    """Copia el APU elegido al ítem, armado según el modo de recursos (pliego, biblioteca o híbrido)."""
    item = _item_o_404(db, item_id)
    try:
        apu_srv.vincular_item(db, item, datos.apu_id, datos.modo, datos.recordar, confianza=datos.confianza, confirmado=True)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.post("/{proyecto_id}/vincular-auto", response_model=VincularAutoOut)
def vincular_auto(proyecto_id: int, datos: VincularAutoIn, db: Session = Depends(get_db)):
    """Modo automático (estimar=true): vincula todo y completa con estimaciones marcadas lo que falte. Con estimar=false vincula solo
    las coincidencias seguras (confianza alta, misma unidad del B-1) y el resto queda para revisar."""
    proyecto = _solo_proyecto(db, proyecto_id, "Armar en automático")
    try:
        resumen = apu_srv.vincular_automatico(
            db, proyecto, datos.modo, datos.biblioteca_ids, datos.minimo_confianza, estimar=datos.estimar)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return VincularAutoOut(**resumen, proyecto=srv.a_proyecto_out(proyecto))


def _proyecto_actualizado(db: Session, proyecto_id: int) -> ProyectoOut:
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


def _convertir_errores(accion):
    try:
        return accion()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


# ---- Columnas propias del presupuesto (auxiliares: no entran en ningún precio ni total) --------------------------------------------

@router.post("/{proyecto_id}/columnas", response_model=ProyectoOut, status_code=201)
def crear_columna(proyecto_id: int, datos: ColumnaNuevaIn, db: Session = Depends(get_db)):
    """Agrega una columna propia al presupuesto (texto, número, moneda, fecha, casilla, lista…)."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: columnas_srv.crear(db, proyecto, datos.titulo, datos.tipo, datos.config, datos.junto_a, datos.lado == "derecha"))
    return srv.a_proyecto_out(proyecto)


@router.post("/columnas/{columna_id}/duplicar", response_model=ProyectoOut, status_code=201)
def duplicar_columna(columna_id: int, db: Session = Depends(get_db)):
    """Copia la columna con su configuración y sus valores, a la derecha de la original."""
    proyecto_id = _convertir_errores(lambda: columnas_srv.duplicar(db, columna_id))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.get("/formulas/ayuda", response_model=FormulaAyudaOut)
def ayuda_formulas():
    """Las funciones de las fórmulas (con su ejemplo) y los valores de cada ítem que una fórmula puede citar: lo que muestra el editor."""
    return columnas_srv.ayuda()


@router.post("/{proyecto_id}/columnas/probar", response_model=FormulaProbarOut)
def probar_formula(proyecto_id: int, datos: FormulaProbarIn, db: Session = Depends(get_db)):
    """Prueba una fórmula SIN guardarla: si está bien escrita y qué resultado da en los primeros ítems. Un error de escritura es una
    respuesta normal (ok=false, con el motivo y su posición), no un error HTTP."""
    proyecto = _o_404(db, proyecto_id)
    return columnas_srv.probar(proyecto, datos.formula, datos.columna_id, datos.titulo, srv.variables_item)


@router.patch("/columnas/{columna_id}", response_model=ProyectoOut)
def editar_columna(columna_id: int, datos: ColumnaEditIn, db: Session = Depends(get_db)):
    """Renombra la columna, cambia su tipo (solo si sus valores siguen siendo válidos) o su configuración (decimales, total, ancho, visible, opciones)."""
    col = _convertir_errores(lambda: columnas_srv.editar(db, columna_id, datos.model_dump(exclude_unset=True)))
    return srv.a_proyecto_out(db.get(Proyecto, col.proyecto_id))


@router.post("/columnas/{columna_id}/mover", response_model=ProyectoOut)
def mover_columna(columna_id: int, datos: ColumnaMoverIn, db: Session = Depends(get_db)):
    proyecto_id = _convertir_errores(lambda: columnas_srv.mover(db, columna_id, datos.direccion))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.put("/{proyecto_id}/vista-columnas", response_model=VistaColumnasOut)
def guardar_vista_columnas(proyecto_id: int, datos: VistaColumnasIn, db: Session = Depends(get_db)):
    """Qué columnas de la tabla se ven y en qué orden (integradas y propias, todas en una lista). Es de este proyecto.
    Lista vacía: vuelve la vista de siempre en las integradas. Responde corto: solo la vista y las columnas propias."""
    proyecto = _o_404(db, proyecto_id)
    vista = vista_srv.guardar(db, proyecto, [e.model_dump(exclude_unset=True) for e in datos.columnas])
    return VistaColumnasOut(vista_columnas=[VistaColumnaOut(**e) for e in vista], columnas=srv.columnas_out(proyecto))


@router.delete("/columnas/{columna_id}", response_model=ProyectoOut)
def borrar_columna(columna_id: int, db: Session = Depends(get_db)):
    """Borra la columna y todos sus valores."""
    proyecto_id = _convertir_errores(lambda: columnas_srv.borrar(db, columna_id))
    return srv.a_proyecto_out(db.get(Proyecto, proyecto_id))


@router.patch("/items/{item_id}/extras", response_model=ProyectoOut)
def fijar_extras(item_id: int, datos: ExtrasIn, db: Session = Depends(get_db)):
    """Cambia los valores de las columnas propias de un ítem (también los del B-1: son columnas auxiliares)."""
    item = _convertir_errores(lambda: columnas_srv.fijar_valores(db, item_id, datos.valores, datos.moneda))
    return srv.a_proyecto_out(db.get(Proyecto, item.modulo.proyecto_id))


@router.post("/{proyecto_id}/items/pegar", response_model=ProyectoOut)
def pegar_en_items(proyecto_id: int, datos: PegarItemsIn, db: Session = Depends(get_db)):
    """Pega cantidades o precios de varios ítems de una vez (desde Excel). Todo o nada."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: srv.pegar_en_items(db, proyecto, datos.campo, [(c.item_id, c.valor) for c in datos.celdas], datos.moneda))
    return srv.a_proyecto_out(proyecto)


@router.post("/{proyecto_id}/extras/pegar", response_model=ProyectoOut)
def pegar_extras(proyecto_id: int, datos: PegarExtrasIn, db: Session = Depends(get_db)):
    """Pega muchas celdas de una vez (desde Excel). Todo o nada: si una no es válida no se guarda ninguna."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: columnas_srv.pegar(db, proyecto, [(c.item_id, c.clave, c.valor) for c in datos.celdas], datos.moneda))
    return srv.a_proyecto_out(proyecto)


def _editar_linea(db: Session, linea_id: int, parcial: bool, cambiar):
    """Aplica un cambio de línea. Con `parcial` devuelve solo los ítems que cambiaron y el recurso; sin él, el proyecto entero."""
    if not parcial:
        return _proyecto_actualizado(db, _convertir_errores(cambiar))
    proyecto_id, clave, items = _convertir_errores(lambda: apu_srv.items_con_el_recurso_de(db, linea_id))
    srv.precargar_origenes(db, items)
    antes = {it.id: srv.a_item_out(it) for it in items}
    _convertir_errores(cambiar)
    # Con columnas fórmula puede cambiar cualquier fila: se manda todo.
    if columnas_srv.tiene_formulas(db.get(Proyecto, proyecto_id)):
        return _proyecto_actualizado(db, proyecto_id)
    cambios = []
    for it in items:
        previo = antes[it.id]
        if srv.a_item_out(it) != previo:
            cambios.append(srv.cambio_de_item(it, (previo.semaforo, previo.total)))
    return CambioLineasOut(cambios=cambios, recursos=apu_srv.recursos_de_items(items, solo=clave))


@router.patch("/apu-lineas/{linea_id}", response_model=Union[CambioLineasOut, ProyectoOut])
def editar_linea(linea_id: int, datos: LineaEditIn, parcial: bool = False, db: Session = Depends(get_db)):
    """Cambia la cantidad (rendimiento o consumo por unidad del ítem), el precio, la unidad o el origen de una línea."""
    cambios = datos.model_dump(exclude_unset=True)
    aplicar = cambios.pop("aplicar_precio_a_recurso", True)
    return _editar_linea(db, linea_id, parcial, lambda: apu_srv.editar_linea(db, linea_id, cambios, aplicar))


@router.post("/apu-lineas/{linea_id}/restablecer", response_model=Union[CambioLineasOut, ProyectoOut])
def restablecer_linea(linea_id: int, datos: LineaRestablecerIn, parcial: bool = False, db: Session = Depends(get_db)):
    """Devuelve la cantidad y/o el precio de una línea al valor por defecto (biblioteca, pliego o método automático)."""
    return _editar_linea(db, linea_id, parcial,
                         lambda: apu_srv.restablecer_linea(db, linea_id, datos.campos, datos.aplicar_precio_a_recurso))


@router.delete("/apu-lineas/{linea_id}", response_model=ProyectoOut)
def eliminar_linea(linea_id: int, db: Session = Depends(get_db)):
    proyecto_id = _convertir_errores(lambda: apu_srv.eliminar_linea(db, linea_id))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/items/{item_id}/lineas", response_model=ProyectoOut)
def agregar_linea(item_id: int, datos: LineaNuevaIn, db: Session = Depends(get_db)):
    item = _item_o_404(db, item_id)
    proyecto_id = _convertir_errores(lambda: apu_srv.agregar_linea(
        db, item, datos.tipo, datos.descripcion, datos.unidad, datos.cantidad, datos.precio_unitario,
        origen_rendimiento=datos.origen_rendimiento, formula=datos.formula, estimacion=datos.estimacion, moneda=datos.moneda))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/{proyecto_id}/precio-recurso", response_model=ProyectoOut)
def precio_recurso(proyecto_id: int, datos: PrecioRecursoIn, db: Session = Depends(get_db)):
    """Fija el precio de un recurso en todos los APU del proyecto que lo usan."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: apu_srv.fijar_precio_recurso(db, proyecto, datos.clave, datos.precio_unitario, datos.moneda))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/{proyecto_id}/precio-recurso/restablecer", response_model=ProyectoOut)
def restablecer_precio_recurso(proyecto_id: int, datos: PrecioRecursoIn, db: Session = Depends(get_db)):
    """Flecha circular de la lista de precios: el recurso vuelve a su precio por defecto en todas las líneas que lo cambiaron."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: apu_srv.restablecer_precio_recurso(db, proyecto, datos.clave))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/{proyecto_id}/editar-recursos", response_model=ProyectoOut)
def editar_recursos(proyecto_id: int, datos: EditarRecursosIn, db: Session = Depends(get_db)):
    """Lista de recursos: renombrar, cambiar unidad o tipo, unificar los elegidos o quitarlos de todos los APU."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: recursos_srv.editar(db, proyecto, **datos.model_dump()))
    return _proyecto_actualizado(db, proyecto_id)


@router.get("/{proyecto_id}/unificar-recursos/propuesta")
def proponer_precios(proyecto_id: int, db: Session = Depends(get_db)):
    """Vista previa de la unificación de precios (no guarda nada)."""
    return recursos_srv.proponer_precios(db, _o_404(db, proyecto_id))


@router.post("/{proyecto_id}/unificar-recursos/aprobar", response_model=ProyectoOut)
def aprobar_precios(proyecto_id: int, datos: AprobarPreciosIn, db: Session = Depends(get_db)):
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: recursos_srv.aplicar_precios(db, proyecto, datos.precios))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/{proyecto_id}/unificar-recursos", response_model=ProyectoOut)
def unificar_recursos(proyecto_id: int, db: Session = Depends(get_db)):
    """Un recurso, un precio: iguala en todos los ítems el precio de los recursos que quedaron con precios distintos
    (p. ej. «Plomero»). No rehace los APU ni toca precios escritos por la persona. Deja un aviso por cada recurso igualado."""
    proyecto = _o_404(db, proyecto_id)
    _convertir_errores(lambda: apu_srv.unificar_precios_recursos(db, proyecto))
    return _proyecto_actualizado(db, proyecto_id)


@router.post("/{proyecto_id}/cronograma", response_model=CronogramaOut)
def cronograma(proyecto_id: int, datos: CronogramaIn, db: Session = Depends(get_db)):
    """Cronograma desde la mano de obra de los APU: personas, jornada, calendario, secuencia y hitos por módulo."""
    proyecto = _solo_proyecto(db, proyecto_id, "El cronograma")
    return _convertir_errores(lambda: crono_srv.calcular_cronograma(proyecto, datos))


def _cronograma_para_pdf(proyecto: Proyecto, datos: CronogramaPdfIn) -> dict:
    """El cronograma que se imprime: el que la pantalla ya calculó (viene en la petición) o, si no viene, se calcula aquí."""
    if datos.cronograma is not None:
        return datos.cronograma.model_dump(mode="json")
    return _convertir_errores(lambda: crono_srv.calcular_cronograma(proyecto, datos)).model_dump(mode="json")


@router.post("/{proyecto_id}/cronograma/pdf")
def cronograma_pdf(proyecto_id: int, datos: CronogramaPdfIn, db: Session = Depends(get_db)):
    """PDF del cronograma con diseño tipo MS Project (tabla + Gantt, ruta crítica en rojo); se abre en la pestaña."""
    proyecto = _solo_proyecto(db, proyecto_id, "El cronograma")
    crono = _cronograma_para_pdf(proyecto, datos)
    semana, feriados = crono_srv.calendario_de(crono_srv.con_referencia(datos))
    diseno = _diseno_o_404(db, datos.diseno) if datos.diseno else None  # sin diseño: el formato de siempre
    empresa_cfg = config_srv.empresa_para_exportar(db)
    # El contratista que se imprime sale de Configuración (datos de la empresa), igual que en B-1 y B-2; `empresa` de la petición solo
    # sirve a quien lo mande expresamente.
    contratista = (datos.empresa or "").strip() or (empresa_cfg or {}).get("nombre") or None
    contenido = exportar_cronograma_pdf(
        {"nombre": proyecto.nombre, "entidad": proyecto.entidad}, crono, contratista, datos.trabaja_sabados,
        [f.isoformat() for f in sorted(feriados)], datos.tipo_plazo, sorted(semana), datos.papel, datos.escala,
        datos.orientacion, datos.repetir_nombres, diseno,
        empresa_cfg if diseno is not None else None)
    return Response(
        content=contenido, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="cronograma-{_nombre_seguro(proyecto.nombre)}.pdf"'},
    )


@router.post("/{proyecto_id}/cronograma/pdf/plan", response_model=PlanPdfOut)
def cronograma_pdf_plan(proyecto_id: int, datos: CronogramaPdfIn, db: Session = Depends(get_db)):
    """Cuántas hojas saldrán con esas opciones de papel, orientación y escala (sin generar el PDF)."""
    proyecto = _solo_proyecto(db, proyecto_id, "El cronograma")
    crono = _cronograma_para_pdf(proyecto, datos)
    diseno = _diseno_o_404(db, datos.diseno) if datos.diseno else None
    hay_logo = diseno is not None and _cargar_logo(config_srv.empresa_para_exportar(db)) is not None
    return plan_cronograma_pdf(crono, datos.papel, datos.orientacion, datos.escala, datos.repetir_nombres, extra_superior(diseno, hay_logo))


def _moneda_del_documento(db: Session, proyecto: Proyecto, moneda: Optional[str]):
    """(principal, secundaria) con que sale el documento: lo que eligió la persona en «Monedas» (una o dos monedas) o la moneda del proyecto;
    con `moneda` se pide una en concreto («BOB» para los formularios oficiales). Ver `services.monedas.moneda_de_documento`."""
    try:
        return monedas_srv.moneda_de_documento(db, proyecto, moneda, alcance.dueno(db))
    except ValueError as e:  # moneda desconocida o sin cotización (SinCotizacion también es un ValueError)
        raise HTTPException(status_code=422, detail=str(e)) from e


def _datos_en_moneda(db: Session, proyecto: Proyecto, datos: dict, moneda: Optional[str]) -> dict:
    principal, secundaria = _moneda_del_documento(db, proyecto, moneda)
    total_bob = datos.get("total")  # el total en bolivianos, antes de convertir: de ahí sale el equivalente en la segunda moneda
    salida = datos if principal is None else convertir_proyecto(datos, *principal)
    if secundaria is not None:
        salida = dict(salida)
        agregar_secundaria(salida, *secundaria, total_bob=total_bob)
    return salida


@router.post("/{proyecto_id}/exportar")
def exportar(proyecto_id: int, datos: ExportarIn, db: Session = Depends(get_db)):
    """Excel con el B-1 lleno (precios y literal), resumen, análisis de precios, recursos y, si se pide, cronograma."""
    proyecto = _o_404(db, proyecto_id)
    crono = None
    if datos.cronograma is not None:
        crono = _convertir_errores(lambda: crono_srv.calcular_cronograma(proyecto, datos.cronograma)).model_dump(mode="json")
    datos_proyecto = srv.a_proyecto_out(proyecto).model_dump(mode="json")
    datos_proyecto["variables_filas"] = columnas_srv.variables_para_excel(proyecto, srv.variables_item)  # lo del APU que usan las fórmulas
    contenido = exportar_xlsx(_datos_en_moneda(db, proyecto, datos_proyecto, datos.moneda), crono, datos.solo,
                              datos.papel, datos.orientacion, _diseno_o_404(db, datos.diseno), config_srv.empresa_para_exportar(db))
    nombre = _nombre_seguro(proyecto.nombre)
    prefijo = {"b1": "formulario-B1", "b2": "formulario-B2"}.get(datos.solo or "", "presupuesto")
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{prefijo}-{nombre}.xlsx"'},
    )


def _diseno_o_404(db: Session, clave: Optional[str]):
    try:
        return config_srv.resolver_diseno(db, clave)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/{proyecto_id}/pdf/tabla")
def exportar_pdf_tabla(proyecto_id: int, papel: PapelFormulario = "carta", orientacion: OrientacionPagina = "horizontal",
                       diseno: Optional[str] = None, moneda: Optional[str] = None, db: Session = Depends(get_db)):
    """PDF «Mi presupuesto»: la tabla con las columnas que se ven en este proyecto y en su orden. No es un formulario oficial."""
    proyecto = _o_404(db, proyecto_id)
    datos = _datos_en_moneda(db, proyecto, srv.a_proyecto_out(proyecto).model_dump(mode="json"), moneda)
    contenido = exportar_tabla_pdf(datos, papel, orientacion, _diseno_o_404(db, diseno), config_srv.empresa_para_exportar(db))
    return Response(content=contenido, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="mi-presupuesto-{_nombre_seguro(proyecto.nombre)}.pdf"'})


@router.get("/{proyecto_id}/pdf/{formulario}")
def exportar_pdf(proyecto_id: int, formulario: Literal["b1", "b2"], papel: PapelFormulario = "carta",
                 orientacion: OrientacionPagina = "vertical", diseno: Optional[str] = None, moneda: Optional[str] = None, db: Session = Depends(get_db)):
    """PDF listo para imprimir del Formulario B-1 (presupuesto) o B-2 (análisis de precios, uno por ítem), con el formato del DBC.
    `papel`: carta | a4 | oficio | doble_carta. `orientacion`: vertical | horizontal.
    `diseno`: predefinido:<codigo> | propio:<id> (sin él, el Clásico). Usa los datos de la empresa de Configuración."""
    proyecto = _o_404(db, proyecto_id)
    datos = _datos_en_moneda(db, proyecto, srv.a_proyecto_out(proyecto).model_dump(mode="json"), moneda)  # como lo eligió la persona; «BOB» fuerza bolivianos
    exportar = exportar_b1_pdf if formulario == "b1" else exportar_b2_pdf
    contenido = exportar(datos, papel, orientacion, _diseno_o_404(db, diseno), config_srv.empresa_para_exportar(db))
    return Response(
        content=contenido, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="formulario-{formulario.upper()}-{_nombre_seguro(proyecto.nombre)}.pdf"'},  # inline: se abre en la pestaña
    )


@router.get("/items/{item_id}/hoja-b2")
def hoja_b2_del_item(item_id: int, moneda: Optional[str] = None, db: Session = Depends(get_db)):
    """Hoja B-2 (análisis de precio unitario) de un ítem con el modelo de cálculo del proyecto, calculada en el servidor. Por defecto en la
    moneda del proyecto (con las mismas cifras que su PDF); con `moneda=BOB`, en bolivianos."""
    item = _item_o_404(db, item_id)
    proyecto = db.get(Proyecto, item.modulo.proyecto_id)
    datos, fila = srv.datos_b2_item(proyecto, item)
    m, _ = _moneda_del_documento(db, proyecto, moneda)  # la hoja de un ítem no lleva el equivalente en la segunda moneda
    if m is not None:
        datos, fila = convertir_item_solo(datos, fila, *m)
    return construir_hoja_b2(datos, fila)


@router.get("/items/{item_id}/pdf-b2")
def pdf_b2_del_item(item_id: int, papel: PapelFormulario = "carta", orientacion: OrientacionPagina = "vertical",
                    diseno: Optional[str] = None, moneda: Optional[str] = None, db: Session = Depends(get_db)):
    """PDF de la hoja B-2 de un ítem; se abre en el visor del navegador (inline)."""
    item = _item_o_404(db, item_id)
    proyecto = db.get(Proyecto, item.modulo.proyecto_id)
    datos, fila = srv.datos_b2_item(proyecto, item)
    m, _ = _moneda_del_documento(db, proyecto, moneda)  # la hoja de un ítem no lleva el equivalente en la segunda moneda
    if m is not None:
        datos, fila = convertir_item_solo(datos, fila, *m)
    return Response(
        content=exportar_b2_item_pdf(datos, fila, papel, orientacion, _diseno_o_404(db, diseno), config_srv.empresa_para_exportar(db)),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="B2-item{item.numero}-{_nombre_seguro(proyecto.nombre)}.pdf"'},
    )


@router.post("/{proyecto_id}/a-biblioteca")
def a_biblioteca(proyecto_id: int, datos: LlevarABibliotecaIn, db: Session = Depends(get_db)):
    """Sin `acciones_items` solo revisa (no escribe nada); con ellas, guarda."""
    proyecto = _o_404(db, proyecto_id)
    b = db.get(Biblioteca, datos.biblioteca_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Biblioteca no encontrada.")
    if datos.acciones_items is None:
        return _convertir_errores(lambda: llevar.revisar(proyecto, b, datos.item_ids))
    return _convertir_errores(lambda: llevar.aplicar(db, proyecto, b, datos.acciones_items, datos.acciones_recursos))


@router.put("/{proyecto_id}/numeracion", response_model=ProyectoOut)
def numeracion(proyecto_id: int, datos: NumeracionIn, db: Session = Depends(get_db)):
    proyecto = _o_404(db, proyecto_id)
    datos.modulo = datos.modulo.strip()[:12] or "M01"
    proyecto.numeracion = datos.model_dump()
    db.commit()
    return srv.a_proyecto_out(proyecto)


@router.get("/{proyecto_id}/cronograma/opciones")
def leer_opciones_cronograma(proyecto_id: int, db: Session = Depends(get_db)):
    return _o_404(db, proyecto_id).cronograma_form or {}


@router.put("/{proyecto_id}/cronograma/opciones")
def guardar_opciones_cronograma(proyecto_id: int, datos: dict, db: Session = Depends(get_db)):
    _o_404(db, proyecto_id).cronograma_form = datos
    db.commit()
    return datos


@router.post("/{proyecto_id}/reajuste")
def reajuste_ds5775(proyecto_id: int, datos: dict = Body(...), excel: bool = False, db: Session = Depends(get_db)):
    from ..services import reajuste
    proyecto = _solo_proyecto(db, proyecto_id, "El reajuste de precios")
    try:
        r = reajuste.calcular(proyecto, datos)
    except (ValueError, KeyError, TypeError, ArithmeticError) as e:
        raise HTTPException(422, str(e)) from None
    if not excel:
        return r
    return Response(reajuste.excel(proyecto.nombre, r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
