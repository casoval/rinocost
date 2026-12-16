import type { CambioItem } from './api';
import type { ProyectoOut } from './types';

// Los importes se suman en centavos enteros: así dan exactamente lo mismo que el cálculo del servidor.
const centavos = (v: string | null | undefined) => (v == null ? 0 : Math.round(Number(v) * 100));
const texto = (c: number) => (c / 100).toFixed(2);

/** Pone en el proyecto un ítem recién editado y rehace los totales que dependen de él, sin volver a pedirlo todo. */
export function aplicarCambioItem(p: ProyectoOut, c: CambioItem | ProyectoOut): ProyectoOut {
  if (!('parcial' in c)) return c.id === p.id ? c : p; // llegó el proyecto entero (hay columnas fórmula)
  const nuevo = c.item;
  let total = 0;
  let conPrecio = 0;
  const modulos = p.modulos.map((m) => {
    const tiene = m.items.some((i) => i.id === nuevo.id);
    const items = tiene ? m.items.map((i) => (i.id === nuevo.id ? { ...nuevo, etiqueta: i.etiqueta } : i)) : m.items;
    const suma = items.reduce((s, i) => s + centavos(i.total), 0);
    const n = items.filter((i) => i.precio_unitario != null).length;
    total += suma;
    conPrecio += n;
    return tiene ? { ...m, items, total: texto(suma), items_con_precio: n } : m;
  });

  let resumen = p.resumen_confianza;
  if (resumen) {
    const cuantos = { ...resumen.items };
    const montos = { ...resumen.montos };
    const mover = (semaforo: string | null | undefined, importe: string | null | undefined, signo: 1 | -1) => {
      const k = semaforo ?? 'sin_precio';
      cuantos[k as keyof typeof cuantos] += signo;
      if (semaforo) montos[semaforo as keyof typeof montos] = texto(centavos(montos[semaforo as keyof typeof montos]) + signo * centavos(importe));
    };
    mover(c.antes_semaforo, c.antes_total, -1);
    mover(nuevo.semaforo, nuevo.total, 1);
    resumen = { items: cuantos, montos };
  }

  // La lista de precios muestra el texto y la unidad del ítem donde se usa cada recurso.
  const antes = p.modulos.flatMap((m) => m.items).find((i) => i.id === nuevo.id);
  const cambioTexto = antes != null && (antes.descripcion !== nuevo.descripcion || antes.unidad !== nuevo.unidad);
  const recursos = !cambioTexto ? p.recursos : p.recursos.map((r) => (r.usado_en.some((u) => u.item_id === nuevo.id)
    ? { ...r, usado_en: r.usado_en.map((u) => (u.item_id === nuevo.id ? { ...u, item_descripcion: nuevo.descripcion, item_unidad: nuevo.unidad ?? '' } : u)) }
    : r));

  return { ...p, modulos, recursos, total: texto(total), items_con_precio: conPrecio, resumen_confianza: resumen };
}
