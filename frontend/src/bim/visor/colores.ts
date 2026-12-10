/** Colores del visor 3D (valores RGB 0-255). Funciones puras. */

export type RGB = [number, number, number];

/** Rosado-naranja que destaca sobre casi cualquier color de elemento. */
export const COLOR_SELECCION: RGB = [255, 140, 0];

function hslARgb(h: number, s: number, l: number): RGB {
  const a = s * Math.min(l, 1 - l);
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
  };
  return [f(0), f(8), f(4)];
}

/** Un color estable por clase IFC: la misma clase se ve igual en cualquier modelo y en cualquier sesión. */
export function colorDeClase(clase: string): RGB {
  let h = 2166136261; // FNV-1a
  for (let i = 0; i < clase.length; i++) {
    h ^= clase.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return hslARgb(Math.abs(h) % 360, 0.55, 0.55);
}

/** Mezcla `a` hacia `b` (t = 0 deja `a`, t = 1 deja `b`). */
export function mezclar(a: RGB, b: RGB, t: number): RGB {
  return [Math.round(a[0] + (b[0] - a[0]) * t), Math.round(a[1] + (b[1] - a[1]) * t), Math.round(a[2] + (b[2] - a[2]) * t)];
}
