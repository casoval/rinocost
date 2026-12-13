/** Tipos de la comunidad (espejo de backend/app/services/comunidad.py). */
export type TipoPublicacion = 'biblioteca' | 'plantilla' | 'proyecto';
export type Visibilidad = 'publica' | 'usuarios' | 'privada';
export type OrdenCatalogo = 'recientes' | 'mejor_calificadas' | 'mas_llevadas';

/** Cómo se presenta una persona: alias (o su nombre), foto y ciudad. Nunca el correo. */
export interface AutorComunidad { id: number; nombre: string; foto: string | null; ciudad: string | null }
/** De dónde son los precios y a qué fecha están al día (lo declara quien publica). `fecha` viene como «AAAA-MM-DD». */
export interface PreciosPublicacion { ciudad: string | null; moneda: string | null; fecha: string | null }

export interface PublicacionTarjeta {
  id: number;
  tipo: TipoPublicacion;
  titulo: string;
  descripcion: string | null;
  visibilidad: Visibilidad;
  estado: 'activa' | 'retirada';
  autor: AutorComunidad;
  precios: PreciosPublicacion;
  es_mia: boolean;
  /** La autora comparte solo una parte. */
  parcial?: boolean;
  calificacion: { promedio: number | null; total: number };
  llevadas: number;
  ya_llevada: boolean;
  /** items siempre; recursos (bibliotecas) o módulos (plantillas y proyectos). */
  cifras: { items: number; recursos?: number; modulos?: number };
  comentarios_habilitados: boolean;
  creado_en: string;
  actualizado_en: string;
  /** Id de la biblioteca, plantilla o proyecto publicado. */
  objeto_id: number | null;
}

export interface CatalogoOut { total: number; pagina: number; por_pagina: number; publicaciones: PublicacionTarjeta[] }

export interface ResumenComunidad { publicaciones: number; autores: number; llevadas: number; ciudades: string[] }

export interface PerfilPublicoOut {
  id: number;
  nombre: string;
  foto: string | null;
  ciudad: string | null;
  bio: string | null;
  miembro_desde: string;
  es_yo: boolean;
  puede_reportar: boolean;
  estadisticas: { publicaciones: number; llevadas: number; calificaciones: number; promedio: number | null };
  foro: { temas: number; respuestas: number };
  publicaciones: PublicacionTarjeta[];
}

export interface ItemBibPrevia { id: number; codigo: string | null; nombre: string; unidad: string; grupo_id: number | null; lineas: number; costo_directo: string | null; incompleto: boolean }
export interface GrupoPrevia { id: number; nombre: string; padre_id: number | null }
export interface ContenidoBiblioteca { grupos: GrupoPrevia[]; items: ItemBibPrevia[]; total_items: number; truncado: boolean }
export interface ItemPlantillaPrevia { id: number; descripcion: string; unidad: string; cantidad: string }
export interface ModuloPrevia { id: number; codigo: string; nombre: string; items: ItemPlantillaPrevia[] }
export interface ContenidoProyecto { modulos: ModuloPrevia[]; total_items: number; truncado: boolean }

export interface ComentarioOut { id: number; texto: string; creado_en: string; autor: AutorComunidad; puede_borrar: boolean; puede_reportar: boolean }
export interface PersonaConAcceso { id: number; nombre: string; correo: string }

export interface PublicacionDetalle extends PublicacionTarjeta {
  contenido: ContenidoBiblioteca | ContenidoProyecto;
  distribucion: Record<'1' | '2' | '3' | '4' | '5', number>;
  mi_calificacion: number | null;
  puede_calificar: boolean;
  puede_comentar: boolean;
  puede_reportar: boolean;
  comentarios: ComentarioOut[];
  motivo_retiro: string | null;
  /** Solo la autora ve con quién compartió. */
  con_acceso: PersonaConAcceso[] | null;
  /** Solo la autora: ids de los ítems que comparte (null = todo). */
  seleccion?: number[] | null;
}

export interface PublicarIn {
  tipo: TipoPublicacion;
  objeto_id: number;
  titulo: string;
  descripcion?: string;
  visibilidad: Visibilidad;
  comentarios_habilitados: boolean;
  correos: string[];
  precios_ciudad?: string;
  precios_moneda?: string;
  precios_fecha?: string;
  /** Compartir solo estos ítems. */
  item_ids?: number[];
}

export interface EditarPublicacionIn {
  titulo?: string; descripcion?: string; visibilidad?: Visibilidad; comentarios_habilitados?: boolean;
  /** Vacío = quitarlo. */
  precios_ciudad?: string; precios_moneda?: string; precios_fecha?: string | null;
  /** null = compartir todo. */
  item_ids?: number[] | null;
}

/** Mi perfil en la comunidad (lo que yo edito). `nombre_real` solo lo veo yo. */
export interface MiPerfilComunidad {
  id: number; alias: string | null; bio: string | null; ciudad: string | null; foto: string | null;
  nombre_real: string; nombre_publico: string; tiene_alias: boolean;
}
export interface PerfilEdicion { alias?: string; bio?: string; ciudad?: string }

export type MotivoReporte = 'spam' | 'ofensivo' | 'suplantacion' | 'datos_falsos' | 'derechos' | 'otro';
export interface ReporteIn { usuario_id: number; motivo: MotivoReporte; detalle?: string; publicacion_id?: number; comentario_id?: number }
export type EstadoReporte = 'pendiente' | 'atendido' | 'descartado';
export interface PersonaAdmin { id: number; nombre: string; correo: string; activo: boolean; rol: string }
export interface ReporteAdmin {
  id: number; estado: EstadoReporte; motivo: MotivoReporte; motivo_texto: string; detalle: string | null; evidencia: string | null; creado_en: string;
  reportante: PersonaAdmin | null;
  reportado: (PersonaAdmin & { alias: string | null; pendientes: number }) | null;
  publicacion: { id: number; titulo: string; estado: 'activa' | 'retirada' } | null;
  comentario: { id: number; texto: string } | null;
  tema_foro: { id: number; titulo: string; estado: EstadoTemaForo } | null;
  respuesta_foro: { id: number; texto: string; oculta: boolean } | null;
  nota_admin: string | null; resuelto_en: string | null; resuelto_por: string | null;
}
export interface ReportesOut { total: number; pagina: number; por_pagina: number; pendientes: number; reportes: ReporteAdmin[] }
export interface ResolverReporteIn { decision: 'atendido' | 'descartado'; nota?: string; retirar_publicacion?: boolean; suspender_cuenta?: boolean }

export interface LlevarIn {
  destino: 'nueva' | 'existente';
  biblioteca_id?: number;
  nombre?: string;
  item_ids?: number[];
  grupo_ids?: number[];
  modulo_ids?: number[];
}
export interface LlevarOut { tipo: 'biblioteca' | 'plantilla'; id: number; nombre: string; agregados: number; omitidos: string[] }
export interface AccesoOut { con_acceso: PersonaConAcceso[]; sin_cuenta: string[] }

// ---- Foro (espejo de backend/app/services/foro.py) ----
export type CategoriaForo = 'presupuestos' | 'rendimientos' | 'licitaciones' | 'cronogramas' | 'bim' | 'obra' | 'app' | 'ideas' | 'general';
export type EstadoTemaForo = 'abierto' | 'cerrado' | 'oculto';
export type OrdenForo = 'actividad' | 'recientes' | 'sin_respuesta' | 'resueltos' | 'populares';

export interface ResumenForo {
  categorias: { id: CategoriaForo; titulo: string; descripcion: string; temas: number }[];
  temas: number; respuestas: number; participantes: number;
}

export interface TemaTarjeta {
  id: number; titulo: string; extracto: string; categoria: CategoriaForo; categoria_titulo: string; estado: EstadoTemaForo;
  fijado: boolean; resuelto: boolean; vistas: number; respuestas: number; me_sirve: number; yo_me_sirve: boolean;
  autor: AutorComunidad; es_mio: boolean; ultima_respuesta_de: AutorComunidad | null; creado_en: string; ultima_actividad: string;
}
export interface TemasOut { total: number; pagina: number; por_pagina: number; temas: TemaTarjeta[] }

export interface RespuestaForo {
  id: number;
  /** Nulo cuando la respuesta fue retirada por moderación y quien mira no es su autor ni el administrador. */
  texto: string | null; oculta: boolean; autor: AutorComunidad | null; creado_en: string; editado_en: string | null;
  me_sirve: number; yo_me_sirve: boolean; es_util: boolean; es_mia: boolean;
  puede_editar: boolean; puede_borrar: boolean; puede_reportar: boolean; puede_dar_me_sirve: boolean; puede_marcar_util: boolean;
}
export interface TemaDetalle extends TemaTarjeta {
  texto: string; motivo_oculto: string | null; editado_en: string | null; respuesta_util_id: number | null;
  respuestas_lista: RespuestaForo[]; truncado: boolean;
  puede_responder: boolean; puede_editar: boolean; puede_borrar: boolean; puede_cerrar: boolean; puede_reportar: boolean;
  puede_dar_me_sirve: boolean; puede_marcar_util: boolean;
}
export interface FiltrosForo { categoria?: CategoriaForo | ''; q?: string; orden?: OrdenForo; pagina?: number; por_pagina?: number; mios?: boolean }
export interface ReporteForoIn { motivo: MotivoReporte; detalle?: string; tema_id?: number; respuesta_id?: number }
