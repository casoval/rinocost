import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { useUsuarioOpcional } from '../sesion';
import { enlaces } from '../ruta';
import type { CatalogoOut, OrdenCatalogo, TipoPublicacion } from '../tiposComunidad';
import { TarjetaPublicacion } from './TarjetaPublicacion';
import './comunidad.css';

const TIPOS: { id: TipoPublicacion | ''; texto: string }[] = [
  { id: '', texto: 'Todo' }, { id: 'biblioteca', texto: 'Bibliotecas' }, { id: 'plantilla', texto: 'Plantillas' }, { id: 'proyecto', texto: 'Proyectos' },
];
const ORDENES: { id: OrdenCatalogo; texto: string }[] = [
  { id: 'recientes', texto: 'Más recientes' }, { id: 'mejor_calificadas', texto: 'Mejor calificadas' }, { id: 'mas_llevadas', texto: 'Más llevadas' },
];

/** Catálogo de la comunidad: buscar, filtrar por tipo y ordenar. Se puede mirar sin cuenta. */
export function Comunidad() {
  const usuario = useUsuarioOpcional();
  const [q, setQ] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [tipo, setTipo] = useState<TipoPublicacion | ''>('');
  const [orden, setOrden] = useState<OrdenCatalogo>('recientes');
  const [pagina, setPagina] = useState(1);
  const [datos, setDatos] = useState<CatalogoOut | null>(null);
  const [error, setError] = useState('');
  const pedido = useRef(0);

  useEffect(() => {   // espera a que la persona deje de escribir
    const t = window.setTimeout(() => { setBusqueda(q.trim()); setPagina(1); }, 300);
    return () => window.clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const mio = ++pedido.current;
    setError('');
    api.comunidadCatalogo({ q: busqueda, tipo, orden, pagina, por_pagina: 12 })
      .then((d) => { if (mio === pedido.current) setDatos(d); })
      .catch((e) => { if (mio === pedido.current) setError(mensajeDe(e)); });
  }, [busqueda, tipo, orden, pagina]);

  const paginas = datos ? Math.max(1, Math.ceil(datos.total / datos.por_pagina)) : 1;
  return (
    <section className="pantalla-com" aria-labelledby="t-com">
      <header className="cab-com">
        <div>
          <h2 id="t-com">Comunidad</h2>
          <p className="tenue">Bibliotecas, plantillas y proyectos que comparten otras personas. Mira lo que hay, llévalo a tu cuenta (todo o solo una parte) y califícalo para ayudar a los demás.</p>
        </div>
        {usuario && <a className="boton" href={enlaces.mias}>Mis publicaciones</a>}
      </header>

      <div className="filtros-com">
        <input type="search" className="campo" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar en la comunidad" placeholder="Buscar por título, descripción o autor" />
        <div className="pestanas-com" role="tablist" aria-label="Tipo">
          {TIPOS.map((t) => (
            <button key={t.id || 'todo'} type="button" role="tab" aria-selected={tipo === t.id} className="pestana-com" onClick={() => { setTipo(t.id); setPagina(1); }}>{t.texto}</button>
          ))}
        </div>
        <label className="orden-com">Ordenar
          <select value={orden} onChange={(e) => { setOrden(e.target.value as OrdenCatalogo); setPagina(1); }}>
            {ORDENES.map((o) => <option key={o.id} value={o.id}>{o.texto}</option>)}
          </select>
        </label>
      </div>

      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!datos && !error && <p className="tenue" role="status">Cargando…</p>}
      {datos && datos.publicaciones.length === 0 && (
        <p className="panel vacio-com">
          {busqueda || tipo ? 'No hay publicaciones con esos filtros.' : 'Todavía no hay nada publicado. ¡Sé la primera persona en compartir una biblioteca o una plantilla!'}
        </p>
      )}
      {datos && datos.publicaciones.length > 0 && (
        <>
          <p className="tenue" role="status">{datos.total.toLocaleString('es-BO')} {datos.total === 1 ? 'resultado' : 'resultados'}</p>
          <ul className="rejilla-pub">{datos.publicaciones.map((p) => <TarjetaPublicacion key={p.id} p={p} />)}</ul>
          {paginas > 1 && (
            <nav className="paginacion" aria-label="Páginas">
              <button type="button" className="boton" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>← Anterior</button>
              <span className="tenue">Página {pagina} de {paginas}</span>
              <button type="button" className="boton" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Siguiente →</button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
