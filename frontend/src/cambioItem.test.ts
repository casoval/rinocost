import { describe, expect, it } from 'vitest';
import { aplicarCambioItem } from './cambioItem';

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
