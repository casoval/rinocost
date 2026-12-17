/**
 * Moneda en pantalla. Reemplaza a las copias sueltas de `bs()`.
 *
 * Regla de oro: el servidor guarda y entrega TODO en bolivianos. Aquí solo se decide cómo se VE un monto (y en qué moneda se interpreta
 * lo que la persona escribe). El cambio siempre es «bolivianos por 1 unidad de la moneda» (USD: 11,91): mostrado = bolivianos ÷ cambio.
 *
 * Qué moneda se ve:
 *  - Fuera de un proyecto (bibliotecas, comunidad…): la que eligió la persona.
 *  - Dentro de un proyecto en otra moneda: la del proyecto, con el cambio que quedó congelado en él.
 *  - Dentro de un proyecto en bolivianos: la que eligió la persona.
 * Las pantallas llaman a `monto()`/`importe()` al dibujarse; `useVistaMoneda()` las vuelve a dibujar cuando la vista cambia.
 */
import { useSyncExternalStore } from 'react';

export interface MonedaDef { codigo: string; nombre: string; simbolo: string; decimales: number; pais: string; letras: string; automatica: boolean }

export interface CotizacionMoneda {
  moneda: string;
  bob_por_unidad: string | null;
  fecha: string | null;
  fuente: string | null;
  tipo: 'oficial' | 'cruzado' | null;
  detalle: string | null;
  obtenido_en: string | null;
  desactualizada: boolean;
}

export interface PreferenciaMoneda { moneda: string; secundaria: string | null; ver_ambas: boolean; cambios_manuales: Record<string, string> }

export interface CambioEfectivo { moneda: string; bob_por_unidad: string; fecha: string | null; fuente: string; tipo: 'base' | 'manual' | 'oficial' | 'cruzado'; detalle: string; desactualizado: boolean }

export interface AvisoMoneda { codigo: string; nivel: 'advertencia' | 'informacion'; mensaje: string }

export interface EstadoMonedaProyecto { moneda: string; tc_valor: string | null; tc_fecha: string | null; tc_fuente: string | null; avisos: AvisoMoneda[]; recalculo?: { lineas_recalculadas: number; items_recalculados: number; omitidos_otra_moneda: number } | null }

export interface ActualizacionCotizaciones { omitido: boolean; guardadas: number; errores: Record<string, string>; cotizaciones: CotizacionMoneda[]; mensaje: string | null }

/** Un lado de la vista: una moneda y su cambio (bolivianos por unidad). */
export interface Lado { codigo: string; nombre: string; simbolo: string; decimales: number; tc: number }
export interface Vista { principal: Lado; secundaria: Lado | null }

export const LADO_BOB: Lado = { codigo: 'BOB', nombre: 'bolivianos', simbolo: 'Bs', decimales: 2, tc: 1 };

let vistaUsuario: Vista = { principal: LADO_BOB, secundaria: null };
let vista: Vista = vistaUsuario;
const oyentes = new Set<() => void>();
const avisar = () => oyentes.forEach((f) => f());

/** Lo que eligió la persona para el resto de la app (bibliotecas, comunidad…). Avisa a quien esté mirando. */
export function fijarVistaUsuario(v: Vista) {
  vistaUsuario = v;
  vista = v;
  avisar();
}

/** Al abrir un proyecto. SIN avisar: se llama mientras se dibuja el proyecto, que ya vuelve a dibujar a sus hijos. */
export function fijarVistaProyecto(v: Vista) {
  if (mismaVista(vista, v)) return;
  vista = v;
}

/** Al salir del proyecto. */
export function restaurarVistaUsuario() {
  if (vista === vistaUsuario) return;
  vista = vistaUsuario;
  avisar();
}

function mismaLado(a: Lado | null, b: Lado | null) {
  return a === b || (a != null && b != null && a.codigo === b.codigo && a.tc === b.tc);
}
const mismaVista = (a: Vista, b: Vista) => mismaLado(a.principal, b.principal) && mismaLado(a.secundaria, b.secundaria);

export function useVistaMoneda(): Vista {
  return useSyncExternalStore((f) => { oyentes.add(f); return () => { oyentes.delete(f); }; }, () => vista);
}

export const vistaActual = () => vista;

export function ladoDe(def: MonedaDef | undefined, tcTexto: string | null | undefined): Lado | null {
  const tc = Number(tcTexto);
  if (!def || !Number.isFinite(tc) || tc <= 0) return null;
  return { codigo: def.codigo, nombre: def.nombre.toLowerCase(), simbolo: def.simbolo, decimales: def.decimales, tc };
}

/** La vista de la persona a partir de sus preferencias. Si falta el cambio de una moneda, se cae a bolivianos en lugar de inventar uno. */
export function vistaDePreferencia(pref: PreferenciaMoneda, defs: MonedaDef[], cambios: Record<string, string | null | undefined>): Vista {
  const lado = (codigo: string | null): Lado | null => {
    if (!codigo || codigo === 'BOB') return codigo ? LADO_BOB : null;
    return ladoDe(defs.find((d) => d.codigo === codigo), cambios[codigo]);
  };
  const principal = lado(pref.moneda) ?? LADO_BOB;
  const secundaria = pref.ver_ambas ? lado(pref.secundaria) : null;
  return { principal, secundaria: secundaria && secundaria.codigo !== principal.codigo ? secundaria : null };
}

/** La vista de un proyecto. Si al proyecto se le puso otra moneda, manda la suya, con su cambio congelado (y, si la persona pidió ver dos,
 *  la segunda es el boliviano). Si está en bolivianos (lo normal), se ve como la persona eligió en «Monedas», con su cambio de hoy. */
export function vistaDeProyecto(moneda: string, tcValor: string | null, defs: MonedaDef[], usuario: Vista): Vista {
  if (moneda === 'BOB') return usuario;
  const propia = ladoDe(defs.find((d) => d.codigo === moneda), tcValor);
  if (!propia) return { principal: LADO_BOB, secundaria: null }; // sin cambio guardado no se inventa uno
  return { principal: propia, secundaria: usuario.secundaria ? LADO_BOB : null };
}

// ---------------------------------------------------------------------------------------------- formato
const numero = (n: number, decimales: number) => n.toLocaleString('es-BO', { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
const aNumero = (v: string | number): number => (typeof v === 'number' ? v : Number(v.replace(/,/g, '')));

/** El número en la moneda principal, sin símbolo (es lo que reemplaza a las `bs()` sueltas). `vacio`: qué mostrar si no hay valor. */
export function monto(v: string | number | null | undefined, vacio = '—'): string {
  if (v == null || v === '') return vacio;
  const n = aNumero(v);
  if (!Number.isFinite(n)) return vacio;
  const p = vista.principal;
  return numero(n / p.tc, p.decimales);
}

/** Con símbolo: «Bs 1.000,00», «US$ 83,96» o, si se ven las dos, «US$ 83,96 · Bs 1.000,00». */
export function importe(v: string | number | null | undefined, vacio = '—'): string {
  if (v == null || v === '') return vacio;
  const n = aNumero(v);
  if (!Number.isFinite(n)) return vacio;
  const { principal: p, secundaria: s } = vista;
  const base = `${p.simbolo} ${numero(n / p.tc, p.decimales)}`;
  return s ? `${base} · ${s.simbolo} ${numero(n / s.tc, s.decimales)}` : base;
}

/** Solo la segunda moneda (cuando se ven las dos), para ponerla chica al lado de la principal. */
export function montoSecundario(v: string | number | null | undefined): string | null {
  const s = vista.secundaria;
  if (!s || v == null || v === '') return null;
  const n = aNumero(v);
  return Number.isFinite(n) ? `${s.simbolo} ${numero(n / s.tc, s.decimales)}` : null;
}

/** Un monto de la lista de proyectos, con símbolo: cada proyecto con la misma regla que al abrirlo (`vistaDeProyecto`). */
export function importeEn(v: string | number | null | undefined, codigo: string | undefined, tcTexto: string | null | undefined, defs: MonedaDef[], vacio = '—'): string {
  if (v == null || v === '') return vacio;
  const n = aNumero(v);
  if (!Number.isFinite(n)) return vacio;
  const { principal: p, secundaria: s } = vistaDeProyecto(codigo || 'BOB', tcTexto ?? null, defs, vistaUsuario);
  const base = `${p.simbolo} ${numero(n / p.tc, p.decimales)}`;
  return s ? `${base} · ${s.simbolo} ${numero(n / s.tc, s.decimales)}` : base;
}

export const simbolo = () => vista.principal.simbolo;
export const nombreMoneda = () => vista.principal.nombre;

/** Moneda en la que se interpreta lo que la persona escribe en un precio: nada (= bolivianos) o el código de la moneda principal.
 *  Solo se manda en las pantallas del PROYECTO, que es donde el servidor sabe convertirla. */
export const monedaDeEntrada = (): string | undefined => (vista.principal.codigo === 'BOB' ? undefined : vista.principal.codigo);

/** Un monto que la persona escribió en la moneda de la pantalla -> bolivianos (para parámetros de cálculo que no se guardan como precio). */
export const aBolivianos = (n: number): number => n * vista.principal.tc;

/** Un precio de bolivianos al texto que se edita en la moneda principal: hasta 4 decimales, sin ceros de más, con coma. */
export function textoEditable(bob: string | null): string {
  if (bob == null) return '';
  const p = vista.principal;
  if (p.codigo === 'BOB') return bob.replace('.', ',');
  const n = Number(bob) / p.tc;
  if (!Number.isFinite(n)) return '';
  return n.toFixed(4).replace(/\.?0+$/, '').replace('.', ',');
}
