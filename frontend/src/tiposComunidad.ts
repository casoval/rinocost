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
}

export interface EditarPublicacionIn {
  titulo?: string; descripcion?: string; visibilidad?: Visibilidad; comentarios_habilitados?: boolean;
  /** Vacío = quitarlo. */
  precios_ciudad?: string; precios_moneda?: string; precios_fecha?: string | null;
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
