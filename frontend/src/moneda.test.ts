import { afterEach, describe, expect, it } from 'vitest';
import {
  fijarVistaProyecto, fijarVistaUsuario, importe, importeEn, LADO_BOB, ladoDe, monedaDeEntrada, monto, montoSecundario, restaurarVistaUsuario, textoEditable,
  vistaActual, vistaDePreferencia, vistaDeProyecto, type MonedaDef,
} from './moneda';

const USD: MonedaDef = { codigo: 'USD', nombre: 'Dólar estadounidense', simbolo: 'US$', decimales: 2, pais: 'EEUU', letras: 'Dólares Americanos', automatica: true };
const CLP: MonedaDef = { codigo: 'CLP', nombre: 'Peso chileno', simbolo: 'CLP$', decimales: 0, pais: 'Chile', letras: 'Pesos Chilenos', automatica: false };
const DEFS = [USD, CLP];
const usd = (tc = '12') => ladoDe(USD, tc)!;

afterEach(() => fijarVistaUsuario({ principal: LADO_BOB, secundaria: null }));

describe('en bolivianos (lo de siempre)', () => {
  it('no cambia nada: mismo formato que las bs() de antes', () => {
    expect(monto('1234.5')).toMatch(/^1[.\u00a0]?234,50$/);
    expect(importe('1234.5')).toMatch(/^Bs 1[.\u00a0]?234,50$/);
    expect(monto(null)).toBe('—');
    expect(monto(null, 'sin precio')).toBe('sin precio');
    expect(monedaDeEntrada()).toBeUndefined();
    expect(textoEditable('10.5000')).toBe('10,5000'); // idéntico a como se editaba antes
  });
});

describe('en dólares', () => {
  it('convierte dividiendo por el cambio', () => {
    fijarVistaUsuario({ principal: usd('12'), secundaria: null });
    expect(monto('120')).toBe('10,00');
    expect(importe('120')).toBe('US$ 10,00');
    expect(monedaDeEntrada()).toBe('USD');
  });
  it('vacío y valores raros no rompen', () => {
    fijarVistaUsuario({ principal: usd(), secundaria: null });
    expect(monto('')).toBe('—');
    expect(monto('abc')).toBe('—');
  });
  it('texto editable: hasta 4 decimales, sin ceros de más', () => {
    fijarVistaUsuario({ principal: usd('12'), secundaria: null });
    expect(textoEditable('126')).toBe('10,5');
    expect(textoEditable('100')).toBe('8,3333');
    expect(textoEditable('120')).toBe('10');
    expect(textoEditable(null)).toBe('');
  });
  it('ver las dos monedas', () => {
    fijarVistaUsuario({ principal: LADO_BOB, secundaria: usd('12') });
    expect(importe('120')).toMatch(/^Bs 120,00 · US\$ 10,00$/);
    expect(montoSecundario('120')).toBe('US$ 10,00');
    expect(monedaDeEntrada()).toBeUndefined(); // lo que se escribe sigue siendo en bolivianos
  });
  it('moneda sin decimales (peso chileno)', () => {
    fijarVistaUsuario({ principal: ladoDe(CLP, '0.0125')!, secundaria: null });
    expect(monto('100')).toMatch(/^8[.\u00a0]?000$/);
  });
});

describe('vista de la persona y del proyecto', () => {
  const pref = { moneda: 'USD', secundaria: 'BOB', ver_ambas: false, cambios_manuales: {} };
  it('sin cambio disponible se cae a bolivianos, no se inventa', () => {
    expect(vistaDePreferencia(pref, DEFS, {}).principal.codigo).toBe('BOB');
    expect(vistaDePreferencia(pref, DEFS, { USD: '11.91' }).principal.codigo).toBe('USD');
  });
  it('ocultar los bolivianos = otra moneda como principal y no ver ambas', () => {
    const v = vistaDePreferencia(pref, DEFS, { USD: '11.91' });
    expect(v.secundaria).toBeNull();
    expect(vistaDePreferencia({ ...pref, ver_ambas: true }, DEFS, { USD: '11.91' }).secundaria?.codigo).toBe('BOB');
  });
  it('el proyecto manda con su cambio congelado, no con el de hoy', () => {
    const persona = vistaDePreferencia(pref, DEFS, { USD: '13' });
    const v = vistaDeProyecto('USD', '11.91', DEFS, persona);
    expect(v.principal.tc).toBe(11.91);
  });
  it('proyecto en bolivianos: se ve como eligió la persona', () => {
    const soloUsd = { principal: usd('12'), secundaria: null };
    expect(vistaDeProyecto('BOB', null, DEFS, soloUsd)).toEqual(soloUsd);
    const ambas = { principal: usd('12'), secundaria: LADO_BOB };
    expect(vistaDeProyecto('BOB', null, DEFS, ambas)).toEqual(ambas);
  });
  it('nunca repite la misma moneda como segunda', () => {
    const v = vistaDeProyecto('USD', '11.91', DEFS, { principal: usd('12'), secundaria: LADO_BOB });
    expect([v.principal.codigo, v.secundaria?.codigo]).toEqual(['USD', 'BOB']);
  });
  it('la lista de proyectos sigue la misma regla', () => {
    fijarVistaUsuario({ principal: usd('12'), secundaria: LADO_BOB });
    expect(importeEn('120', 'BOB', null, DEFS)).toBe('US$ 10,00 · Bs 120,00');
    expect(importeEn('119.1', 'USD', '11.91', DEFS)).toBe('US$ 10,00 · Bs 119,10');
    fijarVistaUsuario({ principal: LADO_BOB, secundaria: null });
    expect(importeEn('120', 'BOB', null, DEFS)).toBe('Bs 120,00');
  });
  it('proyecto en moneda sin cambio guardado: bolivianos', () => {
    expect(vistaDeProyecto('USD', null, DEFS, { principal: LADO_BOB, secundaria: null }).principal.codigo).toBe('BOB');
  });
  it('abrir y salir de un proyecto', () => {
    fijarVistaUsuario({ principal: LADO_BOB, secundaria: null });
    fijarVistaProyecto({ principal: usd('12'), secundaria: null });
    expect(monto('120')).toBe('10,00');
    restaurarVistaUsuario();
    expect(vistaActual().principal.codigo).toBe('BOB');
  });
});
