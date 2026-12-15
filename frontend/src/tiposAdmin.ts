// Tipos de lo que devuelven /planes, /suscripcion y /admin/* (etapas 0.3 y 0.5).

export interface CotizacionOut {
  meses: number; lista: number; descuento_duracion: number; descuento_promocion: number; total: number; ahorro: number; promocion: string | null;
}
export interface PlanOferta {
  id: number; codigo: string; nombre: string; descripcion: string | null; precio_mensual: number; moneda: string;
  max_proyectos: number | null; max_bibliotecas: number | null; max_plantillas: number | null; max_usuarios: number | null;
  funciones: Record<string, boolean>; es_actual: boolean; opciones: CotizacionOut[];
  /** base = el plan de la cuenta; ia = complemento de IA, que se contrata aparte y entrega créditos cada mes. */
  tipo: 'base' | 'ia'; creditos_mensuales: number;
}
export interface UsoRecurso { usados: number; limite: number | null }
export interface MiSuscripcion {
  estado: 'gratis' | 'vigente' | 'en_gracia';
  plan: { id: number; codigo: string; nombre: string; funciones: Record<string, boolean> } | null;
  inicio: string | null; fin: string | null; gracia_hasta: string | null;
  uso: { proyectos: UsoRecurso; plantillas: UsoRecurso; bibliotecas: UsoRecurso };
  /** Complemento de IA vigente, si lo tiene (no cambia el plan de la cuenta). */
  ia: { plan_id: number; nombre: string; creditos_mensuales: number; inicio: string; fin: string } | null;
}

export interface PlanAdmin {
  id: number; codigo: string; nombre: string; descripcion: string | null; precio_mensual: number; moneda: string;
  max_proyectos: number | null; max_bibliotecas: number | null; max_plantillas: number | null; max_usuarios: number | null;
  funciones: Record<string, boolean>; activo: boolean; orden: number;
  tipo: 'base' | 'ia'; creditos_mensuales: number;
}
export type PlanEdicion = Omit<PlanAdmin, 'id' | 'codigo' | 'moneda' | 'tipo'>;
export interface DuracionAdmin { id: number; meses: number; descuento_pct: number; activo: boolean }
export interface PromocionAdmin {
  id: number; nombre: string; tipo: 'porcentaje' | 'monto'; valor: number; plan_id: number | null; usuario_id: number | null;
  inicio: string | null; fin: string | null; activa: boolean; creado_en: string;
}
export type PromocionNueva = Omit<PromocionAdmin, 'id' | 'creado_en'>;
export interface ConfiguracionAdmin { combinar_descuentos: 'acumular' | 'mayor'; dias_gracia: number }
export interface SuscripcionAdmin {
  id: number; usuario_id: number; plan_id: number; meses: number; inicio: string; fin: string; estado: 'activa' | 'reemplazada' | 'cancelada';
  origen: 'manual' | 'qr'; referencia: string | null; moneda: string; precio_lista: number; descuento_duracion: number; descuento_promocion: number;
  precio_final: number; promocion_id: number | null; creado_por: number | null; creado_en: string;
}
export interface UsuarioAdmin {
  id: number; correo: string; nombre: string; rol: 'usuario' | 'admin'; activo: boolean; creado_en: string; ultimo_acceso: string | null;
  plan_codigo: string | null; plan_nombre: string | null; estado_plan: 'gratis' | 'vigente' | 'en_gracia'; plan_fin: string | null;
  uso: { proyectos: number; plantillas: number; bibliotecas: number };
  correo_verificado: boolean;
  /** Complemento de IA vigente de la persona (aparte de su plan). */
  ia_nombre?: string | null; ia_fin?: string | null;
  /** Datos personales (null en cuentas que todavía no los completaron). La fecha de nacimiento no sale del servidor: solo la edad. */
  perfil: { pais: string | null; ciudad: string | null; telefono: string | null; profesion: string | null; como_supo: string | null; empresa: string | null; edad: number | null; completo: boolean } | null;
}
export interface RegistroAuditoria {
  id: number; fecha: string; actor_id: number | null; accion: string; objeto: string | null; detalle: Record<string, unknown> | null; ip: string | null;
}
export interface EstadisticasAdmin {
  usuarios: { total: number; activos: number; suspendidos: number; administradores: number; nuevos_30_dias: number; con_acceso_7_dias: number };
  planes: { codigo: string; nombre: string; personas: number }[];
  suscripciones_vigentes: number;
  ingresos: { moneda: string; total: number; ultimos_30_dias: number; por_mes: { mes: string; monto: number }[] };
  contenido: { proyectos: number; plantillas: number; bibliotecas: number };
}
