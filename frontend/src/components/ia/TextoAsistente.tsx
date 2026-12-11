import { bloques, type Trozo } from './formatoIa';

const Linea = ({ partes }: { partes: Trozo[] }) => <>{partes.map((p, i) => (p.negrita ? <strong key={i}>{p.t}</strong> : <span key={i}>{p.t}</span>))}</>;

/** Dibuja la respuesta del asistente (párrafos, listas y negrita) con elementos de React: nunca inserta HTML, así que un texto raro no puede hacer nada. */
export function TextoAsistente({ texto }: { texto: string }) {
  return (
    <>
      {bloques(texto).map((b, i) => {
        if (b.tipo === 'ul') return <ul key={i}>{b.items.map((it, j) => <li key={j}><Linea partes={it} /></li>)}</ul>;
        if (b.tipo === 'ol') return <ol key={i}>{b.items.map((it, j) => <li key={j}><Linea partes={it} /></li>)}</ol>;
        return <p key={i}>{b.lineas.map((l, j) => <span key={j}>{j > 0 && <br />}<Linea partes={l} /></span>)}</p>;
      })}
    </>
  );
}
