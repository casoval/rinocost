import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

/**
 * Las hojas de estilo de las pantallas se cargan solo al abrir esa pantalla, pero valen para TODA la página desde ese momento.
 * Si una de ellas redefine una clase del menú o de los botones (p. ej. «.opcion»), el menú de arriba cambia de aspecto
 * en cuanto se abre un proyecto. Cada hoja debe usar nombres propios.
 */
const carpeta = new URL('./components/', import.meta.url);
const hojas: Record<string, string> = Object.fromEntries(
  readdirSync(carpeta).filter((n) => n.endsWith('.css')).map((n) => [n, readFileSync(new URL(n, carpeta), 'utf8')]),
);

const RESERVADAS = ['opcion', 'lateral', 'lat-seccion', 'lat-nuevo', 'lat-ajustes', 'proyecto'];

const sinComentarios = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, '');
/** ¿La hoja abre alguna regla con «.clase» (sola o como parte de un selector), y no con otra clase que solo empieza igual (.opcion-num)? */
const usaClase = (css: string, clase: string) => new RegExp(`(^|[\\s,}>+~])\\.${clase}(?![\\w-])`, 'm').test(sinComentarios(css));

describe('hojas de estilo de las pantallas', () => {
  it('encuentra las hojas', () => { expect(Object.keys(hojas).length).toBeGreaterThan(5); expect(hojas['preguntas.css']?.length).toBeGreaterThan(100); });

  it('detecta una clase reservada (control de la propia prueba)', () => {
    expect(usaClase('.opcion { color:red; }', 'opcion')).toBe(true);
    expect(usaClase('.a, .opcion:hover { color:red; }', 'opcion')).toBe(true);
    expect(usaClase('.opcion-num { color:red; }', 'opcion')).toBe(false);
    expect(usaClase('/* .opcion */ .pregunta-opcion { color:red; }', 'opcion')).toBe(false);
  });

  for (const clase of RESERVADAS) {
    it(`ninguna hoja de pantalla redefine la clase global «.${clase}»`, () => {
      const culpables = Object.entries(hojas)
        .filter(([ruta]) => !/MenuLateral|barra-inferior|cuenta/i.test(ruta))
        .filter(([, css]) => usaClase(css, clase))
        .map(([ruta]) => ruta);
      expect(culpables).toEqual([]);
    });
  }
});
