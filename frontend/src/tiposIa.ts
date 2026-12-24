// Tipos de la IA (espejo de backend/app/ia/esquemas.py).
export type NivelModelo = 'rapido' | 'estandar' | 'experto';
/** Lo que la persona puede pedir: que el sistema elija según la tarea («auto») o uno de los tres niveles. */
export type NivelElegido = 'auto' | NivelModelo;
export type NivelAcceso = 0 | 1 | 2;

export interface SaldoIa { saldo: number; ia_disponible: boolean; niveles: NivelModelo[] }
export interface MovimientoIa { id: number; fecha: string; tipo: string; creditos: number; saldo_despues: number; referencia: string | null }
export interface UsoIa {
  id: number; fecha: string; agente: string; tarea: string | null; canal: string; nivel: string; modelo_id: string;
  tokens_entrada: number; tokens_salida: number; creditos: number; estado: 'en_curso' | 'ok' | 'error';
}
export interface ConsentimientoIa { aceptado: boolean; nivel_acceso: NivelAcceso; proyectos_excluidos: number[]; permite_propuestas: boolean }
export interface ConsentimientoEnvio { aceptar: boolean; nivel_acceso: NivelAcceso; proyectos_excluidos: number[]; permite_propuestas?: boolean }
export type AgenteIa = 'asistente' | 'presupuesto' | 'apu' | 'materiales' | 'especificaciones' | 'cronograma' | 'calculo' | 'bim';
export interface ChatEnvio { mensaje: string; sesion_id?: number | null; proyecto_id?: number | null; nivel: NivelElegido; agente?: AgenteIa }
/** Parámetros del cronograma (los mismos de la pantalla) que la IA ya calculó y verificó; la persona decide si los prueba. No cambian datos. */
export interface SugerenciaCronograma {
  titulo: string; motivo: string | null;
  parametros: Record<string, string | number | boolean | null>;
  resultado: { dias_calendario: number; dias_habiles: number; fecha_fin: string | null; cumple_plazo: boolean | null; pico_personas: number; personal_total: number; actividades: number; sin_programar: number; costo_mano_de_obra_y_plazo: { costo_total: string } | null };
}
export interface ChatRespuesta { sesion_id: number; respuesta: string; pasos: number; herramientas_usadas: string[]; creditos: number; saldo: number; propuestas: number[]; sugerencias?: SugerenciaCronograma[];
  /** El nivel con el que se respondió y si lo eligió el sistema (automático) o la persona. */
  nivel_usado?: NivelModelo | null; automatico?: boolean }
export interface SesionIa { id: number; proyecto_id: number | null; titulo: string | null; actualizado_en: string }
export interface MensajeIa { id: number; rol: 'user' | 'model'; texto: string; creado_en: string }
/** `nivel` ya viene resuelto: con «auto», el que el sistema usaría ahora. */
export interface EstimacionIa { nivel: NivelModelo; automatico?: boolean; tokens_entrada: number; tokens_salida: number; creditos_maximo: number; saldo: number }

export interface Transcripcion { texto: string; creditos: number; saldo: number }
export interface LlamadaEstado { disponible: boolean; creditos_por_minuto: number; max_minutos: number; saldo: number }

// Administración
export interface ConfiguracionIaAdmin {
  ia_activa: boolean; tipo_cambio_bob_usd: number; margen: number; bs_por_credito: number;
  tope_solicitud_creditos: number; tope_dia_creditos: number; bono_bienvenida_creditos: number;
  llamada_activa: boolean; llamada_modelo: string; llamada_voz: string; llamada_usd_minuto: number; llamada_max_minutos: number;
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

// Propuestas: la IA propone, la persona aprueba, rechaza o deshace.
export type EstadoPropuesta = 'pendiente' | 'aplicando' | 'aplicada' | 'rechazada' | 'deshaciendo' | 'deshecha';
export interface LineaPrevia {
  op: 'crear_modulo' | 'agregar_item' | 'agregar_desde_biblioteca' | 'editar_item' | 'vincular_apu' | 'editar_rendimiento' | 'fijar_precio_recurso' | 'redactar_especificacion' | 'aplicar_modelo_calculo' | 'crear_vinculo_bim' | 'aplicar_ajuste';
  texto: string; modulo?: string; unidad?: string | null; cantidad?: string | null; precio_unitario?: string | null; total?: string | null; nota?: string;
  cambios?: Record<string, { antes: string | null; despues: string | null }>;
}
export interface PropuestaIa {
  id: number; proyecto_id: number; sesion_id: number | null; agente: string; titulo: string; estado: EstadoPropuesta;
  vista_previa: { lineas: LineaPrevia[]; total_estimado: string | null; cambio_total?: string | null; aviso: string } | null;
  resultado: { revertidos?: number; conservados?: string[]; error?: string } | null;
  creada_en: string; resuelta_en: string | null;
}
