import { fechaCorta } from './formatoComunidad';

/** Un pedazo de un mensaje: texto corrido o un enlace http(s). Es lo único que se vuelve «clicable»; nunca se inserta HTML. */
export type Trozo = { tipo: 'texto'; valor: string } | { tipo: 'enlace'; valor: string };

const ENLACE = /https?:\/\/[^\s<>"]+/gi;
const PUNTUACION_FINAL = /[.,;:!?'”’»)\]}]+$/;

/** Parte un mensaje en texto y enlaces (sin la puntuación que cierra la frase: «mira https://x.bo.» no incluye el punto final). */
export function trozos(texto: string): Trozo[] {
  const out: Trozo[] = [];
  let desde = 0;
  for (const m of texto.matchAll(ENLACE)) {
    let url = m[0];
    const sobra = url.match(PUNTUACION_FINAL)?.[0] ?? '';
    // un paréntesis de cierre pertenece a la dirección solo si ella misma abrió uno (p. ej. wikipedia.org/wiki/Foo_(bar))
    if (sobra.startsWith(')') && (url.match(/\(/g)?.length ?? 0) > (url.slice(0, url.length - sobra.length).match(/\)/g)?.length ?? 0)) {
      url = url.slice(0, url.length - sobra.length + 1);
    } else {
      url = url.slice(0, url.length - sobra.length);
    }
    if (url.length <= 'https://'.length) continue;
    const i = m.index!;
    if (i > desde) out.push({ tipo: 'texto', valor: texto.slice(desde, i) });
    out.push({ tipo: 'enlace', valor: url });
    desde = i + url.length;
  }
  if (desde < texto.length) out.push({ tipo: 'texto', valor: texto.slice(desde) });
  return out;
}

/** El servidor manda fechas con o sin zona horaria; sin zona son UTC. */
export function aFecha(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
}

/** «hace 5 min», «hace 3 h», «hace 2 días»; pasado un mes, la fecha. */
export function hace(iso: string, ahora: Date = new Date()): string {
  const seg = Math.max(0, Math.round((ahora.getTime() - aFecha(iso).getTime()) / 1000));
  if (seg < 60) return 'hace un momento';
  const min = Math.floor(seg / 60);
  if (min < 60) return `hace ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `hace ${h} h`;
  const d = Math.floor(h / 24);
  if (d < 31) return d === 1 ? 'ayer' : `hace ${d} días`;
  return fechaCorta(aFecha(iso).toISOString().slice(0, 10));
}

export const plural = (n: number, uno: string, varios: string) => `${n.toLocaleString('es-BO')} ${n === 1 ? uno : varios}`;
