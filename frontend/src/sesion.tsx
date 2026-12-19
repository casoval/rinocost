import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, EVENTO_SESION_VENCIDA, type UsuarioActual } from './api';
import { CompletarPerfil } from './components/CompletarPerfil';
import { SitioPublico } from './components/SitioPublico';

interface ContextoSesion { usuario: UsuarioActual; cerrarSesion: () => Promise<void> }
const Ctx = createContext<ContextoSesion | null>(null);
const CtxOpcional = createContext<UsuarioActual | null>(null);

/** La persona con sesión, o null si es una visita (la comunidad se puede mirar sin cuenta). Sirve en el sitio público y en la app. */
export function useUsuarioOpcional(): UsuarioActual | null {
  return useContext(CtxOpcional);
}

/** Igual que useSesion, pero devuelve null en vez de fallar cuando no hay sesión (la comunidad también la ven las visitas). */
export function useSesionOpcional(): ContextoSesion | null {
  return useContext(Ctx);
}

/** Quién ha iniciado sesión. Solo se usa dentro de <ProveedorSesion>, que ya garantiza que hay un usuario. */
export function useSesion(): ContextoSesion {
  const c = useContext(Ctx);
  if (!c) throw new Error('useSesion se usa dentro de <ProveedorSesion>.');
  return c;
}

/** Sin sesión muestra el sitio público (portada, comunidad y acceso); con sesión, la aplicación. */
export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<UsuarioActual | null>(null);
  const [cargando, setCargando] = useState(true);
  const [aviso, setAviso] = useState('');

  useEffect(() => {
    api.yo().then(setUsuario).catch(() => setUsuario(null)).finally(() => setCargando(false));
  }, []);

  useEffect(() => {
    const vencida = () => { setUsuario(null); setAviso('Tu sesión terminó (también ocurre si entraste desde otro dispositivo: solo se permite uno a la vez). Inicia sesión de nuevo.'); };
    window.addEventListener(EVENTO_SESION_VENCIDA, vencida);
    return () => window.removeEventListener(EVENTO_SESION_VENCIDA, vencida);
  }, []);

  const cerrarSesion = useCallback(async () => {
    try { await api.logout(); } finally { setUsuario(null); setAviso(''); }
  }, []);

  if (cargando) return <div className="acceso-fondo" role="status" aria-live="polite"><p className="acceso-cargando">Cargando…</p></div>;
  if (!usuario) return <SitioPublico aviso={aviso} onEntra={(u) => { setAviso(''); setUsuario(u); }} />;
  // Cuenta recién creada, o anterior a los datos personales: se piden una vez antes de entrar a la app. (=== false: si el servidor no manda el dato, no se bloquea a nadie.)
  if (usuario.perfil_completo === false) return <CompletarPerfil usuario={usuario} alTerminar={setUsuario} alSalir={() => void cerrarSesion()} />;
  return <Ctx.Provider value={{ usuario, cerrarSesion }}><CtxOpcional.Provider value={usuario}>{children}</CtxOpcional.Provider></Ctx.Provider>;
}
