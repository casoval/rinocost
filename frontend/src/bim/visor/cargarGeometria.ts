/** Lee la geometría de un IFC en un Worker y la va entregando por bloques. El archivo no sale del computador. */
import type { Bloque, PeticionGeometria, RespuestaGeometria } from './mensajes';

export class ArchivoDistinto extends Error {
  constructor() {
    super('Este archivo no es el mismo que importaste a este proyecto (su contenido es distinto), así que sus elementos no coincidirían con los vinculados. Elige el archivo original.');
  }
}

export interface ResultadoGeometria {
  conForma: number;
  sinForma: number;
}

export interface Callbacks {
  alBloque: (b: Bloque, hechos: number) => void;
  alFase: (fase: 'comprobando' | 'abriendo' | 'dibujando', total: number) => void;
}

/**
 * @param huellaEsperada SHA-256 del modelo importado: si el archivo elegido no la tiene, se rechaza antes de leer nada más.
 * @param senal          para cancelar (se detiene el Worker).
 */
export function cargarGeometria(archivo: File, huellaEsperada: string | null, cb: Callbacks, senal?: AbortSignal): Promise<ResultadoGeometria> {
  const worker = new Worker(new URL('./geometriaWorker.ts', import.meta.url), { type: 'module' });
  const enviar = (m: PeticionGeometria) => worker.postMessage(m);
  return new Promise<ResultadoGeometria>((resolver, rechazar) => {
    let terminado = false;
    const acabar = (f: () => void) => { if (terminado) return; terminado = true; worker.terminate(); f(); };
    senal?.addEventListener('abort', () => acabar(() => rechazar(new Error('Carga cancelada.'))), { once: true });
    worker.onerror = (ev) => acabar(() => rechazar(new Error(ev.message || 'Falló la lectura del modelo.')));
    worker.onmessage = (ev: MessageEvent<RespuestaGeometria>) => {
      const m = ev.data;
      if (terminado) return;
      if (m.tipo === 'error') acabar(() => rechazar(new Error(m.mensaje)));
      else if (m.tipo === 'huella') {
        if (huellaEsperada && m.huella !== huellaEsperada) acabar(() => rechazar(new ArchivoDistinto()));
        else enviar({ tipo: 'seguir' });
      } else if (m.tipo === 'fase') cb.alFase(m.fase, m.total);
      else if (m.tipo === 'bloque') cb.alBloque(m.bloque, m.hechos);
      else acabar(() => resolver({ conForma: m.conForma, sinForma: m.sinForma }));
    };
    cb.alFase('comprobando', 0);
    enviar({ tipo: 'abrir', archivo });
  });
}
