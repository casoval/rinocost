import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { PlanOferta } from '../tiposAdmin';
import { ComplementoIa, creditosPorBs, separarPlanes } from './ComplementoIa';

const plan = (p: Partial<PlanOferta> & { id: number; nombre: string }): PlanOferta => ({
  codigo: p.nombre.toLowerCase().replace(' ', '_'), descripcion: null, precio_mensual: 0, moneda: 'BOB', max_proyectos: null, max_bibliotecas: null, max_plantillas: null, max_usuarios: null,
  funciones: {}, es_actual: false, opciones: [], tipo: 'base', creditos_mensuales: 0, ...p,
});
const opcion = (meses: number, total: number, lista = total) => ({ meses, lista, descuento_duracion: lista - total, descuento_promocion: 0, total, ahorro: lista - total, promocion: null });
const ia = [
  plan({ id: 10, nombre: 'IA Inicial', tipo: 'ia', precio_mensual: 50, creditos_mensuales: 55, opciones: [opcion(1, 50), opcion(3, 142.5, 150)] }),
  plan({ id: 11, nombre: 'IA Plus', tipo: 'ia', precio_mensual: 100, creditos_mensuales: 115, es_actual: true, opciones: [opcion(1, 100)] }),
  plan({ id: 12, nombre: 'IA Total', tipo: 'ia', precio_mensual: 200, creditos_mensuales: 240, opciones: [opcion(1, 200)] }),
];
const html = (planes: PlanOferta[], meses = 1) => renderToStaticMarkup(<ComplementoIa planes={planes} meses={meses} onElegir={() => undefined} />);

describe('separarPlanes', () => {
  it('aparta los complementos de IA de los planes de la cuenta', () => {
    const base = plan({ id: 1, nombre: 'Independiente', precio_mensual: 30 });
    const r = separarPlanes([base, ...ia]);
    expect(r.base.map((p) => p.nombre)).toEqual(['Independiente']);
    expect(r.complementos.map((p) => p.nombre)).toEqual(['IA Inicial', 'IA Plus', 'IA Total']);
  });
  it('un plan sin «tipo» (respuesta de un servidor anterior) se trata como plan de la cuenta', () => {
    const viejo = { ...plan({ id: 2, nombre: 'Viejo' }), tipo: undefined } as unknown as PlanOferta;
    expect(separarPlanes([viejo]).base).toHaveLength(1);
  });
});

describe('creditosPorBs', () => {
  it('los complementos grandes rinden más créditos por boliviano', () => {
    expect(creditosPorBs(ia[0])).toBeCloseTo(1.1, 6);
    expect(creditosPorBs(ia[2])).toBeCloseTo(1.2, 6);
  });
  it('con precio 0 no divide por cero', () => {
    expect(creditosPorBs({ precio_mensual: 0, creditos_mensuales: 10 })).toBe(0);
  });
});

describe('ComplementoIa', () => {
  it('muestra los tres complementos con sus créditos mensuales', () => {
    const h = html(ia);
    for (const n of ['IA Inicial', 'IA Plus', 'IA Total']) expect(h).toContain(n);
    for (const c of ['55 créditos', '115 créditos', '240 créditos']) expect(h).toContain(c);
  });
  it('marca el complemento actual y ofrece renovarlo; los demás se eligen', () => {
    const h = html(ia);
    expect(h).toContain('Tu complemento');
    expect(h).toContain('>Renovar<');
    expect(h.match(/Elegir este complemento/g)).toHaveLength(2);
  });
  it('aclara que se contrata aparte y sirve con cualquier plan', () => {
    expect(html(ia)).toContain('sirve con cualquier plan');
  });
  it('con la duración elegida muestra el precio mensual de esa duración', () => {
    expect(html(ia, 3)).toMatch(/Bs 47[.,]50/);  // 142,50 ÷ 3 meses
  });
  it('sin complementos no muestra nada', () => {
    expect(html([])).toBe('');
  });
  it('no muestra el identificador de ningún modelo de Gemini', () => {
    expect(html(ia)).not.toMatch(/gemini/i);
  });
});
