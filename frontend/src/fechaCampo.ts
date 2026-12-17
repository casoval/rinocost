/**
 * Fechas del campo de fecha propio (`CampoFecha`). Las fechas viajan como «AAAA-MM-DD» (igual que `<input type="date">`) y se muestran y
 * escriben como «dd/mm/aaaa». Todo se calcula con año, mes y día sueltos, sin zonas horarias: no hay días que se corran por el huso.
 */

export const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
export const DIAS_CORTOS = ['Lu', 'Ma', 'Mi', 'Ju', 'Vi', 'Sá', 'Do'];
export const DIAS_LARGOS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];

export interface Dia { a: number; m: number; d: number }

const dos = (n: number) => String(n).padStart(2, '0');

export const aISO = (a: number, m: number, d: number): string => `${String(a).padStart(4, '0')}-${dos(m)}-${dos(d)}`;

export function diasDelMes(a: number, m: number): number {
  return new Date(Date.UTC(a, m, 0)).getUTCDate();
}

function esReal(a: number, m: number, d: number): boolean {
  return a >= 1000 && a <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= diasDelMes(a, m);
}

/** «AAAA-MM-DD» → año, mes y día; null si no es una fecha que exista (31 de abril, 29 de febrero de un año común…). */
export function desdeISO(iso: string): Dia | null {
  const r = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!r) return null;
  const [a, m, d] = [Number(r[1]), Number(r[2]), Number(r[3])];
  return esReal(a, m, d) ? { a, m, d } : null;
}

export function sumarDias(iso: string, n: number): string {
  const x = desdeISO(iso);
  if (!x) return iso;
  const f = new Date(Date.UTC(x.a, x.m - 1, x.d + n));
  return aISO(f.getUTCFullYear(), f.getUTCMonth() + 1, f.getUTCDate());
}

/** Suma meses conservando el día; si el mes de llegada es más corto, cae en su último día (31 de enero + 1 mes = 28 o 29 de febrero). */
export function sumarMeses(iso: string, n: number): string {
  const x = desdeISO(iso);
  if (!x) return iso;
  const total = x.a * 12 + (x.m - 1) + n;
  const a = Math.floor(total / 12);
  const m = (total % 12) + 1;
  return aISO(a, m, Math.min(x.d, diasDelMes(a, m)));
}

/** Día de la semana con el lunes como 0 y el domingo como 6 (así empieza la semana en el calendario). */
export function diaDeLaSemana(iso: string): number {
  const x = desdeISO(iso);
  if (!x) return 0;
  return (new Date(Date.UTC(x.a, x.m - 1, x.d)).getUTCDay() + 6) % 7;
}

/** Las 6 semanas (42 días) que dibuja el calendario de un mes: empiezan el lunes anterior o igual al día 1 y completan con los meses vecinos. */
export function semanasDelMes(a: number, m: number): string[][] {
  const primero = aISO(a, m, 1);
  const inicio = sumarDias(primero, -diaDeLaSemana(primero));
  return Array.from({ length: 6 }, (_, s) => Array.from({ length: 7 }, (_, d) => sumarDias(inicio, s * 7 + d)));
}

/** «AAAA-MM-DD» → «dd/mm/aaaa» (vacío si no es una fecha). */
export function aTexto(iso: string | null | undefined): string {
  const x = iso ? desdeISO(iso) : null;
  return x ? `${dos(x.d)}/${dos(x.m)}/${String(x.a).padStart(4, '0')}` : '';
}

/** «dd/mm/aaaa» (también «d/m/aaaa» y con «-» o «.») → «AAAA-MM-DD»; null si está incompleta o la fecha no existe. */
export function deTexto(texto: string): string | null {
  const r = /^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$/.exec(texto.trim());
  if (!r) return null;
  const [d, m, a] = [Number(r[1]), Number(r[2]), Number(r[3])];
  return esReal(a, m, d) ? aISO(a, m, d) : null;
}

/**
 * Da forma de «dd/mm/aaaa» a lo que se va escribiendo: pone las barras solas, acepta «/», «-», «.» o espacio como separador (y completa con un
 * cero: «5/3» → «05/03»), ignora lo que no sea número y no deja pasar de 4 cifras en el año. Una fecha pegada como «1990-03-15» se convierte.
 */
export function enmascarar(entrada: string): string {
  const iso = /^\s*(\d{4})-(\d{2})-(\d{2})\s*$/.exec(entrada);
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`;
  const partes = [''];
  for (const c of entrada) {
    const i = partes.length - 1;
    if (c >= '0' && c <= '9') {
      if (partes[i]!.length < (i === 2 ? 4 : 2)) partes[i] += c;
      else if (i < 2) partes.push(c);   // la tercera cifra del día ya es del mes, y la del mes, del año
    } else if ('/-. '.includes(c) && partes[i]!.length > 0 && i < 2) {
      if (partes[i]!.length === 1) partes[i] = '0' + partes[i];
      partes.push('');
    }
  }
  return partes.join('/');
}

/** ¿Queda antes del mínimo o después del máximo? (null si está dentro o no hay límites) */
export function fueraDeRango(iso: string, min?: string, max?: string): 'antes' | 'despues' | null {
  if (min && iso < min) return 'antes';
  if (max && iso > max) return 'despues';
  return null;
}

export function limitar(iso: string, min?: string, max?: string): string {
  if (min && iso < min) return min;
  if (max && iso > max) return max;
  return iso;
}

/** «13 de diciembre de 2026» (para lectores de pantalla). */
export function aTextoLargo(iso: string): string {
  const x = desdeISO(iso);
  return x ? `${x.d} de ${MESES[x.m - 1]} de ${x.a}` : '';
}

/** Hora «HH:MM» de 24 horas mientras se escribe: pone los dos puntos solos. */
export function enmascararHora(entrada: string): string {
  const d = entrada.replace(/\D/g, '').slice(0, 4);
  return d.length > 2 ? `${d.slice(0, 2)}:${d.slice(2)}` : d;
}

export const horaValida = (t: string): boolean => /^([01]\d|2[0-3]):[0-5]\d$/.test(t);
