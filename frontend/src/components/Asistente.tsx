import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ConsentimientoIa, SaldoIa } from '../tiposIa';
import type { ProyectoResumen } from '../types';
import { Chat } from './ia/Chat';
import { Creditos } from './ia/Creditos';
import { Privacidad } from './ia/Privacidad';
import { creditos } from './ia/formatoIa';
import './administracion.css';
import './ia.css';

type Pestana = 'chat' | 'creditos' | 'privacidad';
const PESTANAS: { id: Pestana; texto: string }[] = [{ id: 'chat', texto: 'Conversar' }, { id: 'creditos', texto: 'Mis créditos' }, { id: 'privacidad', texto: 'Privacidad y acceso' }];

/** El asistente de IA: conversación, créditos y permisos. Es opcional: solo funciona si la persona lo acepta y tiene créditos. */
interface Props {
  proyectos: ProyectoResumen[];
  compacto?: boolean;
  proyectoActual?: number | null;
  onCambio?: (proyectoId: number) => void;
}

export function Asistente({ proyectos, compacto = false, proyectoActual = null, onCambio }: Props) {
  const [pestana, setPestana] = useState<Pestana>('chat');
  const [saldo, setSaldo] = useState<SaldoIa | null>(null);
  const [consent, setConsent] = useState<ConsentimientoIa | null>(null);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0); // sube cuando cambia el saldo, para que «Mis créditos» vuelva a pedir sus datos

  const cargar = useCallback(async () => {
    try { const [s, c] = await Promise.all([api.iaSaldo(), api.iaConsentimiento()]); setSaldo(s); setConsent(c); setError(''); } catch (e) { setError(mensajeDe(e)); }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);

  const alSaldo = (nuevo: number) => { setSaldo((s) => (s ? { ...s, saldo: nuevo } : s)); setVersion((v) => v + 1); };

  // Ventana flotante: solo la conversación (o, la primera vez, lo que hay que aceptar).
  if (compacto) {
    return (
      <div className="ia ia-compacto">
        {error && <p className="mensaje error" role="alert">{error} <button type="button" className="enlace" onClick={() => void cargar()}>Reintentar</button></p>}
        {saldo && consent && (consent.aceptado ? (
          <>
            <small className="ia-saldo-mini">Saldo: <strong>{creditos(saldo.saldo)}</strong> créditos</small>
            <Chat compacto proyectoActual={proyectoActual} onCambio={onCambio} saldo={saldo} consentimiento={consent} proyectos={proyectos} onSaldo={alSaldo} onVerCreditos={() => {}} />
          </>
        ) : <Privacidad consentimiento={consent} proyectos={proyectos} inicial onGuardado={(c) => setConsent(c)} />)}
        {!saldo && !error && <p className="tenue" role="status">Cargando…</p>}
      </div>
    );
  }

  return (
    <section aria-labelledby="t-ia" className="adm ia">
      <header className="cabecera">
        <div>
          <h2 id="t-ia">Asistente</h2>
          <p className="tenue">Pregúntale por tus presupuestos. Es opcional y se paga con créditos; tú decides qué puede ver.</p>
        </div>
        {saldo && <div className="ia-chip-saldo" title="Tu saldo de créditos"><span className="tenue">Saldo</span> <strong>{creditos(saldo.saldo)}</strong></div>}
      </header>
      {error && <p className="mensaje error" role="alert">{error} <button type="button" className="enlace" onClick={() => void cargar()}>Reintentar</button></p>}
      {saldo && consent && (
        consent.aceptado || pestana !== 'chat' ? (
          <>
            <div className="adm-pestanas" role="tablist" aria-label="Secciones del asistente">
              {PESTANAS.map((p) => (
                <button key={p.id} type="button" role="tab" aria-selected={pestana === p.id} className={pestana === p.id ? 'activa' : undefined} onClick={() => setPestana(p.id)}>{p.texto}</button>
              ))}
            </div>
            <div role="tabpanel" className="adm-panel">
              {pestana === 'chat' && <Chat saldo={saldo} consentimiento={consent} proyectos={proyectos} onSaldo={alSaldo} onVerCreditos={() => setPestana('creditos')} />}
              {pestana === 'creditos' && <Creditos saldo={saldo} version={version} />}
              {pestana === 'privacidad' && <Privacidad consentimiento={consent} proyectos={proyectos} onGuardado={(c) => { setConsent(c); if (!c.aceptado) setPestana('chat'); }} />}
            </div>
          </>
        ) : (
          <div className="adm-panel">
            <div className="adm-pestanas" role="tablist" aria-label="Secciones del asistente">
              {PESTANAS.map((p) => (
                <button key={p.id} type="button" role="tab" aria-selected={pestana === p.id} className={pestana === p.id ? 'activa' : undefined} onClick={() => setPestana(p.id)}>{p.texto}</button>
              ))}
            </div>
            <Privacidad consentimiento={consent} proyectos={proyectos} inicial onGuardado={(c) => setConsent(c)} />
          </div>
        )
      )}
      {!saldo && !error && <p className="tenue" role="status">Cargando…</p>}
    </section>
  );
}
