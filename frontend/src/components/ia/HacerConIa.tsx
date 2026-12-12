import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConsentimientoIa, EstimacionIa, NivelModelo, PropuestaIa, SaldoIa } from '../../tiposIa';
import type { ProyectoOut } from '../../types';
import { NIVELES, creditos } from './formatoIa';
import { PropuestaTarjeta } from './PropuestaTarjeta';
import { TextoAsistente } from './TextoAsistente';
import '../ia.css';

interface Props {
  proyecto: ProyectoOut;
  /** Después de aplicar o deshacer, el proyecto cambió: se vuelve a pedir y se entrega aquí. */
  onActualizar: (p: ProyectoOut) => void;
}

const EJEMPLOS = [
  'Arma el presupuesto de una vivienda de 80 m² de un piso: obras preliminares, obra gruesa y acabados.',
  'Completa lo que falte en las obras preliminares usando mis bibliotecas.',
];

/** «Hacer con IA»: el botón del proyecto y su panel. La persona elige hacerlo a mano o pedírselo a la IA; la IA solo deja propuestas que se aplican con un clic y se deshacen. */
export function HacerConIa({ proyecto, onActualizar }: Props) {
  const [abierto, setAbierto] = useState(false);
  return (
    <>
      <button type="button" className="boton ia-boton" onClick={() => setAbierto(true)} title="Pídele a la IA que arme o complete este presupuesto. Tú revisas y apruebas">✨ Hacer con IA</button>
      {abierto && <Panel proyecto={proyecto} onActualizar={onActualizar} onCerrar={() => setAbierto(false)} />}
    </>
  );
}

function Panel({ proyecto, onActualizar, onCerrar }: Props & { onCerrar: () => void }) {
  const [saldo, setSaldo] = useState<SaldoIa | null>(null);
  const [consent, setConsent] = useState<ConsentimientoIa | null>(null);
  const [propuestas, setPropuestas] = useState<PropuestaIa[]>([]);
  const [texto, setTexto] = useState('');
  const [nivel, setNivel] = useState<NivelModelo>('rapido');
  const [estimacion, setEstimacion] = useState<EstimacionIa | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [respuesta, setRespuesta] = useState<{ texto: string; costo: number } | null>(null);
  const [error, setError] = useState('');
  const [acepto, setAcepto] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const [s, c, p] = await Promise.all([api.iaSaldo(), api.iaConsentimiento(), api.iaPropuestas(proyecto.id)]);
      setSaldo(s); setConsent(c); setPropuestas(p);
      setNivel((n) => (s.niveles.includes(n) ? n : s.niveles[0] ?? n));
    } catch (e) { setError(mensajeDe(e)); }
  }, [proyecto.id]);
  useEffect(() => { void cargar(); }, [cargar]);
  useEffect(() => {
    const cerrar = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    window.addEventListener('keydown', cerrar);
    return () => window.removeEventListener('keydown', cerrar);
  }, [onCerrar]);

  const listo = !!saldo?.ia_disponible && !!consent?.aceptado && consent.nivel_acceso >= 1 && consent.permite_propuestas && !consent.proyectos_excluidos.includes(proyecto.id);
  useEffect(() => {
    if (!listo || !saldo?.niveles.includes(nivel)) { setEstimacion(null); return; }
    let vivo = true;
    const t = window.setTimeout(() => { api.iaEstimar(nivel, Math.min(texto.length, 49_000), 'presupuesto').then((e) => { if (vivo) setEstimacion(e); }).catch(() => { if (vivo) setEstimacion(null); }); }, 400);
    return () => { vivo = false; window.clearTimeout(t); };
  }, [listo, nivel, texto.length, saldo?.niveles]);

  async function activar() {
    if (!consent) return;
    setOcupado(true); setError('');
    try {
      setConsent(await api.iaFijarConsentimiento({ aceptar: true, nivel_acceso: Math.max(1, consent.nivel_acceso) as 1 | 2, proyectos_excluidos: consent.proyectos_excluidos, permite_propuestas: true }));
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  async function pedir() {
    const t = texto.trim();
    if (!t || trabajando) return;
    setTrabajando(true); setError(''); setRespuesta(null);
    try {
      const r = await api.iaChat({ mensaje: t, proyecto_id: proyecto.id, nivel, agente: 'presupuesto' });
      setRespuesta({ texto: r.respuesta, costo: r.creditos });
      setSaldo((s) => (s ? { ...s, saldo: r.saldo } : s));
      setTexto('');
    } catch (e) { setError(mensajeDe(e)); } finally {
      setTrabajando(false);
      void cargar(); // aunque falle a mitad, lo que ya quedó propuesto se puede revisar
    }
  }

  async function sobrePropuesta(accion: (id: number) => Promise<PropuestaIa>, p: PropuestaIa, cambiaProyecto: boolean) {
    setOcupado(true); setError('');
    try {
      await accion(p.id);
      if (cambiaProyecto) onActualizar(await api.obtener(proyecto.id));
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); void cargar(); }
  }

  const pendientes = propuestas.filter((p) => p.estado === 'pendiente');
  const anteriores = propuestas.filter((p) => p.estado !== 'pendiente').slice(0, 8);

  return (
    <div className="ia-panel-fondo" onMouseDown={(e) => { if (e.target === e.currentTarget) onCerrar(); }}>
      <aside className="ia-panel" role="dialog" aria-modal="true" aria-labelledby="t-hacer-ia">
        <header>
          <div>
            <h3 id="t-hacer-ia">Hacer con IA</h3>
            <p className="tenue">Proyecto «{proyecto.nombre}». La IA propone; tú decides.</p>
          </div>
          <div className="ia-panel-cab-der">
            {saldo && <span className="ia-chip-saldo" title="Tu saldo de créditos"><span className="tenue">Saldo</span> <strong>{creditos(saldo.saldo)}</strong></span>}
            <button type="button" className="boton chico" onClick={onCerrar} aria-label="Cerrar">✕</button>
          </div>
        </header>

        <p className="tenue ia-panel-alt">También puedes armar todo a mano, como siempre: la IA es opcional y no cambia nada hasta que apruebes su propuesta.</p>
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {!saldo && !error && <p className="tenue" role="status">Cargando…</p>}

        {saldo && consent && !saldo.ia_disponible && <p className="mensaje error" role="status">La IA no está disponible por ahora. La administración debe activarla.</p>}

        {saldo?.ia_disponible && consent && consent.proyectos_excluidos.includes(proyecto.id) && (
          <p className="mensaje error" role="status">Excluiste este proyecto de la IA. Quítalo de la lista en Asistente → Privacidad y acceso.</p>
        )}

        {saldo?.ia_disponible && consent && !consent.proyectos_excluidos.includes(proyecto.id) && !listo && (
          <div className="ia-activar panel">
            <p><strong>Para armar con IA necesito tu permiso.</strong> La IA verá este proyecto (y lo que le escribas, enviado a Google Gemini) y podrá <em>proponer</em> cambios. Nunca los aplica sola.</p>
            {!consent.aceptado && (
              <label className="adm-check ia-acepto"><input type="checkbox" checked={acepto} onChange={(e) => setAcepto(e.target.checked)} />
                <span>Entiendo y acepto que mis mensajes y los datos del proyecto se envíen a Google para procesarlos.</span></label>
            )}
            <button type="button" className="boton primario" disabled={ocupado || (!consent.aceptado && !acepto)} onClick={() => void activar()}>Permitir que la IA proponga cambios</button>
          </div>
        )}

        {listo && saldo && (
          <div className="ia-pedir">
            <label>¿Qué quieres que haga?
              <textarea rows={3} maxLength={4000} value={texto} disabled={trabajando} onChange={(e) => setTexto(e.target.value)}
                        placeholder="Describe la obra o lo que falta. Ej.: vivienda de 80 m², un piso, con cubierta de calamina…" />
            </label>
            <ul className="ia-ejemplos">{EJEMPLOS.map((e) => <li key={e}><button type="button" className="boton chico" disabled={trabajando} onClick={() => setTexto(e)}>{e}</button></li>)}</ul>
            <div className="ia-opciones">
              <label>Nivel
                <select value={nivel} disabled={trabajando} onChange={(e) => setNivel(e.target.value as NivelModelo)} title={NIVELES[nivel].ayuda}>
                  {saldo.niveles.map((n) => <option key={n} value={n}>{NIVELES[n].texto}</option>)}
                </select>
              </label>
              {estimacion && <span className="tenue ia-costo" title="Es el máximo que se aparta (varios pasos); lo normal es que cueste bastante menos y lo no usado se devuelve.">Cuesta hasta {creditos(estimacion.creditos_maximo)} créditos</span>}
              <button type="button" className="boton primario" disabled={trabajando || !texto.trim() || saldo.saldo <= 0} onClick={() => void pedir()}>{trabajando ? 'Armando…' : 'Armar con IA'}</button>
            </div>
            {saldo.saldo <= 0 && <p className="mensaje error" role="status">Te quedaste sin créditos. Pide una recarga a la administración.</p>}
            {trabajando && <p className="tenue" role="status">La IA está consultando tu proyecto y tus bibliotecas. Puede tardar un minuto.</p>}
          </div>
        )}

        {respuesta && (
          <div className="ia-msg ia" role="status">
            <span className="ia-msg-quien">IA</span>
            <div className="ia-msg-texto"><TextoAsistente texto={respuesta.texto} /></div>
            <small className="tenue ia-msg-pie">Costó {creditos(respuesta.costo)} créditos</small>
          </div>
        )}

        {pendientes.length > 0 && (
          <section aria-label="Propuestas pendientes" className="ia-props">
            <h4>Para revisar</h4>
            {pendientes.map((p) => (
              <PropuestaTarjeta key={p.id} propuesta={p} ocupado={ocupado} onAplicar={(x) => void sobrePropuesta(api.iaAplicarPropuesta, x, true)}
                                onRechazar={(x) => void sobrePropuesta(api.iaRechazarPropuesta, x, false)} onDeshacer={(x) => void sobrePropuesta(api.iaDeshacerPropuesta, x, true)} />
            ))}
          </section>
        )}
        {anteriores.length > 0 && (
          <section aria-label="Propuestas anteriores" className="ia-props">
            <h4>Anteriores</h4>
            {anteriores.map((p) => (
              <PropuestaTarjeta key={p.id} propuesta={p} ocupado={ocupado} onAplicar={(x) => void sobrePropuesta(api.iaAplicarPropuesta, x, true)}
                                onRechazar={(x) => void sobrePropuesta(api.iaRechazarPropuesta, x, false)} onDeshacer={(x) => void sobrePropuesta(api.iaDeshacerPropuesta, x, true)} />
            ))}
          </section>
        )}
      </aside>
    </div>
  );
}
