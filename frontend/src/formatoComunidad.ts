import type { PreciosPublicacion } from './tiposComunidad';

/** «AAAA-MM-DD» como fecha local (sin el corrimiento de zona horaria que causa `new Date('2026-11-20')`). */
export function fechaLocal(iso: string): Date {
  const [a, m, d] = iso.split('-').map(Number);
  return new Date(a!, (m ?? 1) - 1, d ?? 1);
}

const corta = new Intl.DateTimeFormat('es-BO', { day: 'numeric', month: 'short', year: 'numeric' });
export const fechaCorta = (iso: string) => corta.format(fechaLocal(iso));

/** Meses completos entre una fecha y hoy (0 si es de este mes o futura). */
export function mesesDesde(iso: string, hoy: Date = new Date()): number {
  const f = fechaLocal(iso);
  const m = (hoy.getFullYear() - f.getFullYear()) * 12 + (hoy.getMonth() - f.getMonth()) - (hoy.getDate() < f.getDate() ? 1 : 0);
  return Math.max(0, m);
}

export const MESES_PRECIOS_VIEJOS = 6;

/** Cuánto hace que están al día los precios, en palabras, y si ya es mucho (para avisar a quien los va a usar). */
export function antiguedadPrecios(p: PreciosPublicacion, hoy: Date = new Date()): { texto: string; viejo: boolean } | null {
  if (!p.fecha) return null;
  const m = mesesDesde(p.fecha, hoy);
  const texto = m === 0 ? 'este mes' : m === 1 ? 'hace 1 mes' : m < 12 ? `hace ${m} meses` : `hace ${Math.floor(m / 12)} ${Math.floor(m / 12) === 1 ? 'año' : 'años'}`;
  return { texto, viejo: m >= MESES_PRECIOS_VIEJOS };
}

/** Ej.: «La Paz · BOB». */
/** De dónde son los precios. La moneda ya no se muestra: todos los precios están en bolivianos y cada persona los ve en la que elija. */
export const lugarMoneda = (p: PreciosPublicacion) => [p.ciudad].filter(Boolean).join(' · ');
