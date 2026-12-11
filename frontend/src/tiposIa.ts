// Tipos de la IA (espejo de backend/app/ia/esquemas.py).
export type NivelModelo = 'rapido' | 'estandar' | 'experto';
export type NivelAcceso = 0 | 1 | 2;

export interface SaldoIa { saldo: number; ia_disponible: boolean; niveles: NivelModelo[] }
export interface MovimientoIa { id: number; fecha: string; tipo: string; creditos: number; saldo_despues: number; referencia: string | null }
export interface UsoIa {
  id: number; fecha: string; agente: string; tarea: string | null; canal: string; nivel: string; modelo_id: string;
  tokens_entrada: number; tokens_salida: number; creditos: number; estado: 'en_curso' | 'ok' | 'error';
}
export interface ConsentimientoIa { aceptado: boolean; nivel_acceso: NivelAcceso; proyectos_excluidos: number[] }
export interface ConsentimientoEnvio { aceptar: boolean; nivel_acceso: NivelAcceso; proyectos_excluidos: number[] }
export interface ChatEnvio { mensaje: string; sesion_id?: number | null; proyecto_id?: number | null; nivel: NivelModelo }
export interface ChatRespuesta { sesion_id: number; respuesta: string; pasos: number; herramientas_usadas: string[]; creditos: number; saldo: number }
export interface SesionIa { id: number; proyecto_id: number | null; titulo: string | null; actualizado_en: string }
export interface MensajeIa { id: number; rol: 'user' | 'model'; texto: string; creado_en: string }
export interface EstimacionIa { nivel: NivelModelo; tokens_entrada: number; tokens_salida: number; creditos_maximo: number; saldo: number }

// Administración
export interface ConfiguracionIaAdmin {
  ia_activa: boolean; tipo_cambio_bob_usd: number; margen: number; bs_por_credito: number;
  tope_solicitud_creditos: number; tope_dia_creditos: number; bono_bienvenida_creditos: number;
}
export interface ModeloIaAdmin {
  nivel: NivelModelo; proveedor: 'gemini'; modelo_id: string; precio_entrada_usd: number; precio_salida_usd: number; activo: boolean; nota: string | null;
}
export type ModeloIaEnvio = Omit<ModeloIaAdmin, 'nivel'>;
export interface ProbarModeloIa { texto: string; tokens_entrada: number; tokens_salida: number; costo_usd: number; creditos_equivalentes: number; estimado: boolean }
export interface CreditosEnvio { tipo: 'recarga' | 'bono' | 'reembolso' | 'ajuste'; creditos: number; referencia: string | null; clave: string }
export interface ConsumoIaAdmin {
  dias: number; costo_usd_total: number; creditos_cobrados_total: number; creditos_en_circulacion: number;
  grupos: { agente: string; modelo: string; canal: string; llamadas: number; tokens_entrada: number; tokens_salida: number; costo_usd: number; creditos: number }[];
}
