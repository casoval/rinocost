import { useCallback, useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConsentimientoIa, EstimacionIa, NivelElegido, PropuestaIa, SaldoIa, SesionIa , SugerenciaCronograma } from '../../tiposIa';
import type { ProyectoResumen } from '../../types';
import { fecha } from '../admin/formato';
import { HERRAMIENTAS, NIVELES, creditos, guardarNivel, nivelDisponible, nivelGuardado, nivelUsado } from './formatoIa';
import { SelectorNivel } from './SelectorNivel';
import { TextoAsistente } from './TextoAsistente';
import { confirmar } from '../../avisos';
import { BotonVoz } from './BotonVoz';
import { PropuestaTarjeta } from './PropuestaTarjeta';
import { PanelLlamada } from './Llamada';
import { IconoAsistente, IconoEnviar } from './IconoAsistente';

interface Mensaje { rol: 'user' | 'model'; texto: string; usadas?: string[]; costo?: number; nivel?: string; sugerencias?: SugerenciaCronograma[] }
interface Props {
  saldo: SaldoIa;
  consentimiento: ConsentimientoIa;
  proyectos: ProyectoResumen[];
  onSaldo: (nuevo: number) => void;
  onVerCreditos: () => void;
  /** En la ventana flotante: sin la lista de conversaciones y con el proyecto que está abierto ya elegido. */
  compacto?: boolean;
  proyectoActual?: number | null;
  /** Se aplicó o deshizo una propuesta: hay que volver a leer ese proyecto. */
  onCambio?: (proyectoId: number) => void;
}

/** Conversación con el asistente: lista de conversaciones a la izquierda, mensajes y cuadro de escribir a la derecha. */
export function Chat({ saldo, consentimiento, proyectos, onSaldo, onVerCreditos, compacto = false, proyectoActual = null, onCambio }: Props) {
  const [sesiones, setSesiones] = useState<SesionIa[]>([]);
  const [sesionId, setSesionId] = useState<number | null>(null);
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [texto, setTexto] = useState('');
  const [nivel, setNivel] = useState<NivelElegido>(nivelGuardado);
  const elegirNivel = (n: NivelElegido) => { setNivel(n); guardarNivel(n); };
  const elegido = proyectoActual && !consentimiento.proyectos_excluidos.includes(proyectoActual) ? String(proyectoActual) : '';
  const [proyectoId, setProyectoId] = useState(elegido);
  const [propuestas, setPropuestas] = useState<PropuestaIa[]>([]);
  const [resolviendo, setResolviendo] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [estimacion, setEstimacion] = useState<EstimacionIa | null>(null);
  const fin = useRef<HTMLDivElement>(null);
  const [llamando, setLlamando] = useState(false);

  const cargarSesiones = useCallback(async () => { try { setSesiones(await api.iaSesiones()); } catch (e) { setError(mensajeDe(e)); } }, []);
  useEffect(() => { void cargarSesiones(); }, [cargarSesiones]);
  useEffect(() => { fin.current?.scrollIntoView({ block: 'end' }); }, [mensajes, enviando]);
  useEffect(() => { if (saldo.niveles.length > 0 && !nivelDisponible(saldo.niveles, nivel)) setNivel('auto'); }, [saldo.niveles, nivel]);  // el nivel que usaba se apagó

  // «Esta consulta cuesta hasta X»: se recalcula (con una pequeña espera) al cambiar el nivel o el largo de lo escrito.
  // En automático dice además con qué nivel se respondería, y respeta el de la conversación abierta.
  const largo = mensajes.reduce((n, m) => n + m.texto.length, 0) + texto.length;
  useEffect(() => {
    if (!nivelDisponible(saldo.niveles, nivel)) { setEstimacion(null); return; }
    let vivo = true;
    const t = window.setTimeout(() => { api.iaEstimar(nivel, Math.min(largo, 49_000), 'asistente', sesionId).then((e) => { if (vivo) setEstimacion(e); }).catch(() => { if (vivo) setEstimacion(null); }); }, 400);
    return () => { vivo = false; window.clearTimeout(t); };
  }, [nivel, largo, saldo.niveles, sesionId]);

  // Lee una respuesta con la voz del navegador (gratis: no usa créditos).
  useEffect(() => () => window.speechSynthesis?.cancel(), []);
  const escuchar = (t: string) => {
    const voz = window.speechSynthesis;
    if (voz.speaking) { voz.cancel(); return; }
    const u = new SpeechSynthesisUtterance(t.replace(/[*#`_]/g, ''));
    u.lang = 'es-US';
    voz.speak(u);
  };

  const nueva = () => { setSesionId(null); setMensajes([]); setError(''); setPropuestas([]); setProyectoId(elegido); };
  // Al abrir otro proyecto, la ventana empieza una conversación sobre ese (la anterior queda guardada).
  useEffect(() => { if (compacto && elegido && elegido !== proyectoId) nueva(); }, [elegido]);

  /** Suma a la conversación las propuestas recién creadas, para revisarlas aquí mismo. */
  async function traerPropuestas(ids: number[], pid: number) {
    try {
      const nuevas = (await api.iaPropuestas(pid)).filter((p) => ids.includes(p.id));
      setPropuestas((antes) => [...antes.filter((p) => !ids.includes(p.id)), ...nuevas]);
    } catch (e) { setError(mensajeDe(e)); }
  }

  async function resolver(accion: (id: number) => Promise<PropuestaIa>, p: PropuestaIa, cambiaDatos: boolean) {
    setResolviendo(true); setError('');
    try {
      const r = await accion(p.id);
      setPropuestas((todas) => todas.map((x) => (x.id === r.id ? r : x)));
      if (cambiaDatos && proyectoId) onCambio?.(Number(proyectoId));
    } catch (e) { setError(mensajeDe(e)); } finally { setResolviendo(false); }
  }

  async function abrir(s: SesionIa) {
    setError('');
    try {
      const ms = await api.iaMensajes(s.id);
      setPropuestas([]); setSesionId(s.id); setProyectoId(s.proyecto_id ? String(s.proyecto_id) : '');
      setMensajes(ms.map((m) => ({ rol: m.rol, texto: m.texto })));
    } catch (e) { setError(mensajeDe(e)); }
  }

  async function borrar(s: SesionIa) {
    if (!(await confirmar({ titulo: 'Borrar la conversación', mensaje: `¿Borrar la conversación «${s.titulo ?? 'sin título'}»? No se puede deshacer.`, peligro: true, aceptar: 'Borrar' }))) return;
    try { await api.iaBorrarSesion(s.id); if (sesionId === s.id) nueva(); await cargarSesiones(); } catch (e) { setError(mensajeDe(e)); }
  }

  /** `dicho` es un mensaje de voz ya transcrito: se envía directo, sin tocar lo que haya en el cuadro. */
  async function enviar(dicho?: string) {
    const t = (dicho ?? texto).trim().slice(0, 4000);
    if (!t || enviando) return;
    setError(''); setEnviando(true); if (dicho === undefined) setTexto('');
    setMensajes((m) => [...m, { rol: 'user', texto: t }]);
    try {
      const r = await api.iaChat({ mensaje: t, sesion_id: sesionId, proyecto_id: sesionId === null && proyectoId ? Number(proyectoId) : null, nivel });
      setSesionId(r.sesion_id);
      setMensajes((m) => [...m, { rol: 'model', texto: r.respuesta, usadas: r.herramientas_usadas, costo: r.creditos, nivel: r.nivel_usado ? nivelUsado(r.nivel_usado, !!r.automatico) : undefined, sugerencias: r.sugerencias }]);
      onSaldo(r.saldo);
      void cargarSesiones();
      if (r.propuestas?.length && proyectoId) void traerPropuestas(r.propuestas, Number(proyectoId));
    } catch (e) {
      setMensajes((m) => m.slice(0, -1)); // la pregunta no se envió: vuelve al cuadro para reintentar
      setTexto(t); setError(mensajeDe(e));
    } finally { setEnviando(false); }
  }

  const sinSaldo = saldo.saldo <= 0;
  const bloqueado = !saldo.ia_disponible || sinSaldo;
  const visibles = proyectos.filter((p) => !consentimiento.proyectos_excluidos.includes(p.id));
  const sinLectura = consentimiento.nivel_acceso === 0;

  return (
    <div className={compacto ? 'ia-chat compacto' : 'ia-chat'}>
      {compacto ? (
        <button type="button" className="enlace ia-nueva" onClick={nueva}>＋ Nueva conversación</button>
      ) : (
      <aside className="ia-sesiones" aria-label="Conversaciones">
        <button type="button" className="boton primario" onClick={nueva}>＋ Nueva conversación</button>
        <ul>
          {sesiones.map((s) => (
            <li key={s.id} className={s.id === sesionId ? 'activa' : undefined}>
              <button type="button" className="ia-sesion" onClick={() => void abrir(s)} aria-current={s.id === sesionId ? 'true' : undefined}>
                <strong>{s.titulo || 'Conversación'}</strong><small className="tenue">{fecha(s.actualizado_en)}</small>
              </button>
              <button type="button" className="ia-borrar" aria-label={`Borrar la conversación ${s.titulo ?? ''}`} title="Borrar" onClick={() => void borrar(s)}>✕</button>
            </li>
          ))}
          {sesiones.length === 0 && <li className="tenue ia-vacia">Aquí aparecerán tus conversaciones.</li>}
        </ul>
      </aside>
      )}

      <section className="ia-hilo" aria-label="Conversación">
        {!saldo.ia_disponible && <p className="mensaje error" role="status">El asistente no está disponible por ahora. La administración debe activarlo.</p>}
        {saldo.ia_disponible && sinSaldo && (
          <p className="mensaje error" role="status">Te quedaste sin créditos. Pide una recarga a la administración. <button type="button" className="enlace" onClick={onVerCreditos}>Ver mis créditos</button></p>
        )}
        <div className="ia-mensajes" role="log" aria-live="polite" aria-label="Mensajes">
          {mensajes.length === 0 && (
            <div className="ia-bienvenida">
              <span className="ia-avatar grande" aria-hidden="true"><IconoAsistente tam={30} /></span>
              <h3>¿En qué te ayudo?</h3>
              <p className="tenue">Puedo explicarte un presupuesto, buscar ítems sin precio, revisar un APU o ayudarte a entender los semáforos.
                {sinLectura ? ' Con tu acceso actual no leo tus proyectos: solo lo que me escribas.' : ' Elige abajo el proyecto sobre el que quieres conversar.'}</p>
              <ul className="ia-ejemplos">
                {['¿Cómo va este presupuesto? ¿Qué le falta?', '¿Qué ítems no tienen precio todavía?', 'Revisa el APU del ítem 3 y dime qué datos son menos confiables.'].map((e) => (
                  <li key={e}><button type="button" className="ia-sugerencia" onClick={() => setTexto(e)}>{e}</button></li>
                ))}
              </ul>
            </div>
          )}
          {mensajes.map((m, i) => (
            <article key={i} className={m.rol === 'user' ? 'ia-msg yo' : 'ia-msg ia'}>
              {m.rol === 'model' && <span className="ia-avatar chico" aria-hidden="true"><IconoAsistente tam={15} /></span>}
              <span className="ia-msg-quien">{m.rol === 'user' ? 'Tú' : 'Asistente'}</span>
              <div className="ia-msg-texto">{m.rol === 'user' ? <p>{m.texto}</p> : <TextoAsistente texto={m.texto} />}</div>
              {m.sugerencias?.map((s) => (
                <div key={s.titulo} className="ia-prop panel">
                  <strong>{s.titulo}</strong>
                  <p>{s.resultado.dias_calendario} días calendario · hasta {s.resultado.pico_personas} personas</p>
                  <p className="tenue">{Object.entries(s.parametros).map(([k, v]) => `${k}: ${String(v)}`).join(' · ')}</p>
                  <p className="tenue">Para probarla, pon estos valores en la pestaña Cronograma.</p>
                </div>
              ))}
              {m.rol === 'model' && typeof window !== 'undefined' && 'speechSynthesis' in window && (
                <button type="button" className="enlace ia-escuchar" onClick={() => escuchar(m.texto)}>🔊 Escuchar o detener</button>
              )}
              {m.rol === 'model' && m.costo !== undefined && (
                <small className="tenue ia-msg-pie">
                  {m.usadas && m.usadas.length > 0 && <>Consultó: {[...new Set(m.usadas)].map((h) => HERRAMIENTAS[h] ?? h).join(', ')} · </>}{m.nivel && <>Nivel {m.nivel} · </>}Costó {creditos(m.costo)} créditos
                </small>
              )}
            </article>
          ))}
          {enviando && <div className="ia-msg ia pensando" role="status"><span className="ia-avatar chico" aria-hidden="true"><IconoAsistente tam={15} /></span><span className="ia-msg-quien">Asistente</span><div className="ia-puntos" aria-label="Pensando"><i /><i /><i /></div></div>}
          {propuestas.map((p) => (
            <PropuestaTarjeta key={p.id} propuesta={p} ocupado={resolviendo} onAplicar={(x) => void resolver(api.iaAplicarPropuesta, x, true)}
                              onRechazar={(x) => void resolver(api.iaRechazarPropuesta, x, false)} onDeshacer={(x) => void resolver(api.iaDeshacerPropuesta, x, true)} />
          ))}
          <div ref={fin} />
        </div>

        {error && <p className="mensaje error" role="alert">{error}</p>}

        <div className="ia-compositor">
          <div className="ia-opciones">
            <label>Proyecto
              <select value={proyectoId} disabled={sesionId !== null || sinLectura || enviando} onChange={(e) => setProyectoId(e.target.value)}
                      title={sesionId !== null ? 'El proyecto queda fijo mientras dura la conversación' : sinLectura ? 'Con tu acceso actual el asistente no lee proyectos' : ''}>
                <option value="">Ninguno</option>
                {visibles.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
              </select>
            </label>
            <SelectorNivel valor={nivel} niveles={saldo.niveles} disabled={enviando} onCambio={elegirNivel} />
            <button type="button" className="boton" disabled={bloqueado || enviando} onClick={() => setLlamando(true)} title="Habla en vivo con el asistente sobre el proyecto elegido">📞 Llamar</button>
            {estimacion && <span className="tenue ia-costo" title="Es el máximo que se aparta antes de responder; lo normal es que cueste bastante menos. Lo no usado se devuelve.">Cuesta hasta {creditos(estimacion.creditos_maximo)} créditos{estimacion.automatico && <> · nivel {NIVELES[estimacion.nivel].texto}</>}</span>}
          </div>
          <BotonVoz directo disabled={bloqueado || enviando} onTexto={(t) => void enviar(t)} onSaldo={onSaldo} />
          <div className="ia-escribir">
            <textarea value={texto} rows={2} maxLength={4000} placeholder={bloqueado ? 'El asistente no está disponible' : 'Escribe tu pregunta… (Enter envía, Shift+Enter hace un salto de línea)'}
                      aria-label="Tu mensaje" disabled={bloqueado || enviando} onChange={(e) => setTexto(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void enviar(); } }} />
            <button type="button" className="boton primario ia-enviar" disabled={bloqueado || enviando || !texto.trim()} onClick={() => void enviar()}><IconoEnviar /><span>{enviando ? 'Pensando…' : 'Enviar'}</span></button>
          </div>
        </div>
      </section>
      {llamando && <PanelLlamada proyecto={sinLectura ? null : visibles.find((p) => String(p.id) === proyectoId) ?? null}
                                onSaldo={onSaldo} onCambio={onCambio} onTermino={() => void cargarSesiones()} onCerrar={() => setLlamando(false)} />}
    </div>
  );
}
