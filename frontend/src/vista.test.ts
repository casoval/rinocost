import { describe, expect, it } from 'vitest';
import { colorDe } from './reglas';
import { ordenar, pasa } from './vista';
import type { ColumnaOut, ConfigColumna, ItemOut, TipoColumna } from './types';

const col = (tipo: TipoColumna, config: ConfigColumna = {}): ColumnaOut => ({ id: 1, clave: 'c', titulo: 'C', tipo, orden: 1, config, en_uso: 0 });
const item = (id: number, v: unknown) => ({ id, extras: v === undefined ? {} : { c: v }, calculados: {} }) as unknown as ItemOut;
const ids = (l: ItemOut[]) => l.map((i) => i.id);

describe('filtros y orden', () => {
  const items = [item(1, '10'), item(2, undefined), item(3, '2'), item(4, '10')];
  it('ordena como número, estable y con los vacíos al final en los dos sentidos', () => {
    expect(ids(ordenar(items, col('numero'), 'asc'))).toEqual([3, 1, 4, 2]);
    expect(ids(ordenar(items, col('numero'), 'desc'))).toEqual([1, 4, 3, 2]);
    expect(ids(items)).toEqual([1, 2, 3, 4]); // no toca el original
  });
  it('rango con extremos incluidos y coma decimal', () => {
    expect(ids(items.filter((i) => pasa(i, col('numero'), { tipo: 'rango', min: '2,0', max: '10' })))).toEqual([1, 3, 4]);
  });
  it('texto sin distinguir mayúsculas; lista con vacíos', () => {
    expect(pasa(item(1, 'Ferretería'), col('texto'), { tipo: 'texto', contiene: 'FERRE' })).toBe(true);
    expect(pasa(item(1, undefined), col('lista'), { tipo: 'valores', valores: [''] })).toBe(true);
    expect(pasa(item(1, 'A'), col('lista'), { tipo: 'valores', valores: [''] })).toBe(false);
  });
});

describe('colores', () => {
  it('vale la primera regla que se cumple y un vacío no es cero', () => {
    const c = col('numero', { reglas: [{ op: 'mayor', valor: '50', color: 'rojo' }, { op: 'menor', valor: '100', color: 'verde' }] });
    expect(colorDe(c, '60')).toBe('rojo');
    expect(colorDe(c, '20')).toBe('verde');
    expect(colorDe(c, undefined)).toBeNull();
  });
  it('casilla, texto y resultado de fórmula', () => {
    expect(colorDe(col('casilla', { reglas: [{ op: 'igual', valor: 'no', color: 'gris' }] }), undefined)).toBe('gris');
    expect(colorDe(col('formula', { reglas: [{ op: 'contiene', valor: 'caro', color: 'azul' }] }), { texto: 'Muy CARO' })).toBe('azul');
    expect(colorDe(col('formula', { reglas: [{ op: 'mayor', valor: '1', color: 'azul' }] }), { error: '#DIV/0!', mensaje: '' })).toBeNull();
  });
});
