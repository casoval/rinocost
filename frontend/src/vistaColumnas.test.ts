import { existsSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { ColumnaOut, VistaColumna } from './types';
import {
  alternarVisible, CATALOGO, columnasEnOrden, FIJAS, hayColumnasExtra, intercambiar, llevaTotal, moverVisible, mostrarTodas, pegadas, repartoDelRotulo, soloVisibles, vistaCompleta,
} from './vistaColumnas';

const col = (clave: string, orden: number, config: ColumnaOut['config'] = {}): ColumnaOut =>
  ({ id: orden, clave, titulo: clave.toUpperCase(), tipo: 'numero', orden, config, en_uso: 0 });
const ids = (v: VistaColumna[]) => v.map((e) => e.id);
const v = (...pares: [string, boolean?][]): VistaColumna[] => pares.map(([id, visible]) => ({ id, visible: visible ?? true }));

describe('vistaCompleta', () => {
  it('sin vista guardada: las seis de siempre visibles, los costos ocultos y las propias al final', () => {
    const r = vistaCompleta(undefined, [col('b', 2), col('a', 1)]);
    expect(ids(r).slice(0, 6)).toEqual(FIJAS);
    expect(r.filter((e) => e.visible).map((e) => e.id)).toEqual([...FIJAS, 'x:a', 'x:b']);
    expect(ids(r).slice(-2)).toEqual(['x:a', 'x:b']);
    expect(r).toHaveLength(20 + 2);
  });

  it('descarta ids desconocidos y repetidos, y agrega lo que falta', () => {
    const r = vistaCompleta(v(['total'], ['fantasma'], ['total'], ['x:borrada'], ['n', false]), []);
    expect(ids(r).slice(0, 2)).toEqual(['total', 'n']);
    expect(new Set(ids(r)).size).toBe(ids(r).length);
    expect(r.find((e) => e.id === 'n')?.visible).toBe(false);
  });

  it('la visibilidad de una propia sale de su configuración', () => {
    const r = vistaCompleta(v(['x:a', true]), [col('a', 1, { visible: false })]);
    expect(r.find((e) => e.id === 'x:a')?.visible).toBe(false);
  });

  it('la descripción no se oculta', () => {
    expect(vistaCompleta(v(['descripcion', false]), []).find((e) => e.id === 'descripcion')?.visible).toBe(true);
    expect(alternarVisible(v(['descripcion']), 'descripcion', false)[0].visible).toBe(true);
  });
});

describe('columnasEnOrden', () => {
  it('une cada id con su definición', () => {
    const r = columnasEnOrden(undefined, [col('a', 1)]);
    const a = r.find((c) => c.id === 'x:a');
    expect(a && a.propia && a.col.titulo).toBe('A');
    expect(r.find((c) => c.id === 'mano_obra')).toMatchObject({ propia: false, visible: false });
  });
  it('hayColumnasExtra: solo con propias o de costos visibles', () => {
    expect(hayColumnasExtra(soloVisibles(columnasEnOrden(undefined, [])))).toBe(false);
    expect(hayColumnasExtra(soloVisibles(columnasEnOrden(undefined, [col('a', 1)])))).toBe(true);
    expect(hayColumnasExtra(soloVisibles(columnasEnOrden(undefined, [col('a', 1, { visible: false })])))).toBe(false);
    expect(hayColumnasExtra(soloVisibles(columnasEnOrden(alternarVisible(vistaCompleta(undefined, []), 'equipo', true), [])))).toBe(true);
  });
});

describe('moverVisible', () => {
  const base = v(['a'], ['b', false], ['c'], ['d']);
  it('salta las ocultas: un clic siempre cambia algo en pantalla', () => {
    expect(ids(moverVisible(base, 'c', 'izquierda'))).toEqual(['c', 'a', 'b', 'd']);
    expect(ids(moverVisible(base, 'a', 'derecha'))).toEqual(['b', 'c', 'a', 'd']);
  });
  it('en el borde no hace nada', () => {
    expect(moverVisible(base, 'a', 'izquierda')).toBe(base);
    expect(moverVisible(base, 'd', 'derecha')).toBe(base);
    expect(moverVisible(base, 'zzz', 'derecha')).toBe(base);
  });
  it('mueve de a una posición entre visibles', () => {
    const t = v(['a'], ['b'], ['c']);
    expect(ids(moverVisible(t, 'b', 'derecha'))).toEqual(['a', 'c', 'b']);
    expect(ids(moverVisible(t, 'b', 'izquierda'))).toEqual(['b', 'a', 'c']);
  });
  it('si solo hay ocultas al lado, no se mueve', () => {
    const t = v(['a'], ['b', false], ['c', false]);
    expect(moverVisible(t, 'a', 'derecha')).toBe(t);
  });
});

describe('intercambiar y mostrarTodas', () => {
  it('cambia de lugar con la de al lado, ocultas incluidas', () => {
    const t = v(['a'], ['b', false], ['c']);
    expect(ids(intercambiar(t, 'a', 'abajo'))).toEqual(['b', 'a', 'c']);
    expect(ids(intercambiar(t, 'c', 'arriba'))).toEqual(['a', 'c', 'b']);
    expect(intercambiar(t, 'a', 'arriba')).toBe(t);
    expect(intercambiar(t, 'c', 'abajo')).toBe(t);
  });
  it('mostrarTodas no deja ninguna oculta', () => {
    expect(mostrarTodas(v(['a', false], ['b'])).every((e) => e.visible)).toBe(true);
  });
});

describe('pegadas (columnas inmovilizadas)', () => {
  const pegar = (orden: string[]) => pegadas(soloVisibles(columnasEnOrden(v(...orden.map((i): [string] => [i])), [])));
  it('N° y Descripción al inicio: N° en 0 y Descripción tras los 64 px de N°', () => {
    const r = pegar(['n', 'descripcion', 'unidad']);
    expect([r.izquierda.get('n'), r.izquierda.get('descripcion'), r.ultima]).toEqual([0, 64, 'descripcion']);
  });
  it('sin N° visible, la Descripción va en 0', () => {
    const r = pegadas(soloVisibles(columnasEnOrden(v(['n', false], ['descripcion'], ['unidad']), [])));
    expect([r.izquierda.get('descripcion'), r.ultima]).toEqual([0, 'descripcion']);
  });
  it('si otra columna abre la tabla, no se inmoviliza nada', () => {
    const r = pegar(['unidad', 'n', 'descripcion']);
    expect(r.izquierda.size).toBe(0);
    expect(r.ultima).toBeNull();
  });
  it('N° después de la Descripción no se inmoviliza (el ancho de la descripción es variable)', () => {
    const r = pegar(['descripcion', 'n']);
    expect([...r.izquierda.keys()]).toEqual(['descripcion']);
  });
});

describe('rótulo del módulo y totales', () => {
  const visibles = (vista: VistaColumna[], cols: ColumnaOut[] = []) => soloVisibles(columnasEnOrden(vista, cols));
  const forma = (r: ReturnType<typeof repartoDelRotulo>) => [r.antes.length, r.span, r.despues.length];

  it('sin columnas con total, el rótulo ocupa toda la fila', () => {
    expect(forma(repartoDelRotulo(visibles(vistaCompleta(undefined, []))))).toEqual([0, 6, 0]);
  });
  it('llega hasta la primera columna con total y las demás quedan a la derecha', () => {
    const cols = [col('a', 1, { total: 'suma' }), col('b', 2)];
    const r = repartoDelRotulo(visibles(vistaCompleta(undefined, cols), cols));
    expect(forma(r)).toEqual([0, 6, 2]);
    const parcial = repartoDelRotulo(visibles(alternarVisible(vistaCompleta(undefined, []), 'parcial_materiales', true)));
    expect(forma(parcial)).toEqual([0, 6, 1]);
  });
  it('con una columna con total ANTES de la descripción, esa conserva su celda y el rótulo empieza en la descripción', () => {
    const t = visibles(v(['parcial_directo'], ['descripcion'], ['unidad']));
    const r = repartoDelRotulo(t);
    expect(r.antes.map((c) => c.id)).toEqual(['parcial_directo']);
    expect(r.span).toBe(t.length - 1); // desde la descripción hasta el final: no hay más columnas con total
    expect(r.despues).toHaveLength(0);
    expect(r.antes.length + r.span + r.despues.length).toBe(t.length); // ninguna columna queda sin celda
  });
  it('las celdas siempre suman las columnas que se ven', () => {
    const cols = [col('a', 1, { total: 'suma' })];
    for (const orden of [['n', 'descripcion', 'x:a'], ['x:a', 'descripcion'], ['descripcion', 'x:a', 'total'], ['total', 'x:a', 'n', 'descripcion']]) {
      const t = visibles(v(...orden.map((i): [string] => [i])), cols);
      const r = repartoDelRotulo(t);
      expect(r.antes.length + r.span + r.despues.length).toBe(t.length);
      expect(r.span).toBeGreaterThanOrEqual(1);
    }
  });
  it('los costos por unidad no llevan total (no tendría sentido sumarlos)', () => {
    expect(visibles(alternarVisible(vistaCompleta(undefined, []), 'materiales', true)).some(llevaTotal)).toBe(false);
  });
});

describe('el catálogo coincide con el del servidor', () => {
  // Los ids de las columnas integradas viven en dos lugares (services/vista_columnas.py y aquí). Si se agrega una en uno solo, el otro la ignora sin avisar.
  const ruta = new URL('../../backend/app/services/vista_columnas.py', import.meta.url);
  const hay = existsSync(ruta);
  const lista = (py: string, nombre: string) => {
    const m = py.match(new RegExp(`^${nombre}\\s*=\\s*\\(([^)]*)\\)`, 'm'));
    return m ? [...m[1].matchAll(/"([^"]+)"/g)].map((x) => x[1]) : [];
  };
  it.skipIf(!hay)('mismos ids y en el mismo orden', () => {
    const py = readFileSync(ruta, 'utf-8');
    const servidor = [...lista(py, 'FIJAS'), ...lista(py, 'COSTOS_UNIDAD'), ...lista(py, 'COSTOS_PARCIALES')];
    expect(servidor.length).toBeGreaterThan(10);
    expect(CATALOGO.map((c) => c.id)).toEqual(servidor);
  });
  it.skipIf(!hay)('la descripción es la única que no se puede ocultar, en los dos lados', () => {
    const py = readFileSync(ruta, 'utf-8');
    expect(py).toMatch(/SIEMPRE_VISIBLES = frozenset\(\{"descripcion"\}\)/);
    expect(CATALOGO.filter((c) => !c.ocultable).map((c) => c.id)).toEqual(['descripcion']);
  });
});
