import { describe, expect, it } from 'vitest';
import { colorDeClase, mezclar } from './colores';
import { colorAIndice, compactarIndices, indiceAColor, MAX_ELEMENTOS_VISOR } from './indices';

describe('compactarIndices (ocultar elementos)', () => {
  // tres elementos de 1, 2 y 1 triángulos, uno detrás de otro
  const origen = Uint32Array.from([0, 1, 2, /**/ 3, 4, 5, 6, 7, 8, /**/ 9, 10, 11]);
  const rangos = [{ iStart: 0, iCount: 3 }, { iStart: 3, iCount: 6 }, { iStart: 9, iCount: 3 }];

  it('con todos visibles copia todo', () => {
    const d = new Uint32Array(origen.length);
    expect(compactarIndices(origen, d, rangos, [true, true, true])).toBe(12);
    expect([...d]).toEqual([...origen]);
  });
  it('salta los ocultos y deja los visibles pegados al principio', () => {
    const d = new Uint32Array(origen.length).fill(99);
    const n = compactarIndices(origen, d, rangos, [true, false, true]);
    expect(n).toBe(6);
    expect([...d.subarray(0, n)]).toEqual([0, 1, 2, 9, 10, 11]);
  });
  it('con todos ocultos no dibuja nada', () => {
    expect(compactarIndices(origen, new Uint32Array(12), rangos, [false, false, false])).toBe(0);
  });
  it('no necesita lista de rangos', () => {
    expect(compactarIndices(origen, new Uint32Array(12), [], [])).toBe(0);
  });
});

describe('identificador de elemento como color', () => {
  it('ida y vuelta para cualquier índice', () => {
    for (const i of [0, 1, 254, 255, 256, 65535, 65536, 1_000_000, MAX_ELEMENTOS_VISOR]) {
      const [r, g, b] = indiceAColor(i);
      expect(colorAIndice(r, g, b), `índice ${i}`).toBe(i);
    }
  });
  it('el negro es «nada» y nunca es un elemento', () => {
    expect(colorAIndice(0, 0, 0)).toBe(-1);
    expect(indiceAColor(0)).not.toEqual([0, 0, 0]);
  });
  it('dos elementos distintos nunca comparten color', () => {
    const vistos = new Set<string>();
    for (let i = 0; i < 70000; i++) vistos.add(indiceAColor(i).join(','));
    expect(vistos.size).toBe(70000);
  });
});

describe('colores', () => {
  it('el color de una clase es estable y distingue clases', () => {
    expect(colorDeClase('IfcWall')).toEqual(colorDeClase('IfcWall'));
    expect(colorDeClase('IfcWall')).not.toEqual(colorDeClase('IfcSlab'));
    for (const c of colorDeClase('IfcBeam')) { expect(c).toBeGreaterThanOrEqual(0); expect(c).toBeLessThanOrEqual(255); }
  });
  it('mezclar', () => {
    expect(mezclar([0, 0, 0], [100, 200, 50], 0)).toEqual([0, 0, 0]);
    expect(mezclar([0, 0, 0], [100, 200, 50], 1)).toEqual([100, 200, 50]);
    expect(mezclar([0, 0, 0], [100, 200, 50], 0.5)).toEqual([50, 100, 25]);
  });
});
