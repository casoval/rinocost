from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_serializer

from .exportadores.papel import OrientacionPagina, PapelFormulario


class RequisitoOut(BaseModel):
    id: int
    tipo: str
    nombre: str
    unidad: Optional[str]
    detalle: Optional[str]
    pagina: int
    fragmento: str
    estado: str


class DatoTecnicoOut(BaseModel):
    tipo: str
    valor: str
    fragmento: str
    pagina: int


class LineaApuOut(BaseModel):
    fecha_precio: Optional[date] = None
    id: int
    tipo: str
    descripcion: str
    unidad: str
    cantidad: Optional[str]
    precio_unitario: Optional[str]
    origen_dato: str
    origen_rendimiento: str
    requerido_por_pliego: bool
    estado: str
    fuente: Optional[str]
    confianza: Optional[str] = None  # exacta | equivalente | supuesta | estimada | por_defecto (método automático) | None
    semaforo: Optional[str] = None  # verde | amarillo | naranja | rojo | None (pendiente)
    estimacion: Optional[dict] = None  # si el método automático estimó algo: {"cantidad": {...}, "precio": {...}} con rango y nota
    origen_cantidad: Optional[str] = None  # frase: de dónde sale la cantidad (para mostrar al pasar el mouse)
    origen_precio: Optional[str] = None  # frase: de dónde sale el precio
    cantidad_base: Optional[str] = None  # valor por defecto (biblioteca, pliego o método automático) si la persona lo cambió; la pantalla muestra la flecha circular
    precio_base: Optional[str] = None  # ídem para el precio
    formula: Optional[str] = None  # si la cantidad salió de una calculadora (planilla de fierros, etc.): cómo se calculó


class DesgloseOut(BaseModel):
    codigo: str
    etiqueta: str
    porcentaje: Optional[str] = None
    valor: str


class ApuProyectoOut(BaseModel):
    id: int
    origen_apu_id: Optional[int]
    estado: str  # completo | incompleto | vacio
    pendientes: int
    costo: Optional[str]  # costo directo (materiales + mano de obra + equipo)
    precio: Optional[str] = None  # precio unitario según el modelo de cálculo del proyecto
    desglose: Optional[list[DesgloseOut]] = None
    semaforo: Optional[str] = None  # la línea menos confiable
    lineas: list[LineaApuOut]


class UsoRecursoOut(BaseModel):
    """Dónde se usa un recurso: la línea de un ítem del proyecto."""
    item_id: int
    item_numero: int
    item_descripcion: str
    item_unidad: str
    linea_id: int
    unidad: str
    cantidad: Optional[str]
    precio: Optional[str]
    importe: Optional[str]  # cantidad × precio de la línea, sin indirectos
    confianza: Optional[str]  # verde | amarillo | naranja | rojo; None si está pendiente
    origen_cantidad: Optional[str] = None
    origen_precio: Optional[str] = None


class RecursoProyectoOut(BaseModel):
    clave: str
    tipo: str
    nombre: str
    unidad: str
    usos: int
    precio: Optional[str]
    estado: str  # completo | sin_precio | varios
    usado_en: list[UsoRecursoOut] = []
    importe_total: Optional[str] = None  # suma de los importes que ya se pueden calcular
    precio_restablecible: bool = False  # alguna línea tiene un precio por defecto (biblioteca, pliego, método) al que volver: la pantalla muestra la flecha circular
    precio_base: Optional[str] = None  # ese precio por defecto cuando es el mismo en todas las líneas que lo tienen; None si hay varios distintos


class ItemOut(BaseModel):
    id: int
    numero: int
    codigo: Optional[str] = None  # código del ítem en el SICOES (solo propuestas virtuales)
    original: Optional[dict] = None
    codigo_interno: Optional[str] = None
    etiqueta: str = ""  # el número como se muestra: 7 o 2.1
    descripcion: str
    unidad: str
    unidad_normalizada: str
    cantidad: Optional[str]
    cantidad_texto: str
    pagina: int
    bloqueado: bool
    modo_precio: str
    precio_unitario: Optional[str]
    total: Optional[str]
    tiene_especificacion: bool = False
    sin_materiales: bool = False
    requisitos: list[RequisitoOut] = []
    datos_tecnicos: list[DatoTecnicoOut] = []
    caracteristicas: list[str] = []
    apu: Optional[ApuProyectoOut] = None
    vinculo_confianza: Optional[str] = None
    vinculo_confirmado: bool = False
    semaforo: Optional[str] = None  # confianza del precio del ítem (la de su línea menos confiable); None si no tiene precio
    origen: str = "b1"  # b1 | manual | biblioteca: de dónde viene el ítem (solo los que no son del B-1 se pueden editar)
    extras: dict[str, Any] = {}  # valores de las columnas propias del proyecto: {clave de la columna: valor}
    calculados: dict[str, Any] = {}  # resultado de las columnas fórmula: texto decimal, texto, true/false, null o {error, mensaje}
    # Costos del APU para las columnas de costos de la tabla. Claves: materiales, mano_obra, equipo, directo. None si el ítem no tiene un APU completo
    # (nunca se inventa un número). Los unitarios son por unidad del ítem; los parciales son unitario × cantidad, redondeados a 2 decimales.
    costos_unitarios: Optional[dict[str, str]] = None
    costos_parciales: Optional[dict[str, str]] = None
    horas_hombre: Optional[str] = None  # por unidad (ver costos/obra.py)
    horas_hombre_parcial: Optional[str] = None  # × cantidad
    estado_apu: str = "Sin APU"
    analisis: dict[str, str] = {}  # inc_modulo, inc_proyecto, inc_acumulada (en %) y abc; ver costos/incidencia.py


class ColumnaOut(BaseModel):
    """Columna propia del presupuesto (auxiliar: no entra en ningún precio ni total)."""
    id: int
    clave: str
    titulo: str
    tipo: str  # texto | texto_largo | numero | moneda | porcentaje | fecha | casilla | lista
    orden: int
    config: dict[str, Any]  # visible, ancho y, según el tipo: decimales, total, opciones
    en_uso: int = 0  # cuántos ítems tienen valor en ella


class ColumnaNuevaIn(BaseModel):
    titulo: str
    tipo: Literal["texto", "texto_largo", "numero", "moneda", "porcentaje", "fecha", "casilla", "lista", "formula", "enlace", "multiple"]
    config: Optional[dict[str, Any]] = None
    junto_a: Optional[str] = Field(None, max_length=40)  # id de la vista junto a la que se inserta; sin él, al final
    lado: Literal["izquierda", "derecha"] = "derecha"


class ColumnaEditIn(BaseModel):
    titulo: Optional[str] = None
    tipo: Optional[Literal["texto", "texto_largo", "numero", "moneda", "porcentaje", "fecha", "casilla", "lista", "formula", "enlace", "multiple"]] = None
    config: Optional[dict[str, Any]] = None


class FormulaProbarIn(BaseModel):
    formula: str
    columna_id: Optional[int] = None  # si se está editando una columna que ya existe
    titulo: Optional[str] = None  # nombre de la columna nueva (para detectar que se cita a sí misma)


class MuestraFormulaOut(BaseModel):
    item_id: int
    numero: int
    descripcion: str
    valor: Any = None  # texto decimal, texto, true/false, null o {error, mensaje}


class FormulaProbarOut(BaseModel):
    ok: bool
    error: Optional[str] = None
    posicion: Optional[int] = None  # dónde está el error en el texto escrito (empezando en 0)
    muestras: list[MuestraFormulaOut] = []


class FormulaAyudaOut(BaseModel):
    variables: list[dict[str, Any]]
    funciones: list[dict[str, Any]]


class ColumnaMoverIn(BaseModel):
    direccion: Literal["izquierda", "derecha"]


class VistaColumnaIn(BaseModel):
    id: str = Field(max_length=40)  # n, descripcion, materiales, parcial_directo… o «x:<clave>» de una columna propia
    visible: Optional[bool] = None  # sin valor: se queda como estaba
    ancho: Optional[int] = Field(None, ge=1, le=5000)  # px; sin la clave se queda como estaba; null = automático


class VistaColumnasIn(BaseModel):
    """El orden de TODAS las columnas (o las que se quieran acomodar). Lista vacía = la vista de siempre en las integradas."""
    columnas: list[VistaColumnaIn] = Field(default_factory=list, max_length=120)


class VistaColumnaOut(BaseModel):
    id: str
    visible: bool
    ancho: Optional[int] = None  # solo las integradas que la persona ensanchó o angostó (las propias lo llevan en su config)

    @model_serializer(mode="wrap")
    def _sin_ancho_vacio(self, siguiente):
        datos = siguiente(self)
        if datos.get("ancho") is None:
            datos.pop("ancho", None)
        return datos


class VistaColumnasOut(BaseModel):
    """Respuesta corta al acomodar columnas: no hace falta rearmar todo el proyecto (miles de ítems) para cambiar cómo se ve la tabla."""
    vista_columnas: list[VistaColumnaOut]
    columnas: list[ColumnaOut]  # las propias: su visibilidad y su orden también cambian


class ExtrasIn(BaseModel):
    valores: dict[str, Any]  # {clave de la columna: valor nuevo}; vacío o null borra el valor
    moneda: Optional[str] = None  # moneda en la que se escribieron los montos (vacío = bolivianos)


class CeldaExtraIn(BaseModel):
    item_id: int
    clave: str
    valor: Any = None


class PegarExtrasIn(BaseModel):
    celdas: list[CeldaExtraIn]
    moneda: Optional[str] = None  # igual que en ExtrasIn


class CeldaDeItemIn(BaseModel):
    item_id: int
    valor: str


class PegarItemsIn(BaseModel):
    campo: Literal["cantidad", "precio"]
    celdas: list[CeldaDeItemIn]
    moneda: Optional[str] = None  # en la que se escribieron los precios


class NumeracionIn(BaseModel):
    modulo: str = "M01"  # ejemplo del primer módulo: M01, M1, 1, Mod-01
    items: Literal["corrido", "por_modulo"] = "corrido"
    ocultar_modulos: bool = False  # solo tiene efecto con un único módulo


class ModuloOut(BaseModel):
    nombre_original: Optional[str] = None
    id: int
    codigo: str
    nombre: str
    orden: int
    items: list[ItemOut]
    total: str
    items_con_precio: int
    editable: bool = False  # True si ningún ítem viene del B-1: se puede renombrar y borrar
    totales_extras: dict[str, Any] = {}  # total (suma o promedio) de cada columna propia numérica que lo pide
    totales_costos: dict[str, str] = {}  # suma de los costos parciales de sus ítems (materiales, mano_obra, equipo, directo)
    horas_hombre: Optional[str] = None  # suma de las parciales de sus ítems
    incidencia: Optional[str] = None  # peso del módulo en el total del proyecto, en %


class AlertaOut(BaseModel):
    id: int
    item_numero: Optional[int]
    origen: str = "b1"
    nivel: str
    codigo: str
    mensaje: str


class ResumenConfianzaOut(BaseModel):
    """Cuánto del presupuesto es sólido: ítems y monto (con el total del ítem) por color del semáforo."""
    items: dict[str, int]  # verde | amarillo | naranja | rojo | sin_precio
    montos: dict[str, str]  # verde | amarillo | naranja | rojo


class ProyectoOut(BaseModel):
    numeracion: NumeracionIn = NumeracionIn()
    estructura_libre: bool = False  # se desbloqueó lo importado; se puede volver a la configuración inicial
    estructura_fija: bool = False  # viene de un documento y todavía no se desbloqueó
    id: int
    nombre: str
    entidad: Optional[str]
    ubicacion: Optional[str] = None
    notas: Optional[str] = None
    archivo_b1: Optional[str]
    creado_en: datetime
    modulos: list[ModuloOut]
    alertas: list[AlertaOut]
    total: str
    total_items: int
    items_con_precio: int
    items_con_especificacion: int = 0
    items_con_apu: int = 0
    modo_recursos: str = "hibrido"
    modelo_costos: Optional[dict] = None
    recursos: list[RecursoProyectoOut] = []
    resumen_confianza: Optional[ResumenConfianzaOut] = None
    es_plantilla: bool = False
    precio_referencial: Optional[str] = None
    modalidad: str = "fisica"  # fisica | virtual (RUPE del SICOES)
    cuce: Optional[str] = None
    columnas: list[ColumnaOut] = []
    totales_extras: dict[str, Any] = {}  # totales de todo el proyecto, por columna propia
    horas_hombre: Optional[str] = None  # horas-hombre de todo el proyecto
    totales_costos: dict[str, str] = {}  # suma de los costos parciales de todo el proyecto
    vista_columnas: list[VistaColumnaOut] = []  # todas las columnas de la tabla, en orden, con si se ven o no
    # Moneda del proyecto y su cambio congelado. Todos los montos de este objeto siguen en BOLIVIANOS: la pantalla los convierte con `tc_valor`.
    moneda: str = "BOB"
    tc_valor: Optional[str] = None
    tc_fecha: Optional[date] = None
    tc_fuente: Optional[str] = None
    avisos_moneda: list[dict] = []


class CambioItemOut(BaseModel):
    """Respuesta corta al editar un ítem (?parcial=true): armar y enviar todo un proyecto de miles de ítems tarda segundos.
    Trae el ítem como quedó y lo que aportaba ANTES al resumen de confianza; la pantalla rehace los totales con eso."""
    parcial: Literal[True] = True
    item: ItemOut
    antes_semaforo: Optional[str] = None
    antes_total: Optional[str] = None


class CambioLineasOut(BaseModel):
    """Respuesta corta al editar o restablecer una línea (?parcial=true): solo los ítems que cambiaron y ese recurso."""
    parcial: Literal[True] = True
    cambios: list[CambioItemOut]
    recursos: list[RecursoProyectoOut]


class ProyectoResumen(BaseModel):
    id: int
    modalidad: str = "fisica"
    nombre: str
    entidad: Optional[str] = None
    archivo_b1: Optional[str]
    creado_en: datetime
    total_modulos: int
    total_items: int
    total: str
    moneda: str = "BOB"  # moneda del proyecto; `total` sigue en bolivianos
    tc_valor: Optional[str] = None  # bolivianos por unidad de `moneda`, congelado en el proyecto


class PrecioIn(BaseModel):
    precio_unitario: Optional[str] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class BibliotecaOut(BaseModel):
    id: int
    nombre: str
    total_apus: int
    total_lineas: int
    prioridad: int = 100  # 1 = la primera que se consulta
    materiales: int = 0  # recursos distintos de cada tipo
    mano_obra: int = 0
    equipo: int = 0


class ApuResumenOut(BaseModel):
    id: int
    nombre: str
    unidad: str
    codigo: Optional[str]
    lineas: int
    costo: Optional[str]
    grupo_id: Optional[int] = None
    precio: Optional[str] = None  # precio unitario con el modelo de cálculo pedido (solo si se pidió uno)


class UnidadOut(BaseModel):
    id: int
    tipo: str
    simbolo: str
    nombre: Optional[str] = None
    predefinida: bool
    usos: int = 0  # en cuántos datos de la persona está escrita; si es > 0 no se puede borrar ni renombrar


class UnidadIn(BaseModel):
    tipo: str
    simbolo: str
    nombre: Optional[str] = None


class BibliotecaIn(BaseModel):
    nombre: str
    descripcion: Optional[str] = None


class BibliotecaCambios(BaseModel):
    nombre: Optional[str] = None
    descripcion: Optional[str] = None
    prioridad: Optional[int] = None


class GrupoOut(BaseModel):
    id: int
    nombre: str
    padre_id: Optional[int] = None
    orden: int
    items: int = 0


class GrupoIn(BaseModel):
    nombre: str
    padre_id: Optional[int] = None


class ItemRefOut(BaseModel):
    id: int
    nombre: str


class RecursoBibOut(BaseModel):
    codigo: Optional[str] = None
    grupo: Optional[str] = None
    fecha_cotizacion: Optional[date] = None
    id: int
    tipo: str
    nombre: str
    unidad: str
    precio_referencia: Optional[str] = None
    usos: int = 0                                  # líneas de ítems que lo usan
    biblioteca_nombre: Optional[str] = None
    en_items: list[ItemRefOut] = []                # solo los primeros ítems donde se usa (vista rápida); la lista completa: /recursos/{id}/items
    en_items_total: int = 0                        # cuántos ítems distintos lo usan


class ItemUsoOut(BaseModel):
    """Un ítem que usa un recurso, con cuánto de ese recurso lleva."""
    id: int
    nombre: str
    codigo: Optional[str] = None
    unidad: str                                    # unidad del ítem (m2, m3…)
    lineas: int                                    # veces que el ítem usa el recurso (normalmente 1)
    cantidad: Optional[str] = None                 # cantidad del recurso por unidad del ítem; None si a alguna línea le falta


class ResultadoBusquedaOut(BaseModel):
    """Un ítem o recurso encontrado en alguna biblioteca, para verlo o traerlo a la biblioteca que se está editando."""
    tipo: str                                      # item | material | mano_obra | equipo
    id: int
    nombre: str
    unidad: str
    biblioteca_id: int
    biblioteca_nombre: str
    es_de_esta: bool                               # ya es de la biblioteca que se edita
    ya_esta: bool                                  # esta biblioteca ya tiene uno igual (mismo nombre y unidad)
    valor: Optional[str] = None                    # costo directo (ítem) o precio de referencia (recurso)
    detalle: str = ""                              # «6 líneas» (ítem) o «usado en 3 ítems» (recurso)


class RecursoBibIn(BaseModel):
    codigo: Optional[str] = None
    grupo: Optional[str] = None
    fecha_cotizacion: Optional[date] = None
    tipo: str
    nombre: str
    unidad: str
    precio_referencia: Optional[Decimal] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class LineaBibOut(BaseModel):
    id: int
    recurso_id: Optional[int]
    tipo: str
    descripcion: str
    unidad: str
    cantidad: Optional[str]
    precio_unitario: Optional[str]
    importe: Optional[str]
    origen_rendimiento: str


class ApuBibDetalleOut(BaseModel):
    fecha: Optional[date] = None
    id: int
    biblioteca_id: int
    codigo: Optional[str]
    nombre: str
    unidad: str
    grupo_id: Optional[int]
    costo_directo: Optional[str]
    lineas: list[LineaBibOut]
    avisos: list[str] = []


class ApuBibIn(BaseModel):
    fecha: Optional[date] = None
    nombre: str
    unidad: str = ""
    grupo_id: Optional[int] = None
    codigo: Optional[str] = None


class LineaBibIn(BaseModel):
    recurso_id: Optional[int] = None
    tipo: Optional[str] = None
    nombre: Optional[str] = None
    unidad: Optional[str] = None
    cantidad: Optional[Decimal] = None
    precio_unitario: Optional[Decimal] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)
    origen_rendimiento: str = "manual"


class ApuOtraOut(BaseModel):
    """Un ítem de otra biblioteca, para traerlo a la actual."""
    id: int
    nombre: str
    unidad: str
    lineas: int
    costo: Optional[str]
    biblioteca_id: int
    biblioteca_nombre: str


class CopiarApusIn(BaseModel):
    apu_ids: list[int]


class ResultadoCopiaOut(BaseModel):
    agregados: int
    recursos_agregados: int = 0  # de la hoja «Recursos» (sin ítem)
    omitidos: list[str]
    biblioteca: BibliotecaOut


class OrdenBibliotecasIn(BaseModel):
    ids: list[int]


class CalculoItemOut(BaseModel):
    modelo_clave: Optional[str]
    modelo_nombre: str
    completo: bool  # false = al ítem le faltan cantidades o precios: no se inventa el precio
    directos: Optional[dict[str, str]] = None
    desglose: Optional[list[dict]] = None
    precio: Optional[str] = None


class AlertaFilaOut(BaseModel):
    nivel: str
    codigo: str
    mensaje: str
    fila: Optional[int]


class ImportacionBibliotecaOut(BaseModel):
    biblioteca: BibliotecaOut
    alertas: list[AlertaFilaOut]


class CandidatoOut(BaseModel):
    apu_id: int
    nombre: str
    unidad: str
    puntaje: float
    confianza: str
    motivo: str
    compatible_unidad: bool
    avisos: list[str]
    biblioteca_id: Optional[int] = None
    prioridad: int = 100
    cubiertos: int = 0  # recursos del pliego que trae el APU
    pedidos: int = 0
    completitud: float = 0.0  # parte de sus líneas con cantidad y precio
    lineas: int = 0
    criterios: list[str] = []  # por qué es mejor o peor que otro igual de parecido


class VincularIn(BaseModel):
    apu_id: Optional[int] = None  # None = solo con los recursos del pliego
    modo: str = "hibrido"
    recordar: bool = True
    confianza: Optional[str] = None  # la del candidato elegido, si la interfaz la conoce


class EquivalenciaRecursoIn(BaseModel):
    tipo: str
    nombre_a: str
    nombre_b: str


class EquivalenciaRecursoOut(BaseModel):
    id: int
    tipo: str
    nombre_a: str
    nombre_b: str


class LineaBibPrevistaOut(BaseModel):
    """Una línea de un ítem de la biblioteca, para elegir cuáles añadir."""
    id: int
    tipo: str
    descripcion: str
    unidad: str
    cantidad: Optional[str]
    precio_unitario: Optional[str]
    ya_en_item: bool  # el ítem ya tiene ese recurso
    accion: str = "agregar"  # agregar | completar (completa la línea que ya está) | sin_cambios
    nota: Optional[str] = None  # qué haría «Añadir» con esta línea, en una frase


class ApuBusquedaOut(BaseModel):
    apu_id: int
    nombre: str
    unidad: str
    codigo: Optional[str]
    biblioteca_id: int
    biblioteca: str
    prioridad: int
    puntaje: float
    confianza: str
    compatible_unidad: bool
    cubiertos: int
    pedidos: int
    completitud: float
    costo: Optional[str]
    criterios: list[str]
    lineas: list[LineaBibPrevistaOut]


class RecursoBusquedaOut(BaseModel):
    recurso_id: int
    tipo: str
    nombre: str
    unidad: str
    precio: Optional[str]
    biblioteca_id: int
    biblioteca: str
    prioridad: int
    otras_bibliotecas: int  # en cuántas bibliotecas más está (sale la de menor prioridad)
    ya_en_item: bool
    cantidad_tipica: Optional[str] = None  # mediana por unidad del ítem en tus APU con la misma unidad
    cantidad_minima: Optional[str] = None
    cantidad_maxima: Optional[str] = None
    muestras: int = 0


class AgregarDesdeApuIn(BaseModel):
    apu_id: int
    linea_ids: Optional[list[int]] = None  # None = todas las líneas del APU


class AgregarRecursoIn(BaseModel):
    recurso_id: int
    cantidad: Optional[str] = None
    precio: Optional[str] = None


class AgregarOut(BaseModel):
    agregadas: int
    completadas: int  # líneas que el ítem ya tenía y se completaron o mejoraron
    omitidas: int
    avisos: list[str]
    proyecto: ProyectoOut


class OpcionPreguntaOut(BaseModel):
    id: str  # apu:<id> | pliego | rec:<id> | estimado | aceptar
    etiqueta: str
    detalle: str = ""
    semaforo: Optional[str] = None  # confianza de esta opción
    recomendada: bool = False


class LineaPreguntaOut(BaseModel):
    """Una línea por completar en una pregunta de cantidades."""
    linea_id: int
    tipo: str
    descripcion: str
    unidad: str
    actual: Optional[str] = None  # lo que tiene hoy (suposición o estimación)
    propuesta: Optional[str] = None
    minimo: Optional[str] = None
    maximo: Optional[str] = None
    semaforo: Optional[str] = None
    nota: str = ""


class ItemAfectadoOut(BaseModel):
    id: int
    numero: int
    descripcion: str


class PreguntaOut(BaseModel):
    id: str  # apu:<item> | recurso:<clave> | precio:<clave> | cantidad:<item>
    tipo: str  # apu | recurso | precio | cantidad
    titulo: str
    contexto: str = ""
    recurso_tipo: Optional[str] = None  # material | mano_obra | equipo (para buscar otro recurso)
    items: list[ItemAfectadoOut]  # los primeros ítems afectados
    n_items: int
    n_lineas: int
    impacto: str  # Bs del presupuesto que dependen de esta respuesta (referencia para ordenar)
    opciones: list[OpcionPreguntaOut]
    lineas: list[LineaPreguntaOut] = []
    pide_valor: Optional[str] = None  # «precio»: además se puede escribir un valor propio


class PreguntasOut(BaseModel):
    total: int  # pendientes (sin contar las omitidas)
    omitidas: int
    impacto_total: str
    preguntas: list[PreguntaOut]


class RespuestaIn(BaseModel):
    id: str
    opcion: Optional[str] = None
    valor: Optional[str] = None  # precio escrito por la persona
    moneda: Optional[str] = None  # moneda en la que lo escribió (vacío = bolivianos)
    valores: Optional[dict[int, str]] = None  # cantidades por línea (preguntas de cantidad)
    modo: Literal["pliego", "biblioteca", "hibrido"] = "hibrido"
    biblioteca_ids: Optional[list[int]] = None


class OmitirIn(BaseModel):
    id: str


class RespuestaOut(BaseModel):
    proyecto: ProyectoOut
    restantes: int


class CompletarOut(BaseModel):
    lineas: int  # líneas a las que se les puso una estimación
    items: int
    sin_base: int  # líneas que siguen pendientes porque no hay base para estimarlas
    sin_precio: int  # ítems que siguen sin precio
    proyecto: ProyectoOut


class ConfirmacionOut(BaseModel):
    id: int
    dato: str
    nombre: str
    contexto: str
    valor: str
    unidad: Optional[str]


class VincularAutoIn(BaseModel):
    modo: str = "hibrido"
    biblioteca_ids: Optional[list[int]] = None
    minimo_confianza: str = "alta"
    estimar: bool = True  # modo automático: completar con estimaciones (marcadas) lo que falte


class VincularAutoOut(BaseModel):
    vinculados: int
    solo_pliego: int
    por_revisar: int
    sin_candidato: int
    omitidos: int = 0  # ya tenían un APU con trabajo y no se tocaron
    fallidos: int = 0  # ítems que dieron error (los demás siguieron)
    errores: list[str] = []
    sin_precio: int = 0  # ítems que, tras vincular, siguen sin precio
    proyecto: ProyectoOut


class LineaEditIn(BaseModel):
    """Solo se cambia lo que viene en el cuerpo (un campo en null = dejarlo vacío/pendiente)."""

    cantidad: Optional[str] = None
    precio_unitario: Optional[str] = None
    unidad: Optional[str] = None
    origen_rendimiento: Optional[str] = None
    formula: Optional[str] = None  # cómo se calculó la cantidad (si vino de una calculadora)
    estimacion: Optional[dict] = None  # {minimo, maximo, n?, nota?}: marca la cantidad como estimación (valor elegido de una tabla de referencia)
    aplicar_precio_a_recurso: bool = True
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class LineaRestablecerIn(BaseModel):
    """Qué valores de la línea vuelven a su valor por defecto: «cantidad» y/o «precio_unitario»."""

    campos: list[str]
    aplicar_precio_a_recurso: bool = True


class LineaNuevaIn(BaseModel):
    tipo: str
    descripcion: str
    unidad: str = ""
    cantidad: Optional[str] = None
    precio_unitario: Optional[str] = None
    origen_rendimiento: Optional[str] = None  # «calculado» o «referencial» cuando la línea nace de una calculadora
    formula: Optional[str] = None
    estimacion: Optional[dict] = None  # {minimo, maximo, n?, nota?}
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class PrecioRecursoIn(BaseModel):
    clave: str
    precio_unitario: Optional[str] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio (vacío = bolivianos)


class EditarRecursosIn(BaseModel):
    claves: list[str]
    nombre: Optional[str] = None
    unidad: Optional[str] = None
    tipo: Optional[str] = None
    precio_de: Optional[str] = None  # clave del recurso cuyo precio queda para todos
    factores: dict[str, str] = {}  # clave -> unidades nuevas por cada unidad anterior
    quitar: bool = False


class AprobarPreciosIn(BaseModel):
    precios: dict[str, str]  # clave del recurso -> precio aprobado en Bs


class CronogramaIn(BaseModel):
    fecha_inicio: Optional[date] = None  # None = sin fecha (la mayoría de las propuestas): el plazo se cuenta en días, «Día 1» = inicio de obra
    horas_jornada: float = Field(8, gt=0, le=24)
    personas_por_defecto: int = Field(2, ge=1, le=500)
    trabaja_sabados: bool = False  # solo si no viene `dias_laborales`: lunes-sábado en lugar de lunes-viernes
    feriados: list[date] = []  # solo con calendario «habiles»
    # Calendario: «corridos» = se trabaja todos los días sin excepción (7 por semana, sin feriados);
    # «habiles» = solo los días laborales que elige el usuario (`dias_laborales`) y sin los feriados.
    calendario: Literal["corridos", "habiles"] = "habiles"
    dias_laborales: Optional[list[int]] = None  # con «habiles»: días de la semana trabajados (0 = lunes … 6 = domingo); None = lunes-viernes
    secuencia: str = "modulos_en_serie"  # modulos_en_serie | todo_en_serie | todo_en_paralelo | frentes_de_trabajo | logica_constructiva
    predecesoras: dict[int, list[int]] = {}  # «logica_constructiva»: id del ítem -> ids de sus predecesoras (reemplazan a las propuestas)
    personas: dict[int, int] = {}  # id del ítem -> personas (anula el valor por defecto)
    hitos: dict[int, date] = {}  # id del módulo -> fecha límite
    # Ajustes escritos en la tabla del cronograma (por id de ítem). Solo afectan al cronograma, no al presupuesto.
    duraciones: dict[int, Annotated[int, Field(ge=1, le=5000)]] = {}  # días de trabajo fijados
    inicios: dict[int, date] = {}  # «no empezar antes de»
    esperas: dict[int, Annotated[int, Field(ge=0, le=365)]] = {}  # días corridos de espera al terminar (0 = sin espera)
    plazo_exacto: bool = False  # True: si el plan termina antes, se alarga hasta durar justo el plazo
    usar_esperas_pliego: bool = True  # False: no se aplican las esperas (curado, fraguado) leídas del pliego
    horas_hombre: dict[int, Annotated[float, Field(gt=0, le=10_000_000)]] = {}
    # Plazo máximo de la obra y objetivo de la optimización
    plazo_maximo: Optional[int] = Field(None, ge=1, le=5000)  # días máximos de ejecución; None = sin plazo
    tipo_plazo: Literal["calendario", "habiles"] = "calendario"  # en qué días se cuenta el plazo máximo
    objetivo: Literal["manual", "cumplir_plazo", "equilibrado", "mas_rapido", "menor_costo"] = "manual"
    max_personas: int = Field(30, ge=1, le=500)  # tope de personas por actividad al acelerar (en «cumplir_plazo» se calcula solo)
    frentes: int = Field(1, ge=1, le=500)  # con secuencia «frentes_de_trabajo»: cuántos frentes en paralelo
    costo_indirecto_dia: float = Field(0, ge=0)  # Bs por día calendario de obra (para «menor costo»)
    costo_por_persona: float = Field(0, ge=0)  # Bs por persona adicional incorporada (para «menor costo»)
    # Rendimiento de la mano de obra respecto de los APU, en %: 100 = como dice el APU; 70 = la gente rinde 30 % menos (más horas-hombre
    # por el mismo trabajo) y la obra dura más. Solo cambia las DURACIONES del cronograma, no los precios.
    rendimiento_pct: float = Field(100, ge=10, le=300)


    @field_validator("dias_laborales")
    @classmethod
    def _dias_validos(cls, v: Optional[list[int]]) -> Optional[list[int]]:
        if v is None:
            return v
        if not v or any(d < 0 or d > 6 for d in v):
            raise ValueError("Elige al menos un día laboral (0 = lunes … 6 = domingo).")
        return sorted(set(v))


class ActividadCronoOut(BaseModel):
    etiqueta: str = ""  # número como se muestra, según la numeración del proyecto
    item_id: int
    numero: int
    nombre: str
    modulo_id: int
    modulo_codigo: str
    horas_hombre: str
    personas: int
    duracion_dias: int
    inicio: date
    fin: date
    holgura_dias: int
    critica: bool
    espera_dias: int
    espera_fin: Optional[date] = None  # último día de la espera obligatoria (curado/fraguado); None si no tiene
    duracion_total: int = 0  # días del ítem incluida su espera (la espera es parte de su ejecución)
    fin_total: Optional[date] = None  # último día del ítem incluida su espera
    nota: str
    predecesoras: list[int] = []  # ids de los ítems que fijan su inicio (los que «empujan»)
    predecesoras_definidas: list[int] = []  # «logica_constructiva»: ids de las predecesoras asignadas (propuestas o editadas)
    predecesora_manual: bool = False  # True si el usuario cambió las predecesoras de este ítem
    fase: str = ""  # etapa constructiva (solo «logica_constructiva»)
    frente: int = 0  # N° de frente de trabajo (0 = la secuencia no define frentes)


class ModuloCronoOut(BaseModel):
    id: int
    codigo: str
    nombre: str
    inicio: Optional[date]
    fin: Optional[date]
    hito: Optional[date]
    atraso_dias: int
    dias_habiles: int = 0


class SinProgramarOut(BaseModel):
    item_id: int
    numero: int
    nombre: str
    motivo: str


class FrenteCronoOut(BaseModel):
    frente: int
    personas: int  # cuadrilla del frente (la mayor que necesita alguna de sus actividades)
    actividades: int
    numeros: list[int]  # N° de los ítems que hace, en orden
    horas_hombre: str
    dias_habiles: int  # días que el frente está ocupado (suma de sus actividades)
    inicio: Optional[date]
    fin: Optional[date]


class EscenarioCronoOut(BaseModel):
    clave: str  # manual | cumplir_plazo | equilibrado | mas_rapido | menor_costo
    titulo: str
    frentes: int = 0
    personal_total: int = 0
    dias_calendario: int
    dias_habiles: int
    fecha_fin: Optional[date]
    pico_personas: int
    personas_agregadas: int
    costo_plazo: str
    costo_movilizacion: str
    costo_total: str
    cumple_plazo: Optional[bool]
    seleccionado: bool


class CambioForzadoOut(BaseModel):
    concepto: str
    antes: str
    despues: str


class AlertaForzadoOut(BaseModel):
    nivel: Literal["alta", "media", "info"]
    titulo: str
    detalle: str
    recomendacion: Optional[str] = None


class RecomendacionTiempoOut(BaseModel):
    """Un tiempo o ajuste que conviene probar; los campos de acción dicen qué se cambia al aplicarlo."""
    titulo: str
    detalle: str
    plazo: Optional[int] = None  # nuevo plazo máximo, en la unidad del plazo
    rendimiento: Optional[float] = None  # nuevo rendimiento de la mano de obra, %
    objetivo: Optional[str] = None  # método a usar


class ForzadoOut(BaseModel):
    """Aviso cuando se fuerza el tiempo de la obra: qué cambia, qué deja de cumplirse y qué tiempos se recomiendan."""
    titulo: str
    cambios: list[CambioForzadoOut] = []
    alertas: list[AlertaForzadoOut] = []
    recomendaciones: list[RecomendacionTiempoOut] = []


class PlazoInfoOut(BaseModel):
    """Entre qué duraciones se puede mover la obra con el rendimiento actual (en la unidad del plazo)."""
    unidad: str  # «días calendario» | «días hábiles»
    mas_corto: int  # con el tope de personas por actividad: no baja de aquí
    mas_largo: int  # con 1 persona por actividad: no sube de aquí
    rendimiento_sugerido: Optional[float] = None  # % de rendimiento con el que la obra ocuparía el plazo (solo si el plazo es mayor que `mas_largo`)


class CronogramaOut(BaseModel):
    fecha_inicio: date  # sin fecha de inicio es solo una referencia interna (un lunes): el día N = fecha_inicio + N - 1
    sin_fecha: bool = False  # True: no hay fechas reales; mostrar «Día N» en lugar de fechas
    fecha_fin: Optional[date]
    dias_habiles: int
    dias_calendario: int = 0
    plazo_maximo: Optional[int] = None
    tipo_plazo: str = "calendario"
    calendario: str = "habiles"  # «corridos» (todos los días) | «habiles» (días laborales elegidos)
    dias_laborales: list[int] = [0, 1, 2, 3, 4]  # días de la semana trabajados (0 = lunes … 6 = domingo)
    horas_jornada: float = 8  # horas de trabajo por día con las que se calculó
    cumple_plazo: Optional[bool] = None
    objetivo: str = "manual"
    pico_personas: int = 0
    secuencia_usada: str = ""
    frentes: int = 0  # frentes de trabajo del plan elegido (0 = la secuencia no los define)
    automatico: bool = False  # True si el programa calculó solo las personas por actividad (objetivo «cumplir el plazo»)
    max_personas_usado: int = 0  # tope de personas por actividad con el que se calculó (el automático, o el indicado)
    personal_total: int = 0  # personal a contratar (suma de las cuadrillas de los frentes)
    frentes_detalle: list[FrenteCronoOut] = []
    escenarios: list[EscenarioCronoOut] = []
    rendimiento_pct: float = 100
    plazo_info: Optional[PlazoInfoOut] = None
    forzado: Optional[ForzadoOut] = None
    actividades: list[ActividadCronoOut]
    modulos: list[ModuloCronoOut]
    sin_programar: list[SinProgramarOut]
    avisos: list[str]


class CronogramaPdfIn(CronogramaIn):
    empresa: Optional[str] = Field(None, max_length=200)  # contratista que se imprime en el encabezado
    papel: Literal["carta", "oficio", "a4", "a3", "tabloide"] = "carta"
    orientacion: Literal["auto", "horizontal", "vertical"] = "horizontal"  # horizontal = como siempre; auto: la que use menos hojas (en un empate, horizontal)
    escala: Literal["auto", "una_hoja", "meses", "semanas", "dias"] = "auto"  # auto: una hoja si se lee bien, si no por semanas en varias hojas
    repetir_nombres: bool = True  # False = las hojas de continuación llevan solo el Gantt (para pegarlas de lado sin columnas en medio)
    diseno: Optional[str] = Field(None, max_length=60)  # «predefinido:…» o «propio:<id>» (Diseño de formularios); sin él, el formato de siempre
    cronograma: Optional[CronogramaOut] = None  # el cronograma YA calculado y a la vista: con él no se vuelve a calcular (el PDF y la vista previa de hojas salen al instante)


class PlanPdfOut(BaseModel):
    """Cómo saldrá el PDF con esas opciones (sin generarlo)."""
    hojas: int
    columnas: int  # hojas de ancho (para pegarlas de lado)
    filas: int  # hojas de alto
    orientacion: Literal["horizontal", "vertical"]
    escala: Literal["una_hoja", "meses", "semanas", "dias"]
    papel: str
    dias_totales: int
    filas_tabla: int  # actividades + módulos + fin de obra
    dias_por_hoja: int
    puntos_por_dia: float
    filas_por_hoja: int
    gantt_ocupa_pct: int = 100  # qué parte del ancho del Gantt usa el plazo con esta escala (con escala fija y un plazo corto sobra espacio)
    texto_pct: int = 100  # tamaño del contenido respecto al normal (100 = sin reducir; «todo en una hoja» puede bajarlo)


class ExportarIn(BaseModel):
    cronograma: Optional[CronogramaIn] = None  # si viene, se agrega la hoja de cronograma
    solo: Optional[Literal["b1", "b2"]] = None  # None = libro completo; 'b1' o 'b2' = solo ese formulario
    papel: PapelFormulario = "carta"  # papel de impresión de las hojas
    orientacion: Optional[OrientacionPagina] = None  # None = la habitual de cada hoja (B-1 vertical, análisis apaisado)
    diseno: Optional[str] = None  # predefinido:<codigo> | propio:<id>; None = Clásico
    moneda: Optional[str] = None  # None = la moneda del proyecto; «BOB» = bolivianos aunque el proyecto esté en otra moneda


# ---- proyectos en blanco y edición de sus datos, módulos e ítems
class ProyectoNuevoIn(BaseModel):
    modalidad: Literal["fisica", "virtual"] = "fisica"
    cuce: Optional[str] = None
    nombre: str
    entidad: Optional[str] = None
    ubicacion: Optional[str] = None
    notas: Optional[str] = None
    modelo: Optional[str] = None  # 'predefinido:bolivia_b2' | 'perfil:<id>'


class ProyectoDatosIn(BaseModel):
    nombre: Optional[str] = None
    entidad: Optional[str] = None
    ubicacion: Optional[str] = None
    notas: Optional[str] = None
    precio_referencial: Optional[str] = None  # vacío = quitarlo
    modalidad: Optional[Literal["fisica", "virtual"]] = None
    cuce: Optional[str] = None
    moneda: Optional[str] = None  # moneda en la que se escribió el precio referencial (vacío = bolivianos)


class ModuloIn(BaseModel):
    nombre: str
    codigo: Optional[str] = None


class ModuloEditIn(BaseModel):
    nombre: Optional[str] = None
    codigo: Optional[str] = None


class ItemNuevoIn(BaseModel):
    codigo: Optional[str] = None
    descripcion: str
    unidad: str
    cantidad: Optional[str] = None


class ItemEditIn(BaseModel):
    codigo: Optional[str] = None
    descripcion: Optional[str] = None
    unidad: Optional[str] = None
    cantidad: Optional[str] = None


class LlevarABibliotecaIn(BaseModel):
    biblioteca_id: int
    item_ids: list[int] = []
    acciones_items: Optional[dict[int, Literal["crear", "reemplazar", "omitir"]]] = None
    acciones_recursos: dict[str, Literal["biblioteca", "actualizar", "aparte"]] = {}


class CodigoSicoesIn(BaseModel):
    codigo: Optional[str] = None


class ItemDeBibliotecaIn(BaseModel):
    apu_id: int
    cantidad: Optional[str] = None


class ItemsDeBibliotecaIn(BaseModel):
    items: list[ItemDeBibliotecaIn]


class ApuLibreOut(BaseModel):
    apu_id: int
    nombre: str
    unidad: str
    codigo: Optional[str] = None
    biblioteca_id: int
    biblioteca: str
    lineas: int
    costo: Optional[str] = None


class MoverIn(BaseModel):
    direccion: Literal["arriba", "abajo"]


class ItemMoverIn(BaseModel):
    """Una de las dos: `direccion` (un lugar dentro del módulo) o `modulo_id` (pasa al final de ese módulo)."""
    direccion: Optional[Literal["arriba", "abajo"]] = None
    modulo_id: Optional[int] = None


class ProyectoDuplicarIn(BaseModel):
    nombre: Optional[str] = None


# ---- Plantillas de proyecto ---------------------------------------------------


class PlantillaOut(BaseModel):
    id: int
    nombre: str
    descripcion: Optional[str] = None
    total_modulos: int
    total_items: int
    modulos: list[str] = []          # nombres de los primeros módulos, para la vista previa
    creado_en: datetime


class PlantillaNuevaIn(BaseModel):
    nombre: str
    descripcion: Optional[str] = None


class PlantillaDesdeProyectoIn(BaseModel):
    proyecto_id: int
    nombre: str
    descripcion: Optional[str] = None


class PlantillaEditIn(BaseModel):
    nombre: Optional[str] = None
    descripcion: Optional[str] = None


class PlantillaDuplicarIn(BaseModel):
    nombre: Optional[str] = None


class PlantillaAplicarIn(BaseModel):
    nombre: str
    entidad: Optional[str] = None
    ubicacion: Optional[str] = None
    notas: Optional[str] = None
    modelo: Optional[str] = None     # clave del modelo de cálculo; vacío = el de la plantilla


# ---- Ajuste del presupuesto a un precio referencial (simulador) --------------------------------------------

class MetaAjusteIn(BaseModel):
    """Lo que la persona quiere lograr con el total del proyecto."""
    # ninguna: solo probar · porcentaje: bajar/subir un % · monto: bajar/subir Bs · total: dejarlo en (como máximo / como mínimo) Bs
    # · referencial: quedar un % por debajo del precio referencial (0 = justo en el referencial)
    tipo: Literal["ninguna", "porcentaje", "monto", "total", "referencial"] = "ninguna"
    direccion: Literal["bajar", "subir"] = "bajar"
    valor: Optional[str] = None


class PalancaIn(BaseModel):
    """Una cosa que se puede variar. `pct` es el cambio relativo en % (−5 = 5 % menos). Sin `pct` la palanca es LIBRE:
    el programa calcula el % que hace falta para llegar a la meta. En «modelo:<paso>», `valor` fija el porcentaje nuevo."""
    activa: bool = True
    pct: Optional[str] = None
    valor: Optional[str] = None


class RecursoAjusteIn(BaseModel):
    """Cambio puntual sobre UN recurso (manda sobre lo general de su tipo)."""
    clave: str
    precio: Optional[str] = None
    precio_pct: Optional[str] = None
    cantidad_pct: Optional[str] = None


class AjusteIn(BaseModel):
    meta: MetaAjusteIn = MetaAjusteIn()
    palancas: dict[str, PalancaIn] = {}
    recursos: list[RecursoAjusteIn] = []
    items_excluidos: list[int] = []
    precio_referencial: Optional[str] = None  # si no viene, se usa el del proyecto
    moneda: Optional[str] = None  # moneda en la que la persona escribió los montos (meta, referencial, precios); vacío = bolivianos
    copia_previa: bool = True  # solo al aplicar: guardar antes una copia del proyecto


class PalancaOut(BaseModel):
    clave: str
    etiqueta: str
    libre: bool
    pct: Optional[str] = None  # % relativo aplicado (negativo = baja)
    efecto: str  # Bs que cambia el total usando SOLO esta palanca
    items_afectados: int
    antes: Optional[str] = None  # modelo: porcentaje anterior
    despues: Optional[str] = None  # modelo: porcentaje nuevo
    aviso: Optional[str] = None
    rendimiento_equivalente: Optional[str] = None  # mano de obra: cuánto más se rinde por hora


class RecursoAjusteOut(BaseModel):
    clave: str
    nombre: str
    tipo: str
    efecto: str
    lineas: int


class ItemAjusteOut(BaseModel):
    id: int
    numero: int
    descripcion: str
    unidad: str
    modulo_id: int
    cantidad: str
    precio_antes: str
    precio_despues: str
    total_antes: str
    total_despues: str
    diferencia: str
    cambia: bool


class ModuloAjusteOut(BaseModel):
    id: int
    codigo: str
    nombre: str
    antes: str
    despues: str
    diferencia: str


class ConceptoAjusteOut(BaseModel):
    codigo: str
    etiqueta: str
    antes: str
    despues: str
    diferencia: str


class ReferencialAjusteOut(BaseModel):
    precio_referencial: str
    antes_pct: str
    despues_pct: str
    excede_antes: bool
    excede_despues: bool
    umbral_85: str
    estado_despues: str
    garantia_adicional: str
    avisos: list[str] = []


class ResultadoMetaOut(BaseModel):
    tipo: str
    objetivo: Optional[str] = None
    alcanzada: Optional[bool] = None
    pct_libre: Optional[str] = None  # el % que el programa calculó para las palancas libres
    minimo_alcanzable: Optional[str] = None
    mensaje: str = ""


class RecursoDisponibleOut(BaseModel):
    """Un recurso del proyecto que se puede cambiar, con lo que pesa en el precio final (con indirectos)."""
    clave: str
    nombre: str
    tipo: str
    unidad: str = ""
    precio: Optional[str] = None  # solo si todas sus líneas tienen el mismo precio
    usos: int
    peso: str  # Bs del total del proyecto que dependen de este recurso
    peso_pct: str


class RecursoCambioOut(BaseModel):
    """Un recurso antes y después: cantidad total, precio medio e importe (costo directo, sin indirectos)."""
    clave: str
    nombre: str
    tipo: str
    unidad: str = ""
    cantidad_antes: str
    cantidad_despues: str
    precio_antes: str
    precio_despues: str
    importe_antes: str
    importe_despues: str
    diferencia: str
    cambia: bool


class PrecioDivididoOut(BaseModel):
    """Un recurso que quedaría con varios precios porque algunos ítems se dejaron fuera del cambio."""
    clave: str
    nombre: str
    tipo: str
    precios: list[str]
    items_cambian: int
    items_fuera: int
    numeros_fuera: list[int]


class AjusteOut(BaseModel):
    total_antes: str
    total_despues: str
    diferencia: str
    diferencia_pct: Optional[str] = None
    meta: ResultadoMetaOut
    referencial: Optional[ReferencialAjusteOut] = None
    palancas: list[PalancaOut]
    recursos: list[RecursoAjusteOut]
    modulos: list[ModuloAjusteOut]
    items: list[ItemAjusteOut]
    conceptos: list[ConceptoAjusteOut]
    avisos: list[str] = []
    items_sin_precio: int = 0
    lineas_cambiadas: int = 0
    recursos_disponibles: list[RecursoDisponibleOut] = []
    recursos_cambio: list[RecursoCambioOut] = []
    precios_divididos: list[PrecioDivididoOut] = []


class AjusteAplicadoOut(BaseModel):
    proyecto: ProyectoOut
    copia_id: Optional[int] = None
    copia_nombre: Optional[str] = None
    lineas_cambiadas: int
    items_cambiados: int
