// La llamada en vivo: navegador ↔ nuestro servidor (WebSocket). La clave de Gemini y el reloj que cobra están en el servidor.
import { abrirAudio, type Audio24 } from './audio';

export type AvisoLlamada =
  | { tipo: 'lista'; max_segundos: number; creditos_por_minuto: number }
  | { tipo: 'texto'; rol: 'user' | 'model'; texto: string }
  | { tipo: 'interrumpido' }
  | { tipo: 'propuestas'; ids: number[] }
  | { tipo: 'error'; mensaje: string; codigo: number }
  | { tipo: 'fin'; motivo: 'colgada' | 'tiempo' | 'error' | 'audio_invalido'; segundos: number; creditos: number; saldo: number; propuestas: number[]; sesion_id: number };

export const urlLlamada = (proyectoId: number | null, lugar: Pick<Location, 'protocol' | 'host'> = window.location) =>
  `${lugar.protocol === 'https:' ? 'wss' : 'ws'}://${lugar.host}/api/ia/llamada/ws${proyectoId ? `?proyecto_id=${proyectoId}` : ''}`;

export interface LlamadaAbierta { colgar: () => void; silenciar: (si: boolean) => void }

/** `alTerminar` se llama una sola vez, cuando ya no hay nada abierto. */
export async function llamar(proyectoId: number | null, alAviso: (a: AvisoLlamada) => void, alTerminar: (cortada: boolean) => void): Promise<LlamadaAbierta> {
  let ws: WebSocket | null = null;
  let lista = false;
  // Primero el micrófono: si la persona no lo permite, no se abre la llamada y no se reserva nada.
  const audio: Audio24 = await abrirAudio((pcm) => { if (lista && ws?.readyState === WebSocket.OPEN) ws.send(pcm); });
  let cerrada = false, avisada = false;
  const terminar = () => { if (cerrada) return; cerrada = true; audio.cerrar(); alTerminar(!avisada); };
  ws = new WebSocket(urlLlamada(proyectoId));
  ws.binaryType = 'arraybuffer';
  ws.onmessage = (e) => {
    if (typeof e.data !== 'string') { audio.reproducir(e.data as ArrayBuffer); return; }
    const a = JSON.parse(e.data) as AvisoLlamada;
    if (a.tipo === 'lista') lista = true;
    if (a.tipo === 'interrumpido') audio.callar();
    if (a.tipo === 'fin' || a.tipo === 'error') avisada = true;
    alAviso(a);
    if (a.tipo === 'fin') terminar();
  };
  ws.onclose = terminar;
  return {
    colgar: () => {
      lista = false; audio.callar(); audio.silenciar(true);
      // Se espera el «fin» del servidor (con lo cobrado) antes de cerrar.
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ tipo: 'colgar' }));
      else { ws?.close(); terminar(); }
    },
    silenciar: audio.silenciar,
  };
}
