import { useEffect, useState, type KeyboardEvent } from 'react';
import { BotonRestablecer } from './BotonRestablecer';

interface Props {
  valor: string | null; // "10.50" tal como lo devuelve la API
  onGuardar: (nuevo: string | null) => Promise<void>;
  etiqueta?: string;
  grupo?: string; // Enter y las flechas arriba/abajo se mueven entre las celdas del mismo grupo
  ancho?: number;
  /** Valor por defecto (biblioteca, pliego o método automático) cuando la persona lo cambió: muestra la flecha circular para volver a él. */
  valorBase?: string | null;
  onRestablecer?: () => Promise<void>;
  /** Texto de la flecha cuando no hay un único valor que mostrar (p. ej. cada línea vuelve al suyo). */
  tituloRestablecer?: string;
}

const aTexto = (v: string | null) => (v == null ? '' : v.replace('.', ','));

/** Celda numérica editable: guarda al salir o con Enter; Esc deshace. Coma o punto decimal. */
export function CeldaPrecio({ valor, onGuardar, etiqueta = 'Precio unitario en bolivianos', grupo = 'precio', ancho, valorBase, onRestablecer, tituloRestablecer }: Props) {
  const [texto, setTexto] = useState(aTexto(valor));
  useEffect(() => setTexto(aTexto(valor)), [valor]);

  async function guardar() {
    const limpio = texto.trim();
    if (limpio === aTexto(valor)) return;
    try {
      await onGuardar(limpio === '' ? null : limpio);
    } catch {
      setTexto(aTexto(valor)); // el error ya se muestra arriba; se vuelve al valor anterior
    }
  }

  function teclas(e: KeyboardEvent<HTMLInputElement>) {
    const campos = Array.from(document.querySelectorAll<HTMLInputElement>(`input[data-grupo="${grupo}"]`));
    const i = campos.indexOf(e.currentTarget);
    if (e.key === 'Enter' || e.key === 'ArrowDown') {
      e.preventDefault();
      campos[i + 1]?.focus();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      campos[i - 1]?.focus();
    } else if (e.key === 'Escape') {
      setTexto(aTexto(valor));
      e.currentTarget.blur();
    }
  }

  const campo = (
    <input
      data-grupo={grupo}
      className="precio"
      inputMode="decimal"
      value={texto}
      placeholder="—"
      aria-label={etiqueta}
      style={ancho ? { width: ancho } : undefined}
      onChange={(e) => setTexto(e.target.value)}
      onBlur={guardar}
      onKeyDown={teclas}
      onFocus={(e) => e.currentTarget.select()}
    />
  );
  if ((valorBase == null && !tituloRestablecer) || !onRestablecer) return campo;
  return (
    <span className="celda-restablecible">
      {campo}
      <BotonRestablecer titulo={tituloRestablecer ?? `Volver al valor por defecto: ${aTexto(valorBase ?? null)}`}
                        onClick={() => { onRestablecer().catch(() => undefined); }} />
    </span>
  );
}
