/**
 * Worker que lee el IFC fuera del hilo principal (la pantalla no se congela). Protocolo, con empuje bajo demanda:
 *   principal -> { tipo: 'abrir', archivo }      worker -> { tipo: 'cabecera', huella, cabecera, total }
 *   principal -> { tipo: 'siguiente' }           worker -> { tipo: 'lote', elementos } | { tipo: 'fin', unidadesPropias, descartadas }
 * El worker solo produce un lote cuando el principal lo pide, es decir, cuando el servidor ya guardó el anterior:
 * con una conexión lenta no se acumulan lotes en memoria.
 */
import * as WebIFC from 'web-ifc';
import wasmUrl from 'web-ifc/web-ifc.wasm?url';
import { abrirIfc, enLotes, type Cabecera, type ElementoCrudo, type Extraccion } from './extraerIfc';

export const ELEMENTOS_POR_LOTE = 2000; // el servidor acepta hasta 5000

export type PeticionAWorker = { tipo: 'abrir'; archivo: File } | { tipo: 'siguiente' };
export type RespuestaDeWorker =
  | { tipo: 'cabecera'; huella: string; cabecera: Cabecera; total: number }
  | { tipo: 'lote'; elementos: ElementoCrudo[] }
  | { tipo: 'fin'; unidadesPropias: number; descartadas: number }
  | { tipo: 'error'; mensaje: string };

const responder = (m: RespuestaDeWorker) => self.postMessage(m);

/** SHA-256 (hex minúsculas) del contenido del .ifc: es la misma huella que calcula el servidor al recibir un archivo. */
async function huellaDe(contenido: ArrayBuffer): Promise<string> {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', contenido));
  return Array.from(h, (b) => b.toString(16).padStart(2, '0')).join('');
}

let extraccion: Extraccion | null = null;
let lotes: Generator<ElementoCrudo[]> | null = null;

async function abrir(archivo: File): Promise<void> {
  if (!globalThis.crypto?.subtle) {
    throw new Error('Este navegador no permite calcular la huella del archivo (hace falta HTTPS o localhost).');
  }
  const contenido = await archivo.arrayBuffer();
  const huella = await huellaDe(contenido);
  const api = new WebIFC.IfcAPI();
  // Se fuerza la versión de un solo hilo: es la única cuyo .wasm se empaqueta aquí.
  await api.Init((ruta, prefijo) => (ruta.endsWith('.wasm') ? wasmUrl : prefijo + ruta), true);
  extraccion = abrirIfc(api, new Uint8Array(contenido));
  lotes = enLotes(extraccion.elementos(), ELEMENTOS_POR_LOTE);
  responder({ tipo: 'cabecera', huella, cabecera: extraccion.cabecera, total: extraccion.total });
}

function siguiente(): void {
  if (!extraccion || !lotes) throw new Error('Primero hay que abrir un archivo.');
  const r = lotes.next();
  if (!r.done) return responder({ tipo: 'lote', elementos: r.value });
  const fin = { tipo: 'fin' as const, unidadesPropias: extraccion.unidadesPropias(), descartadas: extraccion.descartadas() };
  extraccion.cerrar();
  extraccion = null;
  lotes = null;
  responder(fin);
}

self.onmessage = async (ev: MessageEvent<PeticionAWorker>) => {
  try {
    if (ev.data.tipo === 'abrir') await abrir(ev.data.archivo);
    else siguiente();
  } catch (e) {
    responder({ tipo: 'error', mensaje: e instanceof Error ? e.message : 'No se pudo leer el archivo IFC.' });
  }
};
