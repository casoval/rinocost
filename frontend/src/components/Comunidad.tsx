import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { useUsuarioOpcional } from '../sesion';
import { enlaces } from '../ruta';
import type { CatalogoOut, OrdenCatalogo, ResumenComunidad, TipoPublicacion } from '../tiposComunidad';
import { IconoTipo, TarjetaPublicacion } from './TarjetaPublicacion';
import './comunidad.css';
import './cmx.css';

const TIPOS: { id: TipoPublicacion | ''; texto: string }[] = [
  { id: '', texto: 'Todo' }, { id: 'biblioteca', texto: 'Bibliotecas' }, { id: 'plantilla', texto: 'Plantillas' }, { id: 'proyecto', texto: 'Proyectos' },
];
const ORDENES: { id: OrdenCatalogo; texto: string }[] = [
  { id: 'recientes', texto: 'Más recientes' }, { id: 'mejor_calificadas', texto: 'Mejor calificadas' }, { id: 'mas_llevadas', texto: 'Más llevadas' },
];
const cifra = (v: number) => v.toLocaleString('es-BO');

/** Catálogo de la comunidad: buscar, filtrar por tipo y ciudad, y ordenar. Se puede mirar sin cuenta. */
export function Comunidad() {
  const usuario = useUsuarioOpcional();
  const [q, setQ] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [tipo, setTipo] = useState<TipoPublicacion | ''>('');
  const [ciudad, setCiudad] = useState('');
  const [orden, setOrden] = useState<OrdenCatalogo>('recientes');
  const [pagina, setPagina] = useState(1);
  const [datos, setDatos] = useState<CatalogoOut | null>(null);
  const [resumen, setResumen] = useState<ResumenComunidad | null>(null);
  const [error, setError] = useState('');
  const pedido = useRef(0);

  useEffect(() => { api.comunidadResumen().then(setResumen).catch(() => undefined); }, []);
  useEffect(() => {   // espera a que la persona deje de escribir
    const t = window.setTimeout(() => { setBusqueda(q.trim()); setPagina(1); }, 300);
    return () => window.clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const mio = ++pedido.current;
    setError('');
    api.comunidadCatalogo({ q: busqueda, tipo, orden, ciudad, pagina, por_pagina: 12 })
      .then((d) => { if (mio === pedido.current) setDatos(d); })
      .catch((e) => { if (mio === pedido.current) setError(mensajeDe(e)); });
  }, [busqueda, tipo, orden, ciudad, pagina]);

  const paginas = datos ? Math.max(1, Math.ceil(datos.total / datos.por_pagina)) : 1;
  const hayFiltros = Boolean(busqueda || tipo || ciudad);
  const limpiar = () => { setQ(''); setBusqueda(''); setTipo(''); setCiudad(''); setPagina(1); };
  return (
    <>
      <section className="cx-hero" aria-labelledby="t-com">
        <div className="cx-hero-in cx-contenedor">
          <p className="cx-etiqueta">Comunidad RinoCost</p>
          <h1 id="t-com">Lo que ya funcionó en otras obras, listo para llevar a la tuya.</h1>
          <p className="cx-sub">Bibliotecas de precios, plantillas y proyectos que comparten colegas. Llévalos a tu cuenta enteros o solo la parte que necesitas, y ayuda a otros calificando.</p>
          <div className="cx-busca">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar en la comunidad" placeholder="Busca por título, ciudad, descripción o autor…" />
          </div>
          {resumen && resumen.publicaciones > 0 && (
            <ul className="cx-cifras" aria-label="La comunidad en cifras">
              <li><strong>{cifra(resumen.publicaciones)}</strong> {resumen.publicaciones === 1 ? 'publicación' : 'publicaciones'}</li>
              <li><strong>{cifra(resumen.autores)}</strong> {resumen.autores === 1 ? 'autor' : 'autores'}</li>
              <li><strong>{cifra(resumen.llevadas)}</strong> {resumen.llevadas === 1 ? 'copia' : 'copias'} en cuentas</li>
            </ul>
          )}
        </div>
      </section>

      <div className="cx-contenedor">
        <section className="pantalla-com cx-catalogo" aria-label="Catálogo">
          <div className="cx-filtros">
            <div className="pestanas-com" role="tablist" aria-label="Tipo">
              {TIPOS.map((t) => (
                <button key={t.id || 'todo'} type="button" role="tab" aria-selected={tipo === t.id} className="pestana-com" onClick={() => { setTipo(t.id); setPagina(1); }}>
                  {t.id && <IconoTipo tipo={t.id} tamano={16} />}{t.texto}
                </button>
              ))}
            </div>
            <div className="cx-selectores">
              {resumen && resumen.ciudades.length > 0 && (
                <label className="orden-com">Ciudad de los precios
                  <select value={ciudad} onChange={(e) => { setCiudad(e.target.value); setPagina(1); }}>
                    <option value="">Todas</option>
                    {resumen.ciudades.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
              )}
              <label className="orden-com">Ordenar
                <select value={orden} onChange={(e) => { setOrden(e.target.value as OrdenCatalogo); setPagina(1); }}>
                  {ORDENES.map((o) => <option key={o.id} value={o.id}>{o.texto}</option>)}
                </select>
              </label>
            </div>
          </div>

          {error && <p className="mensaje error" role="alert">{error}</p>}
          {!datos && !error && <p className="tenue" role="status">Cargando…</p>}
          {datos && datos.publicaciones.length === 0 && (
            <div className="panel vacio-com">
              <p>{hayFiltros ? 'No hay publicaciones con esos filtros.' : 'Todavía no hay nada publicado. ¡Sé la primera persona en compartir una biblioteca o una plantilla!'}</p>
              {hayFiltros && <button type="button" className="boton" onClick={limpiar}>Quitar filtros</button>}
              {!hayFiltros && !usuario && <a className="boton primario" href={enlaces.registro}>Crear cuenta gratis</a>}
            </div>
          )}
          {datos && datos.publicaciones.length > 0 && (
            <>
              <p className="tenue" role="status">{cifra(datos.total)} {datos.total === 1 ? 'resultado' : 'resultados'}</p>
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
      </div>
    </>
  );
}
