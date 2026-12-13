import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buscarPaises, GRUPOS, nombrePais, PAISES, paisPorCodigo, urlBandera } from './paises';

describe('lista de países', () => {
  it('cada país tiene su bandera en public/banderas', () => {
    const faltan = PAISES.filter((p) => !existsSync(resolve(__dirname, '../public/banderas', `${p.codigo.toLowerCase()}.webp`))).map((p) => p.codigo);
    expect(faltan).toEqual([]);
  });

  it('los grupos cubren todos los países, sin repetir ninguno', () => {
    const codigos = GRUPOS.flatMap((g) => g.paises.map((p) => p.codigo));
    expect(new Set(codigos).size).toBe(codigos.length);
    expect([...codigos].sort()).toEqual(PAISES.map((p) => p.codigo).sort());
  });

  it('Bolivia va primera y los nombres salen en español', () => {
    expect(GRUPOS[0]!.titulo).toBe('Frecuentes');
    expect(GRUPOS[0]!.paises[0]!.codigo).toBe('BO');
    expect(nombrePais('BO')).toBe('Bolivia');
    expect(nombrePais('ES')).toBe('España');
    expect(nombrePais('DE')).toBe('Alemania');
    expect(paisPorCodigo('bo')?.prefijo).toBe('+591');
    expect(paisPorCodigo('US')?.prefijo).toBe('+1');
    expect(paisPorCodigo('xx')).toBeUndefined();
  });

  it('América y el resto del mundo están ordenados por nombre', () => {
    for (const g of GRUPOS.slice(1)) {
      const nombres = g.paises.map((p) => p.nombre);
      expect(nombres).toEqual([...nombres].sort((a, b) => a.localeCompare(b, 'es')));
    }
    expect(GRUPOS[1]!.paises.map((p) => p.codigo)).toContain('CR');
    expect(GRUPOS[2]!.paises.map((p) => p.codigo)).toContain('JP');
  });

  it('la bandera es un archivo estático local', () => {
    expect(urlBandera('BO')).toBe('/banderas/bo.webp');
  });
});

describe('búsqueda de países', () => {
  it('sin texto devuelve todos', () => {
    expect(buscarPaises('')).toHaveLength(PAISES.length);
    expect(buscarPaises('   ')).toHaveLength(PAISES.length);
  });

  it('por nombre, sin importar mayúsculas ni tildes', () => {
    expect(buscarPaises('boli')[0]!.codigo).toBe('BO');
    expect(buscarPaises('PERU')[0]!.codigo).toBe('PE');
    expect(buscarPaises('perú')[0]!.codigo).toBe('PE');
    expect(buscarPaises('Estados')[0]!.codigo).toBe('US');
  });

  it('los que empiezan con el texto salen antes que los que solo lo contienen', () => {
    const r = buscarPaises('guinea').map((p) => p.codigo);
    expect(r.slice(0, 1)).toEqual(['GN']);   // «Guinea» antes que «Papúa Nueva Guinea»
    expect(r).toContain('PG');
  });

  it('por código de país y por prefijo telefónico', () => {
    expect(buscarPaises('bo')[0]!.codigo).toBe('BO');
    expect(buscarPaises('591')[0]!.codigo).toBe('BO');
    expect(buscarPaises('+591')[0]!.codigo).toBe('BO');
    expect(buscarPaises('+34')[0]!.codigo).toBe('ES');
    expect(buscarPaises('+1').map((p) => p.codigo)).toEqual(expect.arrayContaining(['US', 'CA']));
  });

  it('sin coincidencias devuelve vacío', () => {
    expect(buscarPaises('zzzzzz')).toEqual([]);
  });
});
