import { describe, expect, it } from 'vitest';
import { antiguedadPrecios, fechaLocal, mesesDesde } from './formatoComunidad';

const hoy = new Date(2026, 11, 11); // 11 dic 2026

describe('formatoComunidad', () => {
  it('lee la fecha sin corrimiento de zona horaria', () => {
    const f = fechaLocal('2026-11-20');
    expect([f.getFullYear(), f.getMonth(), f.getDate()]).toEqual([2026, 10, 20]);
  });
  it('cuenta meses completos', () => {
    expect(mesesDesde('2026-12-01', hoy)).toBe(0);
    expect(mesesDesde('2026-11-12', hoy)).toBe(0);   // aún no cumple el mes
    expect(mesesDesde('2026-11-11', hoy)).toBe(1);
    expect(mesesDesde('2025-12-11', hoy)).toBe(12);
    expect(mesesDesde('2027-05-01', hoy)).toBe(0);   // futura
  });
  it('avisa que los precios son viejos desde los seis meses', () => {
    const p = (fecha: string | null) => ({ ciudad: null, moneda: null, fecha });
    expect(antiguedadPrecios(p(null), hoy)).toBeNull();
    expect(antiguedadPrecios(p('2026-12-05'), hoy)).toEqual({ texto: 'este mes', viejo: false });
    expect(antiguedadPrecios(p('2026-07-11'), hoy)).toEqual({ texto: 'hace 5 meses', viejo: false });
    expect(antiguedadPrecios(p('2026-06-11'), hoy)).toEqual({ texto: 'hace 6 meses', viejo: true });
    expect(antiguedadPrecios(p('2024-12-01'), hoy)).toEqual({ texto: 'hace 2 años', viejo: true });
  });
});
