from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class PlanIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    descripcion: Optional[str] = Field(None, max_length=300)
    precio_mensual: float = Field(ge=0, le=1_000_000)
    max_proyectos: Optional[int] = Field(None, ge=0)  # vacío = sin límite
    max_bibliotecas: Optional[int] = Field(None, ge=0)
    max_plantillas: Optional[int] = Field(None, ge=0)
    max_usuarios: Optional[int] = Field(None, ge=1)
    creditos_mensuales: float = Field(0, ge=0, le=1_000_000)  # solo los complementos de IA entregan créditos cada mes
    funciones: dict = Field(default_factory=dict)
    activo: bool = True
    orden: int = 100


class PlanNuevo(PlanIn):
    codigo: str = Field(pattern=r"^[a-z][a-z0-9_]{1,29}$")
    tipo: Literal["base", "ia"] = "base"


class PlanOut(PlanIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    codigo: str
    moneda: str
    tipo: str


class DuracionIn(BaseModel):
    meses: int = Field(ge=1, le=60)
    descuento_pct: float = Field(ge=0, le=100)
    activo: bool = True


class DuracionOut(DuracionIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class PromocionIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    tipo: Literal["porcentaje", "monto"]
    valor: float = Field(gt=0)
    plan_id: Optional[int] = None
    usuario_id: Optional[int] = None
    inicio: Optional[datetime] = None
    fin: Optional[datetime] = None
    activa: bool = True


class PromocionOut(PromocionIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    creado_en: datetime


class ConfiguracionIn(BaseModel):
    combinar_descuentos: Literal["acumular", "mayor"]
    dias_gracia: int = Field(ge=0, le=90)


class ActivarIn(BaseModel):
    usuario_id: int
    plan_id: int
    meses: int = Field(ge=1, le=60)
    referencia: Optional[str] = Field(None, max_length=120)


class CotizacionOut(BaseModel):
    meses: int
    lista: float
    descuento_duracion: float
    descuento_promocion: float
    total: float
    ahorro: float
    promocion: Optional[str] = None


class SuscripcionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_id: int
    plan_id: int
    meses: int
    inicio: datetime
    fin: datetime
    estado: str
    origen: str
    referencia: Optional[str]
    moneda: str
    precio_lista: float
    descuento_duracion: float
    descuento_promocion: float
    precio_final: float
    creditos_mensuales: float = 0
    promocion_id: Optional[int]
    creado_por: Optional[int]
    creado_en: datetime


class CuentaIn(BaseModel):
    activo: bool
    motivo: Optional[str] = Field(None, max_length=200)
