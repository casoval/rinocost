import { useCallback, useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConsentimientoIa, EstimacionIa, NivelModelo, SaldoIa, SesionIa } from '../../tiposIa';
import type { ProyectoResumen } from '../../types';
import { fecha } from '../admin/formato';
import { HERRAMIENTAS, NIVELES, creditos } from './formatoIa';
import { TextoAsistente } from './TextoAsistente';
import { confirmar } from '../../avisos';
import { BotonVoz } from './BotonVoz';
import { PanelLlamada } from './Llamada';

interface Mensaje { rol: 'user' | 'model'; texto: string; usadas?: string[]; costo?: number }
interface Props {
  saldo: SaldoIa;
  consentimiento: ConsentimientoIa;
  proyectos: ProyectoResumen[];
  onSaldo: (nuevo: number) => void;
  onVerCreditos: () => void;
}

/** Conversación con el asistente: lista de conversaciones a la izquierda, mensajes y cuadro de escribir a la derecha. */
export function Chat({ saldo, consentimiento, proyectos, onSaldo, onVerCreditos }: Props) {
  const [sesiones, setSesiones] = useState<SesionIa[]>([]);
  const [sesionId, setSesionId] = useState<number | null>(null);
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [texto, setTexto] = useState('');
  const [nivel, setNivel] = useState<NivelModelo>(saldo.niveles[0] ?? 'rapido');
  const [proyectoId, setProyectoId] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const [estimacion, setEstimacion] = useState<EstimacionIa | null>(null);
  const fin = useRef<HTMLDivElement>(null);
  const [llamando, setLlamando] = useState(false);

  const cargarSesiones = useCallback(async () => { try { setSesiones(await api.iaSesiones()); } catch (e) { setError(mensajeDe(e)); } }, []);
  useEffect(() => { void cargarSesiones(); }, [cargarSesiones]);
  useEffect(() => { fin.current?.scrollIntoView({ block: 'end' }); }, [mensajes, enviando]);
  useEffect(() => { if (!saldo.niveles.includes(nivel) && saldo.niveles[0]) setNivel(saldo.niveles[0]); }, [saldo.niveles, nivel]);

  // «Esta consulta cuesta hasta X»: se recalcula (con una pequeña espera) al cambiar el nivel o el largo de lo escrito.
  const largo = mensajes.reduce((n, m) => n + m.texto.length, 0) + texto.length;
  useEffect(() => {
    if (!saldo.niveles.includes(nivel)) { setEstimacion(null); return; }
    let vivo = true;
    const t = window.setTimeout(() => { api.iaEstimar(nivel, Math.min(largo, 49_000)).then((e) => { if (vivo) setEstimacion(e); }).catch(() => { if (vivo) setEstimacion(null); }); }, 400);
    return () => { vivo = false; window.clearTimeout(t); };
  }, [nivel, largo, saldo.niveles]);

  // Lee una respuesta con la voz del navegador (gratis: no usa créditos).
  useEffect(() => () => window.speechSynthesis?.cancel(), []);
  const escuchar = (t: string) => {
    const voz = window.speechSynthesis;
    if (voz.speaking) { voz.cancel(); return; }
    const u = new SpeechSynthesisUtterance(t.replace(/[*#`_]/g, ''));
    u.lang = 'es-US';
    voz.speak(u);
  };

  const nueva = () => { setSesionId(null); setMensajes([]); setError(''); setProyectoId(''); };

  async function abrir(s: SesionIa) {
    setError('');
    try {
      const ms = await api.iaMensajes(s.id);
      setSesionId(s.id); setProyectoId(s.proyecto_id ? String(s.proyecto_id) : '');
      setMensajes(ms.map((m) => ({ rol: m.rol, texto: m.texto })));
    } catch (e) { setError(mensajeDe(e)); }
  }

  async function borrar(s: SesionIa) {
    if (!(await confirmar({ titulo: 'Borrar la conversación', mensaje: `¿Borrar la conversación «${s.titulo ?? 'sin título'}»? No se puede deshacer.`, peligro: true, aceptar: 'Borrar' }))) return;
    try { await api.iaBorrarSesion(s.id); if (sesionId === s.id) nueva(); await cargarSesiones(); } catch (e) { setError(mensajeDe(e)); }
  }

  async function enviar() {
    const t = texto.trim();
    if (!t || enviando) return;
    setError(''); setEnviando(true); setTexto('');
    setMensajes((m) => [...m, { rol: 'user', texto: t }]);
    try {
      const r = await api.iaChat({ mensaje: t, sesion_id: sesionId, proyecto_id: sesionId === null && proyectoId ? Number(proyectoId) : null, nivel });
      setSesionId(r.sesion_id);
      setMensajes((m) => [...m, { rol: 'model', texto: r.respuesta, usadas: r.herramientas_usadas, costo: r.creditos }]);
      onSaldo(r.saldo);
      void cargarSesiones();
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
    <div className="ia-chat">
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

      <section className="ia-hilo" aria-label="Conversación">
        {!saldo.ia_disponible && <p className="mensaje error" role="status">El asistente no está disponible por ahora. La administración debe activarlo.</p>}
        {saldo.ia_disponible && sinSaldo && (
          <p className="mensaje error" role="status">Te quedaste sin créditos. Pide una recarga a la administración. <button type="button" className="enlace" onClick={onVerCreditos}>Ver mis créditos</button></p>
        )}
        <div className="ia-mensajes" role="log" aria-live="polite" aria-label="Mensajes">
          {mensajes.length === 0 && (
            <div className="ia-bienvenida">
              <h3>¿En qué te ayudo?</h3>
              <p className="tenue">Puedo explicarte un presupuesto, buscar ítems sin precio, revisar un APU o ayudarte a entender los semáforos.
                {sinLectura ? ' Con tu acceso actual no leo tus proyectos: solo lo que me escribas.' : ' Elige abajo el proyecto sobre el que quieres conversar.'}</p>
              <ul className="ia-ejemplos">
                {['¿Cómo va este presupuesto? ¿Qué le falta?', '¿Qué ítems no tienen precio todavía?', 'Revisa el APU del ítem 3 y dime qué datos son menos confiables.'].map((e) => (
                  <li key={e}><button type="button" className="boton chico" onClick={() => setTexto(e)}>{e}</button></li>
                ))}
              </ul>
            </div>
          )}
          {mensajes.map((m, i) => (
            <article key={i} className={m.rol === 'user' ? 'ia-msg yo' : 'ia-msg ia'}>
              <span className="ia-msg-quien">{m.rol === 'user' ? 'Tú' : 'Asistente'}</span>
              <div className="ia-msg-texto">{m.rol === 'user' ? <p>{m.texto}</p> : <TextoAsistente texto={m.texto} />}</div>
              {m.rol === 'model' && typeof window !== 'undefined' && 'speechSynthesis' in window && (
                <button type="button" className="enlace ia-escuchar" onClick={() => escuchar(m.texto)}>🔊 Escuchar o detener</button>
              )}
              {m.rol === 'model' && m.costo !== undefined && (
                <small className="tenue ia-msg-pie">
                  {m.usadas && m.usadas.length > 0 && <>Consultó: {[...new Set(m.usadas)].map((h) => HERRAMIENTAS[h] ?? h).join(', ')} · </>}Costó {creditos(m.costo)} créditos
                </small>
              )}
            </article>
          ))}
          {enviando && <div className="ia-msg ia pensando" role="status"><span className="ia-msg-quien">Asistente</span><div className="ia-puntos" aria-label="Pensando"><i /><i /><i /></div></div>}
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
            <label>Nivel
              <select value={nivel} disabled={enviando} onChange={(e) => setNivel(e.target.value as NivelModelo)} title={NIVELES[nivel].ayuda}>
                {saldo.niveles.map((n) => <option key={n} value={n}>{NIVELES[n].texto}</option>)}
                {saldo.niveles.length === 0 && <option value={nivel}>No disponible</option>}
              </select>
            </label>
            <button type="button" className="boton" disabled={bloqueado || enviando} onClick={() => setLlamando(true)} title="Habla en vivo con el asistente sobre el proyecto elegido">📞 Llamar</button>
            {estimacion && <span className="tenue ia-costo" title="Es el máximo que se aparta antes de responder; lo normal es que cueste bastante menos. Lo no usado se devuelve.">Cuesta hasta {creditos(estimacion.creditos_maximo)} créditos</span>}
          </div>
          <BotonVoz disabled={bloqueado || enviando} onTexto={(t) => setTexto((a) => (a ? `${a} ${t}` : t).slice(0, 4000))} onSaldo={onSaldo} />
          <div className="ia-escribir">
            <textarea value={texto} rows={2} maxLength={4000} placeholder={bloqueado ? 'El asistente no está disponible' : 'Escribe tu pregunta… (Enter envía, Shift+Enter hace un salto de línea)'}
                      aria-label="Tu mensaje" disabled={bloqueado || enviando} onChange={(e) => setTexto(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void enviar(); } }} />
            <button type="button" className="boton primario" disabled={bloqueado || enviando || !texto.trim()} onClick={() => void enviar()}>{enviando ? 'Pensando…' : 'Enviar'}</button>
          </div>
        </div>
      </section>
      {llamando && <PanelLlamada proyecto={sinLectura ? null : visibles.find((p) => String(p.id) === proyectoId) ?? null}
                                onSaldo={onSaldo} onTermino={() => void cargarSesiones()} onCerrar={() => setLlamando(false)} />}
    </div>
  );
}
