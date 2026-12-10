/** Mensajes entre la pantalla y el Worker que lee la geometría. Solo tipos (se importan con `import type`). */

export interface ElementoBloque {
  gid: string;
  clase: string;
  nombre: string | null;
  tipo: string | null;
  nivel: string | null;
  materiales: string[];
  /** Rango de vértices del elemento dentro del bloque (los de sus triángulos están en [iStart, iStart + iCount) de `indices`). */
  vStart: number;
  vCount: number;
  iStart: number;
  iCount: number;
}

/** Un trozo de geometría ya listo para dibujar. Las posiciones están en METROS, con el eje vertical en Y (como three.js). */
export interface Bloque {
  posiciones: Float32Array;
  normales: Float32Array;
  /** Color por vértice (RGB 0-255), el que trae el IFC. */
  colores: Uint8Array;
  /** Índices de triángulos, locales al bloque. */
  indices: Uint32Array;
  elementos: ElementoBloque[];
}

export type PeticionGeometria = { tipo: 'abrir'; archivo: File } | { tipo: 'seguir' };

export type RespuestaGeometria =
  | { tipo: 'huella'; huella: string }
  | { tipo: 'fase'; fase: 'abriendo' | 'dibujando'; total: number }
  | { tipo: 'bloque'; bloque: Bloque; hechos: number }
  | { tipo: 'fin'; conForma: number; sinForma: number }
  | { tipo: 'error'; mensaje: string };
