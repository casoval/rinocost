import { describe, expect, it } from 'vitest';
import { bloques, claveNueva, conSigno, creditos, esApartado, trozos } from './formatoIa';

describe('créditos', () => {
  it('muestra 4 decimales bajo 1 crédito y 2 desde ahí', () => {
    expect(creditos(0.0216)).toBe('0,0216');
    expect(creditos(12.5)).toBe('12,50');
  });
  it('pone el signo y usa el menos tipográfico', () => {
    expect(conSigno(5)).toBe('+5,00');
    expect(conSigno(-0.0052)).toBe('−0,0052');
    expect(conSigno(0)).toBe('0,0000');
  });
  it('oculta solo las reservas y liberaciones', () => {
    expect(['reserva', 'liberacion'].every(esApartado)).toBe(true);
    expect(['recarga', 'consumo', 'bono', 'ajuste', 'reembolso'].some(esApartado)).toBe(false);
  });
  it('la clave de cada recarga es distinta', () => {
    expect(claveNueva()).not.toBe(claveNueva());
  });
});

describe('texto del asistente', () => {
  it('separa la negrita', () => {
    expect(trozos('El total es **1.500,00 Bs** hoy')).toEqual([
      { t: 'El total es ', negrita: false }, { t: '1.500,00 Bs', negrita: true }, { t: ' hoy', negrita: false },
    ]);
  });
  it('arma párrafos y listas', () => {
    const b = bloques('Resumen:\n\n- uno\n- **dos**\n\n1. primero\n2. segundo\n\nFin');
    expect(b.map((x) => x.tipo)).toEqual(['p', 'ul', 'ol', 'p']);
    expect(b[1]).toMatchObject({ tipo: 'ul' });
    expect((b[1] as { items: unknown[] }).items).toHaveLength(2);
    expect((b[2] as { items: unknown[] }).items).toHaveLength(2);
  });
  it('un texto vacío no genera bloques', () => {
    expect(bloques('')).toEqual([]);
    expect(bloques('\n\n  \n')).toEqual([]);
  });
  it('no interpreta HTML: queda como texto plano dentro de un trozo', () => {
    const b = bloques('<img src=x onerror=alert(1)> y <script>mal()</script>');
    const t = (b[0] as { lineas: { t: string }[][] }).lineas[0]!.map((x) => x.t).join('');
    expect(t).toBe('<img src=x onerror=alert(1)> y <script>mal()</script>');  // React lo escapa al dibujarlo
  });
  it('un asterisco suelto no rompe nada', () => {
    expect(trozos('2 * 3 = 6 y **sin cerrar')).toEqual([{ t: '2 * 3 = 6 y **sin cerrar', negrita: false }]);
  });
});
