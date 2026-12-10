import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, EVENTO_SESION_VENCIDA, type UsuarioActual } from './api';
import { Acceso } from './components/Acceso';

interface ContextoSesion { usuario: UsuarioActual; cerrarSesion: () => Promise<void> }
const Ctx = createContext<ContextoSesion | null>(null);

/** Quién ha iniciado sesión. Solo se usa dentro de <ProveedorSesion>, que ya garantiza que hay un usuario. */
export function useSesion(): ContextoSesion {
  const c = useContext(Ctx);
  if (!c) throw new Error('useSesion se usa dentro de <ProveedorSesion>.');
  return c;
}

/** Muestra la pantalla de acceso mientras no haya sesión; con sesión, muestra la aplicación. */
export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<UsuarioActual | null>(null);
  const [cargando, setCargando] = useState(true);
  const [aviso, setAviso] = useState('');

  useEffect(() => {
    api.yo().then(setUsuario).catch(() => setUsuario(null)).finally(() => setCargando(false));
  }, []);

  useEffect(() => {
    const vencida = () => { setUsuario(null); setAviso('Tu sesión terminó. Inicia sesión de nuevo.'); };
    window.addEventListener(EVENTO_SESION_VENCIDA, vencida);
    return () => window.removeEventListener(EVENTO_SESION_VENCIDA, vencida);
  }, []);

  const cerrarSesion = useCallback(async () => {
    try { await api.logout(); } finally { setUsuario(null); setAviso(''); }
  }, []);

  if (cargando) return <div className="acceso-fondo" role="status" aria-live="polite"><p className="acceso-cargando">Cargando…</p></div>;
  if (!usuario) return <Acceso aviso={aviso} onEntra={(u) => { setAviso(''); setUsuario(u); }} />;
  return <Ctx.Provider value={{ usuario, cerrarSesion }}>{children}</Ctx.Provider>;
}
