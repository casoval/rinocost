import type { CambioItem, CambioLineas } from './api';
import type { CostosItem, ProyectoOut } from './types';

// Los importes se suman en centavos enteros: así dan exactamente lo mismo que el cálculo del servidor.
const centavos = (v: string | null | undefined) => (v == null ? 0 : Math.round(Number(v) * 100));
const texto = (c: number) => (c / 100).toFixed(2);

const CLAVES_COSTO = ['materiales', 'mano_obra', 'equipo', 'directo', 'b2_materiales', 'b2_mano_obra', 'b2_equipo', 'gastos_generales', 'utilidad', 'impuestos'] as const;
/** Suma costos (en centavos) de varios ítems o módulos; una clave sin ningún valor no aparece (igual que en el servidor). */
function sumarCostos(lista: (Partial<CostosItem> | null | undefined)[]): Partial<CostosItem> {
  const suma: Partial<Record<keyof CostosItem, number>> = {};
  for (const c of lista) for (const k of CLAVES_COSTO) if (c?.[k] != null) suma[k] = (suma[k] ?? 0) + centavos(c[k]);
  const salida: Partial<CostosItem> = {};
  for (const k of CLAVES_COSTO) if (suma[k] !== undefined) salida[k] = texto(suma[k]!);
  return salida;
}

type Modulo = ProyectoOut['modulos'][number];

/** Incidencia y Pareto de todos los ítems: la misma cuenta que `costos/incidencia.py` del servidor (mitades hacia arriba, con enteros).
 *  Hay que rehacerla entera: al cambiar un total cambian los porcentajes de todos los demás. */
export function conIncidencia(modulos: Modulo[]): Modulo[] {
  const totales = modulos.map((m) => m.items.reduce((s, i) => s + centavos(i.total), 0));
  const proyecto = totales.reduce((s, t) => s + t, 0);
  const pct = (parte: number, todo: number) => texto(Number((BigInt(parte) * BigInt(20000) + BigInt(todo)) / (BigInt(2) * BigInt(todo))));
  const analisis = new Map<number, NonNullable<Modulo['items'][number]['analisis']>>();
  if (proyecto > 0) {
    const conTotal = modulos.flatMap((m, k) => m.items.filter((i) => i.total != null).map((i) => ({ id: i.id, t: centavos(i.total), modulo: totales[k] })));
    for (const x of conTotal) analisis.set(x.id, { ...(x.modulo > 0 ? { inc_modulo: pct(x.t, x.modulo) } : {}), inc_proyecto: pct(x.t, proyecto) });
    let acumulado = 0;
    for (const x of [...conTotal].sort((a, b) => b.t - a.t)) { // estable: a igual total, en el orden del presupuesto
      const antes = acumulado * 100;
      acumulado += x.t;
      Object.assign(analisis.get(x.id)!, { inc_acumulada: pct(acumulado, proyecto), abc: antes < 80 * proyecto ? 'A' : antes < 95 * proyecto ? 'B' : 'C' });
    }
  }
  return modulos.map((m, k) => ({
    ...m, incidencia: proyecto > 0 ? pct(totales[k], proyecto) : null,
    items: m.items.map((i) => ({ ...i, analisis: analisis.get(i.id) ?? {} })),
  }));
}

/** Suma de horas-hombre (textos con 2 decimales); null si no hay ninguna, igual que el servidor. */
const sumarHoras = (lista: (string | null | undefined)[]): string | null => {
  const hay = lista.filter((v): v is string => v != null);
  return hay.length ? texto(hay.reduce((s, v) => s + centavos(v), 0)) : null;
};

/** Pone en el proyecto lo recién editado y rehace los totales que dependen de ello, sin volver a pedirlo todo. */
export function aplicarCambioItem(p: ProyectoOut, c: CambioItem | CambioLineas | ProyectoOut): ProyectoOut {
  if (!('parcial' in c)) return c.id === p.id ? c : p; // llegó el proyecto entero (hay columnas fórmula)
  const lista = 'cambios' in c ? c.cambios : [c];
  const nuevos = new Map(lista.map((x) => [x.item.id, x]));
  const anteriores = new Map<number, ProyectoOut['modulos'][number]['items'][number]>();
  let total = 0;
  let conPrecio = 0;
  const modulos = p.modulos.map((m) => {
    let tiene = false;
    const items = m.items.map((i) => {
      const x = nuevos.get(i.id);
      if (!x) return i;
      tiene = true;
      anteriores.set(i.id, i);
      return { ...x.item, etiqueta: i.etiqueta };
    });
    const suma = items.reduce((s, i) => s + centavos(i.total), 0);
    const n = items.filter((i) => i.precio_unitario != null).length;
    total += suma;
    conPrecio += n;
    return tiene ? { ...m, items, total: texto(suma), items_con_precio: n, totales_costos: sumarCostos(items.map((i) => i.costos_parciales)), horas_hombre: sumarHoras(items.map((i) => i.horas_hombre_parcial)) } : m;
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
    lista.forEach((x) => {
      if (!anteriores.has(x.item.id)) return;
      mover(x.antes_semaforo, x.antes_total, -1);
      mover(x.item.semaforo, x.item.total, 1);
    });
    resumen = { items: cuantos, montos };
  }

  let recursos = p.recursos;
  if ('cambios' in c) {
    // al editar una línea el servidor manda rehecho el recurso tocado: se cambia en su sitio
    const porClave = new Map(c.recursos.map((r) => [r.clave, r]));
    recursos = p.recursos.map((r) => porClave.get(r.clave) ?? r);
  } else {
    // La lista de precios muestra el texto y la unidad del ítem donde se usa cada recurso.
    const nuevo = c.item;
    const antes = anteriores.get(nuevo.id);
    if (antes && (antes.descripcion !== nuevo.descripcion || antes.unidad !== nuevo.unidad)) {
      recursos = p.recursos.map((r) => (r.usado_en.some((u) => u.item_id === nuevo.id)
        ? { ...r, usado_en: r.usado_en.map((u) => (u.item_id === nuevo.id ? { ...u, item_descripcion: nuevo.descripcion, item_unidad: nuevo.unidad ?? '' } : u)) }
        : r));
    }
  }

  return { ...p, modulos: conIncidencia(modulos), recursos, total: texto(total), items_con_precio: conPrecio, resumen_confianza: resumen, totales_costos: sumarCostos(modulos.map((m) => m.totales_costos)), horas_hombre: sumarHoras(modulos.map((m) => m.horas_hombre)) };
}
