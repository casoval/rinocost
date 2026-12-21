import { describe, expect, it } from 'vitest';
import { colorDe } from './reglas';
import { ordenar, pasa, tipoDeFiltro } from './vista';
import { columnaFiltrable, INTEGRADAS } from './vistaColumnas';
import type { ColumnaOut, ConfigColumna, ItemOut, TipoColumna } from './types';

const col = (tipo: TipoColumna, config: ConfigColumna = {}): ColumnaOut => ({ id: 1, clave: 'c', titulo: 'C', tipo, orden: 1, config, en_uso: 0 });
const item = (id: number, v: unknown) => ({ id, extras: v === undefined ? {} : { c: v }, calculados: {} }) as unknown as ItemOut;
const ids = (l: ItemOut[]) => l.map((i) => i.id);

describe('filtros y orden', () => {
  const items = [item(1, '10'), item(2, undefined), item(3, '2'), item(4, '10')];
  it('ordena como número, estable y con los vacíos al final en los dos sentidos', () => {
    expect(ids(ordenar(items, col('numero'), 'asc'))).toEqual([3, 1, 4, 2]);
    expect(ids(ordenar(items, col('numero'), 'desc'))).toEqual([1, 4, 3, 2]);
    expect(ids(items)).toEqual([1, 2, 3, 4]); // no toca el original
  });
  it('rango con extremos incluidos y coma decimal', () => {
    expect(ids(items.filter((i) => pasa(i, col('numero'), { tipo: 'rango', min: '2,0', max: '10' })))).toEqual([1, 3, 4]);
  });
  it('texto sin distinguir mayúsculas; lista con vacíos', () => {
    expect(pasa(item(1, 'Ferretería'), col('texto'), { tipo: 'texto', contiene: 'FERRE' })).toBe(true);
    expect(pasa(item(1, undefined), col('lista'), { tipo: 'valores', valores: [''] })).toBe(true);
    expect(pasa(item(1, 'A'), col('lista'), { tipo: 'valores', valores: [''] })).toBe(false);
  });
});

describe('filtros y orden por columnas integradas', () => {
  const fila = (id: number, o: Omit<Partial<ItemOut>, 'costos_parciales'> & { costos_parciales?: Record<string, string> | null }) => ({ id, numero: id, extras: {}, calculados: {}, ...o }) as unknown as ItemOut;
  const items = [
    fila(1, { descripcion: 'Muro de ladrillo', unidad: 'm2', cantidad: '100.0000', precio_unitario: '93.63', total: '9363.00', costos_parciales: { directo: '6200.00', b2_mano_obra: '2672.36' } }),
    fila(2, { descripcion: 'Piso de cerámica', unidad: 'm2', cantidad: '50.0000', precio_unitario: '40.00', total: '2000.00', costos_parciales: { directo: '1312.50', b2_mano_obra: '1002.13' } }),
    fila(3, { descripcion: 'Instalación eléctrica', unidad: 'glb', cantidad: null, precio_unitario: null, total: null, costos_parciales: null }),
    fila(4, { descripcion: 'Pintura', unidad: 'm2', cantidad: '9.0000', precio_unitario: '10.00', total: '90.00', costos_parciales: { directo: '2380.00', b2_mano_obra: '1567.78' } }),
  ];
  const campo = (id: string) => columnaFiltrable(INTEGRADAS.get(id)!);
  const ids = (l: ItemOut[]) => l.map((i) => i.id);

  it('cada integrada tiene un tipo de filtro razonable', () => {
    expect(tipoDeFiltro(campo('descripcion'))).toBe('texto');
    expect(tipoDeFiltro(campo('unidad'))).toBe('texto');
    for (const id of ['n', 'cantidad', 'precio', 'total', 'materiales', 'parcial_b2_mano_obra', 'utilidad']) expect(tipoDeFiltro(campo(id)), id).toBe('rango');
  });
  it('filtra la descripción como una búsqueda, sin distinguir mayúsculas ni tildes de mayúsculas', () => {
    expect(ids(items.filter((i) => pasa(i, campo('descripcion'), { tipo: 'texto', contiene: 'PISO' })))).toEqual([2]);
    expect(ids(items.filter((i) => pasa(i, campo('unidad'), { tipo: 'texto', contiene: 'm2' })))).toEqual([1, 2, 4]);
  });
  it('filtra por un rango de dinero o de cantidad; sin dato no pasa', () => {
    expect(ids(items.filter((i) => pasa(i, campo('total'), { tipo: 'rango', min: '1000', max: '' })))).toEqual([1, 2]);
    expect(ids(items.filter((i) => pasa(i, campo('cantidad'), { tipo: 'rango', min: '', max: '50' })))).toEqual([2, 4]);
    expect(ids(items.filter((i) => pasa(i, campo('parcial_directo'), { tipo: 'rango', min: '2000', max: '7000' })))).toEqual([1, 4]);
  });
  it('ordena por número y no por texto, con los ítems sin dato siempre al final', () => {
    expect(ids(ordenar(items, campo('cantidad'), 'asc'))).toEqual([4, 2, 1, 3]);   // 9 < 50 < 100 (como texto «9» iría al final)
    expect(ids(ordenar(items, campo('cantidad'), 'desc'))).toEqual([1, 2, 4, 3]);
    expect(ids(ordenar(items, campo('parcial_b2_mano_obra'), 'desc'))).toEqual([1, 4, 2, 3]);
    expect(ids(ordenar(items, campo('descripcion'), 'asc'))).toEqual([3, 1, 4, 2]);
    expect(ids(ordenar(items, campo('n'), 'desc'))).toEqual([4, 3, 2, 1]);
  });
  it('las columnas virtuales no chocan con las propias: su clave empieza con @', () => {
    expect(INTEGRADAS.size).toBeGreaterThan(20);
    for (const id of INTEGRADAS.keys()) expect(campo(id).clave).toBe('@' + id);
  });
});

describe('colores', () => {
  it('vale la primera regla que se cumple y un vacío no es cero', () => {
    const c = col('numero', { reglas: [{ op: 'mayor', valor: '50', color: 'rojo' }, { op: 'menor', valor: '100', color: 'verde' }] });
    expect(colorDe(c, '60')).toBe('rojo');
    expect(colorDe(c, '20')).toBe('verde');
    expect(colorDe(c, undefined)).toBeNull();
  });
  it('casilla, texto y resultado de fórmula', () => {
    expect(colorDe(col('casilla', { reglas: [{ op: 'igual', valor: 'no', color: 'gris' }] }), undefined)).toBe('gris');
    expect(colorDe(col('formula', { reglas: [{ op: 'contiene', valor: 'caro', color: 'azul' }] }), { texto: 'Muy CARO' })).toBe('azul');
    expect(colorDe(col('formula', { reglas: [{ op: 'mayor', valor: '1', color: 'azul' }] }), { error: '#DIV/0!', mensaje: '' })).toBeNull();
  });
});
