import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces, recordarDestino } from '../ruta';
import { hace, plural } from '../formatoForo';
import { useUsuarioOpcional } from '../sesion';
import type { RespuestaForo, ResumenForo, TemaDetalle } from '../tiposComunidad';
import { Avatar } from './Avatar';
import { DialogoReporte, type ObjetivoReporte } from './DialogoReporte';
import { EtiquetasTema, TextoForo } from './Foro';
import { FormTema } from './ForoTemaNuevo';
import './foro.css';
import { confirmar, pedirTexto } from '../avisos';

const MAX_RESPUESTA = 3000;

/** Un tema con sus respuestas. Se lee sin cuenta; con sesión se responde, se marca «me sirvió» y se reporta. */
export function ForoTemaVista({ id }: { id: number }) {
  const usuario = useUsuarioOpcional();
  const esAdmin = usuario?.rol === 'admin';
  const [tema, setTema] = useState<TemaDetalle | null>(null);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [categorias, setCategorias] = useState<ResumenForo['categorias']>([]);
  const [editando, setEditando] = useState(false);
  const [reporte, setReporte] = useState<ObjetivoReporte | null>(null);

  const cargar = useCallback(() => {
    setError('');
    api.foroTema(id).then(setTema).catch((e) => { setTema(null); setError(mensajeDe(e)); });
  }, [id]);
  useEffect(() => { setTema(null); setEditando(false); setAviso(''); cargar(); }, [cargar, usuario?.id]);
  useEffect(() => { api.foroResumen().then((r) => setCategorias(r.categorias)).catch(() => undefined); }, []);

  /** Ejecuta una acción y, si sale bien, vuelve a leer el tema; si falla, muestra el motivo. */
  async function hacer(accion: () => Promise<unknown>, ok?: string) {
    setAviso(''); setError('');
    try { await accion(); if (ok) setAviso(ok); cargar(); } catch (e) { setError(mensajeDe(e)); }
  }
  const irAEntrar = () => { recordarDestino(); window.location.hash = enlaces.entrar; };

  if (error && !tema) {
    return (
      <section className="pantalla-com">
        <p><a className="enlace" href={enlaces.foro}>← Volver al foro</a></p>
        <div className="panel vacio-com"><p role="alert">{error}</p></div>
      </section>
    );
  }
  if (!tema) return <p className="tenue pantalla-com" role="status">Cargando…</p>;

  const respuestas = tema.respuestas_lista;
  const nombre = tema.autor.nombre;
  const borrarTema = async () => {
    if (!(await confirmar({ titulo: 'Borrar el tema', mensaje: `¿Borrar el tema «${tema.titulo}»? No se puede deshacer.`, peligro: true, aceptar: 'Borrar' }))) return;
    try { await api.foroBorrarTema(tema.id); window.location.hash = enlaces.foro; } catch (e) { setError(mensajeDe(e)); }
  };

  return (
    <section className="pantalla-com foro-vista" aria-labelledby="t-tema">
      <p><a className="enlace" href={enlaces.foro}>← Volver al foro</a></p>
      {tema.estado === 'oculto' && (
        <p className="mensaje error" role="status">Este tema fue retirado por moderación{tema.motivo_oculto ? `: ${tema.motivo_oculto}` : '.'} Solo lo ven su autor y el equipo.</p>
      )}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}
      {error && <p className="mensaje error" role="alert">{error}</p>}

      <article className="panel foro-principal">
        {editando ? (
          <>
            <h2 id="t-tema">Editar tema</h2>
            <FormTema inicial={{ categoria: tema.categoria, titulo: tema.titulo, texto: tema.texto }} categorias={categorias} etiqueta="Guardar cambios" onCancelar={() => setEditando(false)}
                      onGuardar={async (d) => { setTema(await api.foroEditarTema(tema.id, d)); setEditando(false); }} />
          </>
        ) : (
          <>
            <p className="foro-meta"><EtiquetasTema t={tema} /><a className="foro-etq cat" href={`${enlaces.foro}`}>{tema.categoria_titulo}</a></p>
            <h2 id="t-tema">{tema.titulo}</h2>
            <div className="foro-autor">
              <Avatar nombre={nombre} foto={tema.autor.foto} tamano={40} />
              <div>
                <a href={enlaces.perfil(tema.autor.id)}><strong>{nombre}</strong></a>
                <span className="tenue">{tema.autor.ciudad ? ` · ${tema.autor.ciudad}` : ''} · {hace(tema.creado_en)}{tema.editado_en ? ' · editado' : ''} · {plural(tema.vistas, 'visita', 'visitas')}</span>
              </div>
            </div>
            <TextoForo texto={tema.texto} />
            <div className="foro-acciones">
              <BotonMeSirve activo={tema.yo_me_sirve} total={tema.me_sirve} permitido={tema.puede_dar_me_sirve} registrado={!!usuario} onEntrar={irAEntrar}
                            onClick={() => hacer(() => api.foroMeSirveTema(tema.id))} />
              {tema.puede_editar && <button type="button" className="boton chico" onClick={() => setEditando(true)}>Editar</button>}
              {tema.puede_cerrar && <button type="button" className="boton chico" onClick={() => hacer(() => api.foroCerrar(tema.id, tema.estado !== 'cerrado'), tema.estado === 'cerrado' ? 'Tema reabierto.' : 'Tema cerrado: ya no recibe respuestas.')}>{tema.estado === 'cerrado' ? 'Reabrir' : 'Cerrar tema'}</button>}
              {tema.puede_borrar && <button type="button" className="boton chico peligro" onClick={() => void borrarTema()}>Borrar</button>}
              {tema.puede_reportar && <button type="button" className="boton chico discreto" onClick={() => setReporte({ usuarioId: tema.autor.id, nombre, temaId: tema.id, contexto: `su tema «${tema.titulo}»` })}>Reportar</button>}
            </div>
            {esAdmin && (
              <div className="foro-admin" role="group" aria-label="Moderación">
                <strong>Moderación</strong>
                <button type="button" className="boton chico" onClick={() => hacer(() => api.foroFijar(tema.id, !tema.fijado))}>{tema.fijado ? 'Quitar fijado' : 'Fijar arriba'}</button>
                {tema.estado === 'oculto'
                  ? <button type="button" className="boton chico" onClick={() => hacer(() => api.foroRestaurarTema(tema.id), 'Tema restaurado.')}>Restaurar tema</button>
                  : <button type="button" className="boton chico peligro" onClick={async () => { const m = await pedirTexto({ titulo: 'Retirar el tema', etiqueta: 'Motivo (lo verá su autor)', opcional: true, aceptar: 'Retirar' }); if (m !== null) void hacer(() => api.foroOcultarTema(tema.id, m), 'Tema retirado.'); }}>Retirar tema</button>}
              </div>
            )}
          </>
        )}
      </article>

      <h3 className="foro-resp-titulo">{plural(tema.respuestas, 'respuesta', 'respuestas')}</h3>
      {tema.truncado && <p className="tenue">Se muestran las primeras {respuestas.length} respuestas.</p>}
      <ol className="foro-respuestas">
        {respuestas.map((r) => (
          <FilaRespuesta key={r.id} r={r} tema={tema} registrado={!!usuario} esAdmin={!!esAdmin} onEntrar={irAEntrar} hacer={hacer}
                         onReportar={(o) => setReporte(o)} />
        ))}
      </ol>
      {respuestas.length === 0 && <p className="tenue">Todavía nadie respondió. {tema.puede_responder ? '¡Sé la primera persona!' : ''}</p>}

      <Responder tema={tema} registrado={!!usuario} onEntrar={irAEntrar} onListo={(t) => setTema(t)} />
      {reporte && <DialogoReporte objetivo={reporte} onCerrar={() => setReporte(null)} />}
    </section>
  );
}

function BotonMeSirve({ activo, total, permitido, registrado, onClick, onEntrar }: { activo: boolean; total: number; permitido: boolean; registrado: boolean; onClick: () => void; onEntrar: () => void }) {
  const texto = <>👍 Me sirvió{total > 0 && <span className="foro-n">{total}</span>}</>;
  if (!registrado) return <button type="button" className="boton chico" onClick={onEntrar} title="Entra para marcar lo que te sirvió">{texto}</button>;
  if (!permitido) return <span className="boton chico deshabilitado" title="No se puede marcar en lo propio">{texto}</span>;
  return <button type="button" className={activo ? 'boton chico foro-sirve activo' : 'boton chico foro-sirve'} aria-pressed={activo} onClick={onClick}>{texto}</button>;
}

function FilaRespuesta({ r, tema, registrado, esAdmin, onEntrar, hacer, onReportar }: {
  r: RespuestaForo; tema: TemaDetalle; registrado: boolean; esAdmin: boolean; onEntrar: () => void;
  hacer: (accion: () => Promise<unknown>, ok?: string) => Promise<void>; onReportar: (o: ObjetivoReporte) => void;
}) {
  const [editando, setEditando] = useState(false);
  const [texto, setTexto] = useState(r.texto ?? '');
  const [error, setError] = useState('');
  const autor = r.autor;

  if (r.oculta && r.texto === null) {
    return <li className="foro-resp oculta" id={`r-${r.id}`}><p className="tenue">🚫 Respuesta retirada por moderación.</p>{esAdmin && <button type="button" className="boton chico" onClick={() => hacer(() => api.foroRestaurarRespuesta(r.id))}>Restaurar</button>}</li>;
  }
  async function guardar() {
    setError('');
    try { await api.foroEditarRespuesta(r.id, texto); setEditando(false); await hacer(async () => undefined); } catch (e) { setError(mensajeDe(e)); }
  }
  return (
    <li className={['foro-resp', r.es_util && 'util', r.oculta && 'oculta'].filter(Boolean).join(' ')} id={`r-${r.id}`}>
      {r.es_util && <p className="foro-util-sello">✓ Respuesta que resolvió el tema</p>}
      {r.oculta && <p className="mensaje error">Retirada por moderación: solo la ven su autor y el equipo.</p>}
      <div className="foro-autor">
        {autor && <Avatar nombre={autor.nombre} foto={autor.foto} tamano={34} />}
        <div>
          {autor && <a href={enlaces.perfil(autor.id)}><strong>{autor.nombre}</strong></a>}
          {autor && autor.id === tema.autor.id && <span className="foro-etq cat">Autor del tema</span>}
          <span className="tenue"> · {hace(r.creado_en)}{r.editado_en ? ' · editada' : ''}</span>
        </div>
      </div>
      {editando ? (
        <form onSubmit={(e) => { e.preventDefault(); void guardar(); }}>
          <textarea className="campo" rows={5} maxLength={MAX_RESPUESTA} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Editar tu respuesta" />
          {error && <p className="mensaje error" role="alert">{error}</p>}
          <div className="acciones"><button type="submit" className="boton primario chico" disabled={texto.trim().length < 2}>Guardar</button><button type="button" className="boton chico" onClick={() => { setEditando(false); setTexto(r.texto ?? ''); setError(''); }}>Cancelar</button></div>
        </form>
      ) : (
        <TextoForo texto={r.texto ?? ''} />
      )}
      {!editando && (
        <div className="foro-acciones">
          <BotonMeSirve activo={r.yo_me_sirve} total={r.me_sirve} permitido={r.puede_dar_me_sirve} registrado={registrado} onEntrar={onEntrar} onClick={() => hacer(() => api.foroMeSirveRespuesta(r.id))} />
          {r.puede_marcar_util && <button type="button" className="boton chico" onClick={() => hacer(() => api.foroSolucion(tema.id, r.es_util ? null : r.id))}>{r.es_util ? 'Quitar marca de solución' : '✓ Esta resolvió mi duda'}</button>}
          {r.puede_editar && <button type="button" className="boton chico" onClick={() => setEditando(true)}>Editar</button>}
          {r.puede_borrar && <button type="button" className="boton chico peligro" onClick={async () => { if (await confirmar({ titulo: 'Borrar la respuesta', mensaje: '¿Borrar esta respuesta?', peligro: true, aceptar: 'Borrar' })) void hacer(() => api.foroBorrarRespuesta(r.id)); }}>Borrar</button>}
          {r.puede_reportar && autor && <button type="button" className="boton chico discreto" onClick={() => onReportar({ usuarioId: autor.id, nombre: autor.nombre, respuestaId: r.id, contexto: 'su respuesta' })}>Reportar</button>}
          {esAdmin && (r.oculta
            ? <button type="button" className="boton chico" onClick={() => hacer(() => api.foroRestaurarRespuesta(r.id))}>Restaurar</button>
            : <button type="button" className="boton chico peligro" onClick={() => hacer(() => api.foroOcultarRespuesta(r.id), 'Respuesta retirada.')}>Retirar</button>)}
        </div>
      )}
    </li>
  );
}

function Responder({ tema, registrado, onEntrar, onListo }: { tema: TemaDetalle; registrado: boolean; onEntrar: () => void; onListo: (t: TemaDetalle) => void }) {
  const [texto, setTexto] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  if (tema.estado === 'cerrado') return <p className="panel tenue">🔒 Este tema está cerrado y ya no admite respuestas.</p>;
  if (tema.estado === 'oculto') return null;
  if (!registrado) {
    return <div className="panel foro-entrar"><p>Para responder necesitas una cuenta gratuita.</p><button type="button" className="boton primario" onClick={onEntrar}>Entrar o crear cuenta</button></div>;
  }
  async function enviar() {
    setOcupado(true); setError('');
    try { onListo(await api.foroResponder(tema.id, texto)); setTexto(''); } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }
  return (
    <form className="panel foro-responder" onSubmit={(e) => { e.preventDefault(); void enviar(); }}>
      <h3>Tu respuesta</h3>
      <textarea className="campo" rows={5} maxLength={MAX_RESPUESTA} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Tu respuesta"
                placeholder="Aporta lo que sabes: cifras, fuentes, tu experiencia en obra…" />
      <small className="tenue">{texto.length}/{MAX_RESPUESTA}</small>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <div className="acciones"><button type="submit" className="boton primario" disabled={ocupado || texto.trim().length < 2}>{ocupado ? 'Enviando…' : 'Responder'}</button></div>
    </form>
  );
}
