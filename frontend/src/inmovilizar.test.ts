import { describe, expect, it } from 'vitest';
import { cssInmovil, leerComodidad } from './inmovilizar';

describe('inmovilizar columnas', () => {
  it('apoya cada columna sobre las anteriores', () => {
    const css = cssInmovil([60, 300, 100], 1000);
    expect(css).toContain('th:nth-child(2)');
    expect(css).toContain('left:360px');
  });
  it('no fija más del 70 % del ancho visible', () => {
    expect(cssInmovil([60, 300, 400], 600)).not.toContain('nth-child(3)');
    expect(cssInmovil([500], 600)).toBe('');
  });
  it('sin almacenamiento usa lo de siempre', () => {
    expect(leerComodidad(1)).toEqual({ hasta: null, densidad: 'normal' });
  });
});
