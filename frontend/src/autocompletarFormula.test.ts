import { describe, expect, it } from 'vitest';
import { sugerencias, trozoEnCursor } from './autocompletarFormula';

const catalogo = {
  columnas: [{ nombre: 'Total', ayuda: '' }, { nombre: 'Precio unitario', ayuda: '' }, { nombre: 'Descripción', ayuda: '' }],
  funciones: [
    { nombre: 'SUMA', ayuda: '', maximo: null, agregado: null },
    { nombre: 'SUMA.PROYECTO', ayuda: '', maximo: 1, agregado: 'proyecto' },
    { nombre: 'HOY', ayuda: '', maximo: 0, agregado: null },
  ],
};
const proponer = (f: string, cursor = f.length) => sugerencias(trozoEnCursor(f, cursor), catalogo).map((s) => s.insertar);

describe('autocompletar fórmulas', () => {
  it('sugiere funciones por lo escrito', () => {
    expect(proponer('1+sum')).toEqual(['SUMA(', 'SUMA.PROYECTO([']);
    expect(proponer('ho')).toEqual(['HOY()']);
    expect(proponer('s')).toEqual([]);
  });
  it('sugiere columnas dentro de un corchete, sin importar tildes', () => {
    expect(proponer('SUMA([desc')).toEqual(['[Descripción]']);
    expect(proponer('[')).toHaveLength(3);
  });
  it('reemplaza también el corchete que ya estaba cerrado', () => {
    expect(trozoEnCursor('[To]+1', 3)).toMatchObject({ ini: 0, fin: 4 });
  });
  it('no sugiere dentro de comillas, en medio de una palabra ni tras un número', () => {
    expect(proponer('"sum')).toEqual([]);
    expect(proponer('suma', 2)).toEqual([]);
    expect(proponer('2su')).toEqual([]);
  });
});
