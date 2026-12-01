import type { ResumenConfianzaOut, Semaforo } from '../types';

export const SEMAFORO_ROTULO: Record<Semaforo, string> = {
  verde: 'confiable',
  amarillo: 'suposición',
  naranja: 'estimado',
  rojo: 'sin respaldo',
};
export const SEMAFORO_AYUDA: Record<Semaforo, string> = {
  verde: 'Dato real: el mismo recurso, una equivalencia confirmada, o lo escribiste tú.',
  amarillo: 'Suposición razonable: nombre parecido o dato tomado de un APU parecido de tu biblioteca.',
  naranja: 'Estimación estadística: mediana de tus APU, con rango.',
  rojo: 'Sin respaldo suficiente: se usó un valor general (otra unidad o solo el tipo de recurso). Revísalo.',
};

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function ChipSemaforo({ valor, titulo }: { valor: Semaforo | null; titulo?: string }) {
  if (!valor) return null;
  return <span className={`chip ${valor}`} title={titulo ?? SEMAFORO_AYUDA[valor]}>{SEMAFORO_ROTULO[valor]}</span>;
}

/** Cuánto del presupuesto es sólido: ítems y monto por color del semáforo. */
export function ResumenConfianza({ resumen }: { resumen: ResumenConfianzaOut | null }) {
  if (!resumen) return null;
  const colores: Semaforo[] = ['verde', 'amarillo', 'naranja', 'rojo'];
  const con = colores.reduce((n, c) => n + resumen.items[c], 0);
  if (con === 0 && resumen.items.sin_precio === 0) return null;
  return (
    <div className="semaforo-resumen" role="group" aria-label="Confianza del presupuesto">
      {colores.map((c) => (
        <div key={c} className={`tarjeta-sem ${c}`} title={SEMAFORO_AYUDA[c]}>
          <span>{SEMAFORO_ROTULO[c]}</span>
          <strong>Bs {formato.format(Number(resumen.montos[c]))}</strong>
          <span>{resumen.items[c]} {resumen.items[c] === 1 ? 'ítem' : 'ítems'}</span>
        </div>
      ))}
      {resumen.items.sin_precio > 0 && (
        <div className="tarjeta-sem sin">
          <span>sin precio</span>
          <strong>{resumen.items.sin_precio} {resumen.items.sin_precio === 1 ? 'ítem' : 'ítems'}</strong>
        </div>
      )}
    </div>
  );
}
