// Formato y textos de la IA. Funciones puras (se prueban sin pantalla).
import { monto } from '../../moneda';
import type { NivelElegido, NivelModelo } from '../../tiposIa';

/** Créditos con la precisión justa: los gastos de un mensaje son centavos, así que se muestran 4 decimales hasta 1 crédito y 2 desde ahí. */
export function creditos(n: number): string {
  const v = Math.abs(n) < 1 ? 4 : 2;
  return n.toLocaleString('es-BO', { minimumFractionDigits: v, maximumFractionDigits: v });
}

export const conSigno = (n: number) => `${n > 0 ? '+' : n < 0 ? '−' : ''}${creditos(Math.abs(n))}`;

// Los niveles se muestran por su nombre, nunca por el del modelo: el administrador puede cambiar de modelo sin que la persona lo note.
export const NIVELES: Record<NivelModelo, { texto: string; ayuda: string }> = {
  rapido: { texto: 'Rápido', ayuda: 'Consultas y dudas del día a día. Es el más económico.' },
  estandar: { texto: 'Medio', ayuda: 'Análisis más cuidadosos. Cuesta más por mensaje.' },
  experto: { texto: 'Experto', ayuda: 'Lo más capaz, para tareas complejas. Es el más caro.' },
};
export const AUTOMATICO = { texto: 'Automático', ayuda: 'La IA elige el nivel según la tarea y el tamaño de la conversación. Recomendado si estás empezando.' };

/** «Medio (automático)»: con qué nivel se respondió y quién lo eligió. */
export const nivelUsado = (n: NivelModelo, automatico: boolean) => `${NIVELES[n].texto}${automatico ? ' (automático)' : ''}`;
/** ¿Se puede usar lo que la persona pidió? «Automático» solo necesita que haya algún nivel encendido. */
export const nivelDisponible = (niveles: NivelModelo[], n: NivelElegido) => (n === 'auto' ? niveles.length > 0 : niveles.includes(n));

// Lo último que eligió la persona se recuerda en este navegador (es solo una comodidad; si no hay dónde guardarlo, vale por esta pantalla).
const CLAVE_NIVEL = 'rc_nivel_ia';
export function nivelGuardado(): NivelElegido {
  try {
    const v = window.localStorage.getItem(CLAVE_NIVEL);
    return v === 'rapido' || v === 'estandar' || v === 'experto' ? v : 'auto';
  } catch { return 'auto'; }
}
export function guardarNivel(n: NivelElegido): void {
  try { window.localStorage.setItem(CLAVE_NIVEL, n); } catch { /* sin almacenamiento: no pasa nada */ }
}

export const TIPO_MOVIMIENTO: Record<string, string> = {
  recarga: 'Recarga', bono: 'Bono', reserva: 'Reserva', consumo: 'Consumo', liberacion: 'Liberación', reembolso: 'Reembolso', ajuste: 'Ajuste',
};
/** Reservas y liberaciones son el «apartado» temporal de cada tarea: se ocultan por defecto para que el libro se lea fácil. */
export const esApartado = (tipo: string) => tipo === 'reserva' || tipo === 'liberacion';

export const AGENTES: Record<string, string> = {
  asistente: 'Asistente', presupuesto: 'Armar presupuesto', apu: 'Análisis de APU', cronograma: 'Cronograma', especificaciones: 'Especificaciones', voz: 'Nota de voz', llamada: 'Llamada', planos: 'Planos', importacion: 'Importación',
};

export const HERRAMIENTAS: Record<string, string> = {
  emparejar_items_sin_apu: 'el emparejador de APU', sugerir_precios_recursos: 'los precios sugeridos', calcular_rendimiento: 'las calculadoras', simular_ajuste: 'el ajuste del presupuesto',
  listar_proyectos: 'Lista de proyectos', resumen_proyecto: 'Resumen del proyecto', listar_items: 'Ítems del proyecto',
  ver_apu_del_item: 'APU de un ítem', buscar_apus_biblioteca: 'Búsqueda en bibliotecas', proponer_cambios: 'Propuesta de cambios',
};

export const ACCESO = [
  { nivel: 0 as const, titulo: 'Solo lo que escribo', ayuda: 'El asistente no lee tus proyectos. Solo ve lo que le escribes en la conversación.' },
  { nivel: 1 as const, titulo: 'El proyecto de la conversación', ayuda: 'Puede leer el proyecto que elijas al empezar cada conversación. Nada más.' },
  { nivel: 2 as const, titulo: 'Todos mis proyectos y bibliotecas', ayuda: 'Puede leer cualquiera de tus proyectos y tus bibliotecas, salvo los que excluyas abajo.' },
];

/** Una clave nueva para cada recarga manual: si el botón se aprieta dos veces, el servidor acredita una sola. */
export const claveNueva = () => `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

// ---- Texto del asistente --------------------------------------------------------------------------------

/** Pedazos de una línea: texto común o **negrita**. Se dibujan como elementos de React, nunca como HTML. */
export type Trozo = { t: string; negrita: boolean };
export function trozos(linea: string): Trozo[] {
  return linea.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map((p) => (p.startsWith('**') && p.endsWith('**') && p.length > 4 ? { t: p.slice(2, -2), negrita: true } : { t: p, negrita: false }));
}

export type Bloque = { tipo: 'p'; lineas: Trozo[][] } | { tipo: 'ul'; items: Trozo[][] } | { tipo: 'ol'; items: Trozo[][] };
/** Párrafos y listas simples (con «- », «* » o «1. »). Es lo que el asistente suele escribir; el resto se muestra como texto. */
export function bloques(texto: string): Bloque[] {
  const salida: Bloque[] = [];
  for (const crudo of texto.replace(/\r/g, '').split('\n')) {
    const linea = crudo.trimEnd();
    if (!linea.trim()) { salida.push({ tipo: 'p', lineas: [] }); continue; }  // separador de párrafos
    const vineta = /^\s*[-*•]\s+(.*)$/.exec(linea);
    const numero = /^\s*\d+[.)]\s+(.*)$/.exec(linea);
    const ultimo = salida[salida.length - 1];
    if (vineta || numero) {
      const tipo = vineta ? 'ul' : 'ol';
      const item = trozos((vineta ?? numero)![1]!);
      if (ultimo && ultimo.tipo === tipo) ultimo.items.push(item); else salida.push({ tipo, items: [item] });
    } else if (ultimo && ultimo.tipo === 'p') {
      ultimo.lineas.push(trozos(linea.trim()));  // sigue el mismo párrafo (o el que abrió una línea en blanco)
    } else {
      salida.push({ tipo: 'p', lineas: [trozos(linea.trim())] });
    }
  }
  return salida.filter((b) => b.tipo !== 'p' || b.lineas.length);
}

export const ESTADO_PROPUESTA: Record<string, string> = {
  pendiente: 'Pendiente de tu aprobación', aplicando: 'Aplicando…', aplicada: 'Aplicada', rechazada: 'Rechazada', deshaciendo: 'Deshaciendo…', deshecha: 'Deshecha',
};
export const OP_PROPUESTA: Record<string, string> = {
  crear_modulo: 'Módulo nuevo', agregar_item: 'Ítem nuevo', agregar_desde_biblioteca: 'Ítem con APU de tu biblioteca', editar_item: 'Cambio en un ítem',
  vincular_apu: 'Vincular APU de tu biblioteca', editar_rendimiento: 'Ajuste de rendimiento',
  fijar_precio_recurso: 'Precio desde tu biblioteca', redactar_especificacion: 'Borrador de especificación',
  aplicar_modelo_calculo: 'Cambio de modelo de cálculo', crear_vinculo_bim: 'Vínculo con el modelo BIM', aplicar_ajuste: 'Ajuste del presupuesto',
};
/** Un monto que manda el servidor (en bolivianos) tal como se ve en la moneda de la pantalla (la del proyecto, coma decimal). */
export const bs = (v: string | null | undefined) => monto(v);

/** 75 → «1:15». */
export const reloj = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
