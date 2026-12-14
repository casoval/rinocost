import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { BibliotecaOut } from '../types';
import { useUsuarioOpcional } from '../sesion';
import { enlaces, recordarDestino } from '../ruta';
import { usePublicaciones } from '../publicaciones';
import type { ContenidoBiblioteca, ContenidoProyecto, LlevarOut, PublicacionDetalle } from '../tiposComunidad';
import { antiguedadPrecios, fechaCorta } from '../formatoComunidad';
import { importe, nombreMoneda, vistaActual } from '../moneda';
import { SelectorMonedaVista } from './SelectorMonedaVista';
import { Avatar } from './Avatar';
import { DialogoReporte, type ObjetivoReporte } from './DialogoReporte';
import { EntradaEstrellas, Estrellas } from './Estrellas';
import { FormularioPublicacion } from './FormularioPublicacion';
import { ContenidoBib, ContenidoProy } from './ContenidoCompartido';
import { IconoPin, IconoTipo, NOMBRE_TIPO, cifrasTexto } from './TarjetaPublicacion';
import './comunidad.css';
import './cmx.css';
import { confirmar, pedirTexto } from '../avisos';

const fecha = new Intl.DateTimeFormat('es-BO', { dateStyle: 'medium' });
const fechaHora = new Intl.DateTimeFormat('es-BO', { dateStyle: 'medium', timeStyle: 'short' });
interface Seleccion { items: Set<number>; modulos: Set<number> }
const vacia = (): Seleccion => ({ items: new Set(), modulos: new Set() });

interface Props {
  id: number;
  /** Dentro de la app: abre lo recién llevado (la biblioteca o la plantilla nueva). */
  onIrA?: (tipo: 'biblioteca' | 'plantilla', id: number) => void;
}

/** Una publicación: ficha, vista previa del contenido (con selección para llevar solo una parte), calificación y comentarios. */
export function PublicacionVista({ id, onIrA }: Props) {
  const usuario = useUsuarioOpcional();
  const { recargar: recargarMias } = usePublicaciones();
  const [det, setDet] = useState<PublicacionDetalle | null>(null);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState<{ texto: string; error?: boolean } | null>(null);
  const [seleccion, setSeleccion] = useState<Seleccion>(vacia);
  const [reporte, setReporte] = useState<ObjetivoReporte | null>(null);

  const cargar = useCallback(async () => {
    try { setDet(await api.comunidadPublicacion(id)); setError(''); } catch (e) { setDet(null); setError(mensajeDe(e)); }
  }, [id]);
  useEffect(() => { setDet(null); setAviso(null); setSeleccion(vacia()); void cargar(); }, [cargar]);

  const irAEntrar = () => { recordarDestino(); window.location.hash = enlaces.entrar; };

  if (error) return <section className="pantalla-com"><p className="mensaje error" role="alert">{error}</p><a className="boton" href={enlaces.comunidad}>← Volver a la comunidad</a></section>;
  if (!det) return <section className="pantalla-com"><p className="tenue" role="status">Cargando…</p></section>;

  const dist = det.distribucion;
  const total = det.calificacion.total;
  const esAutor = det.es_mia;
  const hecho = (texto: string, esError = false) => setAviso({ texto, error: esError });

  async function accion(fn: () => Promise<unknown>, ok?: string) {
    try { await fn(); await cargar(); if (ok) hecho(ok); } catch (e) { hecho(mensajeDe(e), true); }
  }

  return (
    <article className="pantalla-com pub-detalle" aria-labelledby="t-pub">
      <p><a className="enlace-simple" href={enlaces.comunidad}>← Comunidad</a></p>
      {det.estado === 'retirada' && <p className="mensaje error" role="alert">Esta publicación fue retirada por el administrador{det.motivo_retiro ? `: ${det.motivo_retiro}` : '.'} Solo tú y la administración la ven.</p>}
      {aviso && <p className={aviso.error ? 'mensaje error' : 'mensaje'} role={aviso.error ? 'alert' : 'status'}>{aviso.texto}</p>}

      <header className="cab-pub">
        <div>
          <p className="tp-cab"><span className={`tp-tipo ${det.tipo}`}><IconoTipo tipo={det.tipo} tamano={14} />{NOMBRE_TIPO[det.tipo]}</span>
            {det.visibilidad === 'usuarios' && <span className="tp-marca">{esAutor ? 'Compartida con personas elegidas' : 'Compartida contigo'}</span>}
            {det.visibilidad === 'privada' && <span className="tp-marca">Privada</span>}</p>
          <h2 id="t-pub">{det.titulo}</h2>
          <p className="pub-autor">
            <Avatar nombre={det.autor.nombre} foto={det.autor.foto} tamano={40} />
            <span><a href={enlaces.perfil(det.autor.id)}><strong>{det.autor.nombre}</strong></a>
              <small className="tenue">{det.autor.ciudad ? `${det.autor.ciudad} · ` : ''}publicada el {fecha.format(new Date(det.creado_en))}</small></span>
          </p>
          <p className="tenue">{cifrasTexto(det)} · {det.llevadas.toLocaleString('es-BO')} {det.llevadas === 1 ? 'copia' : 'copias'}</p>
          {det.descripcion && <p className="pub-desc">{det.descripcion}</p>}
          <FichaPrecios det={det} />
          {det.puede_reportar && <p><button type="button" className="enlace discreto" onClick={() => setReporte({ usuarioId: det.autor.id, nombre: det.autor.nombre, publicacionId: det.id, contexto: `su publicación «${det.titulo}»` })}>Reportar esta publicación</button></p>}
        </div>
        <div className="pub-valoracion">
          <Estrellas promedio={det.calificacion.promedio} total={total} />
          <ul className="distribucion" aria-label="Cómo se repartieron las calificaciones">
            {([5, 4, 3, 2, 1] as const).map((n) => (
              <li key={n}><span>{n}★</span><span className="barra"><span style={{ width: total ? `${(dist[String(n) as '1'] / total) * 100}%` : 0 }} /></span><span className="tenue">{dist[String(n) as '1']}</span></li>
            ))}
          </ul>
        </div>
      </header>

      <Llevar det={det} seleccion={seleccion} usuario={usuario !== null} onEntrar={irAEntrar} onIrA={onIrA} onListo={() => { void cargar(); void recargarMias().catch(() => undefined); }} />

      {usuario && usuario.rol === 'admin' && (
        <p className="acciones">
          {det.estado === 'activa'
            ? <button type="button" className="boton peligro" onClick={async () => { const m = await pedirTexto({ titulo: 'Retirar de la comunidad', etiqueta: 'Motivo del retiro (lo verá la persona autora)', opcional: true, aceptar: 'Retirar' }); if (m !== null) void accion(() => api.comunidadRetirar(det.id, m), 'Publicación retirada.'); }}>Retirar de la comunidad</button>
            : <button type="button" className="boton" onClick={() => void accion(() => api.comunidadRestaurar(det.id), 'Publicación restaurada.')}>Restaurar publicación</button>}
        </p>
      )}

      <section className="panel" aria-labelledby="t-cal">
        <h3 id="t-cal">Tu calificación</h3>
        {esAutor ? <p className="tenue">No puedes calificar tu propia publicación.</p>
          : !usuario ? <p className="tenue"><button type="button" className="enlace" onClick={irAEntrar}>Inicia sesión</button> para calificar y ayudar a otras personas a elegir.</p>
          : (
            <div className="cal-fila">
              <EntradaEstrellas valor={det.mi_calificacion} deshabilitado={!det.puede_calificar} onElegir={(n) => void accion(() => api.comunidadCalificar(det.id, n), `Calificaste con ${n} ${n === 1 ? 'estrella' : 'estrellas'}.`)} />
              {det.mi_calificacion !== null && <button type="button" className="enlace" onClick={() => void accion(() => api.comunidadQuitarCalificacion(det.id), 'Quitaste tu calificación.')}>Quitar mi calificación</button>}
            </div>
          )}
      </section>

      <Contenido det={det} seleccion={seleccion} onSeleccion={(fn) => setSeleccion(fn)} />
      <Comentarios det={det} usuario={usuario !== null} onEntrar={irAEntrar} accion={accion} onReportar={setReporte} />
      {esAutor && <Administrar det={det} accion={accion} onAviso={hecho} onRecargarMias={() => recargarMias().catch(() => undefined)} />}
      {reporte && <DialogoReporte objetivo={reporte} onCerrar={() => setReporte(null)} />}
    </article>
  );
}

// ---------------------------------------------------------------------------------------------- llevar a mi cuenta
function Llevar({ det, seleccion, usuario, onEntrar, onIrA, onListo }: {
  det: PublicacionDetalle; seleccion: Seleccion; usuario: boolean; onEntrar: () => void; onIrA?: Props['onIrA']; onListo: () => void;
}) {
  const [abierto, setAbierto] = useState(false);
  const [destino, setDestino] = useState<'nueva' | 'existente'>('nueva');
  const [nombre, setNombre] = useState(det.titulo);
  const [bibs, setBibs] = useState<BibliotecaOut[]>([]);
  const [bibId, setBibId] = useState<number | ''>('');
  const [ocupado, setOcupado] = useState(false);
  const [hecho, setHecho] = useState<LlevarOut | null>(null);
  const [fallo, setFallo] = useState('');

  useEffect(() => { setHecho(null); setFallo(''); }, [det.id]);
  useEffect(() => { if (abierto && usuario && det.tipo === 'biblioteca') api.bibliotecas().then(setBibs).catch(() => setBibs([])); }, [abierto, usuario, det.tipo]);

  const cuantos = seleccion.items.size + seleccion.modulos.size;
  async function llevar(parcial: boolean) {
    setOcupado(true); setHecho(null); setFallo('');
    try {
      const d: Parameters<typeof api.comunidadLlevar>[1] = { destino: det.tipo === 'biblioteca' ? destino : 'nueva', nombre: destino === 'nueva' ? nombre.trim() || undefined : undefined };
      if (destino === 'existente' && det.tipo === 'biblioteca') d.biblioteca_id = Number(bibId);
      if (parcial) {
        if (seleccion.items.size) d.item_ids = [...seleccion.items];
        if (seleccion.modulos.size) d.modulo_ids = [...seleccion.modulos];
        if (det.tipo !== 'biblioteca' && !d.item_ids) d.item_ids = [];
        if (det.tipo !== 'biblioteca' && !d.modulo_ids) d.modulo_ids = [];
        if (det.tipo === 'biblioteca') delete d.modulo_ids;
      }
      setHecho(await api.comunidadLlevar(det.id, d));
      onListo();
    } catch (e) { setFallo(mensajeDe(e)); } finally { setOcupado(false); }
  }

  if (det.estado !== 'activa' && !det.es_mia) return null;
  return (
    <section className="panel llevar" aria-labelledby="t-llevar">
      <h3 id="t-llevar">Llevar a mi cuenta</h3>
      {!usuario ? (
        <p>Necesitas una cuenta para llevarte {det.tipo === 'biblioteca' ? 'esta biblioteca' : 'esta plantilla'} (entera o solo una parte). Es gratis empezar.{' '}
          <button type="button" className="boton primario" onClick={onEntrar}>Entrar o crear cuenta</button></p>
      ) : (
        <>
          <p className="tenue">Recibes una <strong>copia independiente</strong>: puedes cambiarla sin afectar a {det.autor.nombre}, y lo que {det.autor.nombre} cambie después no te toca.
            {det.tipo !== 'biblioteca' && ' Los datos del cliente y de la obra no se copian.'}</p>
          {!abierto ? <button type="button" className="boton primario" onClick={() => setAbierto(true)}>Elegir qué llevar</button> : (
            <div className="llevar-form">
              {det.tipo === 'biblioteca' && (
                <fieldset className="form-pub-vis">
                  <legend>Destino</legend>
                  <label className="opcion-vis"><input type="radio" checked={destino === 'nueva'} onChange={() => setDestino('nueva')} /><span><strong>Biblioteca nueva</strong></span></label>
                  <label className="opcion-vis"><input type="radio" checked={destino === 'existente'} onChange={() => setDestino('existente')} /><span><strong>Agregar a una de mis bibliotecas</strong><small>Lo que ya tengas igual no se toca.</small></span></label>
                </fieldset>
              )}
              {destino === 'nueva'
                ? <label className="campo-bloque">{det.tipo === 'biblioteca' ? 'Nombre de la biblioteca nueva' : 'Nombre de la plantilla'}<input className="campo" value={nombre} maxLength={200} onChange={(e) => setNombre(e.target.value)} /></label>
                : (
                  <label className="campo-bloque">Mi biblioteca
                    <select className="campo" value={bibId} onChange={(e) => setBibId(e.target.value ? Number(e.target.value) : '')}>
                      <option value="">Elige una…</option>
                      {bibs.map((b) => <option key={b.id} value={b.id}>{b.nombre} ({b.total_apus} ítems)</option>)}
                    </select>
                  </label>
                )}
              <div className="acciones">
                <button type="button" className="boton primario" disabled={ocupado || (destino === 'existente' && bibId === '')} onClick={() => void llevar(false)}>Llevar todo</button>
                <button type="button" className="boton" disabled={ocupado || cuantos === 0 || (destino === 'existente' && bibId === '')} onClick={() => void llevar(true)}>
                  Llevar solo lo marcado{cuantos ? ` (${cuantos})` : ''}
                </button>
                <button type="button" className="boton" onClick={() => setAbierto(false)}>Cerrar</button>
              </div>
              <p className="tenue">Marca abajo, en «Qué incluye», lo que quieras llevar.</p>
            </div>
          )}
          {fallo && <p className="mensaje error" role="alert">{fallo}</p>}
          {hecho && (
            <div className="mensaje" role="status">
              <p><strong>Listo:</strong> se {hecho.agregados === 1 ? 'agregó 1 ' : `agregaron ${hecho.agregados} `}{hecho.tipo === 'biblioteca' ? (hecho.agregados === 1 ? 'ítem' : 'ítems') : (hecho.agregados === 1 ? 'ítem' : 'ítems')} en «{hecho.nombre}».</p>
              {hecho.omitidos.length > 0 && <details><summary>{hecho.omitidos.length} no se agregaron</summary><ul>{hecho.omitidos.map((o) => <li key={o}>{o}</li>)}</ul></details>}
              {onIrA && <button type="button" className="boton" onClick={() => onIrA(hecho.tipo, hecho.id)}>{hecho.tipo === 'biblioteca' ? 'Abrir la biblioteca' : 'Ver mis plantillas'}</button>}
            </div>
          )}
        </>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------- contenido con selección
function Contenido({ det, seleccion, onSeleccion }: { det: PublicacionDetalle; seleccion: Seleccion; onSeleccion: (fn: (s: Seleccion) => Seleccion) => void }) {
  const { items, modulos } = seleccion;
  const [filtro, setFiltro] = useState('');
  useEffect(() => { setFiltro(''); }, [det.id]);
  const setItems = (fn: (s: Set<number>) => Set<number>) => onSeleccion((s) => ({ ...s, items: fn(s.items) }));
  const setModulos = (fn: (s: Set<number>) => Set<number>) => onSeleccion((s) => ({ ...s, modulos: fn(s.modulos) }));
  const usuario = useUsuarioOpcional();
  const puedeElegir = usuario !== null && det.estado === 'activa';
  const alternar = (s: Set<number>, ids: number[], poner: boolean) => { const n = new Set(s); ids.forEach((i) => (poner ? n.add(i) : n.delete(i))); return n; };

  return (
    <section className="panel" aria-labelledby="t-inc">
      <h3 id="t-inc">Qué incluye</h3>
      {det.parcial && <p className="tenue">{det.es_mia ? 'Compartes solo una parte: esto es lo que ven las demás personas.' : 'La persona autora comparte solo una parte.'}</p>}
      {det.tipo === 'biblioteca' && <SelectorMonedaVista />}
      {det.tipo === 'biblioteca'
        ? <ContenidoBib c={det.contenido as ContenidoBiblioteca} items={items} filtro={filtro} setFiltro={setFiltro} puedeElegir={puedeElegir}
                        marcar={(ids, poner) => setItems((s) => alternar(s, ids, poner))} />
        : <ContenidoProy c={det.contenido as ContenidoProyecto} items={items} modulos={modulos} filtro={filtro} setFiltro={setFiltro} puedeElegir={puedeElegir}
                         marcarItems={(ids, poner) => setItems((s) => alternar(s, ids, poner))} marcarModulo={(id, poner) => setModulos((s) => alternar(s, [id], poner))} />}
    </section>
  );
}


// ---------------------------------------------------------------------------------------------- comentarios
function Comentarios({ det, usuario, onEntrar, accion, onReportar }: {
  det: PublicacionDetalle; usuario: boolean; onEntrar: () => void; accion: (fn: () => Promise<unknown>, ok?: string) => Promise<void>; onReportar: (o: ObjetivoReporte) => void;
}) {
  const [texto, setTexto] = useState('');
  const [ocupado, setOcupado] = useState(false);
  if (!det.comentarios_habilitados) return <section className="panel"><h3>Comentarios</h3><p className="tenue">{det.es_mia ? 'Desactivaste los comentarios de esta publicación.' : `${det.autor.nombre} desactivó los comentarios de esta publicación.`}</p></section>;
  return (
    <section className="panel" aria-labelledby="t-com2">
      <h3 id="t-com2">Comentarios ({det.comentarios.length})</h3>
      {!usuario ? <p className="tenue"><button type="button" className="enlace" onClick={onEntrar}>Inicia sesión</button> para comentar.</p> : det.puede_comentar && (
        <form className="form-comentario" onSubmit={async (e) => { e.preventDefault(); if (!texto.trim()) return; setOcupado(true); await accion(() => api.comunidadComentar(det.id, texto), 'Comentario publicado.'); setTexto(''); setOcupado(false); }}>
          <label className="campo-bloque">Tu comentario<textarea className="campo" rows={3} maxLength={1000} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="¿Te sirvió? ¿Qué ajustaste? Sé amable y concreto." /></label>
          <div className="acciones"><button className="boton primario" disabled={ocupado || !texto.trim()}>Comentar</button><span className="tenue">{texto.length}/1000</span></div>
        </form>
      )}
      {det.comentarios.length === 0 ? <p className="tenue">Todavía no hay comentarios.</p> : (
        <ul className="lista-comentarios">
          {det.comentarios.map((c) => (
            <li key={c.id}>
              <Avatar nombre={c.autor.nombre} foto={c.autor.foto} tamano={34} />
              <div className="com-cuerpo">
                <p className="com-cab"><a href={enlaces.perfil(c.autor.id)}><strong>{c.autor.nombre}</strong></a> <span className="tenue">{fechaHora.format(new Date(c.creado_en))}</span>
                  {c.puede_borrar && <button type="button" className="enlace" onClick={async () => { if (await confirmar({ titulo: 'Borrar el comentario', mensaje: '¿Borrar este comentario?', peligro: true, aceptar: 'Borrar' })) void accion(() => api.comunidadBorrarComentario(c.id), 'Comentario borrado.'); }}>Borrar</button>}
                  {c.puede_reportar && <button type="button" className="enlace discreto" onClick={() => onReportar({ usuarioId: c.autor.id, nombre: c.autor.nombre, publicacionId: det.id, comentarioId: c.id, contexto: 'su comentario' })}>Reportar</button>}</p>
                <p className="com-texto">{c.texto}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------- administrar (solo la autora)
function Administrar({ det, accion, onAviso, onRecargarMias }: {
  det: PublicacionDetalle; accion: (fn: () => Promise<unknown>, ok?: string) => Promise<void>; onAviso: (t: string, error?: boolean) => void; onRecargarMias: () => void;
}) {
  const [ocupado, setOcupado] = useState(false);
  return (
    <section className="panel admin-pub" aria-labelledby="t-adm">
      <h3 id="t-adm">Administrar mi publicación</h3>
      <FormularioPublicacion
        key={`${det.actualizado_en}-${det.con_acceso?.length ?? 0}`}
        tipo={det.tipo} objetoId={det.objeto_id as number}
        inicial={{ item_ids: det.seleccion ?? null, titulo: det.titulo, descripcion: det.descripcion ?? '', visibilidad: det.visibilidad, comentarios_habilitados: det.comentarios_habilitados, correos: (det.con_acceso ?? []).map((p) => p.correo),
                   precios_ciudad: det.precios.ciudad ?? '', precios_moneda: 'BOB', precios_fecha: det.precios.fecha ?? '' }}
        textoBoton="Guardar cambios" ocupado={ocupado}
        onGuardar={async (v) => {
          setOcupado(true);
          try {
            await api.comunidadEditar(det.id, { titulo: v.titulo.trim(), descripcion: v.descripcion.trim(), visibilidad: v.visibilidad, comentarios_habilitados: v.comentarios_habilitados,
              precios_ciudad: v.precios_ciudad.trim(), precios_moneda: v.precios_moneda, precios_fecha: v.precios_fecha || null,
              // Solo se manda si cambió qué se comparte.
              ...(JSON.stringify(v.item_ids ?? null) === JSON.stringify(det.seleccion ?? null) ? {} : { item_ids: v.item_ids ?? null }) });
            let extra = '';
            if (v.visibilidad === 'usuarios') {
              const r = await api.comunidadAcceso(det.id, v.correos);
              if (r.sin_cuenta.length) extra = ` Sin cuenta en RinoCost (no se compartió): ${r.sin_cuenta.join(', ')}.`;
            }
            await accion(async () => undefined);
            onRecargarMias();
            onAviso(`Cambios guardados.${extra}`, extra !== '');
          } catch (e) { onAviso(mensajeDe(e), true); } finally { setOcupado(false); }
        }} />
      {det.visibilidad === 'usuarios' && det.con_acceso && (
        <p className="tenue">Con acceso ahora: {det.con_acceso.length ? det.con_acceso.map((p) => `${p.nombre} (${p.correo})`).join(', ') : 'nadie todavía'}.</p>
      )}
      <hr />
      <p className="tenue">Quitar la publicación borra su ficha, calificaciones y comentarios. Tu {det.tipo === 'biblioteca' ? 'biblioteca' : det.tipo === 'plantilla' ? 'plantilla' : 'proyecto'} y las copias que otras personas ya llevaron no se tocan.</p>
      <button type="button" className="boton peligro" onClick={async () => {
        if (!(await confirmar({ titulo: 'Quitar de la comunidad', mensaje: '¿Quitar esta publicación de la comunidad?', peligro: true, aceptar: 'Quitar' }))) return;
        void (async () => { try { await api.comunidadDespublicar(det.id); onRecargarMias(); window.location.hash = enlaces.mias; } catch (e) { onAviso(mensajeDe(e), true); } })();
      }}>Quitar de la comunidad</button>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------- precios: de dónde y de cuándo
/** Ciudad, moneda y fecha de los precios, con un aviso si hace mucho que no se actualizan. */
function FichaPrecios({ det }: { det: PublicacionDetalle }) {
  const p = det.precios;
  const a = antiguedadPrecios(p);
  if (!p.ciudad && !p.moneda && !a) return <p className="ficha-precios vacia tenue">Quien publicó no indicó la ciudad ni la fecha de los precios.</p>;
  return (
    <dl className="ficha-precios" aria-label="Sobre los precios">
      {p.ciudad && <div><dt>Ciudad</dt><dd><IconoPin /> {p.ciudad}</dd></div>}
      <div><dt>Moneda</dt><dd>Bolivianos{vistaActual().principal.codigo !== 'BOB' && <small> · tú los ves en {nombreMoneda()}</small>}</dd></div>
      {a && p.fecha && <div className={a.viejo ? 'vieja' : undefined}><dt>Precios al día</dt><dd>{fechaCorta(p.fecha)} <small>({a.texto})</small></dd></div>}
      <div><dt>Ficha editada</dt><dd>{fecha.format(new Date(det.actualizado_en))}</dd></div>
      {a?.viejo && <p className="aviso-precios" role="note">Estos precios tienen más de seis meses. Revísalos antes de usarlos en un presupuesto.</p>}
    </dl>
  );
}

