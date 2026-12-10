/** Operaciones puras sobre los índices de triángulos del visor (sin three.js, para poder probarlas). */

export interface RangoIndices {
  /** Posición del primer índice del elemento dentro del buffer. */
  iStart: number;
  /** Cuántos índices tiene (3 por triángulo). */
  iCount: number;
}

/**
 * Copia al principio de `destino` los índices de los elementos visibles y devuelve cuántos copió. Es lo que se le pasa al
 * `drawRange` de la malla: ocultar un elemento es dejar de dibujar sus triángulos, sin tocar la geometría.
 * `visibles[k]` corresponde a `rangos[k]`.
 */
export function compactarIndices(origen: Uint32Array, destino: Uint32Array, rangos: RangoIndices[], visibles: ArrayLike<boolean>): number {
  let n = 0;
  for (let k = 0; k < rangos.length; k++) {
    if (!visibles[k]) continue;
    const { iStart, iCount } = rangos[k];
    destino.set(origen.subarray(iStart, iStart + iCount), n);
    n += iCount;
  }
  return n;
}

/**
 * El identificador de un elemento viaja como color (3 bytes) para saber qué hay bajo el puntero. El 0 (negro) es «nada»,
 * por eso el elemento número 0 se codifica como 1. Caben 16 777 215 elementos.
 */
export const MAX_ELEMENTOS_VISOR = 0xffffff - 1;
export function indiceAColor(indice: number): [number, number, number] {
  const id = indice + 1;
  return [(id >> 16) & 255, (id >> 8) & 255, id & 255];
}
export function colorAIndice(r: number, g: number, b: number): number {
  const id = (r << 16) | (g << 8) | b;
  return id === 0 ? -1 : id - 1;
}
