/** Colores de una celda según las reglas de su columna. Solo presentación: no cambia ningún valor.
 *  Debe decidir igual que la condición que se escribe en Excel (exportadores/excel.py). */
import { esErrorCalculo, esTextoCalculado, type ColorRegla, type ColumnaOut, type OpRegla, type ValorCalculado, type ValorExtra } from './types';

export const COLORES: ColorRegla[] = ['rojo', 'naranja', 'amarillo', 'verde', 'azul', 'gris'];
export const MAX_REGLAS = 5;
export const NOMBRE_OP: Record<OpRegla, string> = {
  mayor: 'es mayor que', menor: 'es menor que', igual: 'es igual a', entre: 'está entre', contiene: 'contiene', vacio: 'está vacía', no_vacio: 'no está vacía',
};

export function operadoresDe(c: Pick<ColumnaOut, 'tipo'>): OpRegla[] {
  if (c.tipo === 'casilla') return ['igual'];
  if (c.tipo === 'texto' || c.tipo === 'texto_largo' || c.tipo === 'lista' || c.tipo === 'enlace' || c.tipo === 'multiple') return ['igual', 'contiene', 'vacio', 'no_vacio'];
  const numero: OpRegla[] = ['mayor', 'menor', 'igual', 'entre', 'vacio', 'no_vacio'];
  return c.tipo === 'formula' ? [...numero, 'contiene'] : numero;
}

export type ValorCelda = ValorExtra | ValorCalculado | undefined;

/** El valor como texto plano; '' si está vacío. Los errores de cálculo devuelven su código. */
export function textoDe(v: ValorCelda): string {
  if (v === undefined || v === null) return '';
  if (typeof v === 'boolean') return v ? 'Sí' : 'No';
  if (typeof v === 'string') return v;
  if (esErrorCalculo(v)) return v.error;
  return esTextoCalculado(v) ? v.texto : '';
}

export function colorDe(c: ColumnaOut, v: ValorCelda): ColorRegla | null {
  const texto = textoDe(v);
  const t = texto.toLocaleLowerCase('es');
  // Un número: valor de columna numérica, o resultado numérico de una fórmula (un {texto} no lo es).
  const numerico = c.tipo === 'numero' || c.tipo === 'moneda' || c.tipo === 'porcentaje' || c.tipo === 'formula';
  const n = numerico && typeof v === 'string' && v !== '' ? Number(v) : NaN;
  for (const r of c.config.reglas ?? []) {
    const x = r.valor ?? '';
    let cumple = false;
    if (r.op === 'vacio') cumple = texto === '';
    else if (r.op === 'no_vacio') cumple = texto !== '';
    else if (c.tipo === 'casilla') cumple = (v === true) === (x === 'si');
    else if (texto === '') cumple = false;
    else if (r.op === 'contiene') cumple = t.includes(x.toLocaleLowerCase('es'));
    else if (c.tipo === 'fecha') {
      // AAAA-MM-DD se compara como texto
      cumple = r.op === 'mayor' ? texto > x : r.op === 'menor' ? texto < x : r.op === 'igual' ? texto === x : texto >= x && texto <= (r.valor2 ?? '');
    } else if (numerico && !Number.isNaN(n) && x.trim() !== '' && !Number.isNaN(Number(x.replace(',', '.')))) {
      const a = Number(x.replace(',', '.'));
      const b = Number((r.valor2 ?? '').replace(',', '.'));
      cumple = r.op === 'mayor' ? n > a : r.op === 'menor' ? n < a : r.op === 'igual' ? n === a : n >= a && n <= b;
    } else if (r.op === 'igual') cumple = t === x.toLocaleLowerCase('es');
    if (cumple) return r.color;
  }
  return null;
}
