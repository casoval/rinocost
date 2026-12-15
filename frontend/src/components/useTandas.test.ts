import { describe, expect, it } from 'vitest';
import { filasParaLosNuevos } from './useTandas';

const modulo = (id: number, items: number[]) => ({ id, items: items.map((i) => ({ id: i })) });
const rango = (n: number) => Array.from({ length: n }, (_, i) => i + 1);

describe('filasParaLosNuevos', () => {
  it('alcanza hasta el ítem recién agregado al final de un módulo', () => {
    const r = filasParaLosNuevos([modulo(1, rango(200)), modulo(2, [500])] as never, new Set([...rango(199), 500]));
    expect([...r]).toEqual([[1, 200]]);
  });
  it('no abre nada en una carga masiva ni cuando no hay ítems nuevos', () => {
    expect(filasParaLosNuevos([modulo(1, rango(200))] as never, new Set()).size).toBe(0);
    expect(filasParaLosNuevos([modulo(1, [1, 2])] as never, new Set([1, 2])).size).toBe(0);
  });
});
