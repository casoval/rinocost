import { describe, expect, it } from 'vitest';
import { aplicarCambioItem, conIncidencia } from './cambioItem';

const item = (id: number, total: string | null, semaforo: string | null) =>
  ({ id, total, semaforo, precio_unitario: total, descripcion: `i${id}`, unidad: 'm3', etiqueta: `1.${id}` });
const proyecto = {
  modulos: [{ id: 1, total: '0.30', items_con_precio: 2, items: [item(1, '0.10', 'verde'), item(2, '0.20', 'verde')] }],
  recursos: [], total: '0.30', items_con_precio: 2,
  resumen_confianza: { items: { verde: 2, sin_precio: 0 }, montos: { verde: '0.30' } },
};

describe('aplicarCambioItem', () => {
  it('rehace los totales sin errores de redondeo y conserva la numeración', () => {
    const r = aplicarCambioItem(proyecto as never, {
      parcial: true, item: { ...item(1, null, null), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.10',
    }) as unknown as typeof proyecto;
    expect(r.total).toBe('0.20');
    expect(r.items_con_precio).toBe(1);
    expect(r.modulos[0].items[0].etiqueta).toBe('1.1');
    expect(r.resumen_confianza).toEqual({ items: { verde: 1, sin_precio: 1 }, montos: { verde: '0.20' } });
  });
});

describe('aplicarCambioItem con líneas', () => {
  it('cambia varios ítems a la vez y el recurso tocado', () => {
    const base = { ...proyecto, recursos: [{ clave: 'a', precio: '1' }, { clave: 'b', precio: '2' }] };
    const cambio = (id: number) => ({ item: item(id, '1.00', 'verde') as never, antes_semaforo: 'verde', antes_total: id === 1 ? '0.10' : '0.20' });
    const r = aplicarCambioItem(base as never, { parcial: true, cambios: [cambio(1), cambio(2)], recursos: [{ clave: 'b', precio: '9' }] as never }) as unknown as typeof base;
    expect(r.total).toBe('2.00');
    expect(r.resumen_confianza.montos.verde).toBe('2.00');
    expect(r.recursos).toEqual([{ clave: 'a', precio: '1' }, { clave: 'b', precio: '9' }]);
  });
});

describe('aplicarCambioItem con costos del APU', () => {
  const conCostos = (id: number, directo: string | null) => ({ ...item(id, '1.00', 'verde'), costos_parciales: directo == null ? null : { materiales: directo, mano_obra: '0.00', equipo: '0.00', directo } });
  const base = {
    ...proyecto,
    modulos: [
      { id: 1, total: '0.30', items_con_precio: 2, items: [conCostos(1, '10.10'), conCostos(2, '20.20')], totales_costos: { materiales: '30.30', mano_obra: '0.00', equipo: '0.00', directo: '30.30' } },
      { id: 2, total: '0.00', items_con_precio: 0, items: [conCostos(3, '5.05')], totales_costos: { materiales: '5.05', mano_obra: '0.00', equipo: '0.00', directo: '5.05' } },
    ],
  };

  it('rehace los totales de costos del módulo tocado y del proyecto sin errores de redondeo', () => {
    const r = aplicarCambioItem(base as never, { parcial: true, item: { ...conCostos(1, '10.30'), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.10' }) as unknown as typeof base;
    expect(r.modulos[0].totales_costos.directo).toBe('30.50');
    expect(r.modulos[1].totales_costos.directo).toBe('5.05'); // el otro módulo no se toca
    expect((r as never as { totales_costos: Record<string, string> }).totales_costos.directo).toBe('35.55');
  });

  it('un ítem que pierde su APU deja de sumar, y sin ningún costo el total queda vacío', () => {
    const r = aplicarCambioItem(base as never, { parcial: true, item: { ...conCostos(3, null), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.00' }) as unknown as typeof base;
    expect(r.modulos[1].totales_costos).toEqual({});
    expect((r as never as { totales_costos: Record<string, string> }).totales_costos.directo).toBe('30.30');
  });

  it('suma también los indirectos (gastos generales, utilidad, impuestos) y los omite si el ítem no los tiene', () => {
    const ind = (id: number, gg: string | null) => ({ ...item(id, '1.00', 'verde'), costos_parciales: { materiales: '1.00', mano_obra: '0.00', equipo: '0.00', directo: '1.00', ...(gg == null ? {} : { gastos_generales: gg, utilidad: '0.10' }) } });
    const p = { ...proyecto, modulos: [{ id: 1, total: '0.20', items_con_precio: 2, items: [ind(1, '0.30'), ind(2, '0.20')], totales_costos: {} }] };
    const r = aplicarCambioItem(p as never, { parcial: true, item: { ...ind(1, '0.35'), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.10' }) as unknown as typeof p;
    expect(r.modulos[0].totales_costos).toMatchObject({ gastos_generales: '0.55', utilidad: '0.20', materiales: '2.00' });
    const sin = aplicarCambioItem(p as never, { parcial: true, item: { ...ind(1, null), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.10' }) as unknown as typeof p;
    expect(sin.modulos[0].totales_costos).toMatchObject({ gastos_generales: '0.20', utilidad: '0.10' }); // solo suma el ítem que sí lo tiene
  });

  it('suma también los totales de las secciones B-2', () => {
    const b2 = (id: number, mo: string) => ({ ...item(id, '1.00', 'verde'), costos_parciales: { materiales: '1.00', mano_obra: '0.50', equipo: '0.00', directo: '1.50', b2_mano_obra: mo, b2_equipo: '0.10' } });
    const p = { ...proyecto, modulos: [{ id: 1, total: '0.20', items_con_precio: 2, items: [b2(1, '2.67'), b2(2, '1.00')], totales_costos: {} }] };
    const r = aplicarCambioItem(p as never, { parcial: true, item: { ...b2(1, '2.70'), etiqueta: null } as never, antes_semaforo: 'verde', antes_total: '0.10' }) as unknown as typeof p;
    expect(r.modulos[0].totales_costos).toMatchObject({ b2_mano_obra: '3.70', b2_equipo: '0.20', directo: '3.00' });
  });
});

describe('incidencia al editar un ítem', () => {
  const modulo = (...totales: (string | null)[]) => ({ items: totales.map((total, i) => ({ id: i + 1 + (totales.length === 2 ? 0 : 10), total })) });
  it('da lo mismo que el servidor (mismas cifras que su prueba)', () => {
    const r = conIncidencia([modulo('10.00', '80.00'), modulo('6.00', null, '4.00')] as never);
    expect(r.map((m) => m.incidencia)).toEqual(['90.00', '10.00']);
    expect(r[0].items[1].analisis).toEqual({ inc_modulo: '88.89', inc_proyecto: '80.00', inc_acumulada: '80.00', abc: 'A' });
    expect(r[0].items[0].analisis).toMatchObject({ inc_acumulada: '90.00', abc: 'B' });
    expect(r[1].items[0].analisis).toMatchObject({ inc_acumulada: '96.00', abc: 'B' });
    expect(r[1].items[2].analisis).toMatchObject({ inc_acumulada: '100.00', abc: 'C' });
    expect(r[1].items[1].analisis).toEqual({});
  });
  it('sin totales no divide por cero', () => {
    const r = conIncidencia([modulo(null, null)] as never);
    expect(r[0].incidencia).toBeNull();
  });
});
