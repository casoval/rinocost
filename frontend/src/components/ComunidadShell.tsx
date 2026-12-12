import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { enlaces, recordarDestino, useRuta } from '../ruta';
import { useUsuarioOpcional, useSesionOpcional } from '../sesion';
import type { MiPerfilComunidad } from '../tiposComunidad';
import logoOscuro from '../assets/logo-oscuro.png';
import { Avatar } from './Avatar';
import { ComunidadRutas } from './ComunidadRutas';
import { EVENTO_PERFIL } from './EditarPerfilComunidad';
import './comunidad.css';
import './cmx.css';

interface Props {
  /** Dentro de la app: abre lo recién llevado (la biblioteca o la plantilla nueva). */
  onIrA?: (tipo: 'biblioteca' | 'plantilla', id: number) => void;
  /** Dentro de la app: vuelve a RinoCost. */
  onVolver?: () => void;
}

/**
 * La comunidad como un sitio aparte: su propia cabecera, su propio estilo y su propia navegación, sin el menú de la aplicación.
 * La ven igual las visitas (sin cuenta) y quienes tienen sesión; estos últimos además tienen su perfil y un camino de vuelta a la app.
 */
export function ComunidadShell({ onIrA, onVolver }: Props) {
  const usuario = useUsuarioOpcional();
  const sesion = useSesionOpcional();
  const ruta = useRuta();
  const [perfil, setPerfil] = useState<MiPerfilComunidad | null>(null);
  const [menu, setMenu] = useState(false);
  const caja = useRef<HTMLDivElement>(null);

  const cargarPerfil = useCallback(() => { if (usuario) api.comunidadMiPerfil().then(setPerfil).catch(() => setPerfil(null)); else setPerfil(null); }, [usuario]);
  useEffect(() => { cargarPerfil(); }, [cargarPerfil]);
  useEffect(() => { window.addEventListener(EVENTO_PERFIL, cargarPerfil); return () => window.removeEventListener(EVENTO_PERFIL, cargarPerfil); }, [cargarPerfil]);

  useEffect(() => {   // el menú se cierra con Escape o al hacer clic fuera
    if (!menu) return;
    const fuera = (e: MouseEvent) => { if (caja.current && !caja.current.contains(e.target as Node)) setMenu(false); };
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenu(false); };
    document.addEventListener('mousedown', fuera); document.addEventListener('keydown', tecla);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', tecla); };
  }, [menu]);
  useEffect(() => { setMenu(false); }, [ruta]);

  const nombre = perfil?.nombre_publico ?? usuario?.nombre ?? '';
  const irAEntrar = () => { recordarDestino(); window.location.hash = enlaces.entrar; };
  const volver = onVolver ?? (() => { window.location.hash = enlaces.inicio; });
  const enForo = ruta.pantalla === 'foro' || ruta.pantalla === 'foro-nuevo' || ruta.pantalla === 'tema';
  const enExplorar = ruta.pantalla === 'comunidad' || ruta.pantalla === 'publicacion' || ruta.pantalla === 'perfil';

  return (
    <div className="cmx cmx-pagina">
      <a className="cx-saltar" href="#contenido-comunidad" onClick={(e) => { e.preventDefault(); document.getElementById('contenido-comunidad')?.focus(); }}>Saltar al contenido</a>
      <header className="cx-cab">
        <div className="cx-cab-in">
          <a className="cx-marca" href={enlaces.comunidad} aria-label="Comunidad RinoCost, inicio">
            <img src={logoOscuro} height={28} alt="RinoCost" />
            <span className="cx-marca-texto">Comunidad</span>
          </a>
          <nav className="cx-nav" aria-label="Comunidad">
            <a href={enlaces.comunidad} aria-current={enExplorar ? 'page' : undefined}>Explorar</a>
            <a href={enlaces.foro} aria-current={enForo ? 'page' : undefined}>Foro</a>
            {usuario && <a href={enlaces.mias} aria-current={ruta.pantalla === 'mias' ? 'page' : undefined}>Mis publicaciones</a>}
          </nav>
          <div className="cx-lado">
            {usuario ? (
              <>
                <button type="button" className="cx-volver" onClick={volver}>← Volver a RinoCost</button>
                <div className="cx-cuenta" ref={caja}>
                  <button type="button" className="cx-avatar-boton" aria-haspopup="menu" aria-expanded={menu} aria-label={`Menú de ${nombre}`} onClick={() => setMenu((m) => !m)}>
                    <Avatar nombre={nombre} foto={perfil?.foto} tamano={32} />
                  </button>
                  {menu && (
                    <div className="cx-menu" role="menu">
                      <p className="cx-menu-nombre"><strong>{nombre}</strong><small>{perfil?.tiene_alias ? 'Con tu alias' : 'Con tu nombre'}</small></p>
                      <a role="menuitem" href={enlaces.perfil(usuario.id)}>Mi perfil público</a>
                      <a role="menuitem" href={enlaces.miperfil}>Editar mi perfil</a>
                      <a role="menuitem" href={enlaces.mias}>Mis publicaciones</a>
                      <hr />
                      <button type="button" role="menuitem" onClick={volver}>Volver a RinoCost</button>
                      {sesion && <button type="button" role="menuitem" onClick={() => void sesion.cerrarSesion()}>Cerrar sesión</button>}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <>
                <a className="cx-enlace" href={enlaces.inicio}>Acerca de RinoCost</a>
                <button type="button" className="cx-btn" onClick={irAEntrar}>Entrar</button>
                <a className="cx-btn primario" href={enlaces.registro} onClick={() => recordarDestino()}>Crear cuenta</a>
              </>
            )}
          </div>
        </div>
      </header>
      <main id="contenido-comunidad" tabIndex={-1} className="cx-main"><ComunidadRutas onIrA={onIrA} /></main>
      <footer className="cx-pie"><div className="cx-contenedor"><span>© {new Date().getFullYear()} RinoCost · Comunidad</span><span>Lo que se comparte aquí lo publican personas, no RinoCost. Si ves algo indebido, repórtalo desde el perfil o el comentario.</span></div></footer>
    </div>
  );
}

