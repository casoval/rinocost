import { useCallback, useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { LlamadaEstado, PropuestaIa } from '../../tiposIa';
import { llamar, type AvisoLlamada, type LlamadaAbierta } from '../../voz/llamada';
import { PropuestaTarjeta } from './PropuestaTarjeta';
import { creditos, reloj } from './formatoIa';

interface Props {
  proyecto: { id: number; nombre: string } | null;
  onSaldo: (saldo: number) => void;
  /** Al colgar: para refrescar la lista de conversaciones. */
  onTermino: () => void;
  onCerrar: () => void;
  onCambio?: (proyectoId: number) => void;
}

const FIN = { colgada: 'Llamada terminada.', tiempo: 'La llamada llegó a su tiempo máximo.', error: 'La llamada se cortó por un problema con el servicio de voz.', audio_invalido: 'La llamada se cortó porque llegó audio no válido.' };

export function PanelLlamada({ proyecto, onSaldo, onTermino, onCerrar, onCambio }: Props) {
  const [estado, setEstado] = useState<LlamadaEstado | null>(null);
  const [fase, setFase] = useState<'antes' | 'conectando' | 'hablando' | 'despues'>('antes');
  const [segundos, setSegundos] = useState(0);
  const [maximo, setMaximo] = useState(0);
  const [mudo, setMudo] = useState(false);
  const [dicho, setDicho] = useState<{ rol: 'user' | 'model'; texto: string }[]>([]);
  const [resumen, setResumen] = useState('');
  const [propuestas, setPropuestas] = useState<PropuestaIa[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const abierta = useRef<LlamadaAbierta | null>(null);
  const vivo = useRef(true);
  const ids = useRef<number[]>([]);

  const cargarPropuestas = useCallback(async () => {
    if (!proyecto || !ids.current.length) return;
    try { setPropuestas((await api.iaPropuestas(proyecto.id)).filter((p) => ids.current.includes(p.id))); } catch (e) { setError(mensajeDe(e)); }
  }, [proyecto]);

  useEffect(() => { api.iaLlamadaEstado().then(setEstado).catch((e) => setError(mensajeDe(e))); }, []);
  useEffect(() => { vivo.current = true; return () => { vivo.current = false; abierta.current?.colgar(); }; }, []);
  useEffect(() => {
    if (fase !== 'hablando') return;
    const t = window.setInterval(() => setSegundos((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [fase]);

  function aviso(a: AvisoLlamada) {
    if (a.tipo === 'lista') { setMaximo(a.max_segundos); setFase('hablando'); }
    else if (a.tipo === 'texto') setDicho((d) => [...d, { rol: a.rol, texto: a.texto }]);
    else if (a.tipo === 'propuestas') { ids.current = a.ids; void cargarPropuestas(); }
    else if (a.tipo === 'error') setError(a.mensaje);
    else if (a.tipo === 'fin') {
      setResumen(`${FIN[a.motivo]} Duró ${reloj(a.segundos)} y costó ${creditos(a.creditos)} créditos.`);
      onSaldo(a.saldo); ids.current = a.propuestas; void cargarPropuestas();
    }
  }

  async function empezar() {
    setError(''); setResumen(''); setDicho([]); setSegundos(0); setMudo(false); setFase('conectando');
    try {
      const l = await llamar(proyecto?.id ?? null, aviso, (cortada) => {
        abierta.current = null;
        if (!vivo.current) return;
        if (cortada) setError('Se perdió la conexión. Solo se cobra el tiempo usado.');
        setFase('despues'); onTermino();
      });
      if (!vivo.current) l.colgar(); else abierta.current = l;
    } catch (e) {
      setFase('antes');
      setError(e instanceof DOMException ? 'No se pudo usar el micrófono. Revisa los permisos del navegador.' : mensajeDe(e));
    }
  }

  async function sobre(accion: (id: number) => Promise<PropuestaIa>, p: PropuestaIa) {
    setOcupado(true); setError('');
    try { await accion(p.id); if (proyecto && accion !== api.iaRechazarPropuesta) onCambio?.(proyecto.id); } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); void cargarPropuestas(); }
  }

  const enCurso = fase === 'conectando' || fase === 'hablando';
  const alcanza = !!estado && estado.saldo >= estado.creditos_por_minuto / 2;
  return (
    <div className="ia-panel-fondo">
      <aside className="ia-panel" role="dialog" aria-modal="true" aria-labelledby="t-llamada">
        <header>
          <div>
            <h3 id="t-llamada">Llamada con el asistente</h3>
            <p className="tenue">{proyecto ? `Proyecto «${proyecto.nombre}».` : 'Sin proyecto: elígelo antes de llamar si quieres preguntar por uno.'}</p>
          </div>
          <button type="button" className="boton chico" onClick={onCerrar} aria-label={enCurso ? 'Colgar y cerrar' : 'Cerrar'}>✕</button>
        </header>

        {estado && !estado.disponible && <p className="mensaje error" role="status">Las llamadas todavía no están habilitadas. La administración debe activarlas.</p>}
        {estado?.disponible && !enCurso && (
          <p className="ia-panel-alt">Cuesta {creditos(estado.creditos_por_minuto)} créditos por minuto y dura como máximo {estado.max_minutos} minutos. Tu audio se procesa en Google y no se guarda; lo que se diga queda escrito en tus conversaciones.</p>
        )}

        <div className="ia-llamada-mandos" role="status">
          {fase === 'conectando' && <span>Conectando…</span>}
          {fase === 'hablando' && <strong className="ia-llamada-reloj">{reloj(segundos)} <small className="tenue">de {reloj(maximo)}</small></strong>}
          {enCurso ? (
            <>
              <button type="button" className="boton" aria-pressed={mudo} disabled={fase !== 'hablando'} onClick={() => { abierta.current?.silenciar(!mudo); setMudo(!mudo); }}>{mudo ? 'Activar micrófono' : 'Silenciar'}</button>
              <button type="button" className="boton ia-colgar" disabled={fase !== 'hablando'} onClick={() => abierta.current?.colgar()}>Colgar</button>
            </>
          ) : (
            <button type="button" className="boton primario" disabled={!estado?.disponible || !alcanza} onClick={() => void empezar()}>{fase === 'despues' ? 'Llamar de nuevo' : '📞 Llamar'}</button>
          )}
        </div>
        {estado?.disponible && !alcanza && <p className="mensaje error" role="status">No te alcanzan los créditos para una llamada.</p>}
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {resumen && <p role="status">{resumen}</p>}

        {dicho.length > 0 && (
          <div className="ia-llamada-texto" role="log" aria-label="Lo que se dijo">
            {dicho.map((d, i) => <p key={i}><strong>{d.rol === 'user' ? 'Tú' : 'Asistente'}:</strong> {d.texto}</p>)}
          </div>
        )}

        {propuestas.length > 0 && (
          <section aria-label="Propuestas de la llamada" className="ia-props">
            <h4>Para revisar</h4>
            {propuestas.map((p) => (
              <PropuestaTarjeta key={p.id} propuesta={p} ocupado={ocupado} onAplicar={(x) => void sobre(api.iaAplicarPropuesta, x)}
                                onRechazar={(x) => void sobre(api.iaRechazarPropuesta, x)} onDeshacer={(x) => void sobre(api.iaDeshacerPropuesta, x)} />
            ))}
          </section>
        )}
      </aside>
    </div>
  );
}
