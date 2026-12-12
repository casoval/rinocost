import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces } from '../ruta';
import { recordarDestino } from '../ruta';
import { useUsuarioOpcional } from '../sesion';
import type { PerfilPublicoOut } from '../tiposComunidad';
import { Avatar } from './Avatar';
import { DialogoReporte } from './DialogoReporte';
import { Estrellas } from './Estrellas';
import { IconoPin, TarjetaPublicacion } from './TarjetaPublicacion';
import './comunidad.css';
import './cmx.css';

const fecha = new Intl.DateTimeFormat('es-BO', { month: 'long', year: 'numeric' });

/** Perfil público: quién es y lo que compartió (solo lo que esta visita puede ver). No muestra correos ni datos privados. */
export function PerfilPublico({ id }: { id: number }) {
  const usuario = useUsuarioOpcional();
  const [perfil, setPerfil] = useState<PerfilPublicoOut | null>(null);
  const [error, setError] = useState('');
  const [reportando, setReportando] = useState(false);
  useEffect(() => {
    setPerfil(null); setError('');
    api.comunidadPerfil(id).then(setPerfil).catch((e) => setError(mensajeDe(e)));
  }, [id]);

  if (error) return <div className="cx-contenedor"><section className="pantalla-com"><p className="mensaje error" role="alert">{error}</p><a className="boton" href={enlaces.comunidad}>← Volver a la comunidad</a></section></div>;
  if (!perfil) return <div className="cx-contenedor"><section className="pantalla-com"><p className="tenue" role="status">Cargando…</p></section></div>;
  const e = perfil.estadisticas;
  const irAEntrar = () => { recordarDestino(); window.location.hash = enlaces.entrar; };
  return (
    <section aria-labelledby="t-perfil">
      <div className="cx-portada-perfil" aria-hidden="true" />
      <div className="cx-contenedor">
        <header className="cab-perfil">
          <Avatar nombre={perfil.nombre} foto={perfil.foto} tamano={112} className="avatar-grande" />
          <div className="cab-perfil-datos">
            <h1 id="t-perfil">{perfil.nombre}{perfil.es_yo && <span className="tp-marca"> Eres tú</span>}</h1>
            <p className="tenue cab-perfil-meta">
              {perfil.ciudad && <span className="chip-lugar"><IconoPin />{perfil.ciudad}</span>}
              <span>En RinoCost desde {fecha.format(new Date(perfil.miembro_desde))}</span>
            </p>
            {perfil.bio && <p className="perfil-bio">{perfil.bio}</p>}
          </div>
          <div className="cab-perfil-acciones">
            {perfil.es_yo && <a className="boton" href={enlaces.miperfil}>Editar mi perfil</a>}
            {perfil.puede_reportar && <button type="button" className="boton discreto" onClick={() => setReportando(true)}>Reportar</button>}
            {!usuario && <button type="button" className="boton discreto" onClick={irAEntrar} title="Para reportar a alguien necesitas una cuenta">Reportar</button>}
          </div>
        </header>
        <ul className="cifras-perfil" aria-label="Resumen">
          <li><strong>{e.publicaciones}</strong><span>{e.publicaciones === 1 ? 'publicación' : 'publicaciones'}</span></li>
          <li><strong>{e.llevadas}</strong><span>{e.llevadas === 1 ? 'copia' : 'copias'}</span></li>
          <li><Estrellas promedio={e.promedio} total={e.calificaciones} /></li>
          <li><strong>{perfil.foro.temas + perfil.foro.respuestas}</strong><span title={`${perfil.foro.temas} temas y ${perfil.foro.respuestas} respuestas`}>en el foro</span></li>
        </ul>
        <div className="pantalla-com">
          {perfil.publicaciones.length === 0
            ? <p className="panel vacio-com">{perfil.nombre} todavía no tiene publicaciones que puedas ver.</p>
            : <ul className="rejilla-pub">{perfil.publicaciones.map((p) => <TarjetaPublicacion key={p.id} p={p} />)}</ul>}
        </div>
      </div>
      {reportando && <DialogoReporte objetivo={{ usuarioId: perfil.id, nombre: perfil.nombre }} onCerrar={() => setReportando(false)} />}
    </section>
  );
}
