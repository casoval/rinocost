/**
 * Worker que lee un IFC y entrega su geometría por bloques (el visor 3D la dibuja a medida que llega).
 *
 *   pantalla -> { tipo: 'abrir', archivo }   worker -> { tipo: 'huella', huella }
 *   pantalla -> { tipo: 'seguir' }           (solo si la huella es la del modelo importado)
 *   worker -> { tipo: 'fase', ... } · { tipo: 'bloque', ... } (varios) · { tipo: 'fin', ... }
 *
 * Qué elementos se dibujan: los que están en el modelo importado (los mismos IfcElement de siempre). Lo demás que trae el
 * archivo (espacios, terreno…) no está en la base de datos y no se puede vincular, así que no se dibuja.
 */
import * as WebIFC from 'web-ifc';
import wasmUrl from 'web-ifc/web-ifc.wasm?url';
import { abrirIfc, type ElementoCrudo } from '../extraerIfc';
import type { Bloque, ElementoBloque, PeticionGeometria, RespuestaGeometria } from './mensajes';

const VERTICES_POR_BLOQUE = 150_000;
const ELEMENTOS_POR_BLOQUE = 4_000;

const responder = (m: RespuestaGeometria, transferir: Transferable[] = []) => self.postMessage(m, { transfer: transferir });

async function huellaDe(contenido: ArrayBuffer): Promise<string> {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', contenido));
  return Array.from(h, (b) => b.toString(16).padStart(2, '0')).join('');
}

let contenido: ArrayBuffer | null = null;

async function abrir(archivo: File): Promise<void> {
  if (!globalThis.crypto?.subtle) throw new Error('Este navegador no permite calcular la huella del archivo (hace falta HTTPS o localhost).');
  contenido = await archivo.arrayBuffer();
  responder({ tipo: 'huella', huella: await huellaDe(contenido) });
}

/** Trozos de un bloque que se está armando. */
class ArmadoBloque {
  pos: Float32Array[] = [];
  nor: Float32Array[] = [];
  col: Uint8Array[] = [];
  idx: Uint32Array[] = [];
  elementos: ElementoBloque[] = [];
  vertices = 0;
  indices = 0;

  cerrar(): Bloque {
    const unir = <T extends Float32Array | Uint8Array | Uint32Array>(partes: T[], Tipo: { new (n: number): T }, n: number): T => {
      const salida = new Tipo(n);
      let o = 0;
      for (const p of partes) { salida.set(p as never, o); o += p.length; }
      return salida;
    };
    return {
      posiciones: unir(this.pos, Float32Array, this.vertices * 3), normales: unir(this.nor, Float32Array, this.vertices * 3),
      colores: unir(this.col, Uint8Array, this.vertices * 3), indices: unir(this.idx, Uint32Array, this.indices), elementos: this.elementos,
    };
  }
}

async function dibujar(): Promise<void> {
  if (!contenido) throw new Error('Primero hay que abrir un archivo.');
  const api = new WebIFC.IfcAPI();
  await api.Init((ruta, prefijo) => (ruta.endsWith('.wasm') ? wasmUrl : prefijo + ruta), true);
  responder({ tipo: 'fase', fase: 'abriendo', total: 0 });
  // COORDINATE_TO_ORIGIN: los modelos georreferenciados traen coordenadas de millones de metros y con float32 se «tiemblan».
  const ext = abrirIfc(api, new Uint8Array(contenido), { settings: { COORDINATE_TO_ORIGIN: true }, conCantidades: false });
  contenido = null;
  try {
    const meta = new Map<number, ElementoCrudo>();
    for (const { id, elemento } of ext.elementosConId()) meta.set(id, elemento);
    responder({ tipo: 'fase', fase: 'dibujando', total: meta.size });

    let b = new ArmadoBloque();
    let conForma = 0;
    const volcar = () => {
      if (!b.elementos.length) return;
      const bloque = b.cerrar();
      responder({ tipo: 'bloque', bloque, hechos: conForma }, [bloque.posiciones.buffer, bloque.normales.buffer, bloque.colores.buffer, bloque.indices.buffer]);
      b = new ArmadoBloque();
    };

    api.StreamAllMeshes(ext.modeloId, (malla) => {
      const m = meta.get(malla.expressID);
      if (!m) return;
      const vStart = b.vertices;
      const iStart = b.indices;
      const geoms = malla.geometries;
      for (let g = 0; g < geoms.size(); g++) {
        const colocada = geoms.get(g);
        const geo = api.GetGeometry(ext.modeloId, colocada.geometryExpressID);
        const v = api.GetVertexArray(geo.GetVertexData(), geo.GetVertexDataSize()); // x y z nx ny nz por vértice
        const ix = api.GetIndexArray(geo.GetIndexData(), geo.GetIndexDataSize());
        const t = colocada.flatTransformation; // 4×4 por columnas
        const n = v.length / 6;
        const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), col = new Uint8Array(n * 3);
        const rgb = [colocada.color.x, colocada.color.y, colocada.color.z].map((c) => Math.max(0, Math.min(255, Math.round(c * 255))));
        for (let k = 0; k < n; k++) {
          const x = v[k * 6], y = v[k * 6 + 1], z = v[k * 6 + 2], nx = v[k * 6 + 3], ny = v[k * 6 + 4], nz = v[k * 6 + 5];
          pos[k * 3] = t[0] * x + t[4] * y + t[8] * z + t[12];
          pos[k * 3 + 1] = t[1] * x + t[5] * y + t[9] * z + t[13];
          pos[k * 3 + 2] = t[2] * x + t[6] * y + t[10] * z + t[14];
          const ax = t[0] * nx + t[4] * ny + t[8] * nz, ay = t[1] * nx + t[5] * ny + t[9] * nz, az = t[2] * nx + t[6] * ny + t[10] * nz;
          const l = Math.hypot(ax, ay, az) || 1;
          nor[k * 3] = ax / l; nor[k * 3 + 1] = ay / l; nor[k * 3 + 2] = az / l;
          col[k * 3] = rgb[0]; col[k * 3 + 1] = rgb[1]; col[k * 3 + 2] = rgb[2];
        }
        // Una transformación con espejo (determinante negativo) invierte los triángulos: se corrige el orden de sus vértices.
        const det = t[0] * (t[5] * t[10] - t[6] * t[9]) - t[4] * (t[1] * t[10] - t[2] * t[9]) + t[8] * (t[1] * t[6] - t[2] * t[5]);
        const indices = new Uint32Array(ix.length);
        for (let k = 0; k < ix.length; k += 3) {
          indices[k] = ix[k] + b.vertices;
          indices[k + 1] = ix[det < 0 ? k + 2 : k + 1] + b.vertices;
          indices[k + 2] = ix[det < 0 ? k + 1 : k + 2] + b.vertices;
        }
        b.pos.push(pos); b.nor.push(nor); b.col.push(col); b.idx.push(indices);
        b.vertices += n;
        b.indices += indices.length;
        geo.delete();
      }
      if (b.vertices === vStart) return; // el elemento no tiene forma
      conForma++;
      b.elementos.push({
        gid: m.global_id, clase: m.clase, nombre: m.nombre, tipo: m.tipo, nivel: m.nivel, materiales: m.materiales,
        vStart, vCount: b.vertices - vStart, iStart, iCount: b.indices - iStart,
      });
      if (b.vertices >= VERTICES_POR_BLOQUE || b.elementos.length >= ELEMENTOS_POR_BLOQUE) volcar();
    });
    volcar();
    responder({ tipo: 'fin', conForma, sinForma: meta.size - conForma });
  } finally {
    ext.cerrar();
  }
}

self.onmessage = async (ev: MessageEvent<PeticionGeometria>) => {
  try {
    if (ev.data.tipo === 'abrir') await abrir(ev.data.archivo);
    else await dibujar();
  } catch (e) {
    responder({ tipo: 'error', mensaje: e instanceof Error ? e.message : 'No se pudo leer la geometría del archivo.' });
  }
};
