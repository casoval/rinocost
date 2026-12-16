import { formatearCalculado } from '../columnas';
import type { ColumnaOut, ValorCalculado } from '../types';

interface Props {
  columna: ColumnaOut;
  valor: ValorCalculado | undefined;
  etiqueta: string; // para lectores de pantalla: «Incidencia del ítem 3»
}

/**
 * Celda de una columna fórmula: solo se lee (su valor sale de la fórmula). Un error se ve como el código del error (#DIV/0!…) con
 * su explicación al pasar el mouse; nunca se inventa un número. Pasando el mouse también se ve la fórmula.
 */
export function CeldaCalculada({ columna, valor, etiqueta }: Props) {
  const { texto, clase } = formatearCalculado(columna, valor);
  const detalle = valor !== null && typeof valor === 'object' && 'mensaje' in valor ? `${valor.error}: ${valor.mensaje}` : undefined;
  return (
    <span className={`calculada ${clase}`} role="text" aria-label={`${etiqueta}: ${texto || 'vacío'}${detalle ? `. Error: ${detalle}` : ''}`}
          title={detalle ?? `Calculado: = ${columna.config.formula ?? ''}`}>
      {texto || '—'}
    </span>
  );
}
