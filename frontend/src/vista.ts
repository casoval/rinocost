/** Filtrar y ordenar por columnas propias o integradas (estas como «columnas virtuales», ver vistaColumnas.ts). Solo cambia lo que se VE: ni el orden guardado ni los totales. */
import { esMonto } from './columnas';
import { vistaActual } from './moneda';
import { PREFIJO_VIRTUAL, valorIntegrada } from './vistaColumnas';
import { textoDe, type ValorCelda } from './reglas';
import type { ColumnaOut, ItemOut } from './types';

export type Filtro =
  | { tipo: 'texto'; contiene: string }
  | { tipo: 'rango'; min: string; max: string }
  | { tipo: 'valores'; valores: string[] }; // valores admitidos; '' = celdas vacías

export interface Orden { clave: string; dir: 'asc' | 'desc' }
export type Filtros = Record<string, Filtro>;

export const valorDe = (it: ItemOut, c: ColumnaOut): ValorCelda =>
  c.clave.startsWith(PREFIJO_VIRTUAL) ? valorIntegrada(it, c.clave.slice(1)) : c.tipo === 'formula' ? it.calculados?.[c.clave] : it.extras?.[c.clave];

export function tipoDeFiltro(c: ColumnaOut): Filtro['tipo'] {
  if (c.tipo === 'lista' || c.tipo === 'casilla') return 'valores';
  return ['texto', 'texto_largo', 'enlace', 'multiple'].includes(c.tipo) ? 'texto' : 'rango';
}

const aNumero = (t: string) => (t.trim() === '' ? NaN : Number(t.trim().replace(',', '.')));

export function filtroActivo(f: Filtro | undefined): boolean {
  if (!f) return false;
  if (f.tipo === 'texto') return f.contiene.trim() !== '';
  if (f.tipo === 'rango') return f.min.trim() !== '' || f.max.trim() !== '';
  return true; // lista vacía de valores = no se admite ninguno
}

export function pasa(it: ItemOut, c: ColumnaOut, f: Filtro | undefined): boolean {
  if (!f || !filtroActivo(f)) return true;
  const v = valorDe(it, c);
  if (f.tipo === 'texto') return textoDe(v).toLocaleLowerCase('es').includes(f.contiene.trim().toLocaleLowerCase('es'));
  if (f.tipo === 'valores') {
    if (c.tipo === 'casilla') return f.valores.includes(v === true ? 'Sí' : 'No');
    return f.valores.includes(textoDe(v));
  }
  const texto = textoDe(v);
  if (texto === '') return false;
  if (c.tipo === 'fecha') return (!f.min || texto >= f.min) && (!f.max || texto <= f.max); // AAAA-MM-DD
  const n = typeof v === 'string' ? Number(v) : NaN;
  if (Number.isNaN(n)) return false;
  // En una columna de dinero los límites se escriben en la moneda que se ve; los valores están en bolivianos.
  const tc = esMonto(c) ? vistaActual().principal.tc : 1;
  const min = aNumero(f.min) * tc;
  const max = aNumero(f.max) * tc;
  return (Number.isNaN(min) || n >= min) && (Number.isNaN(max) || n <= max);
}

/** Orden estable; las celdas vacías (y los errores) van al final en los dos sentidos. */
export function ordenar(items: ItemOut[], c: ColumnaOut, dir: Orden['dir']): ItemOut[] {
  const signo = dir === 'asc' ? 1 : -1;
  const clave = (it: ItemOut): number | string | null => {
    const v = valorDe(it, c);
    if (c.tipo === 'casilla') return v === true ? 1 : 0;
    if (v !== null && typeof v === 'object' && 'error' in v) return null;
    const t = textoDe(v);
    if (t === '') return null;
    const numerica = c.tipo === 'numero' || c.tipo === 'moneda' || c.tipo === 'porcentaje' || c.tipo === 'formula';
    return numerica && typeof v === 'string' && !Number.isNaN(Number(v)) ? Number(v) : t;
  };
  return [...items].sort((a, b) => {
    const x = clave(a);
    const y = clave(b);
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    if (typeof x === 'number' && typeof y === 'number') return signo * (x - y);
    return signo * String(x).localeCompare(String(y), 'es', { numeric: true });
  });
}
