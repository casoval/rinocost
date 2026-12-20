import { useEffect, useState } from 'react';
import { api, type UsuarioActual } from '../api';
import { enlaces } from '../ruta';
import type { PublicacionTarjeta, ResumenComunidad } from '../tiposComunidad';
import { Acceso } from './Acceso';
import { LogoEmbiste } from './LogoEmbiste';
import { TarjetaPublicacion } from './TarjetaPublicacion';
import './portada.css';

const Icono = ({ d }: { d: string }) => (
  <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
);

const BENEFICIOS = [
  { icono: 'M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6', titulo: 'Del PDF al presupuesto', texto: 'Sube el formulario B-1 de la convocatoria y obtén tus ítems, cantidades y totales. Sin copiar números a mano.' },
  { icono: 'M4 19V5m0 14h16M8 16V10m4 6V7m4 9v-4', titulo: 'Precios que se explican', texto: 'Cada rendimiento dice de dónde sale. Lo que falta queda marcado como pendiente: nada se inventa.' },
  { icono: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z', titulo: 'Tú tienes la última palabra', texto: 'La ayuda automática propone, nunca impone. Todo lo puedes revisar y cambiar.' },
  { icono: 'M12 3v18M5 8l7-5 7 5M5 16l7 5 7-5', titulo: 'Tu modelo de costos', texto: 'Beneficios sociales, gastos generales, utilidad e impuestos a tu manera, listos para el formato que pide la entidad.' },
  { icono: 'M3 12h4l3-8 4 16 3-8h4', titulo: 'Planifica la obra', texto: 'Cronograma con ruta crítica, y lectura de modelos IFC/BIM para sacar cantidades.' },
  { icono: 'M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M10 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM21 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8', titulo: 'Comparte y reutiliza', texto: 'Publica tus bibliotecas y plantillas, o llévate las de otras personas: enteras o solo la parte que necesitas.' },
];

const PASOS = [
  { n: 1, titulo: 'Crea tu cuenta', texto: 'Es gratis empezar. Solo necesitas un correo.' },
  { n: 2, titulo: 'Arma tu presupuesto', texto: 'Importa la convocatoria, parte de una plantilla o empieza de cero.' },
  { n: 3, titulo: 'Entrega y comparte', texto: 'Exporta a Excel o PDF y, si quieres, publica lo que te sirvió.' },
];

/** Página principal de RinoCost: qué ofrece, en corto, y una muestra de lo que comparte la comunidad. */
export function Portada({ onEntra, aviso, alRecuperar }: { onEntra?: (u: UsuarioActual) => void; aviso?: string; alRecuperar?: (correo: string) => void } = {}) {
  const [resumen, setResumen] = useState<ResumenComunidad | null>(null);
  const [destacadas, setDestacadas] = useState<PublicacionTarjeta[] | null>(null);
  useEffect(() => {
    api.comunidadResumen().then(setResumen).catch(() => undefined);
    api.comunidadCatalogo({ orden: 'mejor_calificadas', por_pagina: 6 }).then((d) => setDestacadas(d.publicaciones)).catch(() => setDestacadas([]));
  }, []);

  return (
    <>
      <section className="pt-hero" aria-labelledby="t-hero">
        <div className="pt-contenedor pt-hero-rejilla">
          <div className="pt-hero-texto">
          <LogoEmbiste />
          <p className="pt-etiqueta">Presupuestos de obra · hecho para Bolivia</p>
          <h1 id="t-hero">Presupuesta, planifica y ahorra tiempo en cada obra.</h1>
          <p className="pt-sub">RinoCost convierte la convocatoria en un presupuesto claro, con precios que puedes explicar y una comunidad que comparte lo que ya funcionó.</p>
          <div className="pt-cta">
            <a className="boton primario pt-grande" href={enlaces.registro}>Crear cuenta gratis</a>
            <a className="boton pt-grande" href={enlaces.comunidad}>Ver la comunidad</a>
          </div>
          </div>
          {onEntra && <Acceso incrustado onEntra={onEntra} aviso={aviso} alRecuperar={alRecuperar} />}
        </div>
      </section>

      <section className="pt-seccion" aria-labelledby="t-ben">
        <div className="pt-contenedor">
          <h2 id="t-ben">Todo lo que necesitas, sin complicarte</h2>
          <ul className="pt-beneficios">
            {BENEFICIOS.map((b) => (
              <li key={b.titulo}><span className="pt-icono"><Icono d={b.icono} /></span><h3>{b.titulo}</h3><p>{b.texto}</p></li>
            ))}
          </ul>
        </div>
      </section>

      <section className="pt-seccion alterna" aria-labelledby="t-pasos">
        <div className="pt-contenedor">
          <h2 id="t-pasos">Así de simple</h2>
          <ol className="pt-pasos">
            {PASOS.map((p) => <li key={p.n}><span className="pt-num" aria-hidden="true">{p.n}</span><h3>{p.titulo}</h3><p>{p.texto}</p></li>)}
          </ol>
        </div>
      </section>

      <section className="pt-seccion" aria-labelledby="t-comu">
        <div className="pt-contenedor">
          <div className="pt-cab-comu">
            <div>
              <h2 id="t-comu">La comunidad de RinoCost</h2>
              <p className="tenue">Bibliotecas, plantillas y proyectos compartidos por otras personas. Llévalos a tu cuenta enteros o solo una parte, califícalos y comenta.</p>
            </div>
            <a className="boton" href={enlaces.comunidad}>Ver todo →</a>
          </div>
          {resumen && resumen.publicaciones > 0 && (
            <ul className="pt-cifras" aria-label="La comunidad en cifras">
              <li><strong>{resumen.publicaciones.toLocaleString('es-BO')}</strong> {resumen.publicaciones === 1 ? 'publicación' : 'publicaciones'}</li>
              <li><strong>{resumen.autores.toLocaleString('es-BO')}</strong> {resumen.autores === 1 ? 'autor' : 'autores'}</li>
              <li><strong>{resumen.llevadas.toLocaleString('es-BO')}</strong> {resumen.llevadas === 1 ? 'copia' : 'copias'} en cuentas</li>
            </ul>
          )}
          {destacadas === null && <p className="tenue" role="status">Cargando…</p>}
          {destacadas && destacadas.length === 0 && <p className="panel">Todavía no hay publicaciones. <a href={enlaces.registro}>Crea tu cuenta</a> y sé la primera persona en compartir.</p>}
          {destacadas && destacadas.length > 0 && <div className="cmx cmx-inline"><ul className="rejilla-pub">{destacadas.map((p) => <TarjetaPublicacion key={p.id} p={p} />)}</ul></div>}
        </div>
      </section>

      <section className="pt-final" aria-labelledby="t-fin">
        <div className="pt-contenedor">
          <h2 id="t-fin">Empieza tu próximo presupuesto hoy</h2>
          <p>Crea tu cuenta gratis y prueba con una plantilla de la comunidad.</p>
          <a className="boton primario pt-grande" href={enlaces.registro}>Crear cuenta gratis</a>
        </div>
      </section>
    </>
  );
}
