import { useEffect, useRef, useState } from 'react';

export interface ItemMenuMas { id: string; titulo: string; ayuda?: string; peligro?: boolean; onClick: () => void }

/** Botón «Más ▾» que reúne las acciones poco frecuentes para que la cabecera no se llene de botones. */
export function MenuMas({ items, etiqueta = 'Más acciones' }: { items: ItemMenuMas[]; etiqueta?: string }) {
  const [abierto, setAbierto] = useState(false);
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (!caja.current?.contains(e.target as Node)) setAbierto(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setAbierto(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', esc); };
  }, [abierto]);
  return (
    <div className="menu-mas" ref={caja}>
      <button type="button" className="boton" aria-haspopup="menu" aria-expanded={abierto} onClick={() => setAbierto((a) => !a)}>
        {etiqueta} <span aria-hidden="true">▾</span>
      </button>
      {abierto && (
        <div className="menu-archivo menu-mas-lista" role="menu">
          {items.map((i, n) => (
            <button key={i.id} type="button" role="menuitem" title={i.ayuda}
                    className={`menu-archivo-item${i.peligro ? ' peligro-item' : ''}`}
                    style={i.peligro && n > 0 ? { borderTop: '1px solid var(--linea)', borderRadius: 0, marginTop: 4, paddingTop: 10 } : undefined}
                    onClick={() => { setAbierto(false); i.onClick(); }}>
              <span>{i.titulo}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
