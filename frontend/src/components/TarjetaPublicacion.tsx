import { enlaces } from '../ruta';
import type { PublicacionTarjeta, TipoPublicacion } from '../tiposComunidad';
import { Estrellas } from './Estrellas';
import './comunidad.css';

export const NOMBRE_TIPO: Record<TipoPublicacion, string> = { biblioteca: 'Biblioteca', plantilla: 'Plantilla', proyecto: 'Proyecto' };

const n = (v: number) => v.toLocaleString('es-BO');
const plural = (v: number, uno: string, varios: string) => `${n(v)} ${v === 1 ? uno : varios}`;

export function cifrasTexto(p: PublicacionTarjeta): string {
  const c = p.cifras;
  return p.tipo === 'biblioteca'
    ? `${plural(c.items, 'ítem', 'ítems')} · ${plural(c.recursos ?? 0, 'recurso', 'recursos')}`
    : `${plural(c.modulos ?? 0, 'módulo', 'módulos')} · ${plural(c.items, 'ítem', 'ítems')}`;
}

/** Una publicación en el catálogo o en un perfil. Todo el recuadro lleva a su página. */
export function TarjetaPublicacion({ p }: { p: PublicacionTarjeta }) {
  return (
    <li className="tarjeta-pub">
      <div className="tp-cab">
        <span className={`tp-tipo ${p.tipo}`}>{NOMBRE_TIPO[p.tipo]}</span>
        {p.visibilidad === 'usuarios' && !p.es_mia && <span className="tp-marca">Compartida contigo</span>}
        {p.es_mia && <span className="tp-marca">Tuya</span>}
        {p.estado === 'retirada' && <span className="tp-marca aviso">Retirada</span>}
      </div>
      <h3><a className="tp-enlace" href={enlaces.publicacion(p.id)}>{p.titulo}</a></h3>
      <p className="tp-desc">{p.descripcion || 'Sin descripción.'}</p>
      <p className="tp-cifras">{cifrasTexto(p)}</p>
      <div className="tp-pie">
        <Estrellas promedio={p.calificacion.promedio} total={p.calificacion.total} />
        <span className="tenue" title="Personas que la llevaron a su cuenta">{plural(p.llevadas, 'copia', 'copias')}</span>
      </div>
      <p className="tp-autor tenue">de <a href={enlaces.perfil(p.autor.id)}>{p.autor.nombre}</a></p>
    </li>
  );
}
