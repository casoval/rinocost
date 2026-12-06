"""Calculadoras de rendimientos (opcionales). No guardan nada: devuelven una propuesta con su fórmula y sus avisos; si la persona
la acepta, el cliente la aplica con PATCH /proyectos/apu-lineas/{id} (origen «calculado» o «referencial»)."""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..rendimientos import (
    DIAMETROS_COMERCIALES, ELEMENTOS, FilaPlanilla, avisos_por_cuantia_total, cantidad_por_unidad_item, limites_de_la_norma,
    planilla_de_fierros, referencia_por_elemento, verificar,
)

router = APIRouter(prefix="/rendimientos", tags=["rendimientos"])


def _convertir(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ArithmeticError:  # decimal.InvalidOperation / OverflowError: números demasiado grandes o pequeños para calcular
        raise HTTPException(status_code=422, detail="Algún valor es demasiado grande o demasiado pequeño para calcular: revisa los números.")


class FilaIn(BaseModel):
    elemento: str = ""
    diametro_mm: Decimal = Field(gt=0, le=60)
    barras: int = Field(ge=0, le=100000)
    longitud_m: Decimal = Field(ge=0, le=1000)
    piezas: int = Field(default=1, ge=0, le=100000)


class PlanillaIn(BaseModel):
    filas: list[FilaIn] = Field(min_length=1, max_length=500)
    volumen_m3: Optional[Decimal] = Field(default=None, gt=0)
    elemento: Optional[str] = None  # zapata | columna | viga | losa | muro (para los avisos de la norma)
    unidad_item: Optional[str] = None  # si se quiere la cantidad por unidad del ítem
    cantidad_item: Optional[Decimal] = Field(default=None, gt=0)
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    fy_mpa: Decimal = Field(default=Decimal(420), gt=0)


class CuantiaIn(BaseModel):
    kg_m3: Decimal = Field(ge=0, le=2000)
    unidad_item: str
    espesor_m: Optional[Decimal] = Field(default=None, gt=0)
    seccion_m2: Optional[Decimal] = Field(default=None, gt=0)
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    elemento: Optional[str] = None
    fy_mpa: Decimal = Field(default=Decimal(420), gt=0)


class VerificarIn(BaseModel):
    elemento: str
    ag_cm2: Optional[Decimal] = None
    as_cm2: Optional[Decimal] = None
    fy_mpa: Decimal = Field(default=Decimal(420), gt=0)
    fc_mpa: Optional[Decimal] = Field(default=None, gt=0)
    bw_cm: Optional[Decimal] = Field(default=None, gt=0)
    d_cm: Optional[Decimal] = Field(default=None, gt=0)
    as_requerida_cm2: Optional[Decimal] = None
    sismica: bool = False
    demuestra_fluencia_retraccion: bool = False
    empalme_traslape: bool = False
    as_horizontal_cm2: Optional[Decimal] = None
    db_mm: Optional[Decimal] = None


def _cuantia_dict(c: Decimal) -> str:
    return str(c)


@router.get("/acero/referencia")
def referencia_acero(fy_mpa: Decimal = Decimal(420)):
    """Lo que fija la NB 1225001 (con su artículo) y, aparte, los valores de referencia de la práctica con sus fuentes."""
    return {
        "norma": _convertir(lambda: limites_de_la_norma(fy_mpa)),
        "referencia": referencia_por_elemento(),
        "elementos": ELEMENTOS,
        "diametros": list(DIAMETROS_COMERCIALES),
        "aviso": "La norma fija cuantías mínimas (y un máximo en columnas), no kg/m³ típicos. La referencia sale de fuentes de otros países "
                 "y es solo un orden de magnitud: la decisión es de quien presupuesta.",
    }


@router.post("/acero/planilla")
def planilla(datos: PlanillaIn):
    """Planilla de fierros: kg totales, por diámetro y por elemento; cuantía en kg/m³ si se da el volumen; y, si se da la unidad y la
    cantidad del ítem, la cantidad de acero por unidad del ítem lista para aplicar a una línea. Es dato real (verde) del proyecto."""
    def calcular():
        filas = [FilaPlanilla(f.elemento, f.diametro_mm, f.barras, f.longitud_m, f.piezas) for f in datos.filas]
        r = planilla_de_fierros(filas, datos.volumen_m3)
        avisos = []
        if datos.elemento and r["cuantia_kg_m3"] is not None:
            avisos = [a.a_dict() for a in avisos_por_cuantia_total(datos.elemento, r["cuantia_kg_m3"], datos.fy_mpa)]
        propuesta = None
        if datos.unidad_item:
            cant, formula = cantidad_por_unidad_item(
                unidad_item=datos.unidad_item, kg_total=r["kg_total"], cantidad_item=datos.cantidad_item, desperdicio_pct=datos.desperdicio_pct)
            propuesta = {"cantidad": str(cant), "formula": f"Planilla de fierros: {formula}", "origen_rendimiento": "calculado", "estimacion": None}
        return {**{k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items() if k not in ("por_diametro", "por_elemento")},
                "por_diametro": [{k: str(v) for k, v in f.items()} for f in r["por_diametro"]],
                "por_elemento": [{"elemento": f["elemento"], "kg": str(f["kg"])} for f in r["por_elemento"]],
                "avisos": avisos, "propuesta": propuesta}
    return _convertir(calcular)


@router.post("/acero/desde-cuantia")
def desde_cuantia(datos: CuantiaIn):
    """Cantidad de acero por unidad del ítem a partir de una cuantía en kg/m³ que la persona escribe o elige de la referencia.
    Con la cuantía escrita por la persona el dato es suyo (verde); si la eligió de la tabla de referencia, el cliente la aplica
    como estimación pasando `estimacion` en el PATCH."""
    def calcular():
        cant, formula = cantidad_por_unidad_item(
            unidad_item=datos.unidad_item, kg_m3=datos.kg_m3, espesor_m=datos.espesor_m, seccion_m2=datos.seccion_m2, desperdicio_pct=datos.desperdicio_pct)
        avisos = [a.a_dict() for a in avisos_por_cuantia_total(datos.elemento, datos.kg_m3, datos.fy_mpa)] if datos.elemento else []
        return {"cantidad": str(cant), "formula": formula, "origen_rendimiento": "calculado", "avisos": avisos}
    return _convertir(calcular)


@router.post("/acero/verificar")
def verificar_norma(datos: VerificarIn):
    """Compara la armadura del usuario con los mínimos (y el máximo de columnas) de la NB 1225001. Son avisos: no bloquean nada."""
    avisos = _convertir(lambda: verificar(
        datos.elemento, ag_cm2=datos.ag_cm2, as_cm2=datos.as_cm2, fy_mpa=datos.fy_mpa, fc_mpa=datos.fc_mpa, bw_cm=datos.bw_cm, d_cm=datos.d_cm,
        as_requerida_cm2=datos.as_requerida_cm2, sismica=datos.sismica, demuestra_fluencia_retraccion=datos.demuestra_fluencia_retraccion,
        empalme_traslape=datos.empalme_traslape, as_horizontal_cm2=datos.as_horizontal_cm2, db_mm=datos.db_mm))
    return {"cumple": not any(a.nivel == "advertencia" for a in avisos), "avisos": [a.a_dict() for a in avisos]}


# ======================================================================================================================
# Calculadoras de mezclas, cobertura, piezas, muros, lineales, razón y cuadrilla. Todas comparten el formato de respuesta de
# `rendimientos.comun.ejecutar`: líneas propuestas (con sus unidades equivalentes y su rango si hay supuestos por defecto), resumen,
# avisos, supuestos con su origen (usuario | pliego | defecto) y la lista de los que quedaron por defecto.
# ======================================================================================================================
from ..rendimientos import cobertura as _cobertura, cuadrilla as _cuadrilla, mezclas as _mezclas, piezas as _piezas, pliego as _pliego, razon as _razon  # noqa: E402
from ..rendimientos.comun import ejecutar, volumen_por_unidad_item  # noqa: E402

_Dec = Decimal


class _ConParametros(BaseModel):
    params: dict[str, Decimal] = {}      # valores de los supuestos que la persona dio o confirmó; los que falten toman el valor por defecto
    origenes: dict[str, str] = {}        # clave → usuario | pliego | defecto


class MezclaIn(_ConParametros):
    tipo: str = "hormigon"
    dosificacion: str                    # «1:2:3» (cemento:arena:grava) o «1:4» (cemento:arena)
    unidad_item: str
    espesor_m: Optional[Decimal] = Field(default=None, gt=0, le=10)
    seccion_m2: Optional[Decimal] = Field(default=None, gt=0, le=100)
    kg_bolsa: Decimal = Field(default=Decimal(50), gt=0, le=100)
    relacion_agua_cemento: Optional[Decimal] = Field(default=None, gt=0, le=3)
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    cemento_minimo_kg_m3: Optional[Decimal] = Field(default=None, gt=0, le=1000)


class CoberturaIn(_ConParametros):
    tipo: str = "latex_interior"         # latex_interior | latex_exterior | esmalte | barniz | sellador | impermeabilizante | otro
    unidad_item: str
    rendimiento_por_mano: bool = True
    rendimiento_propio: Optional[Decimal] = Field(default=None, gt=0, le=100)   # obligatorio si tipo = otro
    descripcion: str = ""


class AsientoIn(BaseModel):
    dosificacion: str
    espesor_m: Decimal = Field(gt=0, le=1)
    tipo: str = "mortero"
    kg_bolsa: Decimal = Field(default=Decimal(50), gt=0, le=100)
    relacion_agua_cemento: Optional[Decimal] = Field(default=None, gt=0, le=3)
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)


class PiezasIn(_ConParametros):
    largo_mm: Decimal = Field(gt=0, le=10000)
    ancho_mm: Decimal = Field(gt=0, le=10000)
    junta_mm: Decimal = Field(default=Decimal(0), ge=0, le=100)
    traslape_largo_mm: Decimal = Field(default=Decimal(0), ge=0, le=10000)
    traslape_ancho_mm: Decimal = Field(default=Decimal(0), ge=0, le=10000)
    descripcion: str = "Pieza"
    colocacion: str = "recta"
    espesor_pieza_mm: Optional[Decimal] = Field(default=None, gt=0, le=200)      # con él se calcula la fragua
    asiento: Optional[AsientoIn] = None                                          # con él se calcula el mortero de asiento


class MezclaMuroIn(BaseModel):
    dosificacion: str
    kg_bolsa: Decimal = Field(default=Decimal(50), gt=0, le=100)
    relacion_agua_cemento: Optional[Decimal] = Field(default=None, gt=0, le=3)
    cemento_minimo_kg_m3: Optional[Decimal] = Field(default=None, gt=0, le=1000)


class MuroIn(_ConParametros):
    largo_mm: Decimal = Field(gt=0, le=2000)
    ancho_mm: Decimal = Field(gt=0, le=2000)
    alto_mm: Decimal = Field(gt=0, le=2000)
    junta_mm: Decimal = Field(default=Decimal(10), ge=0, le=100)
    aparejo: str = "soga"
    descripcion: str = "Ladrillo"
    desperdicio_mortero_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    mezcla: Optional[MezclaMuroIn] = None


class LinealIn(BaseModel):
    separacion_m: Decimal = Field(gt=0, le=10)
    direcciones: int = Field(default=1, ge=1, le=2)
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    largo_pieza_m: Optional[Decimal] = Field(default=None, gt=0, le=100)
    descripcion: str = "Perfil"


class RazonIn(BaseModel):
    base_cantidad: Decimal = Field(ge=0, le=Decimal(10) ** 9)
    base_etiqueta: str = ""
    factor: Decimal = Field(gt=0, le=Decimal(10) ** 6)
    unidad: str = ""
    descripcion: str = ""
    tipo: str = "material"
    desperdicio_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)


class OficioIn(BaseModel):
    descripcion: str = ""
    personas: Decimal = Field(gt=0, le=1000)


class EquipoIn(BaseModel):
    descripcion: str = ""
    cantidad: Decimal = Field(gt=0, le=1000)
    horas_por_jornada: Optional[Decimal] = Field(default=None, gt=0, le=24)


class CuadrillaIn(BaseModel):
    produccion_por_jornada: Decimal = Field(gt=0, le=Decimal(10) ** 9)
    unidad_item: str = ""
    horas_jornada: Decimal = Field(default=Decimal(8), gt=0, le=24)
    oficios: list[OficioIn] = []
    equipos: list[EquipoIn] = []
    cantidad_item: Optional[Decimal] = Field(default=None, gt=0, le=Decimal(10) ** 12)


class DatosTecnicosIn(BaseModel):
    datos: list[dict] = []


@router.get("/opciones")
def opciones():
    """Listas para los selectores de las calculadoras."""
    return {
        "mezcla": [{"clave": k, "nombre": n} for k, n in _mezclas.TIPOS.items()],
        "cobertura": [{"clave": k, "nombre": v[0], "rendimiento": str(v[1]), "minimo": str(v[2]), "maximo": str(v[3])} for k, v in _cobertura.TIPOS.items()]
                     + [{"clave": "otro", "nombre": "Otro producto (das tú el rendimiento)", "rendimiento": None, "minimo": None, "maximo": None}],
        "colocacion": [{"clave": k, "nombre": v[0], "desperdicio": str(v[1])} for k, v in _piezas.COLOCACION.items()],
        "aparejo": [{"clave": k, "nombre": n} for k, n in _piezas.APAREJOS.items()],
        "litros_por_galon": str(_cobertura.LITROS_POR_GALON),
    }


@router.post("/interpretar-datos")
def interpretar_datos(d: DatosTecnicosIn):
    """Pasa los datos técnicos del pliego de un ítem (dosificación, espesor, cemento mínimo, rendimiento declarado) a valores que se pueden precargar."""
    return _pliego.interpretar(d.datos)


@router.post("/mezcla")
def mezcla(d: MezclaIn):
    """Cemento, arena, grava y agua por unidad del ítem a partir de la dosificación en volumen."""
    def correr():
        partes = _mezclas.parsear_dosificacion(d.dosificacion)
        vol, _ = volumen_por_unidad_item(d.unidad_item, d.espesor_m, d.seccion_m2)
        return ejecutar(lambda p: _mezclas.calcular(
            tipo=d.tipo, partes=partes, volumen=vol, u_item=d.unidad_item, p=p, kg_bolsa=d.kg_bolsa, relacion_agua_cemento=d.relacion_agua_cemento,
            desperdicio_pct=d.desperdicio_pct, cemento_minimo_kg_m3=d.cemento_minimo_kg_m3), _mezclas.definiciones(d.tipo), d.params, d.origenes)
    return _convertir(correr)


@router.post("/cobertura")
def cobertura(d: CoberturaIn):
    """Litros (y galones) de pintura, barniz, sellador o impermeabilizante por m²."""
    return _convertir(lambda: ejecutar(lambda p: _cobertura.calcular(
        tipo=d.tipo, unidad_item=d.unidad_item, p=p, rendimiento_por_mano=d.rendimiento_por_mano, rendimiento_propio=d.rendimiento_propio,
        descripcion=d.descripcion), _cobertura.definiciones(d.tipo), d.params, d.origenes))


@router.post("/piezas")
def piezas(d: PiezasIn):
    """Piezas por m² (con junta o traslape y desperdicio), y opcionalmente la fragua y el mortero de asiento."""
    def correr():
        asiento = None
        if d.asiento:
            asiento = {"partes": _mezclas.parsear_dosificacion(d.asiento.dosificacion), "espesor_m": d.asiento.espesor_m, "tipo": d.asiento.tipo,
                       "kg_bolsa": d.asiento.kg_bolsa, "relacion_agua_cemento": d.asiento.relacion_agua_cemento, "desperdicio_pct": d.asiento.desperdicio_pct}
        defs = _piezas.definiciones_piezas(d.colocacion, d.espesor_pieza_mm is not None, asiento is not None, asiento["tipo"] if asiento else "mortero")
        return ejecutar(lambda p: _piezas.calcular_piezas(
            largo_mm=d.largo_mm, ancho_mm=d.ancho_mm, junta_mm=d.junta_mm, p=p, descripcion=d.descripcion, traslape_largo_mm=d.traslape_largo_mm,
            traslape_ancho_mm=d.traslape_ancho_mm, espesor_pieza_mm=d.espesor_pieza_mm, asiento=asiento), defs, d.params, d.origenes)
    return _convertir(correr)


@router.post("/muro")
def muro(d: MuroIn):
    """Ladrillos y mortero de junta por m² de muro, y opcionalmente el cemento y la arena de ese mortero."""
    def correr():
        mezcla_ = None
        if d.mezcla:
            mezcla_ = {"partes": _mezclas.parsear_dosificacion(d.mezcla.dosificacion), "kg_bolsa": d.mezcla.kg_bolsa,
                       "relacion_agua_cemento": d.mezcla.relacion_agua_cemento, "cemento_minimo_kg_m3": d.mezcla.cemento_minimo_kg_m3}
        return ejecutar(lambda p: _piezas.calcular_muro(
            largo_mm=d.largo_mm, ancho_mm=d.ancho_mm, alto_mm=d.alto_mm, junta_mm=d.junta_mm, aparejo=d.aparejo, p=p, descripcion=d.descripcion,
            desperdicio_mortero_pct=d.desperdicio_mortero_pct, mezcla=mezcla_), _piezas.definiciones_muro(mezcla_ is not None), d.params, d.origenes)
    return _convertir(correr)


@router.post("/lineal")
def lineal(d: LinealIn):
    """Metros (y piezas) de perfiles o listones por m² a una separación dada."""
    return _convertir(lambda: ejecutar(lambda p: _piezas.calcular_lineal(
        separacion_m=d.separacion_m, direcciones=d.direcciones, desperdicio_pct=d.desperdicio_pct, largo_pieza_m=d.largo_pieza_m,
        descripcion=d.descripcion), []))


@router.post("/razon")
def razon(d: RazonIn):
    """Cantidad de un recurso como factor de otra cantidad conocida."""
    return _convertir(lambda: ejecutar(lambda p: _razon.calcular(
        base_cantidad=d.base_cantidad, base_etiqueta=d.base_etiqueta, factor=d.factor, unidad=d.unidad, descripcion=d.descripcion, tipo=d.tipo,
        desperdicio_pct=d.desperdicio_pct), []))


@router.post("/cuadrilla")
def cuadrilla(d: CuadrillaIn):
    """Horas-hombre y horas-equipo por unidad del ítem a partir de la producción de la cuadrilla por jornada."""
    return _convertir(lambda: ejecutar(lambda p: _cuadrilla.calcular(
        produccion_por_jornada=d.produccion_por_jornada, unidad_item=d.unidad_item, horas_jornada=d.horas_jornada,
        oficios=[(o.descripcion, o.personas) for o in d.oficios], equipos=[(e.descripcion, e.cantidad, e.horas_por_jornada) for e in d.equipos],
        cantidad_item=d.cantidad_item), []))
