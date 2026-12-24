import { existsSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { ColumnaOut, VistaColumna } from './types';
import { agrupar, ANCHO_MAX, ANCHO_MIN, ANCHO_MIN_PROPIA, acotarAncho, moverJunto, ponerAncho,
  alternarVisible, CATALOGO, COMPOSICION_B2, COMPOSICION_B2_PARCIAL, columnasEnOrden, FIJAS, hayColumnasExtra, llevaTotal, moverVisible, mostrarIds, mostrarTodas, pegadas, repartoDelRotulo, soloVisibles, vistaCompleta,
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
    expect(r).toHaveLength(33 + 2);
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
    const servidor = [...lista(py, 'FIJAS'), ...lista(py, 'COSTOS_UNIDAD'), ...lista(py, 'COSTOS_PARCIALES'), ...lista(py, 'ANALISIS'), ...lista(py, 'OBRA')];
    expect(servidor.length).toBeGreaterThan(10);
    expect(CATALOGO.map((c) => c.id)).toEqual(servidor);
  });
  it.skipIf(!hay)('la descripción es la única que no se puede ocultar, en los dos lados', () => {
    const py = readFileSync(ruta, 'utf-8');
    expect(py).toMatch(/SIEMPRE_VISIBLES = frozenset\(\{"descripcion"\}\)/);
    expect(CATALOGO.filter((c) => !c.ocultable).map((c) => c.id)).toEqual(['descripcion']);
  });
});

describe('atajos de grupo', () => {
  it('mostrarIds muestra solo esas y no cambia el orden', () => {
    const base = vistaCompleta(undefined, []);
    const r = mostrarIds(base, COMPOSICION_B2);
    expect(ids(r)).toEqual(ids(base));
    expect(r.filter((e) => e.visible).map((e) => e.id)).toEqual([...FIJAS.filter((i) => base.find((e) => e.id === i)?.visible), ...COMPOSICION_B2].sort((a, b) => ids(base).indexOf(a) - ids(base).indexOf(b)));
  });
  it('la composición de la hoja B-2 son seis columnas que existen, por unidad y parciales', () => {
    expect(COMPOSICION_B2).toHaveLength(6);
    expect(COMPOSICION_B2_PARCIAL).toHaveLength(6);
    for (const i of [...COMPOSICION_B2, ...COMPOSICION_B2_PARCIAL]) expect(CATALOGO.map((c) => c.id), i).toContain(i);
    expect(COMPOSICION_B2.every((i) => !CATALOGO.find((c) => c.id === i)!.costo!.parcial)).toBe(true);
    expect(COMPOSICION_B2_PARCIAL.every((i) => CATALOGO.find((c) => c.id === i)!.costo!.parcial)).toBe(true);
  });
  it('solo las parciales llevan total (sumar costos por unidad no tendría sentido)', () => {
    const t = soloVisibles(columnasEnOrden(mostrarIds(vistaCompleta(undefined, []), [...COMPOSICION_B2, ...COMPOSICION_B2_PARCIAL]), []));
    expect(t.filter(llevaTotal).map((c) => c.id)).toEqual(COMPOSICION_B2_PARCIAL);
  });
});

describe('los títulos de costos coinciden con los del servidor (también salen en el encabezado del Excel)', () => {
  const ruta = new URL('../../backend/app/services/vista_columnas.py', import.meta.url);
  it.skipIf(!existsSync(ruta))('mismos rótulos', () => {
    const py = readFileSync(ruta, 'utf-8');
    const bloque = py.match(/TITULOS_COSTOS = \{([^}]*)\}/)?.[1] ?? '';
    const servidor = Object.fromEntries([...bloque.matchAll(/"([^"]+)":\s*"([^"]+)"/g)].map((m) => [m[1], m[2]]));
    expect(Object.keys(servidor).length).toBeGreaterThan(10);
    const pantalla = Object.fromEntries(CATALOGO.filter((c) => c.costo).map((c) => [c.id, c.titulo]));
    expect(pantalla).toEqual(servidor);
  });
});

describe('ancho y arrastre de columnas', () => {
  const v = () => vistaCompleta([], []);
  it('acota el ancho y null vuelve al automático', () => {
    expect(ponerAncho(v(), 'precio', 5).find((e) => e.id === 'precio')!.ancho).toBe(ANCHO_MIN);
    expect(acotarAncho('x:a', 5)).toBe(ANCHO_MIN_PROPIA);
    expect(acotarAncho('n', 9999)).toBe(ANCHO_MAX);
    expect(ponerAncho(v(), 'precio', null).find((e) => e.id === 'precio')!.ancho).toBeNull();
  });
  it('conserva el ancho guardado al completar la vista', () => {
    expect(vistaCompleta([{ id: 'precio', visible: true, ancho: 150 }], []).find((e) => e.id === 'precio')!.ancho).toBe(150);
  });
  it('suelta antes o después del destino y no cambia nada si ya está ahí', () => {
    const base = v();
    expect(moverJunto(base, 'total', 'unidad', true).slice(0, 4).map((e) => e.id)).toEqual(['n', 'descripcion', 'total', 'unidad']);
    expect(moverJunto(base, 'n', 'unidad', false).slice(0, 3).map((e) => e.id)).toEqual(['descripcion', 'unidad', 'n']);
    expect(moverJunto(base, 'n', 'descripcion', true)).toBe(base);
    expect(moverJunto(base, 'n', 'n', true)).toBe(base);
  });
});

describe('incidencia y menú agrupado', () => {
  const todas = () => columnasEnOrden([], []);
  it('agrupa, y busca sin importar tildes', () => {
    expect(agrupar(todas()).map((g) => g.id)).toEqual(['presupuesto', 'analisis', 'obra', 'costo_unitario', 'costo_parcial']);
    expect(agrupar(todas(), 'numero')).toEqual([]);
    expect(agrupar(todas(), 'INCIDENCIA').flatMap((g) => g.columnas.map((c) => c.id))).toEqual(['inc_modulo', 'inc_proyecto']);
    expect(agrupar(todas(), 'descripcion')[0].columnas[0].id).toBe('descripcion');
  });
});
