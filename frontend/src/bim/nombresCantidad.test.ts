import { describe, expect, it } from 'vitest';
import { nombreCantidad, textoCantidad, textoUnidad } from './nombresCantidad';

describe('nombres de cantidades del IFC', () => {
  it('traduce los habituales y deja intacto lo desconocido (no se pierde el nombre del modelo)', () => {
    expect(nombreCantidad('NetSideArea')).toBe('Área lateral neta');
    expect(nombreCantidad('GrossVolume')).toBe('Volumen bruto');
    expect(nombreCantidad('MiCantidadPropia')).toBe('MiCantidadPropia');
  });
  it('escribe las unidades con su exponente', () => {
    expect([textoUnidad('m2'), textoUnidad('m3'), textoUnidad('kg'), textoUnidad('u'), textoUnidad('xyz')]).toEqual(['m²', 'm³', 'kg', 'u', 'xyz']);
  });
  it('junta número y unidad', () => {
    expect(textoCantidad(3, 'm3')).toMatch(/^3 m³$/);
    expect(textoCantidad(0.00004, 'm')).toMatch(/^0 m$/); // más de 4 decimales no se muestran (el servidor guarda 4)
  });
});
