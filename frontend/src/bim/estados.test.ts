import { describe, expect, it } from 'vitest';
import { conSigno, filtroVacio, numero, porcentaje, resumenFiltro, sinCriterios } from './estados';

describe('presentación de números', () => {
  it('muestra el signo para que se vea si el modelo trae de más o de menos', () => {
    expect(conSigno(2)).toBe('+2');
    expect(conSigno(-6)).toBe('−6');
    expect(conSigno(0)).toBe('0');
    expect(conSigno(null)).toBe('—');
    expect(porcentaje(-9.09)).toMatch(/^−9,09 %$/);
  });
  it('nunca inventa un número cuando falta', () => {
    expect(numero(null)).toBe('—');
    expect(numero(undefined)).toBe('—');
    expect(numero(0)).toBe('0');
  });
});

describe('descripción de un filtro', () => {
  it('lista lo que cubre, en español', () => {
    const f = { ...filtroVacio(), clases: ['IfcWall'], niveles: ['Planta baja', 'Planta alta'] };
    expect(resumenFiltro(f)).toBe('Clase IfcWall · Nivel Planta baja, Planta alta');
  });
  it('explica el «sin tipo» y los elementos sueltos', () => {
    expect(resumenFiltro({ ...filtroVacio(), tipos: [''] })).toBe('Tipo (sin tipo)');
    expect(resumenFiltro({ ...filtroVacio(), global_ids: ['a'] })).toBe('1 elemento elegido en el visor');
    expect(resumenFiltro({ ...filtroVacio(), global_ids: ['a', 'b', 'c'] })).toBe('3 elementos elegidos en el visor');
  });
  it('un filtro vacío no vincularía nada útil: se detecta', () => {
    expect(sinCriterios(filtroVacio())).toBe(true);
    expect(sinCriterios({ ...filtroVacio(), tipos: [''] })).toBe(false); // «sin tipo» ES un criterio
    expect(resumenFiltro(filtroVacio())).toBe('Sin criterios');
  });
});
