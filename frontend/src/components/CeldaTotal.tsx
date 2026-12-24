import { esMonto, formatearTotal } from '../columnas';
import { Monto, SegundaMoneda } from './Monto';
import type { ColumnaOut, CostosItem, ItemOut, TotalValor } from '../types';
import { DEL_MODELO, type ColTabla, type Integrada } from '../vistaColumnas';

/** Celda de total de una columna propia: el número, o «#error» con su explicación si alguna celda de la columna dio error. */
export function CeldaTotal({ c, valor, clase, ayuda }: { c: ColumnaOut; valor: TotalValor | undefined; clase: string; ayuda?: string }) {
  const t = formatearTotal(c, valor);
  return <td data-et={c.titulo} className={`${clase}${t.error ? ' total-error' : ''}`} title={t.error ?? ayuda}>{t.texto}{esMonto(c) && c.config.total !== 'contar' && typeof valor === 'string' && <SegundaMoneda v={valor} />}</td>;
}

/** Celda de costo de un ítem (Materiales, Mano de obra, Equipo, Costo directo; por unidad o parcial). Vacía si el ítem no tiene un APU completo: nunca se inventa un número. */
export function CeldaCosto({ def, item }: { def: Integrada; item: ItemOut }) {
  const origen = def.costo?.parcial ? item.costos_parciales : item.costos_unitarios;
  const v = def.costo ? origen?.[def.costo.clave] : undefined;
  return (
    <td data-et={def.titulo} className="num celda-costo" title={v == null ? (def.costo && DEL_MODELO.includes(def.costo.clave)
      ? 'Sin dato: el precio se escribió a mano, el APU no está completo, falta la cantidad o el modelo de costos no tiene esta sección.'
      : 'Este ítem no tiene un APU completo (o le falta la cantidad).') : undefined}>
      <Monto v={v} />
    </td>
  );
}

/** Total de una columna de costos en la fila del módulo y al pie: solo los parciales se suman (sumar costos por unidad no tendría sentido). */
export function CeldaTotalCosto({ c, valores, ayuda, pie }: { c: ColTabla; valores: Partial<CostosItem> | undefined; ayuda: string; pie?: boolean }) {
  if (c.propia) return null;
  const costo = c.def.costo;
  const v = costo?.parcial ? valores?.[costo.clave] : undefined;
  return (
    <td data-et={c.def.titulo} className={pie ? 'num' : 'total-extra'} title={v == null ? undefined : ayuda}>
      {v != null && <Monto v={v} />}
    </td>
  );
}

const porciento = (v: string) => `${Number(v).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`;

/** Incidencia o clase ABC de un ítem. Vacía si el ítem no tiene total. */
export function CeldaAnalisis({ def, item }: { def: Integrada; item: ItemOut }) {
  const v = def.analisis ? item.analisis?.[def.analisis] : undefined;
  return (
    <td data-et={def.titulo} className={`celda-costo ${def.numerica ? 'num' : 'celda-abc'}`} title={v == null ? 'Este ítem todavía no tiene total.' : undefined}>
      {v == null ? <span className="tenue">—</span> : def.analisis === 'abc' ? <span className={`clase-abc abc-${v}`}>{v}</span> : porciento(v)}
    </td>
  );
}

const horas = (v: string) => Number(v).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Horas-hombre o estado del APU de un ítem. */
export function CeldaObra({ def, item }: { def: Integrada; item: ItemOut }) {
  const v = def.obra ? item[def.obra] : undefined;
  return (
    <td data-et={def.titulo} className={`celda-costo ${def.numerica ? 'num' : ''}`} title={v == null ? 'Sin datos de mano de obra en el APU.' : undefined}>
      {v == null ? <span className="tenue">—</span> : def.numerica ? horas(v) : v}
    </td>
  );
}

export function CeldaHoras({ titulo, valor, pie }: { titulo: string; valor: string | null | undefined; pie?: boolean }) {
  return <td data-et={titulo} className={pie ? 'num' : 'total-extra'}>{valor == null ? '' : horas(valor)}</td>;
}

/** El peso de un módulo (o el 100 % del proyecto) bajo «Incidencia en el proyecto». */
export function CeldaPeso({ titulo, valor, pie }: { titulo: string; valor: string | null | undefined; pie?: boolean }) {
  return <td data-et={titulo} className={pie ? 'num' : 'total-extra'}>{valor == null ? '' : porciento(valor)}</td>;
}
