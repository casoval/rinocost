export type ModoRecursos = 'pliego' | 'biblioteca' | 'hibrido';
export type Confianza = 'alta' | 'media' | 'baja';
/** Qué tan confiable es el dato de una línea que armó el método automático (vacío: lo puso la persona o está pendiente). */
export type ConfianzaLinea = 'exacta' | 'equivalente' | 'supuesta' | 'estimada' | 'por_defecto';
/** Semáforo único de confianza: verde (dato real) · amarillo (suposición) · naranja (estimación estadística) · rojo (sin respaldo). */
export type Semaforo = 'verde' | 'amarillo' | 'naranja' | 'rojo';

/** Lo que estimó el modo automático para un campo: de dónde salió, con qué rango y cuántas muestras. */
export interface EstimacionCampo { clase: string; minimo: string; maximo: string; n: number; nota: string }
export interface EstimacionLinea { cantidad?: EstimacionCampo; precio?: EstimacionCampo; editado?: boolean }

export interface ResumenConfianzaOut {
  items: Record<Semaforo | 'sin_precio', number>;
  montos: Record<Semaforo, string>;
}

export interface EquivalenciaRecursoOut { id: number; tipo: TipoRecurso; nombre_a: string; nombre_b: string }

export interface LineaApuOut {
  fecha_precio: string | null;
  id: number;
  tipo: 'material' | 'mano_obra' | 'equipo';
  descripcion: string;
  unidad: string;
  cantidad: string | null;
  precio_unitario: string | null;
  origen_dato: 'pliego' | 'biblioteca' | 'ambos' | 'manual';
  origen_rendimiento: string;
  requerido_por_pliego: boolean;
  estado: 'completo' | 'pendiente';
  fuente: string | null;
  confianza: ConfianzaLinea | null;
  semaforo: Semaforo | null;
  estimacion: EstimacionLinea | null;
  /** De dónde sale la cantidad / el precio, en una frase (se muestra al pasar el mouse). */
  origen_cantidad: string | null;
  origen_precio: string | null;
  /** Valor por defecto (biblioteca, pliego o método automático) si la persona lo cambió; con él se muestra la flecha circular. */
  cantidad_base?: string | null;
  precio_base?: string | null;
  /** Si la cantidad salió de una calculadora (planilla de fierros, etc.): cómo se calculó. */
  formula?: string | null;
}

export interface ApuProyectoOut {
  id: number;
  origen_apu_id: number | null;
  estado: 'completo' | 'incompleto' | 'vacio';
  pendientes: number;
  costo: string | null; // costo directo
  precio: string | null; // precio unitario según el modelo de cálculo
  desglose: { codigo: string; etiqueta: string; porcentaje: string | null; valor: string }[] | null;
  semaforo: Semaforo | null;
  lineas: LineaApuOut[];
}

export interface RecursoProyectoOut {
  clave: string;
  tipo: 'material' | 'mano_obra' | 'equipo';
  nombre: string;
  unidad: string;
  usos: number;
  precio: string | null;
  estado: 'completo' | 'sin_precio' | 'varios';
  usado_en: UsoRecursoOut[];
  importe_total: string | null;
  precio_restablecible: boolean; // hay un precio por defecto al que volver (flecha circular)
  precio_base: string | null; // ese precio, si es el mismo en todas las líneas que lo tienen
}

/** Dónde se usa un recurso: la línea de un ítem del proyecto. */
export interface UsoRecursoOut {
  item_id: number;
  item_numero: number;
  item_descripcion: string;
  item_unidad: string;
  linea_id: number;
  unidad: string;
  cantidad: string | null;
  precio: string | null;
  importe: string | null;
  confianza: Semaforo | null;
  origen_cantidad: string | null;
  origen_precio: string | null;
}

export interface RequisitoOut {
  id: number;
  tipo: 'material' | 'mano_obra' | 'equipo';
  nombre: string;
  unidad: string | null;
  detalle: string | null;
  pagina: number;
  fragmento: string;
  estado: string;
}

export interface DatoTecnicoOut {
  tipo: string;
  valor: string;
  fragmento: string;
  pagina: number;
}

export interface ItemOut {
  etiqueta: string;
  codigo_interno: string | null;
  horas_hombre?: string | null; // por unidad
  horas_hombre_parcial?: string | null; // × cantidad
  estado_apu?: string;
  original: { descripcion: string; unidad: string; cantidad_texto: string } | null;
  id: number;
  numero: number;
  /** Código del ítem en el SICOES (solo propuestas virtuales). */
  codigo?: string | null;
  descripcion: string;
  unidad: string;
  unidad_normalizada: string;
  cantidad: string | null;
  cantidad_texto: string;
  pagina: number;
  bloqueado: boolean;
  modo_precio: 'pendiente' | 'directo' | 'apu' | 'global';
  precio_unitario: string | null;
  total: string | null;
  tiene_especificacion: boolean;
  sin_materiales: boolean;
  requisitos: RequisitoOut[];
  datos_tecnicos: DatoTecnicoOut[];
  caracteristicas: string[];
  apu: ApuProyectoOut | null;
  vinculo_confianza: Confianza | null;
  vinculo_confirmado: boolean;
  semaforo: Semaforo | null; // confianza del precio del ítem (su línea menos confiable)
  origen: 'b1' | 'manual' | 'biblioteca'; // solo los que no son del B-1 se pueden editar
  extras?: Record<string, ValorExtra>; // valores de las columnas propias del proyecto, por clave de columna
  calculados?: Record<string, ValorCalculado>; // resultado de las columnas fórmula, por clave de columna
  /** Costos del APU para las columnas de costos de la tabla; null si el ítem no tiene un APU completo (nunca se inventa un número). */
  costos_unitarios?: CostosItem | null; // por unidad del ítem
  costos_parciales?: CostosItem | null; // por unidad × cantidad (null también si falta la cantidad)
  analisis?: Partial<Record<ClaveAnalisis, string>>; // incidencia (en %) y clase ABC
}

/** Valor de una celda de columna propia: texto (también número y fecha ISO, tal como los guarda la API), true (casilla marcada) o ausente. */
export type ValorExtra = string | boolean | null;
export type TipoColumna = 'texto' | 'texto_largo' | 'numero' | 'moneda' | 'porcentaje' | 'fecha' | 'casilla' | 'lista' | 'formula' | 'enlace' | 'multiple';

/** Resultado de una celda calculada. Un NÚMERO viaja como texto decimal ("12.5"); un TEXTO, como {texto}; true/false; null = vacío; o un error. */
export interface ErrorCalculo { error: string; mensaje: string }
export type ValorCalculado = string | boolean | null | ErrorCalculo | { texto: string };
export const esErrorCalculo = (v: unknown): v is ErrorCalculo => typeof v === 'object' && v !== null && 'error' in v;
export const esTextoCalculado = (v: unknown): v is { texto: string } => typeof v === 'object' && v !== null && 'texto' in v;
/** Total de una columna: texto decimal, null (sin datos) o el error que dejó una celda. */
export type TotalValor = string | null | ErrorCalculo;
export type TotalColumna = 'ninguno' | 'suma' | 'promedio' | 'minimo' | 'maximo' | 'contar';

export interface ConfigColumna {
  visible?: boolean;
  ancho?: number;
  decimales?: number; // solo numéricas
  total?: TotalColumna; // solo numéricas
  opciones?: string[]; // solo listas
  formula?: string; // solo fórmulas (sin el «=» inicial)
  formato?: 'numero' | 'moneda' | 'porcentaje'; // solo fórmulas: cómo se muestra un resultado numérico
  reglas?: ReglaColor[]; // colorear celdas según su valor
  descripcion?: string; // ayuda que aparece sobre el encabezado
  color?: ColorRegla | ''; // color del encabezado
  unidad?: string; // se escribe tras el número (kg, m², h)
  exportar?: boolean; // false: no sale en Excel ni PDF
}

export type ColorRegla = 'rojo' | 'naranja' | 'amarillo' | 'verde' | 'azul' | 'gris';
export type OpRegla = 'mayor' | 'menor' | 'igual' | 'entre' | 'contiene' | 'vacio' | 'no_vacio';
export interface ReglaColor { op: OpRegla; color: ColorRegla; valor?: string; valor2?: string }
export interface ConjuntoColumnas { id: number; nombre: string; creado_en: string; columnas: string[] }

/** Costos de un ítem según su APU, en bolivianos (texto decimal con 2 decimales). */
export interface CostosItem {
  materiales: string; mano_obra: string; equipo: string; directo: string;
  /** Secciones del modelo de costos del proyecto. Faltan si el precio se escribió a mano o si el modelo no las tiene («solo costo directo» no lleva impuestos). */
  gastos_generales?: string; utilidad?: string; impuestos?: string;
  /** Totales de las secciones de la hoja B-2 tal como se imprimen (la de mano de obra con cargas sociales e IVA; la de equipo con herramientas). Mismas condiciones. */
  b2_materiales?: string; b2_mano_obra?: string; b2_equipo?: string;
}

/** Una columna de la tabla en la vista del proyecto: su id (de las integradas, o «x:<clave>» de una propia) y si se ve. El orden de la lista es el de la tabla. */
export type ClaveAnalisis = 'inc_modulo' | 'inc_proyecto' | 'inc_acumulada' | 'abc';
export interface VistaGuardada { id: number; nombre: string }

export interface VistaColumna { id: string; visible: boolean; /** Ancho en px elegido arrastrando el borde; sin él (o null al pedirlo) es automático. */ ancho?: number | null; }

/** Columna propia del presupuesto: auxiliar, no entra en ningún precio ni total. */
export interface ColumnaOut {
  id: number;
  clave: string;
  titulo: string;
  tipo: TipoColumna;
  orden: number;
  config: ConfigColumna;
  en_uso: number; // ítems con valor en esta columna
}

/** Ayuda del editor de fórmulas: lo que se puede citar y las funciones disponibles (viene de la API: una sola fuente de verdad). */
export interface FormulaAyuda {
  variables: { nombre: string; ayuda: string }[];
  funciones: { nombre: string; ayuda: string; ejemplo: string; minimo: number; maximo: number | null; agregado: string | null; categoria: string }[];
}

/** Prueba de una fórmula sin guardarla: ¿está bien escrita? y qué da en los primeros ítems. */
export interface FormulaPrueba {
  ok: boolean;
  error: string | null;
  posicion: number | null; // dónde está el error en lo escrito (desde 0)
  muestras: { item_id: number; numero: number; descripcion: string; valor: ValorCalculado }[];
}

export interface ModuloOut {
  nombre_original: string | null;
  id: number;
  codigo: string;
  nombre: string;
  orden: number;
  items: ItemOut[];
  total: string;
  items_con_precio: number;
  editable: boolean; // ningún ítem viene del B-1: se puede renombrar y borrar
  totales_extras?: Record<string, TotalValor>; // suma o promedio por columna propia numérica o fórmula que lo pide
  totales_costos?: Partial<CostosItem>; // suma de los costos parciales de sus ítems (los que tienen APU completo)
  incidencia?: string | null; // peso del módulo en el total del proyecto, en %
  horas_hombre?: string | null;
}

export interface AlertaOut {
  id: number;
  item_numero: number | null;
  origen: 'b1' | 'especificaciones' | 'apu';
  nivel: 'error' | 'advertencia' | 'info';
  codigo: string;
  mensaje: string;
}

export interface ProyectoOut {
  estructura_libre?: boolean; estructura_fija?: boolean;
  horas_hombre?: string | null;
  numeracion: Numeracion;
  id: number;
  nombre: string;
  entidad: string | null;
  ubicacion: string | null;
  notas: string | null;
  archivo_b1: string | null;
  creado_en: string;
  modulos: ModuloOut[];
  alertas: AlertaOut[];
  total: string;
  total_items: number;
  items_con_precio: number;
  items_con_especificacion: number;
  items_con_apu: number;
  modo_recursos: ModoRecursos;
  modelo_costos: ModeloCostos | null;
  recursos: RecursoProyectoOut[];
  resumen_confianza: ResumenConfianzaOut | null;
  es_plantilla?: boolean;
  precio_referencial?: string | null;
  /** fisica (B-1 impreso) o virtual (RUPE del SICOES). */
  modalidad?: 'fisica' | 'virtual';
  cuce?: string | null;
  columnas?: ColumnaOut[];
  totales_extras?: Record<string, TotalValor>;
  totales_costos?: Partial<CostosItem>;
  vista_columnas?: VistaColumna[]; // todas las columnas de la tabla, en orden, con si se ven
  // Moneda del proyecto: los montos que entrega la API siguen en bolivianos y la pantalla los convierte con `tc_valor` (congelado).
  moneda?: string;
  tc_valor?: string | null;
  tc_fecha?: string | null;
  tc_fuente?: string | null;
  avisos_moneda?: { codigo: string; nivel: 'advertencia' | 'informacion'; mensaje: string }[];
}

/** Plantilla de proyecto: módulos e ítems con cantidades fijas y su análisis de precio, para empezar proyectos nuevos. */
export interface PlantillaOut {
  id: number;
  nombre: string;
  descripcion: string | null;
  total_modulos: number;
  total_items: number;
  modulos: string[];
  creado_en: string;
}

export interface ProyectoResumen {
  id: number;
  modalidad?: 'fisica' | 'virtual';
  nombre: string;
  entidad: string | null;
  archivo_b1: string | null;
  creado_en: string;
  total_modulos: number;
  total_items: number;
  total: string; // siempre en bolivianos
  moneda?: string;
  tc_valor?: string | null; // bolivianos por unidad de `moneda`, congelado en el proyecto
}

export interface BibliotecaOut {
  id: number;
  nombre: string;
  total_apus: number;
  total_lineas: number;
  prioridad: number; // 1 = la primera que se consulta
  materiales: number; // recursos distintos de cada tipo
  mano_obra: number;
  equipo: number;
}

export interface AlertaFilaOut {
  nivel: 'error' | 'advertencia' | 'info';
  codigo: string;
  mensaje: string;
  fila: number | null;
}

export interface ImportacionBibliotecaOut {
  biblioteca: BibliotecaOut;
  alertas: AlertaFilaOut[];
}

export interface CandidatoOut {
  apu_id: number;
  nombre: string;
  unidad: string;
  puntaje: number;
  confianza: Confianza;
  motivo: 'equivalencia' | 'texto';
  compatible_unidad: boolean;
  avisos: string[];
}

/** Una línea de un ítem de la biblioteca, para elegir cuáles añadir al ítem del proyecto. */
export interface LineaBibPrevistaOut {
  id: number;
  tipo: 'material' | 'mano_obra' | 'equipo';
  descripcion: string;
  unidad: string;
  cantidad: string | null;
  precio_unitario: string | null;
  ya_en_item: boolean;
  accion: 'agregar' | 'completar' | 'sin_cambios';
  nota: string | null;
}

export interface ApuBusquedaOut {
  apu_id: number;
  nombre: string;
  unidad: string;
  codigo: string | null;
  biblioteca_id: number;
  biblioteca: string;
  prioridad: number;
  puntaje: number;
  confianza: Confianza;
  compatible_unidad: boolean;
  cubiertos: number; // recursos del pliego que trae
  pedidos: number; // recursos que pide el pliego
  completitud: number; // 0 a 1: líneas con cantidad y precio
  costo: string | null;
  criterios: string[];
  lineas: LineaBibPrevistaOut[];
}

export interface RecursoBusquedaOut {
  recurso_id: number;
  tipo: 'material' | 'mano_obra' | 'equipo';
  nombre: string;
  unidad: string;
  precio: string | null;
  biblioteca_id: number;
  biblioteca: string;
  prioridad: number;
  otras_bibliotecas: number;
  ya_en_item: boolean;
  cantidad_tipica: string | null;
  cantidad_minima: string | null;
  cantidad_maxima: string | null;
  muestras: number;
}

export interface AgregarOut {
  agregadas: number;
  completadas: number;
  omitidas: number;
  avisos: string[];
  proyecto: ProyectoOut;
}

export interface VincularAutoOut {
  vinculados: number;
  solo_pliego: number;
  por_revisar: number;
  sin_candidato: number;
  omitidos: number;
  fallidos: number;
  errores: string[];
  sin_precio: number;
  proyecto: ProyectoOut;
}

export type Secuencia = 'modulos_en_serie' | 'todo_en_serie' | 'todo_en_paralelo' | 'frentes_de_trabajo' | 'logica_constructiva';

export type TipoPlazo = 'calendario' | 'habiles';
/** Calendario de trabajo: «corridos» = todos los días sin excepción; «habiles» = solo los días laborales que se eligen. */
export type TipoCalendario = 'corridos' | 'habiles';
export type ObjetivoCrono = 'manual' | 'cumplir_plazo' | 'equilibrado' | 'mas_rapido' | 'menor_costo';

export interface CronogramaIn {
  duraciones?: Record<number, number>;
  esperas?: Record<number, number>;
  usar_esperas_pliego?: boolean;
  plazo_exacto?: boolean;
  inicios?: Record<number, string>;
  horas_hombre?: Record<number, number>;
  fecha_inicio: string | null;
  horas_jornada: number;
  personas_por_defecto: number;
  trabaja_sabados: boolean;
  feriados: string[];
  calendario: TipoCalendario;
  dias_laborales: number[];  // 0 = lunes … 6 = domingo (solo con calendario «habiles»)
  secuencia: Secuencia;
  personas: Record<number, number>;
  predecesoras: Record<number, number[]>;
  hitos: Record<number, string>;
  plazo_maximo: number | null;
  tipo_plazo: TipoPlazo;
  objetivo: ObjetivoCrono;
  max_personas: number;
  frentes: number;
  costo_indirecto_dia: number;
  costo_por_persona: number;
  /** Rendimiento de la mano de obra respecto del APU, en % (100 = como dice el APU). Solo cambia las duraciones. */
  rendimiento_pct: number;
}

export interface PlazoInfoOut {
  unidad: string;
  mas_corto: number;
  mas_largo: number;
  rendimiento_sugerido: number | null;
}

/** Papel de los formularios B-1 y B-2 (PDF y Excel). Doble carta = tabloide 11 × 17 pulg. */
export type PapelFormulario = 'carta' | 'a4' | 'oficio' | 'doble_carta';
export type OrientacionPagina = 'vertical' | 'horizontal';
/** `auto`: la orientación habitual de cada formulario (PDF vertical; en Excel, el análisis de precios apaisado). */
export type OrientacionElegida = 'auto' | OrientacionPagina;
export interface OpcionesPapel { papel: PapelFormulario; orientacion: OrientacionElegida; diseno: string; /** «BOB» = bolivianos aunque el proyecto esté en otra moneda; vacío = la del proyecto. */ moneda?: string }

export type PapelPdf = 'carta' | 'oficio' | 'a4' | 'a3' | 'tabloide';
export type EscalaPdf = 'auto' | 'una_hoja' | 'meses' | 'semanas' | 'dias';
export type OrientacionPdf = 'auto' | 'horizontal' | 'vertical';

export interface CronogramaPdfIn extends CronogramaIn {
  empresa?: string | null;  // ya no se manda: el contratista sale de Configuración
  /** Papel, orientación y escala del Gantt: si el plazo es largo, se reparte en varias hojas legibles. */
  papel: PapelPdf;
  orientacion: OrientacionPdf;
  escala: EscalaPdf;
  /** false = las hojas de continuación llevan solo el Gantt (para pegarlas de lado, sin columnas de nombres en medio). */
  repetir_nombres: boolean;
  /** Diseño de formularios (predefinido:… o propio:<id>); sin él, el cronograma sale como siempre. */
  diseno?: string | null;
  /** El cronograma ya calculado y a la vista: con él el servidor no lo recalcula (el PDF y la vista previa de hojas salen al instante). */
  cronograma?: CronogramaOut | null;
}

/** Cómo saldrá el PDF con esas opciones (lo calcula el servidor, sin generar el PDF). */
export interface PlanPdfOut {
  hojas: number; columnas: number; filas: number;
  orientacion: 'horizontal' | 'vertical'; escala: 'una_hoja' | 'meses' | 'semanas' | 'dias'; papel: string;
  dias_totales: number; filas_tabla: number; dias_por_hoja: number; puntos_por_dia: number; filas_por_hoja: number; texto_pct: number; gantt_ocupa_pct: number;
}

export interface CambioForzadoOut { concepto: string; antes: string; despues: string }
export interface AlertaForzadoOut { nivel: 'alta' | 'media' | 'info'; titulo: string; detalle: string; recomendacion: string | null }
export interface RecomendacionTiempoOut {
  titulo: string;
  detalle: string;
  plazo: number | null;
  rendimiento: number | null;
  objetivo: ObjetivoCrono | null;
}
/** Aviso cuando se fuerza el tiempo de la obra: qué cambia, qué deja de cumplirse y qué tiempos se recomiendan. */
export interface ForzadoOut {
  titulo: string;
  cambios: CambioForzadoOut[];
  alertas: AlertaForzadoOut[];
  recomendaciones: RecomendacionTiempoOut[];
}

export interface ActividadCronoOut {
  etiqueta: string;
  item_id: number;
  numero: number;
  nombre: string;
  modulo_id: number;
  modulo_codigo: string;
  horas_hombre: string;
  personas: number;
  duracion_dias: number;
  inicio: string;
  fin: string;
  holgura_dias: number;
  critica: boolean;
  espera_dias: number;
  espera_fin: string | null;
  duracion_total: number;
  fin_total: string | null;
  nota: string;
  predecesoras: number[];
  predecesoras_definidas: number[];
  predecesora_manual: boolean;
  fase: string;
  frente: number;
}

export interface FrenteCronoOut {
  frente: number;
  personas: number;
  actividades: number;
  numeros: number[];
  horas_hombre: string;
  dias_habiles: number;
  inicio: string | null;
  fin: string | null;
}

export interface ModuloCronoOut {
  id: number;
  codigo: string;
  nombre: string;
  inicio: string | null;
  fin: string | null;
  hito: string | null;
  atraso_dias: number;
  dias_habiles: number;
}

export interface EscenarioCronoOut {
  clave: ObjetivoCrono;
  titulo: string;
  frentes: number;
  personal_total: number;
  dias_calendario: number;
  dias_habiles: number;
  fecha_fin: string | null;
  pico_personas: number;
  personas_agregadas: number;
  costo_plazo: string;
  costo_movilizacion: string;
  costo_total: string;
  cumple_plazo: boolean | null;
  seleccionado: boolean;
}

export interface SinProgramarOut {
  item_id: number;
  numero: number;
  nombre: string;
  motivo: string;
}

export interface CronogramaOut {
  rendimiento_pct: number;
  plazo_info: PlazoInfoOut | null;
  forzado: ForzadoOut | null;
  fecha_inicio: string;
  sin_fecha: boolean;
  fecha_fin: string | null;
  dias_habiles: number;
  dias_calendario: number;
  plazo_maximo: number | null;
  tipo_plazo: TipoPlazo;
  calendario: TipoCalendario;
  dias_laborales: number[];
  horas_jornada: number;
  cumple_plazo: boolean | null;
  objetivo: ObjetivoCrono;
  pico_personas: number;
  secuencia_usada: string;
  frentes: number;
  automatico: boolean;
  max_personas_usado: number;
  personal_total: number;
  frentes_detalle: FrenteCronoOut[];
  escenarios: EscenarioCronoOut[];
  actividades: ActividadCronoOut[];
  modulos: ModuloCronoOut[];
  sin_programar: SinProgramarOut[];
  avisos: string[];
}

export interface PasoModelo { codigo: string; etiqueta: string; porcentaje: string; base: string[]; activo: boolean; minimo?: string; maximo?: string; ayuda?: string }
export interface SeccionModelo { codigo: string; titulo: string; tipo_recurso: string | null; activo: boolean; etiqueta_total?: string | null; pasos: PasoModelo[] }
export interface ProbarModeloOut { problemas: string[]; directos?: Record<string, string>; secciones?: Record<string, string>; lineas?: CalculoLinea[]; total?: string; precio?: string }
/** De qué modelo parte el de un proyecto y con qué valores (para «basado en X · N cambios» y volver a ellos). */
export interface OrigenModelo { clave: string; nombre: string; valores: Record<string, { porcentaje: string; activo: boolean }> }
export interface ModeloCostos { clave?: string; propio?: boolean; id?: number | null; codigo: string; nombre: string; descripcion: string; nota: string; decimales: number; secciones: SeccionModelo[]; origen?: OrigenModelo | null }

export type TipoRecurso = 'material' | 'mano_obra' | 'equipo';
export interface UnidadOut { id: number; tipo: string; simbolo: string; nombre: string | null; predefinida: boolean; usos?: number }
export interface GrupoOut { id: number; nombre: string; padre_id: number | null; orden: number; items: number }
export interface ApuResumenOut { id: number; nombre: string; unidad: string; codigo: string | null; lineas: number; costo: string | null; grupo_id: number | null; precio: string | null }
export interface ApuOtraOut { id: number; nombre: string; unidad: string; lineas: number; costo: string | null; biblioteca_id: number; biblioteca_nombre: string }
export interface ResultadoCopiaOut {
  recursos_agregados?: number; agregados: number; omitidos: string[]; biblioteca: BibliotecaOut }
export interface CalculoLinea { codigo: string; etiqueta: string; porcentaje: string | null; base: string | null; valor: string; seccion: string }
export interface CalculoItemOut { modelo_clave: string | null; modelo_nombre: string; completo: boolean; directos: Record<TipoRecurso, string> | null; desglose: CalculoLinea[] | null; precio: string | null }
export interface ItemRefOut { id: number; nombre: string }
/** `en_items`: ítems distintos de la biblioteca donde se usa (solo los primeros, vista rápida); `en_items_total` es el total; la lista completa se pide con `edItemsDeRecurso`. */
export interface RecursoBibOut { codigo: string | null; grupo: string | null; fecha_cotizacion: string | null; id: number; tipo: TipoRecurso; nombre: string; unidad: string; precio_referencia: string | null; usos: number; biblioteca_nombre: string | null; en_items: ItemRefOut[]; en_items_total: number }
export interface ItemUsoOut { id: number; nombre: string; codigo: string | null; unidad: string; lineas: number; cantidad: string | null }
export type TipoBusqueda = 'item' | TipoRecurso
export interface ResultadoBusqueda { tipo: TipoBusqueda; id: number; nombre: string; unidad: string; biblioteca_id: number; biblioteca_nombre: string; es_de_esta: boolean; ya_esta: boolean; valor: string | null; detalle: string }
export interface LineaBibOut { id: number; recurso_id: number | null; tipo: TipoRecurso; descripcion: string; unidad: string; cantidad: string | null; precio_unitario: string | null; importe: string | null; origen_rendimiento: string }
export interface ApuBibDetalleOut { fecha: string | null; id: number; biblioteca_id: number; codigo: string | null; nombre: string; unidad: string; grupo_id: number | null; costo_directo: string | null; lineas: LineaBibOut[]; avisos: string[] }
export interface LineaNueva { recurso_id?: number; tipo?: TipoRecurso; nombre?: string; unidad?: string; cantidad?: string | null; precio_unitario?: string | null; moneda?: string; origen_rendimiento?: string }

export interface HojaB2Linea { n: number; id: number | null; descripcion: string; unidad: string; cantidad: string | null; precio_unitario: string | null; costo: string | null }
export interface HojaB2Paso { codigo: string; etiqueta: string; porcentaje: string; bases: string[]; base_valor: string | null; importe: string | null }
export interface HojaB2Seccion {
  numero: number; codigo: string; titulo: string; tipo_recurso: TipoRecurso | null; etiqueta_total: string;
  lineas: HojaB2Linea[]; subtotal_directo: string | null; pasos: HojaB2Paso[]; total: string | null;
}
export interface HojaB2Out {
  /** Moneda en la que vienen todas las cifras de la hoja (la del proyecto). */
  moneda?: { codigo: string; simbolo: string };
  proyecto: string;
  item: { id: number; numero: number; descripcion: string; unidad: string; cantidad: string | null; cantidad_texto: string };
  modelo: { codigo: string; nombre: string; decimales: number };
  tiene_apu: boolean; completo: boolean; pendientes: number;
  secciones: HojaB2Seccion[];
  subtotal_por_tipo: Record<TipoRecurso, string>;
  total_sin_redondeo: string | null; precio_adoptado: string | null;
  directos: Record<TipoRecurso, string> | null;
}

// ---- modo semiautomático: cola de preguntas
export interface OpcionPregunta { id: string; etiqueta: string; detalle: string; semaforo: Semaforo | null; recomendada: boolean }
export interface LineaPregunta {
  linea_id: number; tipo: 'material' | 'mano_obra' | 'equipo'; descripcion: string; unidad: string;
  actual: string | null; propuesta: string | null; minimo: string | null; maximo: string | null; semaforo: Semaforo | null; nota: string;
}
export interface ItemAfectado { id: number; numero: number; descripcion: string }
export interface PreguntaOut {
  id: string;
  tipo: 'apu' | 'recurso' | 'precio' | 'cantidad';
  titulo: string;
  contexto: string;
  recurso_tipo: 'material' | 'mano_obra' | 'equipo' | null;
  items: ItemAfectado[];
  n_items: number;
  n_lineas: number;
  impacto: string;
  opciones: OpcionPregunta[];
  lineas: LineaPregunta[];
  pide_valor: string | null;
}
export interface PreguntasOut { total: number; omitidas: number; impacto_total: string; preguntas: PreguntaOut[] }
export interface RespuestaOut { proyecto: ProyectoOut; restantes: number }
export interface CompletarOut { lineas: number; items: number; sin_base: number; sin_precio: number; proyecto: ProyectoOut }
export interface ConfirmacionOut { id: number; dato: 'precio' | 'cantidad'; nombre: string; contexto: string; valor: string; unidad: string | null }

export interface ProyectoNuevo {
  modalidad?: 'fisica' | 'virtual';
  cuce?: string;
  nombre: string;
  entidad?: string;
  ubicacion?: string;
  notas?: string;
  modelo?: string;
}

export interface ProyectoDatos {
  modalidad?: 'fisica' | 'virtual';
  cuce?: string | null;
  /** Moneda en la que se escribió `precio_referencial` (vacío = bolivianos). */
  moneda?: string;
  nombre?: string;
  entidad?: string | null;
  ubicacion?: string | null;
  notas?: string | null;
  precio_referencial?: string | null;
}

/** Ítem de biblioteca que se puede traer a un proyecto (búsqueda sin ítem de referencia). */
export interface ApuLibreOut {
  apu_id: number;
  nombre: string;
  unidad: string;
  codigo: string | null;
  biblioteca_id: number;
  biblioteca: string;
  lineas: number;
  costo: string | null;
}

// ---- Ajuste del presupuesto a un precio referencial ----
export type TipoMeta = 'ninguna' | 'porcentaje' | 'monto' | 'total' | 'referencial';
export interface MetaAjuste { tipo: TipoMeta; direccion: 'bajar' | 'subir'; valor: string }
export interface PalancaAjuste { activa: boolean; pct?: string; valor?: string }
export interface RecursoAjuste { clave: string; precio?: string; precio_pct?: string; cantidad_pct?: string }
export interface AjusteIn {
  meta: MetaAjuste;
  palancas: Record<string, PalancaAjuste>;
  recursos: RecursoAjuste[];
  items_excluidos: number[];
  precio_referencial?: string | null;
  /** Moneda en la que se escribieron los montos (meta, referencial, precios); vacío = bolivianos. */
  moneda?: string;
  copia_previa?: boolean;
}
export interface PalancaAjusteOut {
  clave: string; etiqueta: string; libre: boolean; pct: string | null; efecto: string; items_afectados: number;
  antes: string | null; despues: string | null; aviso: string | null; rendimiento_equivalente: string | null;
}
export interface ItemAjusteOut {
  id: number; numero: number; descripcion: string; unidad: string; modulo_id: number; cantidad: string;
  precio_antes: string; precio_despues: string; total_antes: string; total_despues: string; diferencia: string; cambia: boolean;
}
export interface FilaAjusteOut { antes: string; despues: string; diferencia: string }
export interface AjusteOut {
  total_antes: string; total_despues: string; diferencia: string; diferencia_pct: string | null;
  meta: { tipo: string; objetivo: string | null; alcanzada: boolean | null; pct_libre: string | null; minimo_alcanzable: string | null; mensaje: string };
  referencial: {
    precio_referencial: string; antes_pct: string; despues_pct: string; excede_antes: boolean; excede_despues: boolean;
    umbral_85: string; estado_despues: string; garantia_adicional: string; avisos: string[];
  } | null;
  palancas: PalancaAjusteOut[];
  recursos: { clave: string; nombre: string; tipo: string; efecto: string; lineas: number }[];
  modulos: (FilaAjusteOut & { id: number; codigo: string; nombre: string })[];
  items: ItemAjusteOut[];
  conceptos: (FilaAjusteOut & { codigo: string; etiqueta: string })[];
  avisos: string[];
  items_sin_precio: number;
  lineas_cambiadas: number;
  recursos_disponibles: RecursoDisponibleAjuste[];
  recursos_cambio: RecursoCambioAjuste[];
  precios_divididos: PrecioDivididoAjuste[];
}
export interface RecursoDisponibleAjuste { clave: string; nombre: string; tipo: TipoRecurso; unidad: string; precio: string | null; usos: number; peso: string; peso_pct: string }
export interface RecursoCambioAjuste {
  clave: string; nombre: string; tipo: TipoRecurso; unidad: string; cantidad_antes: string; cantidad_despues: string;
  precio_antes: string; precio_despues: string; importe_antes: string; importe_despues: string; diferencia: string; cambia: boolean;
}
export interface PrecioDivididoAjuste { clave: string; nombre: string; tipo: TipoRecurso; precios: string[]; items_cambian: number; items_fuera: number; numeros_fuera: number[] }
export interface AjusteAplicadoOut { proyecto: ProyectoOut; copia_id: number | null; copia_nombre: string | null; lineas_cambiadas: number; items_cambiados: number }

// ---- Calculadora de acero (NB 1225001)
export interface AvisoNorma { nivel: 'advertencia' | 'informacion'; codigo: string; mensaje: string; articulo: string }
export interface LimiteNormaOut {
  elemento: string; articulo: string; texto: string; kg_m3_minimo: string | null; kg_m3_maximo: string | null; nota: string;
}
export interface FuenteReferenciaOut { fuente: string; minimo: string; maximo: string; url: string; tipo: 'rango' | 'medido' }
export interface ReferenciaElementoOut { elemento: string; nombre: string; minimo: string; maximo: string; fuentes: FuenteReferenciaOut[] }
export interface ReferenciaAceroOut {
  norma: LimiteNormaOut[]; referencia: ReferenciaElementoOut[]; elementos: Record<string, string>; diametros: number[]; aviso: string;
}
export interface PropuestaCantidad { cantidad: string; formula: string; origen_rendimiento: string }
export interface PlanillaAceroOut {
  kg_total: string; volumen_m3: string | null; cuantia_kg_m3: string | null;
  por_diametro: { diametro_mm: string; peso_m: string; metros: string; kg: string }[];
  por_elemento: { elemento: string; kg: string }[];
  avisos: AvisoNorma[]; propuesta: PropuestaCantidad | null;
}
export interface CuantiaAceroOut extends PropuestaCantidad { avisos: AvisoNorma[] }
export interface VerificacionAceroOut { cumple: boolean; avisos: AvisoNorma[] }

// ---- Calculadoras de rendimientos (mezclas, cobertura, piezas, muros, razón, cuadrilla)
export type OrigenSupuesto = 'usuario' | 'pliego' | 'defecto';
export interface LineaPropuestaOut {
  clave: string; tipo: 'material' | 'mano_obra' | 'equipo'; descripcion: string; unidad: string;
  valores: Record<string, string>; rango: Record<string, [string, string]> | null; formula: string;
}
export interface SupuestoOut {
  clave: string; etiqueta: string; valor: string; minimo: string; maximo: string; unidad: string; nota: string;
  fuentes: { fuente: string; url: string }[]; origen: OrigenSupuesto;
}
export interface ResultadoCalculoOut {
  lineas: LineaPropuestaOut[]; resumen: { etiqueta: string; valor: string }[]; avisos: AvisoNorma[]; supuestos: SupuestoOut[]; por_defecto: string[];
}
export interface OpcionesCalculoOut {
  mezcla: { clave: string; nombre: string }[];
  cobertura: { clave: string; nombre: string; rendimiento: string | null; minimo: string | null; maximo: string | null }[];
  colocacion: { clave: string; nombre: string; desperdicio: string }[];
  aparejo: { clave: string; nombre: string }[];
  litros_por_galon: string;
}
export interface DatosPliegoOut {
  dosificaciones: { valor: string; partes: string[]; pagina: number | null }[];
  espesores: { valor: string; metros: string; pagina: number | null }[];
  cemento_minimo: { kg_m3: string; pagina: number | null } | null;
  rendimientos: { valor: string; cantidad: string; unidad: string; por: string; pagina: number | null }[];
  resistencias: { valor: string; kg_cm2: string; mpa: string; pagina: number | null }[];
}

// ---- Rango de las bibliotecas, resistencia del hormigón y opciones de las calculadoras ampliadas
export interface RangoBibliotecaOut {
  n: number; minimo: string | null; mediana: string | null; maximo: string | null; unidad: string; descartadas: number; nota: string;
  muestras: { apu: string; biblioteca: string; valor: string }[];
}
export interface ResistenciaOut {
  fck_kgcm2: string; fck_mpa: string; cemento_minimo: string; cemento_maximo: string; aviso: string;
  puntos: { fck: number; minimo: string; maximo: string; fuente: string; url: string }[];
  candidatas: { dosificacion: string; cemento_kg_m3: string; dentro: boolean; bajo: boolean }[];
}
export interface OpcionesExtraOut {
  encofrado: { elementos: { clave: string; nombre: string; dims: string[] }[]; materiales: { clave: string; nombre: string }[]; etiquetas_dims: Record<string, string> };
  tierras: {
    suelos: { clave: string; nombre: string; abundamiento: string; minimo: string; maximo: string }[]; materiales: { clave: string; nombre: string }[];
    cargas: { clave: string; nombre: string }[]; estados: { clave: string; nombre: string }[];
  };
  perfiles: { tipos: { clave: string; nombre: string; dims: string[]; unidad: string }[]; etiquetas_dims: Record<string, string> };
  capa: { clave: string; nombre: string }[];
}

// ---- datos de la empresa y diseño de los formularios
export interface EmpresaOut {
  nombre: string; nit: string; direccion: string; ciudad: string; telefonos: string[]; correo: string; sitio_web: string;
  eslogan: string; representante: string; cargo: string; registro_profesional: string; tiene_logo: boolean;
}
export type EmpresaIn = Omit<EmpresaOut, 'tiene_logo'>;

export type FamiliaLetra = 'sans' | 'calibri' | 'segoe' | 'verdana' | 'trebuchet' | 'estrecha' | 'serif' | 'georgia' | 'palatino' | 'mono' | 'consolas';
export interface ZonaPagina { mostrar: boolean; izquierda: string; centro: string; derecha: string; linea: boolean }
export interface MarcaAgua {
  tipo: 'ninguna' | 'texto' | 'logo'; texto: string; color: string; opacidad: number; orientacion: 'diagonal' | 'horizontal'; tamano: number;
}
export interface DisenoDef {
  letra: FamiliaLetra; tamano: number; tamano_titulo: number;
  color_principal: string; color_texto_banda: string; color_cabecera_tabla: string; color_texto: string; color_lineas: string;
  color_barra: string; color_modulo: string; color_fondo_pagina: string; filas_alternas: boolean; color_fila_alterna: string;
  grosor_lineas: number; margen_mm: number; encabezado: ZonaPagina; pie: ZonaPagina;
  logo: 'ninguno' | 'izquierda' | 'centro' | 'derecha'; logo_alto_mm: number; marca_agua: MarcaAgua; firma: boolean;
}
export interface DisenoOut { clave: string; nombre: string; descripcion: string; propio: boolean; id: number | null; definicion: DisenoDef }
export interface DisenosOut { disenos: DisenoOut[]; variables: { nombre: string; descripcion: string }[] }
export interface VistaPreviaIn {
  definicion: DisenoDef; formulario: 'b1' | 'b2' | 'cronograma'; papel: PapelFormulario; orientacion: OrientacionPagina; proyecto_id: number | null; muestra?: boolean;
}

// --- Modelos BIM (IFC) ---
export interface AvisoBim { nivel: 'error' | 'advertencia' | 'informacion'; mensaje: string; cantidad: number | null }
export interface ModeloBimOut {
  id: number; archivo: string; esquema: string | null; unidad_longitud: string | null; elementos: number;
  avisos: AvisoBim[]; creado_en: string; estado: 'importando' | 'listo'; origen: 'servidor' | 'navegador';
  /** SHA-256 del .ifc importado: el visor 3D la usa para comprobar que el archivo elegido es el mismo. */
  huella: string | null;
}
export interface LoteBimOut { recibidos: number; guardados: number; repetidos: number; total: number }
export interface CantidadBim { conjunto: string; nombre: string; tipo: string; valor: number; unidad: string }
export interface ElementoBimOut {
  id: number; global_id: string; clase: string; nombre: string | null; tipo: string | null; nivel: string | null;
  materiales: string[]; cantidades: CantidadBim[];
}
export interface ElementosBimPagina { total: number; elementos: ElementoBimOut[] }
export interface ResumenBimCantidad { conjunto: string; nombre: string; tipo: string; unidad: string; total: number; en_elementos: number }
export interface ResumenBimGrupo {
  clase: string; tipo: string | null; nivel: string | null; elementos: number; sin_cantidades: number; cantidades: ResumenBimCantidad[];
}

// --- Vínculos entre elementos del modelo y los ítems del presupuesto ---
export interface FiltroBim { clases: string[]; tipos: string[]; niveles: string[]; materiales: string[]; global_ids: string[] }
export type EstadoComparacion = 'coincide' | 'difiere_poco' | 'difiere_mucho' | 'revisar' | 'sin_b1' | 'sin_vinculo';
export interface VinculoBimOut {
  id: number; modelo_id: number; modelo: string; filtro: FiltroBim; conjunto: string | null; nombre: string; factor: number; nota: string | null;
  elementos: number; con_cantidad: number; sin_cantidad: number; cantidad: number | null; aviso: string | null;
}
export interface ItemComparacionBim {
  item_id: number; numero: number; modulo: string; descripcion: string; unidad: string; bloqueado: boolean; origen: string;
  cantidad_b1: number | null; cantidad_modelo: number | null; diferencia: number | null; porcentaje: number | null;
  estado: EstadoComparacion; vinculos: VinculoBimOut[];
}
export interface ComparacionBimOut {
  umbrales: { coincide: number; poco: number };
  resumen: Record<'items' | 'vinculados' | EstadoComparacion, number>;
  items: ItemComparacionBim[];
}
export interface VinculoBimIn {
  item_id: number; modelo_id: number; filtro: FiltroBim; conjunto: string | null; nombre: string; factor: number; nota: string | null;
}
export interface CantidadDisponibleBim {
  conjunto: string | null; nombre: string; tipo: string; unidad: string; total: number; en_elementos: number; compatible: boolean | null;
}
export interface PrevisualizacionBim {
  elementos: number;
  cantidades: CantidadDisponibleBim[];
  resultado: { elementos: number; con_cantidad: number; sin_cantidad: number; cantidad: number | null; tipo: string | null; aviso: string | null } | null;
  comparacion: { unidad: string; cantidad_b1: number | null; bloqueado: boolean; estado: EstadoComparacion; diferencia: number | null; porcentaje: number | null } | null;
}
export interface OpcionBim { valor: string; elementos: number }
export interface OpcionesBim { clases: OpcionBim[]; tipos: OpcionBim[]; niveles: OpcionBim[]; materiales: OpcionBim[] }
export interface CoberturaBim {
  total: number; vinculados: number; sin_vincular: number;
  clases: { clase: string; total: number; vinculados: number; sin_vincular: number }[];
}

/** Qué faltaría o estaría mal al subir el presupuesto al RUPE (GET /proyectos/{id}/rupe/verificacion). */
export interface RupeProblema { nivel: 'error' | 'advertencia' | 'info'; codigo: string; mensaje: string; item_numero: number | null; datos?: Record<string, unknown> | null }
export interface RupeVerificacion {
  listo: boolean;
  total_items: number;
  recursos: { material: number; mano_obra: number; equipo: number };
  errores: number;
  advertencias: number;
  problemas: RupeProblema[];
  archivos: { clave: string; nombre: string }[];
}

export interface RevisionBib {
  items: { item_id: number; numero: number; descripcion: string; unidad: string; estado: 'nuevo' | 'existe' | 'parecido'; en_biblioteca: string | null; lineas: number }[];
  recursos: { clave: string; tipo: string; nombre: string; unidad: string; precio: string | null; estado: 'nuevo' | 'igual' | 'precio_distinto' | 'parecido'; en_biblioteca: string | null; precio_biblioteca: string | null }[];
}

export interface Numeracion { modulo: string; items: 'corrido' | 'por_modulo'; ocultar_modulos: boolean }
