import { monto, montoSecundario } from '../moneda';
import './monedas.css';

/** La segunda moneda, chica y debajo (solo cuando la persona pidió ver las dos). `v` llega en bolivianos. */
export function SegundaMoneda({ v }: { v: string | number | null | undefined }) {
  const s = montoSecundario(v);
  return s ? <small className="monto-sec">{s}</small> : null;
}

/** El monto de una celda de tabla: la moneda principal y, si se ven las dos, la segunda debajo. */
export function Monto({ v, vacio }: { v: string | number | null | undefined; vacio?: string }) {
  return <>{monto(v, vacio)}<SegundaMoneda v={v} /></>;
}
