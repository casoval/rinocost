import { useState } from 'react';

const Estrella = ({ llena }: { llena: number }) => (
  <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" className="estrella">
    <defs>
      <linearGradient id={`g${Math.round(llena * 100)}`} x1="0" x2="1" y1="0" y2="0">
        <stop offset={`${llena * 100}%`} stopColor="currentColor" />
        <stop offset={`${llena * 100}%`} stopColor="transparent" />
      </linearGradient>
    </defs>
    <path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z" fill={`url(#g${Math.round(llena * 100)})`} stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
  </svg>
);

/** Promedio en estrellas (con fracciones) y, al lado, «4,5 (12)» o «Sin calificaciones». Solo se muestra. */
export function Estrellas({ promedio, total }: { promedio: number | null; total: number }) {
  const p = promedio ?? 0;
  const texto = promedio === null ? 'Sin calificaciones' : `${promedio.toLocaleString('es-BO', { minimumFractionDigits: 1 })} de 5, ${total} ${total === 1 ? 'calificación' : 'calificaciones'}`;
  return (
    <span className={promedio === null ? 'estrellas vacio' : 'estrellas'} role="img" aria-label={texto} title={texto}>
      <span className="estrellas-fila">{[0, 1, 2, 3, 4].map((i) => <Estrella key={i} llena={Math.max(0, Math.min(1, p - i))} />)}</span>
      <span className="estrellas-texto">{promedio === null ? 'Sin calificaciones' : `${promedio.toLocaleString('es-BO', { minimumFractionDigits: 1 })} (${total})`}</span>
    </span>
  );
}

/** Para calificar: cinco botones; al pasar el mouse se ve cuántas estrellas se darían. */
export function EntradaEstrellas({ valor, onElegir, deshabilitado }: { valor: number | null; onElegir: (n: number) => void; deshabilitado?: boolean }) {
  const [sobre, setSobre] = useState(0);
  const mostradas = sobre || valor || 0;
  return (
    <div className="entrada-estrellas" role="radiogroup" aria-label="Tu calificación" onMouseLeave={() => setSobre(0)}>
      {[1, 2, 3, 4, 5].map((n) => (
        <button key={n} type="button" role="radio" aria-checked={valor === n} aria-label={`${n} ${n === 1 ? 'estrella' : 'estrellas'}`} disabled={deshabilitado}
                className={n <= mostradas ? 'estrella-boton llena' : 'estrella-boton'} onMouseEnter={() => setSobre(n)} onFocus={() => setSobre(n)} onBlur={() => setSobre(0)}
                onClick={() => onElegir(n)}>
          <Estrella llena={n <= mostradas ? 1 : 0} />
        </button>
      ))}
    </div>
  );
}
