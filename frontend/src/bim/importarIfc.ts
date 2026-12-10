/**
 * Importa un IFC desde el navegador: lo lee en un Worker (web-ifc), y manda al servidor solo lo extraído, en 3 pasos
 * (abrir importación -> lotes -> finalizar). El archivo NUNCA se sube. Ver backend/app/api/bim.py.
 */
import { api } from '../api';
import type { ModeloBimOut } from '../types';
import type { PeticionAWorker, RespuestaDeWorker } from './ifcWorker';

export interface Progreso {
  fase: 'leyendo' | 'enviando' | 'terminando';
  /** Elementos ya guardados en el servidor. */
  enviados: number;
  /** Elementos que tiene el modelo (sin huecos). */
  total: number;
}

export interface ResultadoImportacion {
  modelo: ModeloBimOut;
  /** Cantidades que no se pudieron mandar por tener un valor inválido (casi siempre 0). */
  descartadas: number;
}

/**
 * @param senal  para cancelar: se detiene el Worker y se borra el modelo a medias del servidor.
 */
export async function importarIfcDesdeNavegador(
  archivo: File,
  proyectoId: number,
  alProgreso: (p: Progreso) => void,
  senal?: AbortSignal,
): Promise<ResultadoImportacion> {
  const worker = new Worker(new URL('./ifcWorker.ts', import.meta.url), { type: 'module' });
  const pedir = (m: PeticionAWorker) => worker.postMessage(m);
  let modeloId: number | null = null;
  let total = 0;
  let enviados = 0;

  const limpiar = async () => {
    worker.terminate();
    if (modeloId !== null) await api.borrarModeloBim(proyectoId, modeloId).catch(() => undefined); // mejor esfuerzo: uno a medias se reemplaza solo al reintentar
  };

  return new Promise<ResultadoImportacion>((resolver, rechazar) => {
    let terminado = false;
    const fallar = async (e: unknown) => {
      if (terminado) return;
      terminado = true;
      await limpiar();
      rechazar(e instanceof Error ? e : new Error('No se pudo importar el modelo.'));
    };
    senal?.addEventListener('abort', () => void fallar(new Error('Importación cancelada.')), { once: true });
    worker.onerror = (ev) => void fallar(new Error(ev.message || 'Falló la lectura del modelo.'));

    worker.onmessage = async (ev: MessageEvent<RespuestaDeWorker>) => {
      if (terminado) return;
      const m = ev.data;
      try {
        if (m.tipo === 'error') throw new Error(m.mensaje);
        if (m.tipo === 'cabecera') {
          total = m.total;
          const modelo = await api.abrirImportacionBim(proyectoId, {
            archivo: archivo.name, huella: m.huella, esquema: m.cabecera.esquema, unidad_longitud: m.cabecera.unidad_longitud,
          });
          modeloId = modelo.id;
          if (terminado) {
            // Se canceló mientras el servidor abría la importación: el modelo nació después de la limpieza.
            await api.borrarModeloBim(proyectoId, modelo.id).catch(() => undefined);
            return;
          }
          alProgreso({ fase: 'leyendo', enviados, total });
          pedir({ tipo: 'siguiente' });
        } else if (m.tipo === 'lote') {
          alProgreso({ fase: 'enviando', enviados, total });
          const r = await api.enviarLoteBim(proyectoId, modeloId!, m.elementos);
          enviados = r.total;
          alProgreso({ fase: 'enviando', enviados, total });
          pedir({ tipo: 'siguiente' });
        } else {
          alProgreso({ fase: 'terminando', enviados, total });
          const modelo = await api.finalizarImportacionBim(proyectoId, modeloId!, m.unidadesPropias);
          terminado = true;
          worker.terminate();
          resolver({ modelo, descartadas: m.descartadas });
        }
      } catch (e) {
        await fallar(e);
      }
    };
    pedir({ tipo: 'abrir', archivo });
  });
}
