import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { SelectorNivel } from './SelectorNivel';
import { NIVELES, nivelDisponible, nivelGuardado, nivelUsado } from './formatoIa';

describe('nivel de la IA: automático o manual', () => {
  it('ofrece Automático (recomendado) y, aparte, los niveles manuales por su nombre', () => {
    const html = renderToStaticMarkup(<SelectorNivel valor="auto" niveles={['rapido', 'estandar', 'experto']} onCambio={() => {}} />);
    expect(html).toContain('Automático (recomendado)');
    expect(html).toContain('<optgroup label="Manual">');
    for (const n of ['Rápido', 'Medio', 'Experto']) expect(html).toContain(`>${n}</option>`);
    expect(html).not.toContain('Estándar');
  });

  it('solo ofrece lo que el administrador tiene encendido', () => {
    const html = renderToStaticMarkup(<SelectorNivel valor="auto" niveles={['rapido']} onCambio={() => {}} />);
    expect(html).toContain('>Rápido</option>');
    expect(html).not.toContain('>Medio</option>');
    expect(html).not.toContain('>Experto</option>');
  });

  it('nunca muestra el nombre de un modelo', () => {
    const html = renderToStaticMarkup(<SelectorNivel valor="estandar" niveles={['rapido', 'estandar', 'experto']} onCambio={() => {}} />);
    expect(html).not.toMatch(/gemini|flash|hydrogen|modelo/i);
    expect(html).toMatch(/<option[^>]*value="estandar"[^>]*selected|<option[^>]*selected[^>]*value="estandar"/);
  });

  it('sin niveles encendidos dice que no está disponible', () => {
    const html = renderToStaticMarkup(<SelectorNivel valor="auto" niveles={[]} onCambio={() => {}} />);
    expect(html).toContain('No disponible');
    expect(html).not.toContain('Automático');
  });

  it('automático solo necesita algún nivel encendido; uno manual, ese nivel', () => {
    expect(nivelDisponible(['experto'], 'auto')).toBe(true);
    expect(nivelDisponible([], 'auto')).toBe(false);
    expect(nivelDisponible(['rapido'], 'experto')).toBe(false);
    expect(nivelDisponible(['rapido', 'experto'], 'experto')).toBe(true);
  });

  it('dice con qué nivel se respondió y si lo eligió el sistema', () => {
    expect(nivelUsado('estandar', true)).toBe('Medio (automático)');
    expect(nivelUsado('rapido', false)).toBe('Rápido');
    expect(Object.values(NIVELES).map((n) => n.texto)).toEqual(['Rápido', 'Medio', 'Experto']);
  });

  it('sin dónde guardar la elección, arranca en automático', () => {
    expect(nivelGuardado()).toBe('auto');
  });
});
