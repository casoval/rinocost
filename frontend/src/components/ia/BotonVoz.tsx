import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../../api';
import { creditos } from './formatoIa';

export const MAX_SEGUNDOS = 60;

interface Props {
  disabled?: boolean;
  /** El texto transcrito. Con `directo` se envía tal cual (mensaje de voz); sin él se agrega al cuadro para revisarlo. */
  directo?: boolean;
  onTexto: (texto: string) => void;
  onSaldo?: (saldo: number) => void;
}

/** Nota de voz: tocar para grabar, tocar otra vez para terminar (o descartar). */
export function BotonVoz({ disabled, directo, onTexto, onSaldo }: Props) {
  const [grabando, setGrabando] = useState(false);
  const [segundos, setSegundos] = useState(0);
  const [transcribiendo, setTranscribiendo] = useState(false);
  const [aviso, setAviso] = useState('');
  const grabador = useRef<MediaRecorder | null>(null);
  const descartar = useRef(false);
  const vivo = useRef(true);
  useEffect(() => { vivo.current = true; return () => { vivo.current = false; descartar.current = true; if (grabador.current?.state === 'recording') grabador.current.stop(); }; }, []);
  useEffect(() => {
    if (!grabando) return;
    const t = window.setInterval(() => setSegundos((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [grabando]);
  useEffect(() => { if (segundos >= MAX_SEGUNDOS) terminar(false); }, [segundos]);

  async function empezar() {
    setAviso('');
    let micro: MediaStream;
    try { micro = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { setAviso('No se pudo usar el micrófono. Revisa los permisos del navegador.'); return; }
    if (!vivo.current) { micro.getTracks().forEach((t) => t.stop()); return; }
    const tipo = ['audio/webm', 'audio/mp4', 'audio/ogg'].find((t) => MediaRecorder.isTypeSupported(t));
    const r = new MediaRecorder(micro, tipo ? { mimeType: tipo } : undefined);
    const trozos: Blob[] = [];
    r.ondataavailable = (e) => { if (e.data.size) trozos.push(e.data); };
    r.onstop = () => {
      micro.getTracks().forEach((t) => t.stop());
      if (!descartar.current) void transcribir(new Blob(trozos, { type: r.mimeType || tipo }));
    };
    descartar.current = false; grabador.current = r;
    r.start();
    setSegundos(0); setGrabando(true);
  }

  function terminar(tirar: boolean) {
    descartar.current = tirar;
    setGrabando(false); setSegundos(0);
    if (grabador.current?.state === 'recording') grabador.current.stop();
  }

  async function transcribir(audio: Blob) {
    setTranscribiendo(true);
    try {
      const r = await api.iaVoz(audio);
      onSaldo?.(r.saldo);
      if (r.texto) onTexto(r.texto);
      const nota = directo ? 'Enviado.' : 'Revisa el texto antes de enviarlo.';
      setAviso(r.texto ? `${nota} La transcripción costó ${creditos(r.creditos)} créditos.` : 'No se entendió la grabación. Intenta de nuevo.');
    } catch (e) { setAviso(mensajeDe(e)); } finally { setTranscribiendo(false); }
  }

  return (
    <span className="ia-voz">
      {grabando ? (
        <>
          <button type="button" className="boton primario ia-grabando" onClick={() => terminar(false)}>{directo ? '➤ Enviar' : '■ Listo'} ({segundos} s)</button>
          <button type="button" className="boton" onClick={() => terminar(true)}>Descartar</button>
        </>
      ) : (
        <button type="button" className="boton" disabled={disabled || transcribiendo} onClick={() => void empezar()} title="Máximo 1 minuto">
          {transcribiendo ? 'Transcribiendo…' : directo ? '🎤 Mensaje de voz' : '🎤 Dictar'}
        </button>
      )}
      {aviso && <small className="tenue" role="status">{aviso}</small>}
    </span>
  );
}
