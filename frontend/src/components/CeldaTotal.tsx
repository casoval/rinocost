import { esMonto, formatearTotal } from '../columnas';
import { SegundaMoneda } from './Monto';
import type { ColumnaOut, TotalValor } from '../types';

/** Celda de total de una columna propia: el número, o «#error» con su explicación si alguna celda de la columna dio error. */
export function CeldaTotal({ c, valor, clase, ayuda }: { c: ColumnaOut; valor: TotalValor | undefined; clase: string; ayuda?: string }) {
  const t = formatearTotal(c, valor);
  return <td data-et={c.titulo} className={`${clase}${t.error ? ' total-error' : ''}`} title={t.error ?? ayuda}>{t.texto}{esMonto(c) && typeof valor === 'string' && <SegundaMoneda v={valor} />}</td>;
}
