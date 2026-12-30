import type { ClipboardEvent } from 'react';
import { esPegadoDeCeldas, leerPegado } from '../columnas';
import { AreaNombre } from './AreaNombre';

interface Props {
  valor: string; etiqueta: string; largo?: boolean;
  /** Con texto, el dato está en edición: aparece el campo nuevo debajo del actual. */
  nuevo?: string; onCambiar: (v: string) => void; onAceptar: () => void; onCancelar: () => void;
  /** Valor leído del documento; si difiere del actual aparece ↺ para restaurar solo este dato. */
  original?: string | null; onRestaurar?: () => void;
  /** Pegado de varias celdas desde Excel a partir de esta fila. */
  onPegar?: (matriz: string[][]) => void;
}

export function CeldaEditable({ valor, etiqueta, largo, nuevo, onCambiar, onAceptar, onCancelar, original, onRestaurar, onPegar }: Props) {
  const props = { 'aria-label': `${etiqueta} (nuevo valor)`, placeholder: etiqueta, className: largo ? 'campo area-nombre' : 'campo',
    value: nuevo ?? '',
    onPaste: (e: ClipboardEvent) => {
      const pegado = e.clipboardData.getData('text');
      if (!onPegar || !esPegadoDeCeldas(pegado)) return;
      e.preventDefault();
      onPegar(leerPegado(pegado));
    },
    onChange: (e: { target: { value: string } }) => onCambiar(e.target.value) };
  return (
    <span className="celda-editable">
      {nuevo === undefined && <span>{valor || '—'}
        {original != null && original !== valor && onRestaurar && (
          <button type="button" className="restaurar" title={`Restaurar: ${original}`} aria-label={`Restaurar ${etiqueta.toLowerCase()}`} onClick={onRestaurar}>↺</button>
        )}
      </span>}
      {nuevo !== undefined && (
        <span onKeyDown={(e) => { if (e.key === 'Escape') onCancelar(); else if (e.key === 'Enter') { e.preventDefault(); onAceptar(); } }}>
          {largo ? <AreaNombre {...props} /> : <input {...props} />}
        </span>
      )}
    </span>
  );
}
