import { describe, expect, it } from 'vitest';
import { debeRecargar, esErrorDeCarga } from './recargaTrasDespliegue';

describe('esErrorDeCarga', () => {
  it('reconoce los mensajes de Chrome, Firefox y Safari', () => {
    expect(esErrorDeCarga(new TypeError('Failed to fetch dynamically imported module: https://x/assets/A-1.js'))).toBe(true);
    expect(esErrorDeCarga(new TypeError('error loading dynamically imported module: https://x/assets/A-1.js'))).toBe(true);
    expect(esErrorDeCarga(new TypeError('Importing a module script failed.'))).toBe(true);
    expect(esErrorDeCarga(new Error('Unable to preload CSS for /assets/A-1.css'))).toBe(true);
  });
  it('no confunde otros errores', () => {
    expect(esErrorDeCarga(new Error('Network request failed'))).toBe(false);
    expect(esErrorDeCarga(new TypeError("Cannot read properties of undefined (reading 'id')"))).toBe(false);
    expect(esErrorDeCarga(undefined)).toBe(false);
  });
});

describe('debeRecargar', () => {
  it('recarga si nunca lo hizo o pasó más de un minuto', () => {
    expect(debeRecargar(1_000_000, null)).toBe(true);
    expect(debeRecargar(1_000_000, 1_000_000 - 61_000)).toBe(true);
    expect(debeRecargar(1_000_000, Number.NaN)).toBe(true);
  });
  it('no recarga dos veces seguidas (evita el bucle)', () => {
    expect(debeRecargar(1_000_000, 1_000_000 - 5_000)).toBe(false);
  });
});
