import { useEffect, useRef, useState, type ReactNode } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces, recordarDestino } from '../ruta';
import { hace, plural, trozos } from '../formatoForo';
import { useUsuarioOpcional } from '../sesion';
import type { CategoriaForo, OrdenForo, ResumenForo, TemaTarjeta, TemasOut } from '../tiposComunidad';
import { Avatar } from './Avatar';
import './comunidad.css';
import './cmx.css';
import './foro.css';

const ORDENES: { id: OrdenForo; texto: string }[] = [
  { id: 'actividad', texto: 'Con actividad reciente' }, { id: 'recientes', texto: 'Más nuevos' }, { id: 'sin_respuesta', texto: 'Sin respuesta' },
  { id: 'resueltos', texto: 'Resueltos' }, { id: 'populares', texto: 'Más comentados' },
];

/** Un mensaje del foro: párrafos respetados y solo los enlaces http(s) son clicables (nunca se inserta HTML). */
export function TextoForo({ texto }: { texto: string }): ReactNode {
  return (
    <p className="foro-texto">
      {trozos(texto).map((t, i) => t.tipo === 'enlace'
        ? <a key={i} href={t.valor} target="_blank" rel="noopener noreferrer nofollow ugc">{t.valor}</a>
        : <span key={i}>{t.valor}</span>)}
    </p>
  );
}

export function EtiquetasTema({ t }: { t: Pick<TemaTarjeta, 'fijado' | 'resuelto' | 'estado'> }) {
  return (
    <>
      {t.fijado && <span className="foro-etq fijado" title="Fijado por el equipo">📌 Fijado</span>}
      {t.resuelto && <span className="foro-etq resuelto">✓ Resuelto</span>}
      {t.estado === 'cerrado' && <span className="foro-etq cerrado">Cerrado</span>}
      {t.estado === 'oculto' && <span className="foro-etq oculto">Retirado</span>}
    </>
  );
}

/** Foro de la comunidad: la gente abre temas por categoría, responde y marca lo que le sirvió. Se puede leer sin cuenta. */
export function Foro() {
  const usuario = useUsuarioOpcional();
  const [resumen, setResumen] = useState<ResumenForo | null>(null);
  const [categoria, setCategoria] = useState<CategoriaForo | ''>('');
  const [q, setQ] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [orden, setOrden] = useState<OrdenForo>('actividad');
  const [mios, setMios] = useState(false);
  const [pagina, setPagina] = useState(1);
  const [datos, setDatos] = useState<TemasOut | null>(null);
  const [error, setError] = useState('');
  const pedido = useRef(0);

  useEffect(() => { api.foroResumen().then(setResumen).catch(() => undefined); }, []);
  useEffect(() => {   // espera a que la persona deje de escribir
    const t = window.setTimeout(() => { setBusqueda(q.trim()); setPagina(1); }, 300);
    return () => window.clearTimeout(t);
  }, [q]);
  useEffect(() => {
    const mio = ++pedido.current;
    setError('');
    api.foroTemas({ categoria, q: busqueda, orden, pagina, por_pagina: 15, mios })
      .then((d) => { if (mio === pedido.current) setDatos(d); })
      .catch((e) => { if (mio === pedido.current) setError(mensajeDe(e)); });
  }, [categoria, busqueda, orden, pagina, mios]);

  const paginas = datos ? Math.max(1, Math.ceil(datos.total / datos.por_pagina)) : 1;
  const hayFiltros = Boolean(categoria || busqueda || mios || orden !== 'actividad');
  const limpiar = () => { setCategoria(''); setQ(''); setBusqueda(''); setOrden('actividad'); setMios(false); setPagina(1); };
  const elegirCategoria = (c: CategoriaForo | '') => { setCategoria(c); setPagina(1); };
  const abrirNuevo = () => {
    if (!usuario) recordarDestino();
    window.location.hash = usuario ? enlaces.foroNuevo : enlaces.entrar;
  };
  const actual = resumen?.categorias.find((c) => c.id === categoria);

  return (
    <>
      <section className="cx-hero foro-hero" aria-labelledby="t-foro">
        <div className="cx-hero-in cx-contenedor">
          <h1 id="t-foro">Foro: pregunta, responde y aprende de otras obras.</h1>
          <p className="cx-sub">Presupuestos, rendimientos, licitaciones, cronogramas… Abre un tema, cuenta lo que te pasó y deja que colegas te den una mano.</p>
          <div className="cx-hero-fila">
            <div className="cx-busca">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar en el foro" placeholder="Busca un tema: «rendimiento contrapiso», «formulario B-2»…" />
            </div>
            <button type="button" className="boton primario foro-nuevo" onClick={abrirNuevo}>＋ Nuevo tema</button>
          </div>
          {resumen && resumen.temas > 0 && (
            <ul className="cx-cifras" aria-label="El foro en cifras">
              <li><strong>{resumen.temas.toLocaleString('es-BO')}</strong> {resumen.temas === 1 ? 'tema' : 'temas'}</li>
              <li><strong>{resumen.respuestas.toLocaleString('es-BO')}</strong> {resumen.respuestas === 1 ? 'respuesta' : 'respuestas'}</li>
              <li><strong>{resumen.participantes.toLocaleString('es-BO')}</strong> {resumen.participantes === 1 ? 'persona participa' : 'personas participan'}</li>
            </ul>
          )}
        </div>
      </section>

      <div className="cx-contenedor">
        <div className="foro-cuerpo">
          <aside className="foro-lateral" aria-label="Categorías">
            <h2 className="foro-lateral-t">Categorías</h2>
            <ul className="foro-cats">
              <li>
                <button type="button" className={categoria === '' ? 'foro-cat activa' : 'foro-cat'} aria-pressed={categoria === ''} onClick={() => elegirCategoria('')}>
                  <span>Todas</span>{resumen && <span className="foro-cat-n">{resumen.temas}</span>}
                </button>
              </li>
              {resumen?.categorias.map((c) => (
                <li key={c.id}>
                  <button type="button" className={categoria === c.id ? 'foro-cat activa' : 'foro-cat'} aria-pressed={categoria === c.id} title={c.descripcion} onClick={() => elegirCategoria(c.id)}>
                    <span>{c.titulo}</span><span className="foro-cat-n">{c.temas}</span>
                  </button>
                </li>
              ))}
            </ul>
            <p className="tenue foro-reglas">Sé amable y concreto. No publiques datos personales ni publicidad. Si ves algo indebido, repórtalo.</p>
          </aside>

          <section className="foro-lista-col" aria-label="Temas">
            {actual && <p className="foro-cat-desc"><strong>{actual.titulo}.</strong> {actual.descripcion}</p>}
            <div className="foro-filtros">
              {usuario && (
                <button type="button" className={mios ? 'boton chico foro-mios activo' : 'boton chico foro-mios'} aria-pressed={mios} onClick={() => { setMios(!mios); setPagina(1); }}>
                  Mis temas
                </button>
              )}
              <label className="orden-com">Ordenar
                <select value={orden} onChange={(e) => { setOrden(e.target.value as OrdenForo); setPagina(1); }}>
                  {ORDENES.map((o) => <option key={o.id} value={o.id}>{o.texto}</option>)}
                </select>
              </label>
              {hayFiltros && <button type="button" className="enlace" onClick={limpiar}>Quitar filtros</button>}
            </div>

            {error && <p className="mensaje error" role="alert">{error}</p>}
            {!datos && !error && <p className="tenue" role="status">Cargando…</p>}
            {datos && datos.temas.length === 0 && (
              <div className="panel vacio-com">
                <p>{hayFiltros ? 'No hay temas con esos filtros.' : 'Todavía no hay temas. ¡Abre el primero y rompe el hielo!'}</p>
                {hayFiltros ? <button type="button" className="boton" onClick={limpiar}>Quitar filtros</button> : <button type="button" className="boton primario" onClick={abrirNuevo}>＋ Nuevo tema</button>}
              </div>
            )}
            {datos && datos.temas.length > 0 && (
              <>
                <p className="tenue" role="status">{plural(datos.total, 'tema', 'temas')}</p>
                <ul className="foro-temas">
                  {datos.temas.map((t) => <FilaTema key={t.id} t={t} />)}
                </ul>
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
      </div>
    </>
  );
}

function FilaTema({ t }: { t: TemaTarjeta }) {
  return (
    <li className={['foro-tema', t.fijado && 'fijado', t.resuelto && 'resuelto'].filter(Boolean).join(' ')}>
      <Avatar nombre={t.autor.nombre} foto={t.autor.foto} tamano={38} />
      <div className="foro-tema-cuerpo">
        <h3><a href={enlaces.tema(t.id)}>{t.titulo}</a></h3>
        <p className="foro-extracto">{t.extracto}</p>
        <p className="foro-meta">
          <EtiquetasTema t={t} />
          <span className="foro-etq cat">{t.categoria_titulo}</span>
          <span>{t.autor.nombre}{t.autor.ciudad ? ` · ${t.autor.ciudad}` : ''}</span>
          <span>{hace(t.creado_en)}</span>
        </p>
      </div>
      <dl className="foro-cifras" aria-label="Actividad del tema">
        <div><dt>Respuestas</dt><dd>{t.respuestas}</dd></div>
        <div><dt>Me sirvió</dt><dd>{t.me_sirve}</dd></div>
        <div className="foro-ultima"><dt>Última actividad</dt><dd>{hace(t.ultima_actividad)}</dd></div>
      </dl>
    </li>
  );
}
