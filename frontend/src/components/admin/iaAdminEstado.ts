import type { ConfiguracionIaAdmin, ModeloIaAdmin, NivelModelo } from '../../tiposIa';
import { NIVELES } from '../ia/formatoIa';

/** Orden en que se muestran y se explican los niveles. */
export const ORDEN_NIVELES: NivelModelo[] = ['rapido', 'estandar', 'experto'];

/** Qué hace cada nivel en el modo Automático. Refleja BASE y UMBRALES de backend/app/ia/auto.py. */
export const USO_AUTOMATICO: Record<NivelModelo, string> = {
  rapido: 'Es el punto de partida del asistente y de materiales. También transcribe las notas de voz, así que conviene dejarlo siempre activo.',
  estandar: 'Es el punto de partida de especificaciones, APU, presupuesto, cálculo, cronograma y BIM, y donde sube el asistente cuando la conversación crece.',
  experto: 'Solo entra en conversaciones muy largas o complejas. Si lo apagas, el Automático usa «Medio» en su lugar.',
};

const PLACEHOLDER = '(definir)';

/** Lo que falta para poder ofrecer un nivel, o null si ya se puede. Son las mismas reglas que aplica el servidor al activar. */
export function faltaParaActivar(modeloId: string, entrada: number, salida: number): string | null {
  const id = modeloId.trim();
  if (id.length < 2 || id === PLACEHOLDER) return 'Falta el identificador del modelo: cópialo de la lista de modelos de Gemini.';
  if (!Number.isFinite(entrada) || !Number.isFinite(salida)) return 'Revisa los precios: algún valor no es un número.';
  if (entrada === 0 && salida === 0) return 'Falta el precio vigente: con precio 0 la IA se usaría gratis.';
  return null;
}

export type EstadoPaso = 'ok' | 'falta' | 'opcional';
export interface Paso { clave: string; estado: EstadoPaso; titulo: string; detalle: string; accion?: string }
export interface Resumen { lista: boolean; titulo: string; detalle: string; pasos: Paso[] }

/** Estado de la IA a partir de lo que ya está guardado: qué funciona, qué falta y qué verán las personas. */
export function resumenIa(config: ConfiguracionIaAdmin, modelos: ModeloIaAdmin[]): Resumen {
  const activos = ORDEN_NIVELES.filter((n) => modelos.some((m) => m.nivel === n && m.activo));
  const nombres = activos.map((n) => NIVELES[n].texto);
  const rapido = activos.includes('rapido');
  const pasos: Paso[] = [
    rapido
      ? { clave: 'rapido', estado: 'ok', titulo: 'Nivel Rápido activo', detalle: 'Responde el asistente y transcribe las notas de voz.' }
      : { clave: 'rapido', estado: 'falta', titulo: 'Activa el nivel Rápido', accion: 'activar el nivel Rápido', detalle: 'Es el mínimo: sin él las notas de voz usarían un nivel más caro y el Automático pierde su punto de partida.' },
    activos.includes('estandar')
      ? { clave: 'estandar', estado: 'ok', titulo: 'Nivel Medio activo', detalle: 'El Automático lo usa para APU, presupuesto, cálculo, cronograma y BIM.' }
      : { clave: 'estandar', estado: 'opcional', titulo: 'Nivel Medio apagado', detalle: 'Recomendado: sin él, esas tareas se resuelven con Rápido.' },
    activos.includes('experto')
      ? { clave: 'experto', estado: 'ok', titulo: 'Nivel Experto activo', detalle: 'Disponible para tareas complejas y para el Automático en conversaciones largas.' }
      : { clave: 'experto', estado: 'opcional', titulo: 'Nivel Experto apagado', detalle: 'Opcional. Actívalo solo después de probarlo con una consulta real.' },
    config.ia_activa
      ? { clave: 'encendida', estado: 'ok', titulo: 'IA encendida', detalle: 'Las personas con créditos ya pueden usarla.' }
      : { clave: 'encendida', estado: 'falta', titulo: 'IA apagada', accion: 'encender la IA', detalle: 'Nadie puede usar la IA, aunque haya niveles activos. Enciéndela cuando termines de revisar.' },
    config.llamada_activa
      ? { clave: 'llamadas', estado: 'ok', titulo: 'Llamadas de voz permitidas', detalle: 'Requieren el bloque de nginx del repositorio (nginx-llamada.conf).' }
      : { clave: 'llamadas', estado: 'opcional', titulo: 'Llamadas de voz apagadas', detalle: 'Opcional. Se encienden en el paso 3.' },
  ];
  const lista = config.ia_activa && rapido;
  if (lista) {
    return { lista, pasos, titulo: 'La IA está funcionando', detalle: `Niveles disponibles para las personas: ${nombres.join(', ')}. En Automático, la IA elige entre ellos.` };
  }
  const faltan = pasos.filter((p) => p.estado === 'falta').map((p) => p.accion ?? p.titulo);
  return { lista, pasos, titulo: 'La IA todavía no está lista', detalle: `Falta ${faltan.join(' y ')}.` };
}

/** Ejemplo del cobro con los números que el administrador está escribiendo; null si alguno no es válido. */
export function ejemploCobro(usd: number, cambio: number, margen: number, bsPorCredito: number): { creditos: number; bs: number } | null {
  if (![usd, cambio, margen, bsPorCredito].every(Number.isFinite) || bsPorCredito <= 0) return null;
  const creditos = (usd * cambio * margen) / bsPorCredito;
  return { creditos, bs: creditos * bsPorCredito };
}
