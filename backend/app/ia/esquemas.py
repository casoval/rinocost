from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Nivel = Literal["rapido", "estandar", "experto"]
NivelPedido = Literal["auto", "rapido", "estandar", "experto"]  # «auto»: el sistema elige el nivel según la tarea (ver ia/auto.py)


class SaldoOut(BaseModel):
    saldo: float
    ia_disponible: bool  # el interruptor general está encendido y hay al menos un nivel activo
    niveles: list[str]  # niveles que se pueden usar ahora


class MovimientoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    fecha: datetime
    tipo: str
    creditos: float
    saldo_despues: float
    referencia: Optional[str]


class UsoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    fecha: datetime
    agente: str
    tarea: Optional[str]
    canal: str
    nivel: str
    modelo_id: str
    tokens_entrada: int
    tokens_salida: int
    creditos: float
    estado: str


class ConfiguracionIaIn(BaseModel):
    ia_activa: bool
    tipo_cambio_bob_usd: float = Field(gt=0, le=1000)
    margen: float = Field(ge=1, le=100)  # menos de 1 = cobrar bajo el costo
    bs_por_credito: float = Field(gt=0, le=1000)
    tope_solicitud_creditos: float = Field(gt=0)
    tope_dia_creditos: float = Field(gt=0)
    bono_bienvenida_creditos: float = Field(ge=0)
    llamada_activa: bool = False
    llamada_modelo: str = Field("gemini-3.8-live", min_length=2, max_length=80)
    llamada_voz: str = Field("Charon", min_length=2, max_length=40)
    llamada_usd_minuto: float = Field(0.03, gt=0, le=10)
    llamada_max_minutos: int = Field(5, ge=1, le=10)  # menos de 15: ver HUERFANA_MIN en medicion.py


class ConfiguracionIaOut(ConfiguracionIaIn):
    model_config = ConfigDict(from_attributes=True)


class ModeloIaIn(BaseModel):
    proveedor: Literal["gemini"] = "gemini"
    modelo_id: str = Field(min_length=2, max_length=80)
    precio_entrada_usd: float = Field(ge=0)
    precio_salida_usd: float = Field(ge=0)
    activo: bool
    nota: Optional[str] = Field(None, max_length=300)


class ModeloIaOut(ModeloIaIn):
    model_config = ConfigDict(from_attributes=True)
    nivel: str


class CreditosIn(BaseModel):
    tipo: Literal["recarga", "bono", "reembolso", "ajuste"] = "recarga"
    creditos: float = Field(description="Positivo suma; negativo (solo en «ajuste») resta.")
    referencia: Optional[str] = Field(None, max_length=160)  # comprobante de pago o motivo
    clave: Optional[str] = Field(None, max_length=60)  # si se repite la misma, no se acredita dos veces


class ProbarModeloOut(BaseModel):
    texto: str
    tokens_entrada: int
    tokens_salida: int
    costo_usd: float
    creditos_equivalentes: float
    estimado: bool


class ConsentimientoIn(BaseModel):
    aceptar: bool = Field(description="True acepta que los textos y datos que uses con la IA se envíen a Google para procesarlos. False revoca.")
    nivel_acceso: int = Field(0, ge=0, le=2, description="0 nada de la base · 1 el proyecto de la conversación · 2 todos tus proyectos y bibliotecas")
    proyectos_excluidos: list[int] = Field(default_factory=list, max_length=500)
    permite_propuestas: bool = Field(False, description="True deja que la IA PROPONGA cambios (los apruebas tú). Requiere nivel de acceso 1 o 2.")


class ConsentimientoOut(BaseModel):
    aceptado: bool
    nivel_acceso: int
    proyectos_excluidos: list[int]
    permite_propuestas: bool = False


class ChatIn(BaseModel):
    mensaje: str = Field(max_length=4000)
    sesion_id: Optional[int] = None
    proyecto_id: Optional[int] = Field(None, description="Solo al crear la conversación; después queda fijo.")
    nivel: NivelPedido = Field("rapido", description="«auto» deja que el sistema elija el nivel según la tarea; rapido, estandar y experto los fija la persona.")
    agente: Literal["asistente", "presupuesto", "apu", "materiales", "especificaciones", "cronograma", "calculo", "bim"] = Field("asistente", description="«presupuesto» arma el presupuesto; «apu» vincula APU y ajusta rendimientos; «materiales» fija precios de recursos desde tus bibliotecas; «especificaciones» redacta borradores; «calculo» cambia a un modelo de cálculo existente; «bim» vincula elementos del modelo IFC con ítems; todos solo proponen cambios (exigen proyecto_id y permiso de proponer). «cronograma» calcula y sugiere parámetros (exige proyecto_id y acceso al proyecto).")


class ChatOut(BaseModel):
    sesion_id: int
    respuesta: str
    pasos: int
    herramientas_usadas: list[str]
    creditos: float
    saldo: float
    propuestas: list[int] = Field(default_factory=list, description="Ids de las propuestas pendientes que dejó este turno.")
    sugerencias: list[dict] = Field(default_factory=list, description="Sugerencias de cronograma (parámetros para probar en la pantalla; no cambian datos).")
    nivel_usado: Optional[Nivel] = Field(None, description="El nivel con el que se respondió (en automático, el que eligió el sistema).")
    automatico: bool = Field(False, description="True si el nivel lo eligió el sistema y no la persona.")


class PropuestaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proyecto_id: int
    sesion_id: Optional[int]
    agente: str
    titulo: str
    estado: str
    vista_previa: Optional[dict]
    resultado: Optional[dict]
    creada_en: datetime
    resuelta_en: Optional[datetime]


class SesionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proyecto_id: Optional[int]
    titulo: Optional[str]
    actualizado_en: datetime


class MensajeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    rol: str
    texto: str
    creado_en: datetime


class TranscripcionOut(BaseModel):
    texto: str
    creditos: float
    saldo: float


class LlamadaEstadoOut(BaseModel):
    disponible: bool
    creditos_por_minuto: float
    max_minutos: int
    saldo: float


class EstimacionOut(BaseModel):
    nivel: str  # el nivel ya resuelto: si se pidió «auto», el que se usaría ahora
    automatico: bool = False
    tokens_entrada: int
    tokens_salida: int
    creditos_maximo: float
    saldo: float
