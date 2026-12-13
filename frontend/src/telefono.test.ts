import { describe, expect, it } from 'vitest';
import { analizarTelefono, nacionalDe, paisDelPrefijo } from './telefono';

describe('celulares', () => {
  it('un celular boliviano, con o sin prefijo', () => {
    expect(analizarTelefono('71234567', 'BO')?.e164).toBe('+59171234567');
    expect(analizarTelefono('+591 71234567', 'BO')?.e164).toBe('+59171234567');
    expect(analizarTelefono('712 34567', 'BO')?.pais).toBe('BO');
  });

  it('números de otros países', () => {
    expect(analizarTelefono('612 34 56 78', 'ES')?.e164).toBe('+34612345678');
    expect(analizarTelefono('(415) 555-2671', 'US')?.e164).toBe('+14155552671');
    expect(analizarTelefono('999 888 777', 'PE')?.e164).toBe('+51999888777');
  });

  it('si escribe el prefijo de otro país, manda el prefijo y no el selector', () => {
    const t = analizarTelefono('+34 612 34 56 78', 'BO');
    expect(t?.e164).toBe('+34612345678');
    expect(t?.pais).toBe('ES');
  });

  it('rechaza lo que no es un número', () => {
    for (const malo of ['', '   ', '123', 'abc', '7123']) expect(analizarTelefono(malo, 'BO')).toBeNull();
  });

  it('reconoce el país por el prefijo internacional', () => {
    expect(paisDelPrefijo('+59171234567')).toBe('BO');
    expect(paisDelPrefijo('+34612345678')).toBe('ES');
    expect(paisDelPrefijo('71234567')).toBeNull();
    expect(paisDelPrefijo('+')).toBeNull();
  });

  it('vuelve a mostrar un número guardado como se escribe en su país', () => {
    expect(nacionalDe('+59171234567', 'BO').replace(/\D/g, '')).toBe('71234567');
    expect(nacionalDe(null, 'BO')).toBe('');
  });
});
