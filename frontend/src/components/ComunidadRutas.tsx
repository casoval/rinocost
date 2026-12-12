import { useEffect } from 'react';
import { useRuta } from '../ruta';
import { Comunidad } from './Comunidad';
import { Foro } from './Foro';
import { ForoTemaNuevo } from './ForoTemaNuevo';
import { ForoTemaVista } from './ForoTemaVista';
import { EditarPerfilComunidad } from './EditarPerfilComunidad';
import { MisPublicaciones } from './MisPublicaciones';
import { PerfilPublico } from './PerfilPublico';
import { PublicacionVista } from './PublicacionVista';

/** Las pantallas de la comunidad según el «#» de la dirección. Las muestra <ComunidadShell>, igual para visitas y para quien tiene sesión. */
export function ComunidadRutas({ onIrA }: { onIrA?: (tipo: 'biblioteca' | 'plantilla', id: number) => void }) {
  const ruta = useRuta();
  useEffect(() => { window.scrollTo(0, 0); }, [ruta.pantalla, 'id' in ruta ? ruta.id : 0]);
  switch (ruta.pantalla) {
    case 'foro': return <Foro />;
    case 'foro-nuevo': return <div className="cx-contenedor"><ForoTemaNuevo /></div>;
    case 'tema': return <div className="cx-contenedor"><ForoTemaVista id={ruta.id} /></div>;
    case 'publicacion': return <div className="cx-contenedor"><PublicacionVista id={ruta.id} onIrA={onIrA} /></div>;
    case 'perfil': return <PerfilPublico id={ruta.id} />;
    case 'mias': return <div className="cx-contenedor"><MisPublicaciones /></div>;
    case 'miperfil': return <div className="cx-contenedor"><EditarPerfilComunidad /></div>;
    default: return <Comunidad />;
  }
}
