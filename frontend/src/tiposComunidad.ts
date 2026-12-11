/** Tipos de la comunidad (espejo de backend/app/services/comunidad.py). */
export type TipoPublicacion = 'biblioteca' | 'plantilla' | 'proyecto';
export type Visibilidad = 'publica' | 'usuarios' | 'privada';
export type OrdenCatalogo = 'recientes' | 'mejor_calificadas' | 'mas_llevadas';

export interface PublicacionTarjeta {
  id: number;
  tipo: TipoPublicacion;
  titulo: string;
  descripcion: string | null;
  visibilidad: Visibilidad;
  estado: 'activa' | 'retirada';
  autor: { id: number; nombre: string };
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

export interface ResumenComunidad { publicaciones: number; autores: number; llevadas: number }

export interface PerfilPublicoOut {
  id: number;
  nombre: string;
  miembro_desde: string;
  es_yo: boolean;
  estadisticas: { publicaciones: number; llevadas: number; calificaciones: number; promedio: number | null };
  publicaciones: PublicacionTarjeta[];
}

export interface ItemBibPrevia { id: number; codigo: string | null; nombre: string; unidad: string; grupo_id: number | null; lineas: number; costo_directo: string | null; incompleto: boolean }
export interface GrupoPrevia { id: number; nombre: string; padre_id: number | null }
export interface ContenidoBiblioteca { grupos: GrupoPrevia[]; items: ItemBibPrevia[]; total_items: number; truncado: boolean }
export interface ItemPlantillaPrevia { id: number; descripcion: string; unidad: string; cantidad: string }
export interface ModuloPrevia { id: number; codigo: string; nombre: string; items: ItemPlantillaPrevia[] }
export interface ContenidoProyecto { modulos: ModuloPrevia[]; total_items: number; truncado: boolean }

export interface ComentarioOut { id: number; texto: string; creado_en: string; autor: { id: number; nombre: string }; puede_borrar: boolean }
export interface PersonaConAcceso { id: number; nombre: string; correo: string }

export interface PublicacionDetalle extends PublicacionTarjeta {
  contenido: ContenidoBiblioteca | ContenidoProyecto;
  distribucion: Record<'1' | '2' | '3' | '4' | '5', number>;
  mi_calificacion: number | null;
  puede_calificar: boolean;
  puede_comentar: boolean;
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
}

export interface EditarPublicacionIn { titulo?: string; descripcion?: string; visibilidad?: Visibilidad; comentarios_habilitados?: boolean }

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
