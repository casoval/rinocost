import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { BotonRestablecer } from './BotonRestablecer';
import { nombreMoneda, textoEditable, vistaActual } from '../moneda';
import { SegundaMoneda } from './Monto';
import { esPegadoDeCeldas, leerPegado } from '../columnas';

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
  /** Es un PRECIO en bolivianos que se muestra (y se escribe) en la moneda de la pantalla. Solo en el proyecto: ahí el servidor sabe convertir lo escrito. */
  convertir?: boolean;
  /** Se ve pero no se edita (vista de referencia en otra moneda). */
  soloLectura?: boolean;
  /** Pegado de varias celdas desde Excel a partir de esta. Sin él, pegar se porta como en cualquier campo. */
  onPegar?: (matriz: string[][]) => void;
}

const aTexto = (v: string | null) => (v == null ? '' : v.replace('.', ','));

/** Celda numérica editable: guarda al salir o con Enter; Esc deshace. Coma o punto decimal. */
export function CeldaPrecio({ valor, onGuardar, etiqueta, grupo = 'precio', ancho, valorBase, onRestablecer, tituloRestablecer, convertir = false, soloLectura = false, onPegar }: Props) {
  const lado = vistaActual().principal;
  const mostrar = (v: string | null) => (convertir ? textoEditable(v) : aTexto(v));
  const [texto, setTexto] = useState(mostrar(valor));
  useEffect(() => setTexto(mostrar(valor)), [valor, convertir, lado.codigo, lado.tc]); // eslint-disable-line react-hooks/exhaustive-deps
  etiqueta ??= convertir ? `Precio unitario en ${nombreMoneda()}` : 'Precio unitario en bolivianos';
  const descartar = useRef(false);  // Esc: al salir de la celda todavía se ve el texto escrito, así que hay que saltarse el guardado

  async function guardar() {
    if (descartar.current) { descartar.current = false; return; }
    const limpio = texto.trim();
    if (soloLectura || limpio === mostrar(valor)) return;
    try {
      await onGuardar(limpio === '' ? null : limpio);
    } catch {
      setTexto(mostrar(valor)); // el error ya se muestra arriba; se vuelve al valor anterior
    }
  }

  function teclas(e: KeyboardEvent<HTMLInputElement>) {
    // Solo las celdas de la misma zona: con la hoja B-2 abierta, las de la lista de atrás no cuentan.
    const zona = e.currentTarget.closest('.b2-ventana');
    const campos = Array.from(document.querySelectorAll<HTMLInputElement>(`input[data-grupo="${grupo}"]`))
      .filter((c) => c.closest('.b2-ventana') === zona);
    const i = campos.indexOf(e.currentTarget);
    if (e.key === 'Enter' || e.key === 'ArrowDown') {
      e.preventDefault();
      if (campos[i + 1]) campos[i + 1].focus();  // al salir de la celda se guarda
      else if (e.key === 'Enter') e.currentTarget.blur();  // en la última no hay siguiente: se sale para que guarde
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      campos[i - 1]?.focus();
    } else if (e.key === 'Escape') {
      setTexto(mostrar(valor));
      descartar.current = true;
      e.currentTarget.blur();
    }
  }

  const campo = (
    <input
      data-grupo={grupo}
      className="precio"
      inputMode="decimal"
      value={texto}
      readOnly={soloLectura}
      placeholder="—"
      aria-label={etiqueta}
      style={ancho ? { width: ancho } : undefined}
      onChange={(e) => setTexto(e.target.value)}
      onBlur={guardar}
      onPaste={(e) => {
        const pegado = e.clipboardData.getData('text');
        if (!onPegar || !esPegadoDeCeldas(pegado)) return;
        e.preventDefault();
        setTexto(mostrar(valor)); // lo que hubiera escrito a medias no se guarda por encima de lo pegado
        onPegar(leerPegado(pegado));
      }}
      onKeyDown={teclas}
      onFocus={(e) => e.currentTarget.select()}
    />
  );
  // La segunda moneda va debajo del campo. Depende de la vista y no del valor, para que el campo no se vuelva a crear al guardar.
  const conSegunda = (c: ReactNode) => (convertir && vistaActual().secundaria ? <span className="con-sec">{c}<SegundaMoneda v={valor} /></span> : c);
  if ((valorBase == null && !tituloRestablecer) || !onRestablecer) return <>{conSegunda(campo)}</>;
  return conSegunda(
    <span className="celda-restablecible">
      {campo}
      <BotonRestablecer titulo={tituloRestablecer ?? `Volver al valor por defecto: ${mostrar(valorBase ?? null)}`}
                        onClick={() => { onRestablecer().catch(() => undefined); }} />
    </span>,
  ) as JSX.Element;
}
