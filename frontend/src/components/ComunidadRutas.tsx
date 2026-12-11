import { useEffect } from 'react';
import { useRuta } from '../ruta';
import { Comunidad } from './Comunidad';
import { MisPublicaciones } from './MisPublicaciones';
import { PerfilPublico } from './PerfilPublico';
import { PublicacionVista } from './PublicacionVista';

/** Las pantallas de la comunidad según el «#» de la dirección. Se usa igual en el sitio público y dentro de la app. */
export function ComunidadRutas({ onIrA }: { onIrA?: (tipo: 'biblioteca' | 'plantilla', id: number) => void }) {
  const ruta = useRuta();
  useEffect(() => { window.scrollTo(0, 0); }, [ruta.pantalla, 'id' in ruta ? ruta.id : 0]);
  switch (ruta.pantalla) {
    case 'publicacion': return <PublicacionVista id={ruta.id} onIrA={onIrA} />;
    case 'perfil': return <PerfilPublico id={ruta.id} />;
    case 'mias': return <MisPublicaciones />;
    default: return <Comunidad />;
  }
}
