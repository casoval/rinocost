import { describe, expect, it } from 'vitest';
import { aFecha, hace, plural, trozos } from './formatoForo';

describe('trozos', () => {
  it('sin enlaces es un solo texto', () => {
    expect(trozos('Hola\n\nmundo')).toEqual([{ tipo: 'texto', valor: 'Hola\n\nmundo' }]);
  });
  it('separa los enlaces y deja fuera la puntuación final', () => {
    expect(trozos('Mira https://rinocost.bo/ayuda. Y también http://a.bo/x?y=1, gracias')).toEqual([
      { tipo: 'texto', valor: 'Mira ' }, { tipo: 'enlace', valor: 'https://rinocost.bo/ayuda' },
      { tipo: 'texto', valor: '. Y también ' }, { tipo: 'enlace', valor: 'http://a.bo/x?y=1' }, { tipo: 'texto', valor: ', gracias' },
    ]);
  });
  it('el paréntesis de cierre solo es de la dirección si ella lo abrió', () => {
    expect(trozos('(ver https://a.bo/x)')).toEqual([{ tipo: 'texto', valor: '(ver ' }, { tipo: 'enlace', valor: 'https://a.bo/x' }, { tipo: 'texto', valor: ')' }]);
    expect(trozos('https://es.wikipedia.org/wiki/Foo_(bar)')).toEqual([{ tipo: 'enlace', valor: 'https://es.wikipedia.org/wiki/Foo_(bar)' }]);
  });
  it('solo http y https: lo demás queda como texto', () => {
    expect(trozos('javascript:alert(1) ftp://x.bo')).toEqual([{ tipo: 'texto', valor: 'javascript:alert(1) ftp://x.bo' }]);
  });
  it('un «https://» suelto no es un enlace', () => {
    expect(trozos('escribe https:// y la dirección')).toEqual([{ tipo: 'texto', valor: 'escribe https:// y la dirección' }]);
  });
});

describe('hace', () => {
  const ahora = new Date('2026-12-12T12:00:00Z');
  it('cuenta en minutos, horas y días', () => {
    expect(hace('2026-12-12T11:59:40Z', ahora)).toBe('hace un momento');
    expect(hace('2026-12-12T11:55:00Z', ahora)).toBe('hace 5 min');
    expect(hace('2026-12-12T09:00:00Z', ahora)).toBe('hace 3 h');
    expect(hace('2026-12-11T09:00:00Z', ahora)).toBe('ayer');
    expect(hace('2026-12-09T09:00:00Z', ahora)).toBe('hace 3 días');
  });
  it('sin zona horaria se toma como UTC (así lo guarda el servidor)', () => {
    expect(aFecha('2026-12-12T11:00:00').toISOString()).toBe('2026-12-12T11:00:00.000Z');
    expect(hace('2026-12-12T11:00:00', ahora)).toBe('hace 1 h');
  });
  it('pasado un mes, la fecha', () => {
    expect(hace('2026-09-01T10:00:00Z', ahora)).toMatch(/2026/);
  });
});

describe('plural', () => {
  it('uno o varios', () => { expect(plural(1, 'respuesta', 'respuestas')).toBe('1 respuesta'); expect(plural(0, 'respuesta', 'respuestas')).toBe('0 respuestas'); });
});
