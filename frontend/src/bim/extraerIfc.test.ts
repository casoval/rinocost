/**
 * El extractor del navegador debe dar lo MISMO que el lector de Python para los mismos archivos.
 * Los .esperado.json los genera Python (backend: `python -m tests.bim_fixtures`); aquí se compara lo extraído con web-ifc.
 * Para comparar, el valor crudo se pasa a SI multiplicando por el factor (el servidor lo hace con Decimal y redondea a 4
 * decimales: por eso la tolerancia de 1e-4).
 */
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import * as WebIFC from 'web-ifc';
import { abrirIfc, enLotes, MENSAJE_NO_ES_IFC, type ElementoCrudo } from './extraerIfc';

const dir = new URL('./__fixtures__/', import.meta.url);
const UNIDAD = { longitud: 'm', area: 'm2', volumen: 'm3', peso: 'kg', conteo: 'u' } as const;
const MODELOS = ['casa', 'peso_kg', 'peso_g', 'peso_sin_unidad', 'pulgadas', 'ifc2x3', 'complejo'];

interface Esperado {
  esquema: string;
  unidad_longitud: string;
  elementos: {
    global_id: string; clase: string; nombre: string | null; tipo: string | null; nivel: string | null; materiales: string[];
    cantidades: { conjunto: string; nombre: string; tipo: string; valor: number; unidad: string }[];
  }[];
}

let api: WebIFC.IfcAPI;
beforeAll(async () => {
  api = new WebIFC.IfcAPI();
  await api.Init();
});

const leer = (nombre: string) => {
  const ext = abrirIfc(api, new Uint8Array(readFileSync(new URL(`${nombre}.ifc`, dir))));
  const elementos = [...ext.elementos()];
  return { ext, elementos };
};
const esperado = (nombre: string): Esperado => JSON.parse(readFileSync(new URL(`${nombre}.esperado.json`, dir), 'utf-8'));
const porClave = <T extends { conjunto: string; nombre: string }>(xs: T[]) => [...xs].sort((a, b) => (a.conjunto + '|' + a.nombre).localeCompare(b.conjunto + '|' + b.nombre));
const vacioANull = (s: string | null) => (s === '' ? null : s);

describe.each(MODELOS)('extractor == lector de Python: %s', (nombre) => {
  it('cabecera, elementos y cantidades coinciden', () => {
    const esp = esperado(nombre);
    const { ext, elementos } = leer(nombre);
    try {
      expect(ext.cabecera).toEqual({ esquema: esp.esquema, unidad_longitud: esp.unidad_longitud });
      expect(ext.total).toBe(esp.elementos.length);
      expect(elementos.map((e) => e.global_id).sort()).toEqual(esp.elementos.map((e) => e.global_id).sort());
      const porId = new Map(elementos.map((e) => [e.global_id, e]));
      for (const e of esp.elementos) {
        const x = porId.get(e.global_id) as ElementoCrudo;
        const ctx = `${nombre}/${e.nombre}`;
        expect(x.clase, ctx).toBe(e.clase);
        expect(vacioANull(x.nombre), ctx).toBe(vacioANull(e.nombre));
        expect(x.tipo, `${ctx} tipo`).toBe(e.tipo);
        expect(x.nivel, `${ctx} nivel`).toBe(e.nivel);
        expect(x.materiales, `${ctx} materiales`).toEqual(e.materiales);
        const ours = porClave(x.cantidades);
        const theirs = porClave(e.cantidades);
        expect(ours.map((c) => [c.conjunto, c.nombre, c.tipo]), `${ctx} cantidades`).toEqual(theirs.map((c) => [c.conjunto, c.nombre, c.tipo]));
        ours.forEach((c, i) => {
          expect(UNIDAD[c.tipo], ctx).toBe(theirs[i].unidad);
          expect(Math.abs(c.valor * c.factor - theirs[i].valor), `${ctx}/${c.nombre}: ${c.valor}×${c.factor} vs ${theirs[i].valor}`).toBeLessThanOrEqual(1.5e-4);
        });
      }
    } finally {
      ext.cerrar();
    }
  });
});

describe('casos concretos', () => {
  it('manda el valor CRUDO y el factor (no convierte: eso lo hace el servidor con Decimal)', () => {
    const { ext, elementos } = leer('casa');
    const largo = elementos.find((e) => e.nombre === 'Muro 1')!.cantidades.find((c) => c.nombre === 'Length')!;
    expect(largo.valor).toBe(4000); // mm tal cual está en el archivo
    expect(largo.factor).toBe(0.001);
    ext.cerrar();
  });

  it('excluye los huecos', () => {
    const { ext, elementos } = leer('casa');
    expect(elementos.map((e) => e.clase)).not.toContain('IfcOpeningElement');
    ext.cerrar();
  });

  it('peso: kilogramo, gramo y sin unidad dan el mismo factor a kg', () => {
    const factores = ['peso_kg', 'peso_g', 'peso_sin_unidad'].map((n) => {
      const { ext, elementos } = leer(n);
      ext.cerrar();
      const p = elementos[0].cantidades.find((c) => c.tipo === 'peso')!;
      return p.valor * p.factor;
    });
    expect(factores).toEqual([5, 5, 5]);
  });

  it('cuenta las cantidades con unidad propia, y solo tras recorrer los elementos', () => {
    const { ext } = leer('complejo');
    expect(ext.unidadesPropias()).toBe(1);
    expect(ext.descartadas()).toBe(0);
    ext.cerrar();
  });

  it('un archivo que no es IFC da un error claro, no el interno de web-ifc', () => {
    for (const basura of ['esto no es un IFC', '', 'ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=NOSEQUE(;\nENDSEC;\nEND-ISO-10303-21;']) {
      expect(() => abrirIfc(api, new TextEncoder().encode(basura)), JSON.stringify(basura.slice(0, 20))).toThrow(MENSAJE_NO_ES_IFC.slice(0, 40));
    }
  });
});

describe('enLotes', () => {
  it('agrupa y deja el último lote corto', () => {
    expect([...enLotes([1, 2, 3, 4, 5], 2)]).toEqual([[1, 2], [3, 4], [5]]);
    expect([...enLotes([], 3)]).toEqual([]);
    expect([...enLotes([1, 2], 5)]).toEqual([[1, 2]]);
  });
  it('rechaza tamaños inválidos', () => {
    expect(() => [...enLotes([1], 0)]).toThrow();
  });
});
