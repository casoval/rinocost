import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces } from '../ruta';
import type { PublicacionTarjeta } from '../tiposComunidad';
import { TarjetaPublicacion } from './TarjetaPublicacion';
import './comunidad.css';
import './cmx.css';

/** Todo lo que la persona publicó, en cualquier visibilidad. Desde cada una se administra quién la ve, los comentarios y se quita. */
export function MisPublicaciones() {
  const [lista, setLista] = useState<PublicacionTarjeta[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.comunidadMias().then(setLista).catch((e) => setError(mensajeDe(e))); }, []);
  return (
    <section className="pantalla-com" aria-labelledby="t-mias">
      <p><a className="enlace-simple" href={enlaces.comunidad}>← Comunidad</a></p>
      <header className="cab-com">
        <div>
          <h2 id="t-mias">Mis publicaciones</h2>
          <p className="tenue">Para publicar algo nuevo, vuelve a RinoCost, ve a <strong>Bibliotecas</strong> (o a Plantillas) y usa «Publicar en la comunidad». Abre una publicación para cambiar quién la ve, sus precios, activar o desactivar los comentarios o quitarla.</p>
        </div>
        <a className="boton" href={enlaces.miperfil}>Editar mi perfil</a>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!lista && !error && <p className="tenue" role="status">Cargando…</p>}
      {lista && lista.length === 0 && <p className="panel vacio-com">Todavía no has publicado nada.</p>}
      {lista && lista.length > 0 && <ul className="rejilla-pub">{lista.map((p) => <TarjetaPublicacion key={p.id} p={p} />)}</ul>}
    </section>
  );
}
