import { enlaces } from '../ruta';
import { antiguedadPrecios, fechaCorta } from '../formatoComunidad';
import type { PublicacionTarjeta, TipoPublicacion } from '../tiposComunidad';
import { Avatar } from './Avatar';
import { Estrellas } from './Estrellas';
import './comunidad.css';
import './cmx.css';

export const NOMBRE_TIPO: Record<TipoPublicacion, string> = { biblioteca: 'Biblioteca', plantilla: 'Plantilla', proyecto: 'Proyecto' };

const ICONO_TIPO: Record<TipoPublicacion, string> = {
  biblioteca: 'M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM20 17v4H6.5A2.5 2.5 0 0 1 4 18.5',
  plantilla: 'M12 3 3 8l9 5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5',
  proyecto: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
};

export const IconoTipo = ({ tipo, tamano = 22 }: { tipo: TipoPublicacion; tamano?: number }) => (
  <svg viewBox="0 0 24 24" width={tamano} height={tamano} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONO_TIPO[tipo]} /></svg>
);

export const IconoPin = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 22s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z" /><circle cx="12" cy="10" r="2.5" /></svg>
);

const n = (v: number) => v.toLocaleString('es-BO');
const plural = (v: number, uno: string, varios: string) => `${n(v)} ${v === 1 ? uno : varios}`;

export function cifrasTexto(p: PublicacionTarjeta): string {
  const c = p.cifras;
  return p.tipo === 'biblioteca'
    ? `${plural(c.items, 'ítem', 'ítems')} · ${plural(c.recursos ?? 0, 'recurso', 'recursos')}`
    : `${plural(c.modulos ?? 0, 'módulo', 'módulos')} · ${plural(c.items, 'ítem', 'ítems')}`;
}

/** Ciudad de los precios y cuánto hace que están al día; si hace mucho, se marca para que nadie los use sin saberlo. */
export function DatosPrecios({ p }: { p: PublicacionTarjeta }) {
  const a = antiguedadPrecios(p.precios);
  if (!p.precios.ciudad && !a) return null;
  return (
    <p className="tp-precios">
      {p.precios.ciudad && <span className="chip-lugar"><IconoPin />{p.precios.ciudad}{p.precios.moneda ? ` · ${p.precios.moneda}` : ''}</span>}
      {a && p.precios.fecha && <span className={a.viejo ? 'chip-fecha vieja' : 'chip-fecha'} title={`Precios al día el ${fechaCorta(p.precios.fecha)}`}>Precios {a.texto}</span>}
    </p>
  );
}

/** Una publicación en el catálogo o en un perfil. Todo el recuadro lleva a su página. */
export function TarjetaPublicacion({ p }: { p: PublicacionTarjeta }) {
  return (
    <li className={`tarjeta-pub tipo-${p.tipo}`}>
      <div className="tp-portada" aria-hidden="true">
        <span className="tp-icono"><IconoTipo tipo={p.tipo} /></span>
      </div>
      <div className="tp-cuerpo">
        <div className="tp-cab">
          <span className={`tp-tipo ${p.tipo}`}>{NOMBRE_TIPO[p.tipo]}</span>
          {p.visibilidad === 'usuarios' && !p.es_mia && <span className="tp-marca">Compartida contigo</span>}
          {p.es_mia && <span className="tp-marca">Tuya</span>}
          {p.estado === 'retirada' && <span className="tp-marca aviso">Retirada</span>}
        </div>
        <h3><a className="tp-enlace" href={enlaces.publicacion(p.id)}>{p.titulo}</a></h3>
        <p className="tp-desc">{p.descripcion || 'Sin descripción.'}</p>
        <DatosPrecios p={p} />
        <p className="tp-cifras">{cifrasTexto(p)}</p>
        <div className="tp-pie">
          <Estrellas promedio={p.calificacion.promedio} total={p.calificacion.total} />
          <span className="tenue" title="Personas que la llevaron a su cuenta">{plural(p.llevadas, 'copia', 'copias')}</span>
        </div>
        <p className="tp-autor"><Avatar nombre={p.autor.nombre} foto={p.autor.foto} tamano={24} /><a href={enlaces.perfil(p.autor.id)}>{p.autor.nombre}</a></p>
      </div>
    </li>
  );
}
