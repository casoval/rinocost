import { useState } from 'react';
import { AreaNombre } from './AreaNombre';

interface Props {
  valor: string; etiqueta: string; onGuardar: (v: string) => void; largo?: boolean; vacio?: string; aviso?: string;
  /** Valor leído del documento; si difiere del actual aparece ↺ para restaurar solo este dato. */
  original?: string | null; onRestaurar?: () => void;
}

/** Se edita donde está: clic, escribir y Enter (o salir). Esc cancela. */
export function CeldaEditable({ valor, etiqueta, onGuardar, largo, vacio = '—', aviso, original, onRestaurar }: Props) {
  const [texto, setTexto] = useState<string | null>(null);
  const terminar = () => {
    if (texto !== null && texto.trim() !== valor) onGuardar(texto.trim());
    setTexto(null);
  };
  const props = {
    'aria-label': etiqueta, title: aviso, autoFocus: true, onBlur: terminar,
    onChange: (e: { target: { value: string } }) => setTexto(e.target.value),
  };
  return (
    <span className="celda-editable">
      {texto === null
        ? <button type="button" className="valor" title={aviso ?? `Editar ${etiqueta.toLowerCase()}`} onClick={() => setTexto(valor)}>{valor || vacio}</button>
        : <span onKeyDown={(e) => { if (e.key === 'Escape') setTexto(null); else if (e.key === 'Enter' && !largo) terminar(); }}>
            {largo ? <AreaNombre className="campo area-nombre" value={texto} {...props} /> : <input className="campo" value={texto} {...props} />}
          </span>}
      {original != null && original !== valor && onRestaurar && (
        <button type="button" className="restaurar" title={`Restaurar: ${original}`} aria-label={`Restaurar ${etiqueta.toLowerCase()}`} onClick={onRestaurar}>↺</button>
      )}
    </span>
  );
}
