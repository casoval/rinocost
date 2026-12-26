import { useEffect, useRef, useState } from 'react';
import MisApps from './MisApps';
import { useSesion } from '../sesion';
import type { Vista } from './MenuLateral';
import './cuenta.css';

const iniciales = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join('') || '?';

const TRAZOS = {
  plan: 'M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM3 10h18M7 15h4',
  escudo: 'M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z',
  salir: 'M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4M16 8l4 4-4 4M20 12H9',
  flecha: 'M6 9l6 6 6-6',
} as const;
function Ico({ f }: { f: keyof typeof TRAZOS }) {
  return <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={TRAZOS[f]} /></svg>;
}

interface Props { vista: Vista; abierto: boolean; onAbrir: (a: boolean) => void; onIr: (v: Vista) => void }

/** Botón con tu avatar y nombre. Reúne lo de la cuenta (Mi plan, Administración, Cerrar sesión) para que la barra de opciones tenga lugar. */
export function MenuCuenta({ vista, abierto, onAbrir, onIr }: Props) {
  const [apps, setApps] = useState(false);
  const { usuario, cerrarSesion } = useSesion();
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (!caja.current?.contains(e.target as Node)) onAbrir(false); };
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') onAbrir(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', tecla); };
  }, [abierto, onAbrir]);

  const primero = usuario.nombre.split(' ')[0];
  const ir = (v: Vista) => { onAbrir(false); onIr(v); };
  return (
    <div className="menu-cuenta" ref={caja}>
      <button type="button" className={abierto ? 'cuenta-boton activo' : 'cuenta-boton'} aria-expanded={abierto} aria-haspopup="menu"
              title={`Tu cuenta: ${usuario.nombre} (${usuario.correo})`} onClick={() => onAbrir(!abierto)}>
        <span className="cuenta-avatar" aria-hidden="true">{iniciales(usuario.nombre)}</span>
        <span className="cuenta-nombre">{primero}</span>
        <span className="cuenta-flecha"><Ico f="flecha" /></span>
      </button>
      {abierto && (
        <div className="cuenta-menu" role="menu" aria-label="Tu cuenta">
          <div className="cuenta-cab">
            <span className="cuenta-avatar grande" aria-hidden="true">{iniciales(usuario.nombre)}</span>
            <div><strong>{usuario.nombre}</strong><span>{usuario.correo}</span>{usuario.rol === 'admin' && <em>Administrador</em>}</div>
          </div>
          <button type="button" role="menuitem" className={vista === 'plan' ? 'activa' : undefined} onClick={() => ir('plan')}><Ico f="plan" /> Mi plan</button>
          <button type="button" role="menuitem" onClick={() => { onAbrir(false); setApps(true); }}><Ico f="plan" /> Mis apps</button>
          {usuario.rol === 'admin' && (
            <button type="button" role="menuitem" className={vista === 'admin' ? 'activa' : undefined} onClick={() => ir('admin')}><Ico f="escudo" /> Administración</button>
          )}
          <hr />
          <button type="button" role="menuitem" className="salir" onClick={() => { onAbrir(false); void cerrarSesion(); }}><Ico f="salir" /> Cerrar sesión</button>
        </div>
      )}
      {apps && <MisApps alCerrar={() => setApps(false)} />}
    </div>
  );
}
