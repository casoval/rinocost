import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces } from '../ruta';
import type { PerfilPublicoOut } from '../tiposComunidad';
import { Estrellas } from './Estrellas';
import { TarjetaPublicacion } from './TarjetaPublicacion';
import './comunidad.css';

const fecha = new Intl.DateTimeFormat('es-BO', { month: 'long', year: 'numeric' });
const iniciales = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join('') || '?';

/** Perfil público: quién es y lo que compartió (solo lo que esta visita puede ver). No muestra correos ni datos privados. */
export function PerfilPublico({ id }: { id: number }) {
  const [perfil, setPerfil] = useState<PerfilPublicoOut | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    setPerfil(null); setError('');
    api.comunidadPerfil(id).then(setPerfil).catch((e) => setError(mensajeDe(e)));
  }, [id]);

  if (error) return <section className="pantalla-com"><p className="mensaje error" role="alert">{error}</p><a className="boton" href={enlaces.comunidad}>← Volver a la comunidad</a></section>;
  if (!perfil) return <section className="pantalla-com"><p className="tenue" role="status">Cargando…</p></section>;
  const e = perfil.estadisticas;
  return (
    <section className="pantalla-com" aria-labelledby="t-perfil">
      <p><a className="enlace-simple" href={enlaces.comunidad}>← Comunidad</a></p>
      <header className="cab-perfil">
        <span className="avatar-perfil" aria-hidden="true">{iniciales(perfil.nombre)}</span>
        <div>
          <h2 id="t-perfil">{perfil.nombre}{perfil.es_yo && <span className="tp-marca"> Eres tú</span>}</h2>
          <p className="tenue">En RinoCost desde {fecha.format(new Date(perfil.miembro_desde))}</p>
        </div>
        <ul className="cifras-perfil" aria-label="Resumen">
          <li><strong>{e.publicaciones}</strong><span>{e.publicaciones === 1 ? 'publicación' : 'publicaciones'}</span></li>
          <li><strong>{e.llevadas}</strong><span>{e.llevadas === 1 ? 'copia' : 'copias'}</span></li>
          <li><Estrellas promedio={e.promedio} total={e.calificaciones} /></li>
        </ul>
      </header>
      {perfil.publicaciones.length === 0
        ? <p className="panel vacio-com">{perfil.nombre} todavía no tiene publicaciones que puedas ver.</p>
        : <ul className="rejilla-pub">{perfil.publicaciones.map((p) => <TarjetaPublicacion key={p.id} p={p} />)}</ul>}
    </section>
  );
}
